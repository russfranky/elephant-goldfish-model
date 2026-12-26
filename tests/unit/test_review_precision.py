# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Unit tests for self-falsification, unanimity-as-warning, and advisory precision rules."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

ALL_DEFAULT_REVIEWERS = (
    "codebase_details",
    "comprehension",
    "design_critic",
    "implementation_readiness",
    "inventive_catalyst",
    "structural",
    "style",
    "zoom_out",
)


@pytest.mark.parametrize("persona", ALL_DEFAULT_REVIEWERS)
def test_all_default_reviewers_require_self_falsification(persona: str) -> None:
    text = (ROOT / "agents" / f"{persona}.md").read_text(encoding="utf-8")
    assert "Self-Falsification Before Reporting" in text
    assert "attempt to disprove it" in text


def test_synthesizer_warns_against_same_family_unanimity() -> None:
    text = (ROOT / "agents" / "synthesizer.md").read_text(encoding="utf-8")
    assert "Unanimity-as-Warning & Minority Preservation" in text
    assert "correlated blind spots" in text
    assert "never discard a single-instance" in text


def test_review_loop_keeps_target_user_findings_non_blocking() -> None:
    text = " ".join(
        (ROOT / "skills/egm-review-loop/SKILL.md").read_text(encoding="utf-8").split()
    )
    assert "self-falsify candidate Blockers and Majors" in text
    assert (
        "Findings from the opt-in `target_user` reviewer (`Advisory Major`, "
        "`Advisory Nit`, and `VALIDATE`) are advisory-only and never make a "
        "round unclean or block convergence."
    ) in text


def test_resolve_handles_target_user_advisory_adjudication() -> None:
    text = " ".join(
        (ROOT / "skills/egm-resolve/SKILL.md").read_text(encoding="utf-8").split()
    )
    assert "Target User Advisory Findings (`egm-target-user`)" in text
    assert "`accept` -> `PROPOSE FIX`" in text
    assert "`reject with reason` -> `CONTEST`" in text
    assert "`promote to VALIDATE` -> `ESCALATE`" in text
    assert "Advisory Major | Advisory Nit | VALIDATE" in text
    assert "Never escalate an advisory finding from `egm-target-user` to `Blocker`." in text
