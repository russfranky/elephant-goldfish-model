#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0

"""Deterministic offline spec-to-code drift verifier for Markdown documents.

Checks active documentation against local repository files using Python stdlib
only (no network access, API keys, or model calls):
  * Broken Relative Link: relative Markdown links that are missing or escape root.
  * Missing File: backticked repo-relative paths that do not exist on disk.
  * Out-of-Bounds Line Range: #Lstart[-Lend] or :start[-end] outside file length.
  * Missing Symbol at Anchor: file::symbol or [`symbol`](file#L...) not found.

Exit codes:
  0: No drift detected.
  1: Drift findings detected.
  2: Invalid arguments or unsafe/unreadable input.
"""

from __future__ import annotations

import argparse
from collections import OrderedDict, defaultdict
from collections.abc import Sequence
import errno
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from urllib.parse import unquote

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_INPUT_BYTES = 10 * 1024 * 1024  # 10 MiB cap per file.
MAX_FINDINGS = 1000
MAX_FILES_SCANNED = 2000
MAX_LINE_CACHE_FILES = 500

INDEX_NAMES = frozenset({"readme.md", "sitemap.md", "index.md"})
DEFAULT_ROOT_PREFIXES = frozenset({
    "skills",
    "agents",
    "resources",
    "scripts",
    "adapters",
    "tests",
    "docs",
    "site",
    "src",
    "lib",
    ".github",
    ".claude-plugin",
    ".codex-plugin",
    ".cursor-plugin",
    "openai",
})
IGNORE_MARKER = "egm-drift:ignore"
_PROPOSED_STATUS_RE = re.compile(
    r"(?i)\bstatus\b\s*[*_:`]*\s*(?:draft|proposed|proposal|not planned|rfc|deprecated|superseded)\b"
)
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*#*\s*$")
_IGNORE_ONLY_RE = re.compile(r"^\s*<!--\s*egm-drift:ignore\s*-->\s*$")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"(`+)([^`]*?)\1")
_SYMBOL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{2,}$")
_CODE_PATH_RE = re.compile(
    r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]*)"
    r"(?:::([A-Za-z_][A-Za-z0-9_]*)|#L(\d+)(?:-L?(\d+))?|:(\d+)(?:-(\d+))?)?$"
)
_ANCHOR_RE = re.compile(r"^L(\d+)(?:-L?(\d+))?$")
_PLACEHOLDER_SUBSTRINGS = ("*", "<", ">", "{", "}", "$", "...", "YYYY-MM-DD")


class UnsafeInputError(ValueError):
  """Raised when an input path violates symlink, size, or root-boundary rules."""


def _has_symlink_component(root: Path, rel: Path) -> bool:
  current = root
  for part in rel.parts:
    current = current / part
    if current.is_symlink():
      return True
  return False


def _read_text_bounded(path: Path, root: Path) -> str:
  """Read a regular UTF-8 file inside root without following symlinks or FIFOs."""
  if path.is_symlink():
    raise UnsafeInputError(f"Refusing symlink: {path}")
  root_resolved = root.resolve()
  abs_path = Path(os.path.normpath(str(path)))
  try:
    rel = abs_path.relative_to(root)
  except ValueError as exc:
    raise UnsafeInputError(f"Path escapes repository root: {path}") from exc
  if _has_symlink_component(root, rel):
    raise UnsafeInputError(f"Refusing symlink component in path: {rel.as_posix()}")

  flags = os.O_RDONLY
  for attr in ("O_NOFOLLOW", "O_NONBLOCK", "O_BINARY"):
    flags |= getattr(os, attr, 0)
  try:
    fd = os.open(abs_path, flags)
  except OSError as exc:
    if exc.errno in (errno.ELOOP, getattr(errno, "EMLINK", errno.ELOOP)):
      raise UnsafeInputError(f"Refusing symlink: {rel.as_posix()}") from exc
    raise UnsafeInputError(f"Cannot open {rel.as_posix()}: {exc.strerror}") from exc

  try:
    fh = os.fdopen(fd, "rb")
  except Exception:
    os.close(fd)
    raise

  with fh:
    st = os.fstat(fh.fileno())
    if not stat.S_ISREG(st.st_mode):
      raise UnsafeInputError(f"Refusing non-regular file: {rel.as_posix()}")
    if st.st_size > MAX_INPUT_BYTES:
      raise UnsafeInputError(
          f"File exceeds {MAX_INPUT_BYTES} byte limit: {rel.as_posix()}"
      )
    if not abs_path.resolve().is_relative_to(root_resolved):
      raise UnsafeInputError(f"Path resolves outside repository root: {rel.as_posix()}")
    raw = fh.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
      raise UnsafeInputError(
          f"File exceeds {MAX_INPUT_BYTES} byte limit: {rel.as_posix()}"
      )

  try:
    return raw.decode("utf-8", errors="strict")
  except UnicodeDecodeError as exc:
    raise UnsafeInputError(f"Invalid UTF-8 in {rel.as_posix()}: {exc}") from exc


