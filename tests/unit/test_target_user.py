# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Unit tests for Target User Goldfish persona, .gitignore safety, and segment validator."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
VALIDATOR_PATH = ROOT / "scripts" / "validate_segment.py"

_SPEC = importlib.util.spec_from_file_location("egm_validate_segment", VALIDATOR_PATH)
assert _SPEC and _SPEC.loader
validate_segment_mod = importlib.util.module_from_spec(_SPEC)
sys.modules["egm_validate_segment"] = validate_segment_mod
_SPEC.loader.exec_module(validate_segment_mod)

VALID_SOUL = """# SOUL.md

## Segment label
indie-cli-dev

## Job and trigger
Review a README before running a new CLI tool.

## Why they care
Cannot afford broken configs or leaked tokens.

## What they trust
Open source code and reproducible tests.

## Proof demanded before signup / payment / permission / data
- Signup: Local mode works without an account.
- Payment: Clear pricing page with free tier limits.
- Permission: Least-privilege scopes shown before grant.
- Data: Privacy statement matching runtime behavior.

## Quit triggers
Forced login before seeing value.

## Voice
Direct, skeptical, prefers exact commands.

## Boundaries
Never pastes API keys into chat.

## Observable core task
Install the tool and complete one dry-run review.

## Population and representativeness limits
Excludes non-CLI enterprise buyers and screen-reader-only workflows.

## Calibration status
Uncalibrated Proto (no live interviews yet).

## Provenance
- Tier: Proto
- Sources: none
- Date: 2026-12-26
- Author: qa-fixture
"""

VALID_MEMORY = """# MEMORY.md

## Prior tools and switching cost
Uses plain markdown reviews; zero switching cost.

## What hurt
2026-09: Review bot flooded a PR with 40 false positives.

## Context constraints
Laptop terminal, intermittent connectivity.

## Verbatim voice of customer
- 2026-12-01 [interview]: "Show me the command before asking for login."

## Encounter log
- 2026-12-10 | surface/app version: README | task: dry-run | stall points: missing example | verdict: churn

## Provenance
- Sources: local notes
- Reviewed by: qa-fixture
- Last review: 2026-12-26
"""


def _write_segment(
    base: Path, *, soul: str = VALID_SOUL, memory: str = VALID_MEMORY
) -> Path:
    segment = base / "indie-cli-dev"
    segment.mkdir(parents=True, exist_ok=True)
    (segment / "SOUL.md").write_text(soul, encoding="utf-8")
    (segment / "MEMORY.md").write_text(memory, encoding="utf-8")
    return segment


def test_target_user_persona_contains_required_mandates() -> None:
    text = (ROOT / "agents" / "target_user.md").read_text(encoding="utf-8")
    for marker in (
        "Strict Read-Only Protocol",
        "Anti-Acquiescence",
        "Task-Bound Over Demographic Stereotype",
        "MISSING SEGMENT PAIR",
        "UNSPECIFIED USER SURFACE",
        "Never `Blocker`",
        "Max 5 `Advisory Major`",
        "exact-string",
        "falsifiable real-user validation question",
    ):
        assert marker in text, f"Missing mandate marker in target_user.md: {marker}"


@pytest.mark.parametrize(
    ("path", "expected_ignored"),
    [
        ("docs/users/_template/SOUL.md", False),
        ("docs/users/_template/MEMORY.md", False),
        ("docs/users/indie/SOUL.md", True),
        ("docs/users/indie/soul.md", True),
        ("docs/users/indie/notes.md", True),
        ("docs/users/b2b/cfo/SOUL.md", True),
    ],
)
def test_gitignore_is_fail_closed_for_docs_users(
    path: str, expected_ignored: bool
) -> None:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "check-ignore", "-q", path],
        check=False,
    )
    assert (result.returncode == 0) is expected_ignored


def test_validator_accepts_repo_templates() -> None:
    result = validate_segment_mod.validate_segment(
        ROOT / "docs" / "users" / "_template",
        allow_template=True,
        check_git=True,
    )
    assert result.ok, result.findings


def test_validator_accepts_clean_filled_segment(tmp_path: Path) -> None:
    segment = _write_segment(tmp_path)
    result = validate_segment_mod.validate_segment(segment, check_git=False)
    assert result.ok, result.findings


