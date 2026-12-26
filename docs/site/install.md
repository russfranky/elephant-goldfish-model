---
title: Install EGM
description: Choose your AI application and install the plugin.
---

## ChatGPT and Codex desktop

The [EGM plugin page](https://chatgpt.com/plugins/plugins_6aeb90f47ec88191a3c107e01d3eb357) ships upstream Google EGM (desktop-only listing). To install this repository's build, package `egm-openai.zip` using [Test a local package](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md#test-a-local-package).

## Claude Cowork

Open the plugin panel and add this marketplace:

```text
russfranky/elephant-goldfish-model
```

## Command line

Run the commands for your application.

### Claude Code

```sh
claude plugin marketplace add russfranky/elephant-goldfish-model
claude plugin install egm@egm
```

### Codex CLI

```sh
codex plugin marketplace add russfranky/elephant-goldfish-model
codex plugin add egm@egm
```

### Antigravity

```sh
agy plugin install https://github.com/russfranky/elephant-goldfish-model
```

## Before your first review

Install the whole plugin, not just the skills. Reviews need separate AI reviewers with fresh conversation contexts.

Cloud review support has limits. See [application support](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/harnesses.md#support-status--contributing-other-harnesses) for details.

## Next step

Follow [Getting started](/getting-started) to develop an idea or review a document.

Need help? Check the [installation guide](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/harnesses.md#install) or [Get Help with Setup](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/getting_started.md#get-help-with-setup).