def _write_utf8_no_symlink(path: Path, content: str) -> None:
  if path.is_symlink():
    raise UnsafeInputError(f"Refusing to write through symlink: {path}")
  path.parent.mkdir(parents=True, exist_ok=True)
  flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
  for attr in ("O_NOFOLLOW", "O_BINARY"):
    flags |= getattr(os, attr, 0)
  try:
    fd = os.open(path, flags, 0o644)
  except OSError as exc:
    if exc.errno in (errno.ELOOP, getattr(errno, "EMLINK", errno.ELOOP)):
      raise UnsafeInputError(f"Refusing to write through symlink: {path}") from exc
    raise UnsafeInputError(f"Cannot write {path}: {exc.strerror}") from exc
  try:
    fh = os.fdopen(fd, "wb")
  except Exception:
    os.close(fd)
    raise
  with fh:
    fh.write(content.encode("utf-8"))


class _BoundedLineCache:
  """Small LRU cache for target source file lines."""

  def __init__(self, root: Path, max_entries: int = MAX_LINE_CACHE_FILES) -> None:
    self._root = root
    self._max_entries = max_entries
    self._cache: OrderedDict[Path, list[str]] = OrderedDict()

  def get_lines(self, path: Path) -> list[str]:
    if path in self._cache:
      self._cache.move_to_end(path)
      return self._cache[path]
    lines = _read_text_bounded(path, self._root).splitlines()
    self._cache[path] = lines
    if len(self._cache) > self._max_entries:
      self._cache.popitem(last=False)
    return lines


def _discover_prefixes(root: Path, extra: Sequence[str]) -> frozenset[str]:
  prefixes = set(DEFAULT_ROOT_PREFIXES)
  prefixes.update(p.strip("/") for p in extra if p.strip("/"))
  if root.is_dir():
    for entry in root.iterdir():
      if entry.name == ".git" or entry.is_symlink():
        continue
      if entry.is_dir():
        prefixes.add(entry.name)
  return frozenset(prefixes)


def _normalize_heading(title: str) -> str:
  cleaned = re.sub(r"[*_`]", "", title).strip().lower()
  return cleaned


def _is_proposed_doc(text: str) -> bool:
  head = "\n".join(text.splitlines()[:30])
  return _PROPOSED_STATUS_RE.search(head) is not None


def _contains_placeholder(raw: str) -> bool:
  return any(tok in raw for tok in _PLACEHOLDER_SUBSTRINGS)


def _check_target_exists(
    root: Path,
    candidate_abs: Path,
) -> tuple[str, Path | None]:
  """Return ('ok'|'missing'|'escaped'|'symlink', normalized_abs_or_none)."""
  root_resolved = root.resolve()
  norm_str = os.path.normpath(str(candidate_abs))
  norm_path = Path(norm_str)
  try:
    rel = norm_path.relative_to(root)
  except ValueError:
    return "escaped", None
  if _has_symlink_component(root, rel):
    return "symlink", None
  if not norm_path.exists():
    return "missing", None
  if not norm_path.resolve().is_relative_to(root_resolved):
    return "escaped", None
  return "ok", norm_path


def _parse_range_pair(
    start_str: str | None,
    end_str: str | None,
) -> tuple[int, int] | None:
  if start_str is None:
    return None
  start = int(start_str)
  end = int(end_str) if end_str is not None else start
  return start, end


