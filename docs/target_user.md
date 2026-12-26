# Target User Goldfish

## What it is

Target User Goldfish is an opt-in reviewer agent. It reviews the user-facing surface of a change as one modeled user segment, with conditioned fresh eyes. Not naive. Not expert.

An Expert Goldfish asks: is this spec clear and buildable? Target User asks: does this specific user understand it, trust it, finish the core task, and have a reason to return? It reports where that user stalls, distrusts, or leaves. It does not design fixes.

It is a model, not a person. It never claims to be human.

### At a glance

| Property | Value |
| :--- | :--- |
| Role | Opt-in modeled user-segment reviewer (extension beyond upstream EGM) |
| Default status | Not included in default review stages (`egm-review`) |
| Severity cap | `Advisory Major` (max 5 per session), `Advisory Nit`, or `VALIDATE` (never `Blocker`) |
| Convergence impact | Never blocks clean rounds or merges |
| Required inputs | User-facing surface + one `SOUL.md` / `MEMORY.md` pair |
| Privacy boundary | Gitignored (`docs/users/*`, except `_template/`) and excluded from packaged bundles |

## Quick checklist

1. Copy `docs/users/_template/{SOUL,MEMORY}.md` into `docs/users/<segment>/`.
2. Fill `SOUL.md` (motivations, proof demanded, quit triggers) and encounter-only `MEMORY.md`.
3. Delete the template `Rules` block at the top of your copied `MEMORY.md`.
4. Run `python3 scripts/validate_segment.py docs/users/<segment>` until it passes.
5. Dispatch `target_user` in its own isolated `egm-review-loop` run with only the surface + segment pair.
6. Adjudicate findings via `egm-resolve` (`accept`, `reject with reason`, or `promote to VALIDATE`).

### When to use it

- Before shipping a new user-facing surface (BRAINSTORM mode).
- Reviewing a shipped or staged surface for stall, distrust, or quit points (REVIEW mode).
- When you have a concrete segment with a real SOUL.md and MEMORY.md pair.

### When not to use it

- Not a substitute for real users.
- Not a default reviewer. It is not in the default review stages.
- Not for code correctness, architecture, or spec buildability. Use other Goldfish for those.

## Availability

Target User Goldfish is included in `russfranky/elephant-goldfish-model` installs and packaged runtime archives as an opt-in extension beyond upstream `google/elephant-goldfish-model`. If you previously installed upstream `google/elephant-goldfish-model` or the upstream ChatGPT desktop store listing, reinstall from `russfranky/elephant-goldfish-model` (or build a local archive with `scripts/pack_plugin.py`).

## Create a segment pair

Target User needs exactly one segment pair per segment:

- `SOUL.md`: why they care, what they trust, when they quit, proof demanded.
- `MEMORY.md`: encounter-only. Prior tools, what hurt, last session. Never team rationale, roadmap, or prior review output.

Copy the templates:

```sh
mkdir -p docs/users/<segment>
cp docs/users/_template/SOUL.md docs/users/<segment>/SOUL.md
cp docs/users/_template/MEMORY.md docs/users/<segment>/MEMORY.md
```

Fill guidance:

- SOUL.md: describe the segment's motivations and trust boundaries. Proof demanded is what evidence they need before a trust ask.
- MEMORY.md: only what this user encountered. No internal reasoning. No roadmap. No past review findings.
- Demographics never imply competence, literacy, or risk tolerance. Behavior claims need evidence in the pair.

Privacy and gitignore:

- Real pairs stay out of git. `.gitignore` ignores everything under `docs/users/*` except `docs/users/_template/`.
- Packaging scripts (`scripts/pack_plugin.py` and `adapters/opencode/install.py`) exclude private `docs/users/<segment>/` folders from built archives and local installs.
- Never upload raw pairs.
- Reports use the segment label only.

## Validate a segment pair

Run the offline validator before invoking `target_user` (it reports only file names, line numbers, and categories, never raw user quotes):

```sh
python3 scripts/validate_segment.py docs/users/<segment>
```

It checks required `SOUL.md` and `MEMORY.md` sections, unfilled `<placeholder>` markers, team-rationale or prior-review contamination in `MEMORY.md`, and that the segment files are gitignored and untracked. Delete the template `Rules` block at the top of your copied `MEMORY.md` after filling it out, or the validator will flag its example words.

## Run a review

Run Target User through the `egm-review-loop` skill. Use a fresh subagent context, same as other Goldfish.

Worked example input:

```text
TargetFile: src/onboarding/SignupFlow.tsx
SemanticTarget: full file
Reviewers: target_user
Standards: none (no document standard exists for target_user; the persona file agents/target_user.md is the standard)
GoldfishContext:
  - src/onboarding/SignupFlow.tsx
  - docs/users/indie-dev/SOUL.md
  - docs/users/indie-dev/MEMORY.md
```

