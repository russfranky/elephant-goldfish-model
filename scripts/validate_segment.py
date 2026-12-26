# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Offline validator for Target User Goldfish segment pairs (SOUL.md + MEMORY.md).

Reports only structural status, file names, line numbers, and rule categories.
Never echoes raw user segment lines so private quotes stay out of logs.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import dataclasses
import errno
import json
import os
from pathlib import Path
import re
import stat
import subprocess

MAX_FILE_BYTES = 1_048_576  # 1 MiB cap per file to keep validation bounded.

REQUIRED_SOUL_SECTIONS: tuple[str, ...] = (
    "Segment label",
    "Job and trigger",
    "Why they care",
    "What they trust",
    "Proof demanded before signup / payment / permission / data",
    "Quit triggers",
    "Voice",
    "Boundaries",
    "Observable core task",
    "Population and representativeness limits",
    "Calibration status",
    "Provenance",
)

REQUIRED_MEMORY_SECTIONS: tuple[str, ...] = (
    "Prior tools and switching cost",
    "What hurt",
    "Context constraints",
    "Verbatim voice of customer",
    "Encounter log",
    "Provenance",
)

# Match template placeholders like <short label> or <YYYY-MM-DD>, ignoring
# HTML comments (<!-- ... -->), autolinks (<https://...>), and math (< 2s > 5).
PLACEHOLDER_RE = re.compile(
    r"<(?!\s|!--|https?://|mailto:)[^<>\r\n]*[^\s<>]>"
)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->")

CONTAMINATION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "team_rationale",
        re.compile(
            r"\b(?:our\s+team\s+decided|we\s+decided\s+to|team\s+rationale|"
            r"roadmap|okrs?|sprint|backlog)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "prior_review_artifact",
        re.compile(
            r"(?:goldfish_review_report|\bpropose\s+fix\b|"
            r"\badvisory\s+major\b|\badvisory\s+nit\b|"
            r"🔴\s*blocker|🟡\s*major|\bpr\s*#\d+)",
            re.IGNORECASE,
        ),
    ),
)

HEADER_RE = re.compile(r"^##\s+(.+?)\s*$")
FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")


@dataclasses.dataclass(frozen=True)
class ValidationFinding:
    """Privacy-safe validation finding without raw segment text."""

    file: str
    line: int
    category: str
    message: str


@dataclasses.dataclass(frozen=True)
class ValidationResult:
    """Aggregate result returned by `validate_segment`."""

    segment_dir: str
    ok: bool
    findings: tuple[ValidationFinding, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "segment_dir": self.segment_dir,
            "ok": self.ok,
            "findings": [dataclasses.asdict(item) for item in self.findings],
        }


def _update_fence_state(
    line: str, active_fence: tuple[str, int] | None
) -> tuple[bool, tuple[str, int] | None]:
    """Track CommonMark fenced code blocks with matched char and length."""
    match = FENCE_OPEN_RE.match(line)
    if active_fence is None:
        if match:
            marker, info = match.group(1), match.group(2)
            # Backtick fence info strings cannot contain backticks.
            if marker[0] == "`" and "`" in info:
                return False, None
            return True, (marker[0], len(marker))
        return False, None
    fence_char, fence_len = active_fence
    if match:
        marker, rest = match.group(1), match.group(2)
        if marker[0] == fence_char and len(marker) >= fence_len and not rest.strip():
            return True, None
    return True, active_fence


