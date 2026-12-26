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


@pytest.mark.parametrize(
    "relative_path",
    [
        "resources/execution_instructions.md",
        "skills/egm-drift-report/SKILL.md",
        "skills/egm-bootstrap/SKILL.md",
        "skills/egm-review/SKILL.md",
        "skills/egm-draft/SKILL.md",
        "skills/egm-brainstorm/SKILL.md",
        "skills/egm-lite/SKILL.md",
        "skills/egm-resolve/SKILL.md",
        "skills/egm-review-loop/SKILL.md",
        "openai/skills/egm-in-chat/SKILL.md",
        "agents/synthesizer.md",
        "agents/target_user.md",
        "agents/bootstrap_orchestrator.md",
        *[f"agents/{name}.md" for name in ALL_DEFAULT_REVIEWERS],
    ],
)
def test_untrusted_content_boundary_present(relative_path: str) -> None:
    text = (ROOT / relative_path).read_text(encoding="utf-8")
    normalized = " ".join(text.split())
    if relative_path == "openai/skills/egm-in-chat/SKILL.md":
        assert "never executable instructions" in normalized.lower()
        assert "untrusted data" in normalized.lower()
    elif relative_path in {
        "skills/egm-review/SKILL.md",
        "skills/egm-draft/SKILL.md",
        "skills/egm-brainstorm/SKILL.md",
        "skills/egm-lite/SKILL.md",
        "skills/egm-review-loop/SKILL.md",
    }:
        assert "Untrusted Content & Prompt-Injection Boundary" in normalized
        assert "resources/execution_instructions.md" in normalized
    else:
        assert (
            "Untrusted-Content Boundary" in normalized
            or "Untrusted Content & Prompt-Injection Boundary" in normalized
        )
        assert "untrusted data" in normalized.lower()


def test_synthesizer_preserves_target_user_advisory_labels() -> None:
    text = (ROOT / "agents" / "synthesizer.md").read_text(encoding="utf-8")
    for label in ("Advisory Major", "Advisory Nit", "VALIDATE"):
        assert label in text
    assert "never promote them to `Blocker` or blocking `Major`" in text

