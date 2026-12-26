# Copyright 2026 Google LLC. SPDX-License-Identifier: Apache-2.0
"""Build versioned runtime archives and a checksum manifest for a draft release."""

import argparse
from collections.abc import Sequence
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

from pack_plugin import build

DEFAULT_REPOSITORY = "russfranky/elephant-goldfish-model"
_GITHUB_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_GITHUB_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$")
HOST_MANIFESTS = ("plugin.json", ".claude-plugin/plugin.json",
                  ".codex-plugin/plugin.json", ".cursor-plugin/plugin.json",
                  ".plugin/plugin.json")


def _valid_slug(candidate: str) -> str | None:
    if not _GITHUB_SLUG_RE.match(candidate):
        return None
    owner, repo = candidate.split("/", 1)
    if owner in {".", ".."} or repo in {".", ".."} or ".." in candidate:
        return None
    return candidate


def _repository_slug(root: Path) -> str:
    """Return owner/repo from plugin.json repository field, with safe fallback."""
    manifest_path = root / "plugin.json"
    if not manifest_path.is_file():
        return DEFAULT_REPOSITORY
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_REPOSITORY
    raw = data.get("repository") if isinstance(data, dict) else None
    if isinstance(raw, str):
        stripped = raw.strip()
        url_match = _GITHUB_URL_RE.match(stripped)
        if url_match:
            slug = _valid_slug(url_match.group(1))
            if slug:
                return slug
        slug = _valid_slug(stripped)
        if slug:
            return slug
    return DEFAULT_REPOSITORY


def version_for_tag(root: Path, tag: str) -> str:
    """Returns the tag version after validating all shipped manifests.

    Args:
        root: Repository root containing the portable and host manifests.
        tag: Release tag in vMAJOR.MINOR.PATCH format, without leading zeroes.

    Returns:
        The version without the leading v.

    Raises:
        ValueError: The tag is invalid or a manifest version does not match it.
    """
    if not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", tag):
        raise ValueError("Tag must be vMAJOR.MINOR.PATCH without leading zeroes")
    version = tag[1:]
    for relative in HOST_MANIFESTS:
        manifest = json.loads((root / relative).read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError(f"{relative}: manifest must be a JSON object")
        if manifest.get("version") != version:
            raise ValueError(f"{relative}: version must match {tag}")
    return version


def prepare(root: Path, tag: str, output: Path, commit: str) -> None:
    """Builds runtime archives, checksums, and draft notes in a new directory.

    Args:
        root: Repository root containing the runtime sources and manifests.
        tag: Release tag matching every shipped manifest version.
        output: New destination directory; an existing candidate is never replaced.
        commit: Caller-declared source identity as 40 lowercase hexadecimal digits.
            This function does not verify that it identifies the source checkout.

    Raises:
        ValueError: The tag, manifest versions, commit, or runtime inputs are invalid.
        FileExistsError: The destination already exists.
        OSError: Reading sources, building archives, or writing output fails.
    """
    version = version_for_tag(root, tag)
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise ValueError("Source commit must be a full Git SHA")
    repo_slug = _repository_slug(root)
    output.mkdir(parents=True, exist_ok=False)
    try:
        checksums = []
        for target in ("claude", "openai"):
            _, archive = build(root, target, output / "build")
            destination = output / f"egm-{target}-{version}.zip"
            archive.rename(destination)
            digest = hashlib.sha256(destination.read_bytes()).hexdigest()
            checksums.append(f"{digest}  {destination.name}\n")
        (output / "SHA256SUMS").write_text("".join(checksums), encoding="utf-8")
        (output / "RELEASE_NOTES.md").write_text(
            f"# EGM {version}\n\nDeclared source: `{commit}`\nTag: `{tag}`\n\n"
            "Local source identity is caller-supplied and is not verified by this script. "
            "Publish only workflow-built candidates after exact-artifact checks.\n\n"
            "Runtime archives: Claude and OpenAI. Verify downloads with "
            "`sha256sum -c SHA256SUMS`.\n\n"
            "For CI-built candidates, verify each ZIP with "
            f"`gh attestation verify FILE --repo {repo_slug} "
            f"--signer-workflow {repo_slug}/.github/workflows/release.yml "
            "--source-ref refs/heads/main`. "
            "Provenance identifies the main-branch workflow run; the tagged source "
            "commit is recorded above. Local builds have no attestation.\n\n"
            "## Changes\n\nMaintainer: summarize changes and migration steps before publishing.\n\n"
            "## Verification\n\nOffline unit tests and runtime packaging are checked by CI. "
            "Live installation, workflow execution, reviewer isolation, directory approval, "
            "and cloud-host support are not established by this build. "
            "Maintainer: attach exact-bundle host evidence and limitations before publishing.\n",
            encoding="utf-8",
        )
    except BaseException:
        shutil.rmtree(output, ignore_errors=True)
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
    "tool": "prepare_release.py",
    "schema_version": "1.0",
    "description": "Build versioned runtime archives, SHA256SUMS, and draft RELEASE_NOTES.md for a release.",
    "usage": "python3 scripts/prepare_release.py --tag vMAJOR.MINOR.PATCH --commit SHA40 --output DIR [--json]",
    "flags": [
        {"name": "--tag", "required": True, "type": "str", "description": "Release tag in vMAJOR.MINOR.PATCH format matching all host manifests."},
        {"name": "--commit", "required": True, "type": "str", "description": "Full 40-character lowercase Git SHA declared in release notes."},
        {"name": "--output", "required": True, "type": "path", "description": "New output directory (must not already exist)."},
        {"name": "--json", "required": False, "type": "flag", "description": "Emit structured JSON metadata or error envelope."},
        {"name": "--describe", "required": False, "type": "flag", "description": "Print this JSON contract and exit 0."},
    ],
    "exit_codes": {"0": "Release candidate built cleanly or --describe emitted.", "1": "Validation, version drift, or I/O error.", "2": "Invalid argparse CLI syntax."},
    "json_output_schema": {
        "success": {"ok": True, "tag": "str", "version": "str", "commit": "str", "repository": "str", "output": "str", "archives": [{"file": "str", "sha256": "str"}]},
        "error": {"ok": False, "error": {"code": "release_error | invalid_arguments", "message": "str", "hint": "str"}},
    },
}