def _verify_line_and_symbol(
    *,
    cache: _BoundedLineCache,
    target_path: Path,
    line_range: tuple[int, int] | None,
    symbol: str | None,
    doc_rel: str,
    lineno: int,
    display_target: str,
    symbol_target: str,
    add_finding,
) -> None:
  if target_path.is_dir():
    if line_range is not None:
      add_finding(
          doc_rel,
          lineno,
          "Out-of-Bounds Line Range",
          display_target,
          "Line anchor targets a directory instead of a file.",
      )
    return

  if line_range is None and symbol is None:
    return

  lines = cache.get_lines(target_path)
  total_lines = len(lines)

  if line_range is not None:
    start, end = line_range
    if start < 1 or end < start or end > total_lines:
      add_finding(
          doc_rel,
          lineno,
          "Out-of-Bounds Line Range",
          display_target,
          f"Referenced range {start}-{end} is outside file length ({total_lines} lines).",
      )
      return
    search_text = "\n".join(lines[start - 1 : end])
    scope_desc = f"lines {start}-{end}"
  else:
    search_text = "\n".join(lines)
    scope_desc = "target file"

  if symbol is not None:
    if re.search(rf"\b{re.escape(symbol)}\b", search_text) is None:
      add_finding(
          doc_rel,
          lineno,
          "Missing Symbol at Anchor",
          symbol_target,
          f"Symbol '{symbol}' was not found in {scope_desc}.",
      )


def _iter_target_docs(
    root: Path,
    targets: Sequence[Path],
) -> tuple[list[Path], list[str]]:
  docs: list[Path] = []
  seen: set[Path] = set()
  skipped_index: list[str] = []

  def _add_doc(path: Path) -> None:
    norm = Path(os.path.normpath(str(path)))
    if norm in seen:
      return
    if len(docs) >= MAX_FILES_SCANNED:
      raise UnsafeInputError(
          f"Exceeded maximum scanned document limit ({MAX_FILES_SCANNED})"
      )
    seen.add(norm)
    docs.append(norm)

  for raw_target in targets:
    candidate = raw_target if raw_target.is_absolute() else (root / raw_target)
    norm = Path(os.path.normpath(str(candidate)))
    try:
      rel = norm.relative_to(root)
    except ValueError as exc:
      raise UnsafeInputError(f"Target escapes repository root: {raw_target}") from exc
    if _has_symlink_component(root, rel):
      raise UnsafeInputError(f"Refusing symlink in target path: {rel.as_posix()}")
    if not norm.exists():
      raise UnsafeInputError(f"Target does not exist: {rel.as_posix()}")
    if norm.is_file():
      _add_doc(norm)
    elif norm.is_dir():
      for entry in sorted(norm.rglob("*.md")):
        entry_rel = entry.relative_to(root)
        if _has_symlink_component(root, entry_rel):
          raise UnsafeInputError(
              f"Refusing symlink in directory walk: {entry_rel.as_posix()}"
          )
        if entry.name.lower() in INDEX_NAMES:
          skipped_index.append(entry_rel.as_posix())
          continue
        _add_doc(entry)
    else:
      raise UnsafeInputError(f"Target is not a regular file or directory: {rel.as_posix()}")

  return docs, skipped_index