def test_validator_rejects_missing_files_and_sections(tmp_path: Path) -> None:
    segment = _write_segment(tmp_path)
    (segment / "MEMORY.md").unlink()
    missing = validate_segment_mod.validate_segment(segment, check_git=False)
    assert not missing.ok
    assert any(f.category == "missing_file" and f.file == "MEMORY.md" for f in missing.findings)

    incomplete = _write_segment(tmp_path / "incomplete", soul="# SOUL\n\n## Segment label\nx\n")
    sec = validate_segment_mod.validate_segment(incomplete, check_git=False)
    assert not sec.ok
    assert any(
        f.category == "missing_section" and "Observable core task" in f.message
        for f in sec.findings
    )


def test_validator_rejects_unfilled_placeholders_when_not_template(
    tmp_path: Path,
) -> None:
    soul = VALID_SOUL.replace("indie-cli-dev", "<short label>")
    segment = _write_segment(tmp_path, soul=soul)
    res = validate_segment_mod.validate_segment(segment, check_git=False)
    assert not res.ok
    assert any(f.category == "unfilled_placeholder" and f.file == "SOUL.md" for f in res.findings)


def test_validator_flags_memory_contamination_without_echoing_secret_quotes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret_quote = "CONFIDENTIAL_USER_QUOTE_94827"
    contaminated = VALID_MEMORY + (
        f"\n- {secret_quote}: our team decided to ship this roadmap item after "
        "Advisory Major in goldfish_review_report.md\n"
    )
    segment = _write_segment(tmp_path, memory=contaminated)
    exit_code = validate_segment_mod.main([str(segment), "--no-git-check"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "contamination_team_rationale" in captured.out
    assert "contamination_prior_review_artifact" in captured.out
    assert secret_quote not in captured.out
    assert secret_quote not in captured.err


def test_validator_enforces_gitignore_and_untracked_in_git_repo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.email", "test@example.com"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.name", "Test"],
        check=True,
    )
    segment = _write_segment(repo / "docs" / "users")

    not_ignored = validate_segment_mod.validate_segment(segment, check_git=True)
    assert not not_ignored.ok
    assert any(f.category == "git_not_ignored" for f in not_ignored.findings)

    (repo / ".gitignore").write_text("docs/users/*\n!docs/users/_template/\n", encoding="utf-8")
    ignored_ok = validate_segment_mod.validate_segment(segment, check_git=True)
    assert ignored_ok.ok, ignored_ok.findings

    subprocess.run(
        ["git", "-C", str(repo), "add", "-f", "docs/users/indie-cli-dev/SOUL.md"],
        check=True,
    )
    tracked_bad = validate_segment_mod.validate_segment(segment, check_git=True)
    assert not tracked_bad.ok
    assert any(f.category == "git_tracked" for f in tracked_bad.findings)


def test_validator_rejects_fifo_non_blocking_and_emits_specific_hints(
    tmp_path: Path,
) -> None:
    import json
    import os

    assert "symlink_rejected" in validate_segment_mod._CATEGORY_HINTS
    assert "not_a_file" in validate_segment_mod._CATEGORY_HINTS
    generic_hint = validate_segment_mod._hint_for_category("__unknown_category__")

    # Symlink leaf emits symlink_rejected with its specific hint (not generic).
    sym_seg = tmp_path / "sym_seg"
    sym_seg.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text(VALID_SOUL, encoding="utf-8")
    (sym_seg / "SOUL.md").symlink_to(outside)
    (sym_seg / "MEMORY.md").write_text(VALID_MEMORY, encoding="utf-8")
    sym_res = validate_segment_mod.validate_segment(sym_seg, check_git=False)
    sym_finding = next(f for f in sym_res.findings if f.category == "symlink_rejected")
    sym_dict = sym_res.to_dict()["findings"]
    assert any(
        item["category"] == "symlink_rejected" and item["hint"] != generic_hint
        for item in sym_dict
    ), sym_finding

    # POSIX FIFO must fail fast with not_a_file instead of hanging.
    if hasattr(os, "mkfifo"):
        fifo_seg = tmp_path / "fifo_seg"
        fifo_seg.mkdir()
        os.mkfifo(fifo_seg / "SOUL.md")
        (fifo_seg / "MEMORY.md").write_text(VALID_MEMORY, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR_PATH), "--no-git-check", "--json", str(fifo_seg)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=3,
            check=False,
        )
        assert proc.returncode == 1
        payload = json.loads(proc.stdout)
        fifo_finding = next(f for f in payload["findings"] if f["file"] == "SOUL.md")
        assert fifo_finding["category"] == "not_a_file"
        assert fifo_finding["hint"] != generic_hint