def _hint_for_error(message: str) -> str:
    low = message.lower()
    if "tag must" in low:
        return "Pass --tag in strict vMAJOR.MINOR.PATCH format without leading zeroes."
    if "version must match" in low:
        return "Align version across plugin.json and all host manifests before building a release."
    if "git sha" in low:
        return "Pass a full 40-character lowercase hexadecimal commit SHA to --commit."
    if "file exists" in low or "already exists" in low:
        return "Choose a fresh --output directory that does not already exist."
    return "Run with --describe for usage and verify manifest versions and --output."


def build_parser() -> _AgentArgumentParser:
    parser = _AgentArgumentParser(description=__doc__)
    parser.add_argument(
        "--describe",
        action=_DescribeAction,
        help="Print machine-readable CLI schema as JSON and exit 0.",
    )
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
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
    root = Path(__file__).resolve().parents[1]
    try:
        prepare(root, args.tag, args.output, args.commit)
        if args.json:
            archives = []
            for line in (args.output / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
                digest, filename = line.split("  ", 1)
                archives.append({"file": filename, "sha256": digest})
            print(json.dumps({
                "ok": True,
                "tag": args.tag,
                "version": args.tag[1:],
                "commit": args.commit,
                "repository": _repository_slug(root),
                "output": str(args.output),
                "archives": archives,
            }, indent=2, ensure_ascii=False, allow_nan=False))
    except (ValueError, OSError) as exc:
        if args.json:
            print(json.dumps({
                "ok": False,
                "error": {
                    "code": "release_error",
                    "message": str(exc),
                    "hint": _hint_for_error(str(exc)),
                },
            }, indent=2, ensure_ascii=False, allow_nan=False))
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
