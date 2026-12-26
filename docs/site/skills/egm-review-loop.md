---
title: Custom review
description: Choose reviewers and standards for your document.
---

## What it does

You choose the document, the reviewers, and the standard that each reviewer applies. Fresh reviewers read the document. The assistant applies the fixes you approve. The review repeats until two rounds in a row find no serious problem, or until it reaches five rounds. At five rounds, the assistant asks you how to continue.

The eight built-in reviewers check structure, writing style, clarity for a new reader, design decisions, readiness to build, technical detail, unnecessary complexity, and false architectural compromises. Reviewers verify candidate blockers and majors against the supplied context before reporting them, and you can give any reviewer your own standard as a file. See the [personas and standards reference](https://github.com/russfranky/elephant-goldfish-model/blob/main/resources/README.md). This repository also includes the opt-in, advisory-only [Target User Goldfish](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/target_user.md) reviewer (`target_user`).

## When to use it

Use Custom review when you want to choose the reviewers and the standards. It reviews design documents, READMEs, feature specifications, and plans. It also reviews other documents, for example a project proposal or a brief. Also use it to review one part of a long document.

## What you get

A report of the findings and a document that contains the fixes you approved.

## Example

```text
/egm-review-loop
Review study-space-plan.md.
Help me choose reviewers and standards
for the opening schedule and responsibilities.
```

## Full instructions

The assistant follows the [Custom review skill instructions](../../../skills/egm-review-loop/SKILL.md) in the repository.