def scan_drift(
    repo_root: Path,
    targets: Sequence[Path],
    *,
    skip_proposed: bool = False,
    skip_sections: Sequence[str] = (),
    root_prefixes: Sequence[str] = (),
) -> dict[str, object]:
  """Run deterministic drift checks and return a structured report dict."""
  root = repo_root.resolve()
  if not root.is_dir():
    raise UnsafeInputError(f"Repository root is not a directory: {repo_root}")

  prefixes = _discover_prefixes(root, root_prefixes)
  skip_section_set = {_normalize_heading(name) for name in skip_sections if name.strip()}
  docs, skipped_files = _iter_target_docs(root, targets)
  cache = _BoundedLineCache(root)

  findings: list[dict[str, object]] = []
  seen_findings: set[tuple[str, int, str, str]] = set()
  truncated = False

  def add_finding(
      doc_rel: str,
      lineno: int,
      category: str,
      target: str,
      detail: str,
  ) -> None:
    nonlocal truncated
    key = (doc_rel, lineno, category, target)
    if key in seen_findings:
      return
    if len(findings) >= MAX_FINDINGS:
      truncated = True
      return
    seen_findings.add(key)
    findings.append({
        "doc": doc_rel,
        "line": lineno,
        "severity": "Major",
        "category": category,
        "target": target,
        "detail": detail,
    })

  scanned_count = 0
  for doc_path in docs:
    doc_rel = doc_path.relative_to(root).as_posix()
    text = _read_text_bounded(doc_path, root)
    if skip_proposed and _is_proposed_doc(text):
      skipped_files.append(doc_rel)
      continue
    scanned_count += 1

    fence_char: str | None = None
    fence_len = 0
    skip_heading_level: int | None = None
    ignore_next_line = False

    for lineno, line in enumerate(text.splitlines(), start=1):
      fence_match = _FENCE_RE.match(line)
      if fence_match:
        marker = fence_match.group(1)
        if fence_char is None:
          fence_char = marker[0]
          fence_len = len(marker)
        elif marker[0] == fence_char and len(marker) >= fence_len:
          fence_char = None
          fence_len = 0
        continue
      if fence_char is not None:
        continue

      heading_match = _HEADING_RE.match(line)
      if heading_match:
        level = len(heading_match.group(1))
        title = _normalize_heading(heading_match.group(2))
        if skip_heading_level is not None and level <= skip_heading_level:
          skip_heading_level = None
        if title in skip_section_set:
          skip_heading_level = level
          ignore_next_line = False
          continue
      if skip_heading_level is not None:
        continue

      if _IGNORE_ONLY_RE.match(line):
        ignore_next_line = True
        continue
      if not line.strip():
        continue
      if ignore_next_line:
        ignore_next_line = False
        continue
      if IGNORE_MARKER in line:
        continue

      code_spans = [m.span() for m in _INLINE_CODE_RE.finditer(line)]

      def _inside_code_span(pos: int, _spans=code_spans) -> bool:
        return any(start <= pos < end for start, end in _spans)

      # Check 1: Markdown links whose '[' is outside inline backtick spans.
      link_label_spans: list[tuple[int, int]] = []
      for link_match in _LINK_RE.finditer(line):
        if _inside_code_span(link_match.start()):
          continue
        label_raw = link_match.group(1).strip()
        target_raw = link_match.group(2).strip()
        link_label_spans.append(link_match.span(1))

        if (
            target_raw.startswith(("http://", "https://", "mailto:", "ftp://", "#"))
            or _contains_placeholder(target_raw)
        ):
          continue

        no_query = target_raw.split("?", 1)[0]
        if "#" in no_query:
          path_part, fragment = no_query.split("#", 1)
        else:
          path_part, fragment = no_query, ""
        if not path_part:
          continue
        if "\x00" in path_part:
          add_finding(
              doc_rel,
              lineno,
              "Broken Relative Link",
              target_raw,
              "Link contains a null byte.",
          )
          continue
        decoded_path = unquote(path_part)
        if "\x00" in decoded_path or "\\" in decoded_path:
          add_finding(
              doc_rel,
              lineno,
              "Broken Relative Link",
              target_raw,
              "Link contains unsafe characters or backslashes.",
          )
          continue

        candidate = doc_path.parent / PurePosixPath(decoded_path)
        status, norm_target = _check_target_exists(root, candidate)
        if status != "ok" or norm_target is None:
          add_finding(
              doc_rel,
              lineno,
              "Broken Relative Link",
              target_raw,
              f"Relative link target is {status}.",
          )
          continue

        line_range: tuple[int, int] | None = None
        if fragment:
          anchor_m = _ANCHOR_RE.match(fragment)
          if anchor_m:
            line_range = _parse_range_pair(anchor_m.group(1), anchor_m.group(2))

        symbol: str | None = None
        if label_raw.startswith("`") and label_raw.endswith("`") and len(label_raw) >= 3:
          inner = label_raw.strip("`").strip()
          if _SYMBOL_RE.match(inner) and not (
              line_range is None and inner == norm_target.stem
          ):
            symbol = inner

        _verify_line_and_symbol(
            cache=cache,
            target_path=norm_target,
            line_range=line_range,
            symbol=symbol,
            doc_rel=doc_rel,
            lineno=lineno,
            display_target=target_raw,
            symbol_target=f"{target_raw}::{symbol}" if symbol else target_raw,
            add_finding=add_finding,
        )

      # Check 2-4: Inline backticked repo-relative paths outside link labels.
      for code_match in _INLINE_CODE_RE.finditer(line):
        if any(
            l_start <= code_match.start() and code_match.end() <= l_end
            for l_start, l_end in link_label_spans
        ):
          continue
        raw_token = code_match.group(2).strip().rstrip(".,;")
        if not raw_token or _contains_placeholder(raw_token):
          continue
        if raw_token.startswith(("http://", "https://", "mailto:", "/")):
          continue
        path_m = _CODE_PATH_RE.match(raw_token)
        if not path_m:
          continue
        rel_str = path_m.group(1)
        top_prefix = rel_str.split("/", 1)[0]
        if top_prefix not in prefixes:
          continue
        if "\\" in rel_str or "\x00" in rel_str:
          continue

        symbol = path_m.group(2)
        if path_m.group(3) is not None:
          line_range = _parse_range_pair(path_m.group(3), path_m.group(4))
        elif path_m.group(5) is not None:
          line_range = _parse_range_pair(path_m.group(5), path_m.group(6))
        else:
          line_range = None

        candidate = root / PurePosixPath(rel_str.rstrip("/"))
        status, norm_target = _check_target_exists(root, candidate)
        if status != "ok" or norm_target is None:
          add_finding(
              doc_rel,
              lineno,
              "Missing File",
              raw_token,
              f"Referenced repository path is {status}.",
          )
          continue

        _verify_line_and_symbol(
            cache=cache,
            target_path=norm_target,
            line_range=line_range,
            symbol=symbol,
            doc_rel=doc_rel,
            lineno=lineno,
            display_target=raw_token,
            symbol_target=raw_token,
            add_finding=add_finding,
        )

  by_category: dict[str, int] = defaultdict(int)
  for item in findings:
    by_category[str(item["category"])] += 1

  return {
      "ok": not findings and not truncated,
      "files_scanned": scanned_count,
      "files_skipped": sorted(set(skipped_files)),
      "truncated": truncated,
      "findings": findings,
      "totals": {
          "findings": len(findings),
          "by_category": dict(sorted(by_category.items())),
      },
  }


