---
title: Review
description: Review a software design with independent reviewers.
---

## What it does

Fresh reviewers read your design document in five sequential stages:

1. **Stage 5 — Initial Zoom Out**: Overall approach, simplicity, and false compromises.
2. **Stage 6 — Comprehension**: How clear the document is to a new reader (with no extra context).
3. **Stage 7 — Critic Review**: Design decisions, structure, risks, and clarity.
4. **Stage 8 — Intermediate Zoom Out**: Overall approach again, after your changes.
5. **Stage 9 — Implementation Readiness**: Whether someone can build from the document without guessing.

Choose one of four presets:

- **Interactive** (stop after each stage for your decisions).
- **Consolidated** (run every stage and write one combined report).
- **Feature spec only** (Stages 5–8; skips implementation planning).
- **Implementation plan only** (Stage 9).

## When to use it

Use Review for a software design document. For another type of document, use [Custom review](/skills/egm-review-loop).

## What you get

One report for each stage, or one combined `consolidated_review_report.md`. After a stage finishes, use [Resolve findings](/skills/egm-resolve) to adjudicate the report. A full review spawns several independent AI agents; see the [review cost FAQ](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/faq.md#q-what-does-a-review-cost-and-how-long-does-it-take) for measured runs and token impact.

## Example

```text
/egm-review design_draft.md
```

## Full instructions

The assistant follows the [Review skill instructions](../../../skills/egm-review/SKILL.md) in the repository.
