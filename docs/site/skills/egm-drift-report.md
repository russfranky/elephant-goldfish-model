---
title: Check for drift
description: Compare documents with the current source code.
---

## What it does

The assistant performs a read-only audit of each design document or README in a folder (skipping index files like `README.md` inside `docs/designs/` and `SITEMAP.md`) against the current source code. It never edits code or documents during the audit. It reports only verified differences across five categories: missing features, incomplete models, logic shortcuts, architectural divergence, and stale references.

## When to use it

Use Check for drift after implementation.

## What you get

A dated report file listing each difference with its severity (`High`, `Medium`, or `Low`), category, and `Doc:` / `Code:` evidence anchors. A document with no differences shows "No drift detected." For fast, deterministic CI checks of links, missing files, line ranges, and symbol anchors, use the companion offline CLI `scripts/check_drift.py` (see [Developer CLI scripts](https://github.com/russfranky/elephant-goldfish-model/blob/main/scripts/README.md)).

## Example

```text
/egm-drift-report docs/designs
```

## Full instructions

The assistant follows the [Check for drift skill instructions](../../../skills/egm-drift-report/SKILL.md) in the repository.
