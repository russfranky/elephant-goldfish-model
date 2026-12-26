# Test Plan: Goldfish Review Resolve Skill

Frontmatter and link checks run in `pytest tests/unit` (see [TESTING.md](../../TESTING.md)).

## Protocol Verification Checklist

When evaluating or exploring `egm-resolve` interactively in chat, verify:

-   **Step 1 (Intake & Context):** Ingests `TargetFile`, `LineRange`, and `FindingsList`.
-   **Step 2 (Evaluate & Categorize):** Defends valid design choices with checkable evidence (`CONTEST`), gives the user refutations that no reviewed file supports (`ESCALATE`), drafts concrete repairs (`PROPOSE FIX`), and records Nits without a fix (`DECLINE`). Preserves reviewer severity (`CONTEST` instead of relabeling a `Blocker` to `Nit`).
-   **Target User Advisory Mapping (opt-in extension):** Maps `accept` -> `PROPOSE FIX`, `reject with reason` -> `CONTEST`/`DECLINE`, and `promote to VALIDATE` -> `ESCALATE`; never escalates advisory findings to `Blocker`.
-   **Step 3 (Report Fixes):** Generates `goldfish_review_report.md` artifact including advisory severities when present.
-   **Step 4 (Resolution Gate):** Prompts the user with clear decision choices (`auto accept`, `continue`, `interactive breakdown`) without modal popups. `auto accept` applies only `PROPOSE FIX` and skips `CONTEST`, `ESCALATE`, and `DECLINE`. `interactive breakdown` records decisions first and applies approved edits together after all items are decided.

## Offline Scenario Audit

```bash
python3 scripts/eval_scenarios.py audit --skill egm-resolve --min-negative-per-skill 2
```