Notes:

- Reviewer shortnames map to `agents/{name}.md`.
- There is no document standard for `target_user`. The persona file is the standard.
- Run `target_user` in its own dispatch with `SOUL.md` and `MEMORY.md` so private segment files are not passed to other reviewers (such as `comprehension` or `design_critic`).
- `GoldfishContext` for a `target_user` run should name only the user surface file(s) plus the segment `SOUL.md` and `MEMORY.md` paths.
- Target User reviews only the user-facing surface a real user would see.

### Host behavior

- **Excluded from host agent folders**: `target_user` is intentionally omitted from `.claude-plugin/agents/` and `REVIEWERS` (`tests/unit/test_harnesses.py`). In Claude Code, it therefore runs via a general-purpose subagent reading `agents/target_user.md` instead of a Claude adapter, so `omitClaudeMd: true` and read-only tool allowlists are **not** automatically applied by the adapter.
- **OpenCode V1 adapter**: `adapters/opencode/install.py` excludes `target_user` and denies it from default agent registration. See [harnesses.md](harnesses.md) for host-by-host isolation details.

Modes:

- BRAINSTORM: walks a proposed surface before it ships.
- REVIEW: walks a shipped or staged surface.

Audit vectors, in order:

1. First 60 seconds.
2. Core task completion.
3. Trust asks (signup, payment, permission, data). Judged against SOUL boundaries. Never completed. No real signup or payment.
4. Stall and quit points.
5. Reason to return.

## Read the output

Output format:

- Segment label.
- Paraphrase.
- First-60-seconds read.
- Trust ledger table: ask, SOUL boundary, proof demanded, proof shown, verdict (met/unmet).
- Findings, one per line: `[SEVERITY] classification (stall, distrust, or leave) | verbatim surface cite | memory cite or none | what the segment does next`.
- Verdict: continue or churn, with the single strongest reason.

Findings cite surface text verbatim. Memory citations must exact-match MEMORY.md or the finding is withdrawn.

Example finding line (invented for illustration only):

```text
[Advisory Major] stall | "Connect your billing account to continue" | none | user hesitates and reads the rest of the page before deciding
```

### Resolution mapping (`egm-resolve`)

Elephant answers each finding, mapped deterministically into `egm-resolve` categories (never `Blocker`, never blocking convergence in `egm-review-loop`):

| Target User decision | `egm-resolve` category | Behavior |
| :--- | :--- | :--- |
| `accept` | `PROPOSE FIX` | Included in `auto accept` when a concrete edit is proposed |
| `reject with reason` | `CONTEST` or `DECLINE` | `CONTEST` with checkable evidence, or `DECLINE` for an advisory Nit |
| `promote to VALIDATE` | `ESCALATE` | Prompts a concrete, falsifiable real-user test; never auto-applied |

## Limits

- Advisory only. Severity is capped at Advisory Major, Advisory Nit, or VALIDATE. Never Blocker. Never gates a merge.
- Max 5 Advisory Major findings per session.
- Reported risks in synthetic-persona research (motivating advisory caps rather than proven universal rates): published evaluations report memory-context acquiescence/sycophancy, variance collapse across simulated participants, and preference sign-flipping against human baselines (see [Synthetic User Bias, Synthers AI, 2026](https://synthers.ai/blog/synthetic-user-bias/) and [Whose Personae?, arXiv:2512.00461](https://arxiv.org/html/2512.00461v1)). Treat every finding as a hypothesis to test, not a population percentage or conversion forecast. Every `VALIDATE` finding must state a concrete, falsifiable real-user validation question or observable behavioral test.
- Evidence is honest but limited. Two pre-registered runs, same model in all arms, blind judged, rubric written before outputs were read. The segment was a developer using an AI coding assistant to write specs.
- Four unique Target findings were human-confirmed real across two surfaces, passing a cumulative 3-finding gate set before the runs.
- Noise caveat: per-run increment over noise is unproven. Target unique findings equaled the no-persona noise arm in both runs.
- MEMORY was encounter background only and remains unproven until live sessions with a swapped-memory control.
- Kill criteria exist in the design doc.

## Stop conditions

- Missing segment pair: the reviewer reports `MISSING SEGMENT PAIR` and stops. It never improvises a segment.
- No user surface specified: the reviewer reports `UNSPECIFIED USER SURFACE` and stops.

## Links

- Design doc: [designs/target_user_goldfish.md](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/target_user_goldfish.md)
- Persona: [agents/target_user.md](../agents/target_user.md)
- Templates: [users/_template/SOUL.md](users/_template/SOUL.md) and [users/_template/MEMORY.md](users/_template/MEMORY.md)