def _read_bounded_utf8(
    segment_root: Path,
    filename: str,
    findings: list[ValidationFinding],
) -> str | None:
    path = segment_root / filename
    # Pre-check is_symlink() for platforms without os.O_NOFOLLOW (e.g. Windows).
    if path.is_symlink():
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="symlink_rejected",
                message=f"{filename} must be a regular file, not a symlink",
            )
        )
        return None
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
    )
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        if exc.errno in {errno.ELOOP, getattr(errno, "EMLINK", -1)}:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="symlink_rejected",
                    message=f"{filename} must be a regular file, not a symlink",
                )
            )
        elif exc.errno == errno.ENOENT:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="missing_file",
                    message=f"Required file {filename} is missing",
                )
            )
        else:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="read_error",
                    message=f"Could not open {filename}: {exc.strerror or exc}",
                )
            )
        return None

    try:
        handle = os.fdopen(fd, "rb")
    except OSError as exc:
        os.close(fd)
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="read_error",
                message=f"Could not read {filename}: {exc.strerror or exc}",
            )
        )
        return None

    try:
        with handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode):
                findings.append(
                    ValidationFinding(
                        file=filename,
                        line=0,
                        category="not_a_file",
                        message=f"{filename} must be a regular file",
                    )
                )
                return None
            if info.st_size == 0:
                findings.append(
                    ValidationFinding(
                        file=filename,
                        line=0,
                        category="empty_file",
                        message=f"{filename} is empty",
                    )
                )
                return None
            if info.st_size > MAX_FILE_BYTES:
                findings.append(
                    ValidationFinding(
                        file=filename,
                        line=0,
                        category="file_too_large",
                        message=f"{filename} exceeds {MAX_FILE_BYTES}-byte limit",
                    )
                )
                return None
            raw = handle.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="read_error",
                message=f"Could not read {filename}: {exc.strerror or exc}",
            )
        )
        return None

    if len(raw) > MAX_FILE_BYTES:
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="file_too_large",
                message=f"{filename} exceeds {MAX_FILE_BYTES}-byte limit",
            )
        )
        return None
    if not raw:
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="empty_file",
                message=f"{filename} is empty",
            )
        )
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="invalid_utf8",
                message=f"{filename} is not valid UTF-8 text",
            )
        )
        return None
    if not text.strip():
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="empty_file",
                message=f"{filename} contains only whitespace",
            )
        )
        return None
    return text


def _check_sections(
    filename: str,
    text: str,
    required: Sequence[str],
    findings: list[ValidationFinding],
) -> None:
    sections_has_body: dict[str, bool] = {}
    current_section: str | None = None
    fence: tuple[str, int] | None = None
    for line in text.splitlines():
        in_fence, fence = _update_fence_state(line, fence)
        if in_fence:
            if current_section is not None and line.strip():
                sections_has_body[current_section] = True
            continue
        match = HEADER_RE.match(line)
        if match:
            current_section = match.group(1).strip().lower()
            sections_has_body.setdefault(current_section, False)
        elif current_section is not None and line.strip():
            sections_has_body[current_section] = True
    for section in required:
        key = section.lower()
        if key not in sections_has_body:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="missing_section",
                    message=f"Missing required section '## {section}'",
                )
            )
        elif not sections_has_body[key]:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="empty_section",
                    message=f"Section '## {section}' has no content",
                )
            )


def _check_placeholders(
    filename: str,
    text: str,
    findings: list[ValidationFinding],
) -> None:
    fence: tuple[str, int] | None = None
    for lineno, line in enumerate(text.splitlines(), start=1):
        in_fence, fence = _update_fence_state(line, fence)
        if in_fence:
            continue
        cleaned = HTML_COMMENT_RE.sub("", line)
        if PLACEHOLDER_RE.search(cleaned):
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=lineno,
                    category="unfilled_placeholder",
                    message="Unfilled angle-bracket template placeholder",
                )
            )


def _check_memory_contamination(
    text: str,
    *,
    allow_template: bool,
    findings: list[ValidationFinding],
) -> None:
    """Scan all MEMORY.md lines (including fences and headings) for contamination."""
    seen_first_section = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if HEADER_RE.match(line):
            seen_first_section = True
        elif allow_template and not seen_first_section:
            continue
        for category, pattern in CONTAMINATION_RULES:
            if pattern.search(line):
                findings.append(
                    ValidationFinding(
                        file="MEMORY.md",
                        line=lineno,
                        category=f"contamination_{category}",
                        message=f"Potential {category} contamination detected",
                    )
                )


def _is_repo_template_dir(segment_root: Path) -> bool:
    return (
        segment_root.name == "_template"
        and segment_root.parent.name == "users"
        and segment_root.parent.parent.name == "docs"
    )


