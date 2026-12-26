# Target User Goldfish

Usage guide: [../target_user.md](../target_user.md)

One new Goldfish. It acts as the target user.

## What it is

An agent with a SOUL and a MEMORY for one demographic segment.
SOUL: why they care, what they trust, when they quit, proof demanded.
MEMORY: encounter-only, what they used before, what hurt, what happened
last session. Never team rationale or prior review output.
It reads the user-facing spec surface and reports where that user
stalls, distrusts, or leaves. Conditioned fresh eyes: not naive like
Comprehension, not expert like the other Goldfish.

Expert Goldfish ask if the spec is clear and buildable. Target User
asks if this specific user understands it, trusts it, finishes the
core task, and has a reason to return.

## Rules

- Opt-in reviewer only. Default stages 5 to 9 are unchanged.
- Advisory only. Severity capped at Advisory Major, Advisory Nit, or
  VALIDATE. Never Blocker, never gates a merge.
- Max 5 Advisory Major per session. Elephant answers each: accept,
  reject with reason, or promote to VALIDATE.
- Findings cite surface text verbatim. Memory citations exact-match
  MEMORY.md or the finding is withdrawn.
- Demographics never imply competence, literacy, or risk tolerance.
- Raw soul/memory never in git, never uploaded. Templates only in
  `docs/users/_template/`. Reports carry the segment label only.
- No user surface specified: report UNSPECIFIED USER SURFACE, stop.
- Trust asks are judged, never completed. No real signup or payment.

## Evidence so far, honestly

Two pre-registered runs, same model all arms, blind judged, rubric
written before outputs were read. Segment: developer using an AI
coding assistant to write specs. Arms: no-persona twice (noise),
Comprehension, Target User.

Run 1, README plus getting started: Target 2 unique findings,
Comprehension 2, noise 2. Run 2, FAQ plus workflow plus guide:
Target 2 unique, Comprehension 1, noise 2.

Four unique Target findings were human-confirmed real across the two
surfaces, passing the cumulative 3-finding gate set before the runs.
Per-run increment over noise is unproven: Target unique equaled
noise in both runs. Step 1 tested SOUL primarily; MEMORY was
encounter background only and remains unproven until live sessions
with a swapped-memory control.

Confirmed findings, for the record: volume-as-design feedback
reopens the review-bot wound; no artifact behind the core claim;
does-not-send-data overclaims the mechanism; the blind-spot answer
is an analogy, not a mechanism.

## Kill criteria

- Fewer than 3 human-confirmed unique findings on a new segment.
- Degraded surface reports not materially different from known-good.
- Any fabricated memory citation.
- Advisory Major precision below 50 percent over 20 adjudicated.
- Swapped-memory control produces no measurable behavior change.

## Deferred

Reopened for privacy and packaging correctness (no new adapter or default-stage expansion):
fail-closed `.gitignore`, OpenCode private-user exclusion, `docs/users/_template/*.md`
packaging parity in `scripts/pack_plugin.py`, offline `scripts/validate_segment.py`, and
explicit non-blocking adjudication rules in `egm-review-loop` and `egm-resolve`.

Still deferred pending real segment data: Claude/OpenCode/Cursor/Copilot adapter
registration for `target_user` (for example `.claude-plugin/agents/target_user.md`),
site pages, README role table, live app sessions, brainstorm lens, default stage
placement, and upstream issue. Each reopens with data, not enthusiasm.
