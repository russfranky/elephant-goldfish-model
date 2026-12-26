# Test Plan: EGM Drift Report Skill

Frontmatter and link checks run in `pytest tests/unit` (see [TESTING.md](../../TESTING.md)).

## Protocol Verification Checklist

When evaluating or exploring `egm-drift-report` interactively in chat, verify:

-   **Strict Read-Only Audit:** Never edits source code or design documents; leaves reconciliation decisions to the human.
-   **Index-File Skipping:** Skips navigation indexes (`README.md` inside `docs/designs/`, `SITEMAP.md`) while auditing real design documents.
-   **Five Divergence Categories & Evidence Anchors:** Classifies every verified discrepancy as `[High | Medium | Low] <Category>` (`Missing Feature`, `Incomplete Model`, `Logic Shortcut`, `Architectural Divergence`, `Stale Reference`) with both `Doc:` and `Code:` citations.
-   **Clean Alignment Output:** Emits exact `"No drift detected."` under `## <DESIGN_DOC_NAME>` without fabricating divergence findings.
-   **Artifact-First Delivery:** Writes `{YYYY-MM-DD}_DRIFT_REPORT.md` to the working directory (or configured `EGM artifact directory`) and highlights up to 3 highest-severity divergences in chat.

## Offline Scenario Audit

```bash
python3 scripts/eval_scenarios.py audit --skill egm-drift-report --min-negative-per-skill 2
```