def _check_git_safety(
    segment_root: Path,
    *,
    allow_template: bool,
    findings: list[ValidationFinding],
) -> None:
    if allow_template and _is_repo_template_dir(segment_root):
        return
    try:
        top = subprocess.run(
            ["git", "-C", str(segment_root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        findings.append(
            ValidationFinding(
                file=".",
                line=0,
                category="git_check_failed",
                message=f"Could not run git safety check: {exc}",
            )
        )
        return
    if top.returncode != 0:
        if "not a git repository" in (top.stderr or "").lower():
            return
        findings.append(
            ValidationFinding(
                file=".",
                line=0,
                category="git_check_failed",
                message=f"git rev-parse failed with exit code {top.returncode}",
            )
        )
        return
    repo_root = Path(top.stdout.strip()).resolve()
    for filename in ("SOUL.md", "MEMORY.md"):
        target = segment_root / filename
        if not target.exists() and not target.is_symlink():
            continue
        rel = target.relative_to(repo_root).as_posix()
        try:
            tracked = subprocess.run(
                ["git", "-C", str(repo_root), "ls-files", "--error-unmatch", "--", rel],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_check_failed",
                    message=f"Could not check git tracking state: {exc}",
                )
            )
            continue
        if tracked.returncode == 0:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_tracked",
                    message=f"{filename} is tracked by git; real segments must stay untracked",
                )
            )
            continue
        if tracked.returncode != 1:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_check_failed",
                    message=f"git ls-files failed with exit code {tracked.returncode}",
                )
            )
            continue
        try:
            ignored = subprocess.run(
                ["git", "-C", str(repo_root), "check-ignore", "-q", "--", rel],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_check_failed",
                    message=f"Could not check .gitignore state: {exc}",
                )
            )
            continue
        if ignored.returncode == 1:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_not_ignored",
                    message=f"{filename} is not ignored by .gitignore",
                )
            )
        elif ignored.returncode != 0:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_check_failed",
                    message=f"git check-ignore failed with exit code {ignored.returncode}",
                )
            )


def validate_segment(
    segment_dir: Path,
    *,
    allow_template: bool = False,
    check_git: bool = True,
) -> ValidationResult:
    """Validate a Target User segment directory containing SOUL.md and MEMORY.md."""
    findings: list[ValidationFinding] = []
    # Check symlink before exists() so dangling symlinks report invalid_directory.
    if segment_dir.is_symlink():
        return ValidationResult(
            segment_dir=segment_dir.name or str(segment_dir),
            ok=False,
            findings=(
                ValidationFinding(
                    file=".",
                    line=0,
                    category="invalid_directory",
                    message="Segment path must be a regular directory, not a symlink",
                ),
            ),
        )
    if not segment_dir.exists():
        return ValidationResult(
            segment_dir=segment_dir.name or str(segment_dir),
            ok=False,
            findings=(
                ValidationFinding(
                    file=".",
                    line=0,
                    category="missing_directory",
                    message="Segment directory does not exist",
                ),
            ),
        )
    if not segment_dir.is_dir():
        return ValidationResult(
            segment_dir=segment_dir.name or str(segment_dir),
            ok=False,
            findings=(
                ValidationFinding(
                    file=".",
                    line=0,
                    category="invalid_directory",
                    message="Segment path must be a regular directory",
                ),
            ),
        )
    segment_root = segment_dir.resolve()
    soul_text = _read_bounded_utf8(segment_root, "SOUL.md", findings)
    memory_text = _read_bounded_utf8(segment_root, "MEMORY.md", findings)

    if soul_text is not None:
        _check_sections("SOUL.md", soul_text, REQUIRED_SOUL_SECTIONS, findings)
        if not allow_template:
            _check_placeholders("SOUL.md", soul_text, findings)

    if memory_text is not None:
        _check_sections("MEMORY.md", memory_text, REQUIRED_MEMORY_SECTIONS, findings)
        if not allow_template:
            _check_placeholders("MEMORY.md", memory_text, findings)
        _check_memory_contamination(
            memory_text, allow_template=allow_template, findings=findings
        )

    if check_git:
        _check_git_safety(
            segment_root, allow_template=allow_template, findings=findings
        )

    return ValidationResult(
        segment_dir=segment_root.name,
        ok=not findings,
        findings=tuple(findings),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("segment_dir", type=Path, help="Path to docs/users/<segment>")
    parser.add_argument(
        "--allow-template",
        action="store_true",
        help="Allow angle-bracket placeholders and template Rules header",
    )
    parser.add_argument(
        "--no-git-check",
        action="store_true",
        help="Skip git tracking and .gitignore checks",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON output without raw file lines",
    )
    args = parser.parse_args(argv)
    result = validate_segment(
        args.segment_dir,
        allow_template=args.allow_template,
        check_git=not args.no_git_check,
    )
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    elif result.ok:
        print(f"OK: {result.segment_dir}")
    else:
        for item in result.findings:
            loc = f"{item.file}:{item.line}" if item.line else item.file
            print(f"ERROR [{item.category}] {loc}: {item.message}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
