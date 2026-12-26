---
title: Resolve findings
description: Check the findings and agree on changes.
---

## What it does

The assistant collects the review findings in `goldfish_review_report.md` and classifies each one as `PROPOSE FIX`, `CONTEST`, `ESCALATE`, or `DECLINE` without changing the reviewer's original severity. Findings that need your knowledge (`ESCALATE`) come first. Opt-in `egm-target-user` advisory findings map deterministically too: `accept` becomes `PROPOSE FIX`, `reject with reason` becomes `CONTEST` or `DECLINE`, and `promote to VALIDATE` becomes `ESCALATE`.

You choose what happens next:

- Comment on the report to accept, reject, or question a finding.
- Accept all suggested fixes (`PROPOSE FIX` only; contested, escalated, and declined items are skipped).
- Go through the findings one at a time (decisions are collected first and approved edits are applied together at the end).
- Continue without changes.

## When to use it

Use Resolve findings after a review. Run it in the conversation that wrote the document, because that assistant knows the reasons for each decision.

## What you get

An updated document that contains the changes you approved.

## Example

```text
/egm-resolve
```

## Full instructions

The assistant follows the [Resolve findings skill instructions](../../../skills/egm-resolve/SKILL.md) in the repository.
