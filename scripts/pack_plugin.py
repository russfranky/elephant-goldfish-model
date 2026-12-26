# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Build runtime folders and reproducible ZIPs without development files."""

import argparse
from collections.abc import Sequence
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

SHARED = (
    "plugin.json", "LICENSE", "README.md",
    "skills/*/SKILL.md", "skills/*/agents/openai.yaml",
    "skills/*/assets/*.svg", "skills/*/assets/*.png", "skills/*/references/*.md",
    "skills/*/references/*.json", "agents/*.md", "resources/*.md",
    "resources/document_standards/*.md", "docs/index.md", "docs/getting_started.md",
    "docs/harnesses.md", "docs/claude.md", "docs/codex.md", "docs/faq.md",
    "docs/privacy.md", "docs/releases.md", "docs/target_user.md",
    "docs/users/_template/*.md",
    "assets/*.svg", "assets/*.png", "docs/assets/*.svg", "docs/assets/*.png",
)
HOST = {
    "claude": (".claude-plugin/plugin.json", ".claude-plugin/icon.png",
               ".claude-plugin/agents/*.md"),
    "openai": (".codex-plugin/plugin.json",),
}
SKILLS = (
    "egm-bootstrap", "egm-brainstorm", "egm-draft", "egm-drift-report",
    "egm-lite", "egm-resolve", "egm-review", "egm-review-loop",
)
REQUIRED_SKILL_FILES = ("SKILL.md", "agents/openai.yaml", "assets/icon.svg")
OPENAI_FILES = tuple(
    f"openai/skills/egm-in-chat/{name}"
    for name in REQUIRED_SKILL_FILES
)
REQUIRED_SHARED = (
    "plugin.json", "LICENSE", "README.md", "assets/icon.svg",
    "docs/index.md", "docs/getting_started.md", "docs/harnesses.md",
    "docs/claude.md", "docs/codex.md", "docs/faq.md", "docs/privacy.md",
    "docs/target_user.md", "docs/users/_template/SOUL.md",
    "docs/users/_template/MEMORY.md",
    "resources/README.md", "resources/execution_instructions.md",
    "skills/egm-bootstrap/references/worker-return.schema.json",
    "skills/egm-bootstrap/references/templates.md",
    "skills/egm-draft/references/design_doc.md",
    "skills/egm-lite/references/rubrics.md",
    "skills/egm-lite/references/templates.md",
) + tuple(
    f"skills/{skill}/{name}"
    for skill in SKILLS
    for name in REQUIRED_SKILL_FILES
) + tuple(
    f"agents/{name}.md" for name in (
        "bootstrap_orchestrator", "codebase_details", "comprehension",
        "design_critic", "implementation_readiness", "inventive_catalyst",
        "structural", "style", "synthesizer", "target_user", "zoom_out",
    )
) + tuple(
    f"resources/document_standards/{name}-standard.md" for name in (
        "feature-spec", "heilmeier", "implementation-readiness",
        "re-implementation", "zoom-out",
    )
)


def require_object(value: object, name: str) -> dict:
  """Return a manifest value that must be a JSON object, or name the bad field."""
  if not isinstance(value, dict):
    raise ValueError(f"Invalid manifest {name}: {value!r}")
  return value