def format_markdown(report: dict[str, object]) -> str:
  """Render drift findings in EGM egm-drift-report Markdown format."""
  findings = report["findings"]
  assert isinstance(findings, list)
  if not findings:
    return "No drift detected.\n"

  grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
  for item in findings:
    grouped[str(item["doc"])].append(item)

  lines: list[str] = []
  for doc_rel in sorted(grouped):
    lines.append(f"## {doc_rel}")
    lines.append("")
    for item in grouped[doc_rel]:
      lines.append(
          f"* `[{item['severity']}] {item['category']}` | "
          f"Doc: `{item['doc']}:{item['line']}` | "
          f"Code: `{item['target']}` | {item['detail']}"
      )
    lines.append("")
  if report.get("truncated"):
    lines.append(f"*(Output truncated at {MAX_FINDINGS} findings.)*")
    lines.append("")
  return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
      "targets",
      nargs="+",
      type=Path,
      help="Markdown files or directories to scan (relative to --repo-root).",
  )
  parser.add_argument(
      "--repo-root",
      type=Path,
      default=DEFAULT_REPO_ROOT,
      help="Repository root directory (default: repo containing scripts/).",
  )
  parser.add_argument(
      "--skip-proposed",
      action="store_true",
      help="Skip documents with Draft/Proposed/Not planned/RFC/Deprecated status.",
  )
  parser.add_argument(
      "--skip-section",
      action="append",
      default=[],
      dest="skip_sections",
      help="Heading title to skip (repeatable, case-insensitive, e.g. Deferred).",
  )
  parser.add_argument(
      "--root-prefix",
      action="append",
      default=[],
      dest="root_prefixes",
      help="Additional top-level directory prefix to recognize in backticked paths.",
  )
  parser.add_argument(
      "--json",
      action="store_true",
      help="Emit structured JSON output.",
  )
  parser.add_argument(
      "--output",
      type=Path,
      help="Optional output file path (refuses symlinks).",
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
  parser = build_parser()
  args = parser.parse_args(argv)
  try:
    report = scan_drift(
        args.repo_root,
        args.targets,
        skip_proposed=args.skip_proposed,
        skip_sections=args.skip_sections,
        root_prefixes=args.root_prefixes,
    )
    rendered = (
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if args.json
        else format_markdown(report)
    )
    if args.output is not None:
      _write_utf8_no_symlink(args.output, rendered)
    else:
      sys.stdout.write(rendered)
    return 0 if report["ok"] else 1
  except UnsafeInputError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
  raise SystemExit(main())
