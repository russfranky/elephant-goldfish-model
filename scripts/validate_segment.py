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
import json
from pathlib import Path
import re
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

PLACEHOLDER_RE = re.compile(r"<[^<>\r\n]+>")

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
FENCE_RE = re.compile(r"^\s*```")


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


def _read_bounded_utf8(
    segment_root: Path,
    filename: str,
    findings: list[ValidationFinding],
) -> str | None:
    path = segment_root / filename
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
    if not path.exists():
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="missing_file",
                message=f"Required file {filename} is missing",
            )
        )
        return None
    resolved = path.resolve()
    if not resolved.is_relative_to(segment_root):
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="path_escape",
                message=f"{filename} resolves outside segment directory",
            )
        )
        return None
    if not path.is_file():
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="not_a_file",
                message=f"{filename} must be a regular file",
            )
        )
        return None
    size = path.stat().st_size
    if size == 0:
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="empty_file",
                message=f"{filename} is empty",
            )
        )
        return None
    if size > MAX_FILE_BYTES:
        findings.append(
            ValidationFinding(
                file=filename,
                line=0,
                category="file_too_large",
                message=f"{filename} exceeds {MAX_FILE_BYTES}-byte limit",
            )
        )
        return None
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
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
    present: set[str] = set()
    in_fence = False
    for line in text.splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADER_RE.match(line)
        if match:
            present.add(match.group(1).strip().lower())
    for section in required:
        if section.lower() not in present:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="missing_section",
                    message=f"Missing required section '## {section}'",
                )
            )


def _check_placeholders(
    filename: str,
    text: str,
    findings: list[ValidationFinding],
) -> None:
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if PLACEHOLDER_RE.search(line):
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
    in_fence = False
    seen_first_section = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if HEADER_RE.match(line):
            seen_first_section = True
            continue
        if allow_template and not seen_first_section:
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


def _check_git_safety(
    segment_root: Path,
    *,
    allow_template: bool,
    findings: list[ValidationFinding],
) -> None:
    if allow_template and segment_root.name == "_template":
        return
    try:
        top = subprocess.run(
            ["git", "-C", str(segment_root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return
    if top.returncode != 0:
        return
    repo_root = Path(top.stdout.strip()).resolve()
    for filename in ("SOUL.md", "MEMORY.md"):
        target = segment_root / filename
        if not target.exists() and not target.is_symlink():
            continue
        rel = target.relative_to(repo_root).as_posix()
        tracked = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--error-unmatch", "--", rel],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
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
        ignored = subprocess.run(
            ["git", "-C", str(repo_root), "check-ignore", "-q", "--", rel],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if ignored.returncode != 0:
            findings.append(
                ValidationFinding(
                    file=filename,
                    line=0,
                    category="git_not_ignored",
                    message=f"{filename} is not ignored by .gitignore",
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
    if segment_dir.is_symlink() or not segment_dir.is_dir():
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