def _is_symlink_or_junction(path: Path) -> bool:
  return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def build(root: Path, target: str, output: Path) -> tuple[Path, Path]:
  """Write a new runtime folder and ZIP; refuse unsafe inputs or overwrites."""
  root = root.resolve()
  folder = output.resolve() / f"egm-{target}"
  archive = folder.with_suffix(".zip")
  if any(path.exists() or _is_symlink_or_junction(path) for path in (folder, archive)):
    raise ValueError("Output folder or ZIP already exists")
  if folder == root or root.is_relative_to(folder) or folder.is_relative_to(root):
    raise ValueError("Output must be outside the source tree")
  sources = {}
  extra = OPENAI_FILES if target == "openai" else ()
  for pattern in SHARED + HOST[target] + extra:
    for path in root.glob(pattern):
      relative = path.relative_to(root)
      if any(_is_symlink_or_junction(root / Path(*relative.parts[:i]))
             for i in range(1, len(relative.parts) + 1)):
        raise ValueError(f"Symlink in runtime path: {relative}")
      if not path.resolve().is_relative_to(root):
        raise ValueError(f"Path outside source: {relative}")
      if path.is_file():
        destination = relative.relative_to("openai") if pattern in extra else relative
        if destination in sources and sources[destination] != path:
          raise ValueError(f"Duplicate bundle path: {destination}")
        sources[destination] = path
  for name in REQUIRED_SHARED + (HOST[target][0],) + extra:
    destination = Path(name).relative_to("openai") if name in extra else Path(name)
    if destination not in sources:
      raise ValueError(f"Missing required file: {name}")
  manifest = require_object(
      json.loads((root / HOST[target][0]).read_text(encoding="utf-8")), HOST[target][0])
  portable = require_object(
      json.loads((root / "plugin.json").read_text(encoding="utf-8")), "plugin.json")
  extensions = require_object(portable.get("extensions", {}), "extensions")
  openai = require_object(extensions.get("com.openai", {}), "com.openai")
  if manifest.get("hooks") or portable.get("hooks") or openai.get("hooks"):
    raise ValueError("Directory packages cannot contain hooks")
  for metadata in (manifest, portable, openai):
    if any(metadata.get(key) for key in ("mcpServers", "mcp", "apps")):
      raise ValueError("This runtime builder does not package MCP or app dependencies")
  agents = manifest.get("agents", [])
  if not isinstance(agents, (str, list)):
    raise ValueError(f"Invalid manifest agents: {agents!r}")
  references = [agents] if isinstance(agents, str) else list(agents)
  if target == "openai":
    skills_root = manifest.get("skills", "./skills/")
    if not isinstance(skills_root, str) or not skills_root:
      raise ValueError(f"Invalid manifest skills path: {skills_root!r}")
    references.extend(str(Path(skills_root) / skill / "SKILL.md") for skill in SKILLS)
    # Codex reads the host manifest, so check it as well as the portable copy.
    interfaces = [manifest.get("interface", {})]
    if "interface" in openai:
      interfaces.append(openai["interface"])
    for interface in interfaces:
      require_object(interface, "interface")
      for key in ("composerIcon", "logo"):
        if not interface.get(key):
          raise ValueError(f"Missing OpenAI interface reference: {key}")
        references.append(interface[key])
  else:
    references.append(manifest.get("icon", "./.claude-plugin/icon.png"))
  for reference in references:
    if not isinstance(reference, str):
      raise ValueError(f"Invalid manifest reference: {reference!r}")
    path = Path(reference)
    if path.is_absolute() or ".." in path.parts or path not in sources:
      raise ValueError(f"Unbundled manifest reference: {reference}")
  _write(sources, folder, archive)
  return folder, archive


def _write(sources: dict[Path, Path], folder: Path, archive: Path) -> None:
  """Copy sources into a new folder and a byte-reproducible ZIP."""
  output = folder.parent
  output.mkdir(parents=True, exist_ok=True)
  # mkdir and hardlink_to refuse existing paths, so this call owns what they create.
  folder.mkdir()
  linked = False
  try:
    with tempfile.TemporaryDirectory(prefix=".egm-", dir=output) as temporary:
      staged = Path(temporary) / archive.name
      with zipfile.ZipFile(staged, "x", zipfile.ZIP_DEFLATED) as bundle:
        for relative in sorted(sources):
          data = sources[relative].read_bytes()
          destination = folder / relative
          destination.parent.mkdir(parents=True, exist_ok=True)
          destination.write_bytes(data)
          destination.chmod(0o644)
          info = zipfile.ZipInfo(relative.as_posix(), (1980, 1, 1, 0, 0, 0))
          info.create_system = 3
          info.external_attr = 0o100644 << 16
          info.compress_type = zipfile.ZIP_DEFLATED
          bundle.writestr(info, data)
      # Windows exclusive file creation can follow a dangling symlink. Linking
      # the completed ZIP claims the final directory entry without following it.
      archive.hardlink_to(staged)
      linked = True
  except BaseException:
    # Partial output would block every retry. A ZIP another build claimed stays.
    shutil.rmtree(folder, ignore_errors=True)
    if linked:
      archive.unlink(missing_ok=True)
    raise


class _DescribeRequested(Exception):
  """Raised by --describe to emit the machine-readable CLI contract."""


class _DescribeAction(argparse.Action):
  def __init__(self, option_strings, dest, help=None):
    super().__init__(option_strings=option_strings, dest=dest, nargs=0, help=help)

  def __call__(self, parser, namespace, values, option_string=None):
    raise _DescribeRequested()


class _AgentArgumentError(Exception):
  """Raised by _AgentArgumentParser to emit structured errors cleanly."""

  def __init__(self, message: str) -> None:
    super().__init__(message)
    self.message = message


