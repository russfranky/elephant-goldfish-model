---
title: Skills
description: Start with an idea, bring a document, or work with an existing codebase. Choose the skill that fits your next task.
---

## Quick comparison

| Skill | Command | Best for | Primary output | Subagents? |
| :--- | :--- | :--- | :--- | :--- |
| [Brainstorm](/skills/egm-brainstorm) | `/egm-brainstorm` | Early idea with no plan yet | `concepts_brief.md` | Yes |
| [Draft](/skills/egm-draft) | `/egm-draft` | Turning a brief or notes into a spec | `design_draft.md` | No |
| [Review](/skills/egm-review) | `/egm-review` | Fixed five-stage software design review | Stage / consolidated reports | Yes |
| [Resolve findings](/skills/egm-resolve) | `/egm-resolve` | Adjudicating findings with human gates | Updated doc & report | No |
| [Custom review](/skills/egm-review-loop) | `/egm-review-loop` | Non-software docs, custom reviewers, or `target_user` | `goldfish_review_report.md` | Yes |
| [Lite](/skills/egm-lite) | `/egm-lite` | Small fixes, refactors, and spec tweaks | `egm_lite_checklist.md` | Yes (review phases) |
| [Document a codebase](/skills/egm-bootstrap) | `/egm-bootstrap` | Writing directory `README.md` contracts | Directory `README.md` files | Yes |
| [Check for drift](/skills/egm-drift-report) | `/egm-drift-report` | Comparing docs with live source code | `YYYY-MM-DD_DRIFT_REPORT.md` | No |

## Develop an idea

Explore the problem, then put the plan in writing.

- [Brainstorm](/skills/egm-brainstorm) `/egm-brainstorm`

  Explore a problem and write a brief.

- [Draft](/skills/egm-draft) `/egm-draft`

  Turn a brief or notes into a design document.

## Review a document

Get independent feedback and work through the findings.

- [Review](/skills/egm-review) `/egm-review`

  Review a software design with independent reviewers.

- [Resolve findings](/skills/egm-resolve) `/egm-resolve`

  Check the findings and agree on changes.

- [Custom review](/skills/egm-review-loop) `/egm-review-loop`

  Choose reviewers and standards for your document (including opt-in, advisory-only `target_user`).

The default review follows the software design workflow. Custom review lets you choose reviewers and standards for another type of document.

## Work with code

Document a codebase, make targeted changes, and check whether code matches the plan.

- [Lite](/skills/egm-lite) `/egm-lite`

  Fast-track small iterations, spec revisions, refactors, and bug fixes.

- [Document a codebase](/skills/egm-bootstrap) `/egm-bootstrap`

  Create or update documentation for existing code.

- [Check for drift](/skills/egm-drift-report) `/egm-drift-report`

  Compare documents with the current source code.

In Antigravity CLI (`agy`) and Claude Code, prefix these commands with `/egm:` (for example `/egm:egm-review`). In ChatGPT on web or desktop, the OpenAI package also includes [`egm-in-chat`](https://github.com/russfranky/elephant-goldfish-model/blob/main/openai/skills/egm-in-chat/SKILL.md) for conversation-only review without a shell.