def _argv_wants_json(argv: Sequence[str]) -> bool:
  for token in argv:
    if token == "--":
      return False
    if token == "--json":
      return True
  return False


class _AgentArgumentParser(argparse.ArgumentParser):
  def error(self, message: str):
    raise _AgentArgumentError(message)


CLI_DESCRIPTOR: dict[str, object] = {
    "tool": "pack_plugin.py",
    "schema_version": "1.0",
    "description": "Build deterministic Claude and OpenAI runtime plugin folders and ZIP archives.",
    "usage": "python3 scripts/pack_plugin.py --target {claude,openai} --output DIR [--json]",
    "flags": [
        {"name": "--target", "required": True, "choices": sorted(HOST), "description": "Target runtime bundle."},
        {"name": "--output", "required": True, "type": "path", "description": "Output directory for folder and ZIP."},
        {"name": "--json", "required": False, "type": "flag", "description": "Emit JSON metadata or error envelope."},
        {"name": "--describe", "required": False, "type": "flag", "description": "Print this JSON contract and exit 0."},
    ],
    "exit_codes": {"0": "Bundle built cleanly or --describe emitted.", "1": "Packaging, validation, or I/O error.", "2": "Invalid argparse CLI syntax."},
    "json_output_schema": {
        "success": {"ok": True, "target": "str", "folder": "str", "archive": "str", "files": "int", "bytes": "int", "sha256": "str"},
        "error": {"ok": False, "error": {"code": "packaging_error | invalid_arguments", "message": "str", "hint": "str"}},
    },
}


def _hint_for_error(message: str) -> str:
  low = message.lower()
  if "already exists" in low:
    return "Pass a fresh --output directory that does not already contain egm-<target> or egm-<target>.zip."
  if "source tree" in low:
    return "Choose an --output directory outside the repository root (for example under $(mktemp -d))."
  if "symlink" in low:
    return "Remove symlinks from bundled runtime paths and rerun."
  if "missing required file" in low:
    return "Restore the missing bundled file and re-verify required runtime layout."
  if "hooks" in low or "mcp" in low:
    return "Remove hooks, mcpServers, mcp, or apps keys from plugin manifests before packaging."
  if "not a directory" in low or "permission denied" in low or "file exists" in low:
    return "Pass a writable directory path (not a file) to --output."
  return "Run with --describe for usage and verify manifest paths and --output directory."


def build_parser() -> _AgentArgumentParser:
  parser = _AgentArgumentParser(description=__doc__)
  parser.add_argument(
      "--describe",
      action=_DescribeAction,
      help="Print machine-readable CLI schema as JSON and exit 0.",
  )
  parser.add_argument("--target", required=True, choices=HOST)
  parser.add_argument("--output", required=True, type=Path)
  parser.add_argument("--json", action="store_true", help="Emit JSON output or error envelope.")
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
  raw_argv = list(sys.argv[1:] if argv is None else argv)
  parser = build_parser()
  try:
    args = parser.parse_args(raw_argv)
  except _DescribeRequested:
    print(json.dumps(CLI_DESCRIPTOR, indent=2, ensure_ascii=False, allow_nan=False))
    return 0
  except _AgentArgumentError as exc:
    if _argv_wants_json(raw_argv):
      print(json.dumps({
          "ok": False,
          "error": {
              "code": "invalid_arguments",
              "message": exc.message,
              "hint": "Run with --describe to inspect valid flags and usage.",
          },
      }, indent=2, ensure_ascii=False, allow_nan=False))
    print(f"Error: {exc.message}", file=sys.stderr)
    return 2
  source_root = Path(__file__).resolve().parents[1]
  try:
    runtime, bundle = build(source_root, args.target, args.output)
    raw = bundle.read_bytes() if args.json else b""
  except (ValueError, OSError) as exc:
    hint = _hint_for_error(str(exc))
    if args.json:
      print(json.dumps({
          "ok": False,
          "error": {"code": "packaging_error", "message": str(exc), "hint": hint},
      }, indent=2, ensure_ascii=False, allow_nan=False))
    print(f"Error: {exc}", file=sys.stderr)
    return 1
  if args.json:
    with zipfile.ZipFile(bundle) as zf:
      file_count = len(zf.namelist())
    print(json.dumps({
        "ok": True,
        "target": args.target,
        "folder": str(runtime),
        "archive": str(bundle),
        "files": file_count,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }, indent=2, ensure_ascii=False, allow_nan=False))
  else:
    print(f"Runtime: {runtime}\nZIP: {bundle}")
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
