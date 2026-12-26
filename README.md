<p align="center">
  <a href="https://github.com/russfranky/elephant-goldfish-model"><img src="docs/assets/readme-header.svg" width="480" height="116" alt="Elephant-Goldfish Model"></a>
</p>

<p align="center">Design with an elephant. Review with a goldfish.</p>

<p align="center">
  <a href="#install">Install</a> &ensp;·&ensp;
  <a href="#try-your-first-design">Quickstart</a> &ensp;·&ensp;
  <a href="docs/index.md">Documentation</a> &ensp;·&ensp;
  <a href="docs/target_user.md">Target User</a> &ensp;·&ensp;
  <a href="https://github.com/russfranky/elephant-goldfish-model/blob/main/SECURITY.md">Security</a>
</p>

<br>

Develop ideas with context and review documents with fresh eyes. This is the `russfranky` edition of the Elephant-Goldfish Model (EGM), an open-source plugin for AI assistants extended from [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) under Apache 2.0 (adding opt-in Target User Goldfish review, offline segment validation, deterministic scenario evaluation, and security/packaging hardening).

**Elephant** holds your project context and drafts the specification. **Goldfish** reviewers examine the draft and referenced source material without the earlier conversation, helping expose unstated assumptions and blind spots. **You** make the architectural trade-offs and approve the specification before implementing.

The built-in draft and design-review workflow targets software specifications. For other documents, choose reviewers and standards with `/egm-review-loop`. Bootstrap and drift reporting apply to software codebases.

https://github.com/user-attachments/assets/93c799a2-10a3-4266-af02-eb79dd33a9a2

## Install

Choose your coding agent. Install the complete plugin so its skills can read the reviewer prompts and document standards.

### ChatGPT and Codex desktop

The public [desktop directory listing](https://chatgpt.com/plugins/plugins_6aeb90f47ec88191a3c107e01d3eb357) ships upstream Google EGM (without `target_user` or this repository's hardening). To install this repository's build in ChatGPT or Codex desktop, build a local archive and upload `egm-openai.zip`:

```sh
python3 scripts/pack_plugin.py --target openai --output "$(mktemp -d)"
```

Upload `<output>/egm-openai.zip` (printed as `ZIP:` by the command above). See [Test a local package](docs/codex.md#test-a-local-package) for upload instructions. For Codex CLI, use the commands below.

### Antigravity CLI

```sh
agy plugin install https://github.com/russfranky/elephant-goldfish-model
```

For the **Antigravity App** and **Antigravity for IDEs** (Visual Studio Code extension), run `/plugin` or see the [installation instructions](docs/harnesses.md#antigravity-app-and-antigravity-for-ides).

### Claude Code

```sh
claude plugin marketplace add russfranky/elephant-goldfish-model
claude plugin install egm@egm
```

If `egm@egm` is installed but disabled in your configuration, run `claude plugin enable egm@egm`.

### Codex CLI

```sh
codex plugin marketplace add russfranky/elephant-goldfish-model
codex plugin add egm@egm
```

Start a new session after installation. For **Claude Cowork** and **ChatGPT Work**, see the [setup guide](docs/harnesses.md).

### Choose your starting point

| You have… | Start with | What happens |
| :--- | :--- | :--- |
| An existing design doc, README, or PR plan | [60-second review](#try-a-60-second-review-on-existing-code) | Audits the doc against live code or checks for drift. |
| A new feature idea and no doc yet | [First design walkthrough](#try-your-first-design) | Brainstorms, drafts section by section, and runs 5-stage review. |
| A small bug fix, refactor, or spec tweak | [EGM Lite](skills/egm-lite/SKILL.md) | Runs a lightweight 5-step checklist, execution, and diff review. |
| An existing codebase lacking docs | [Bootstrap](skills/egm-bootstrap/SKILL.md) | Generates bottom-up directory `README.md` contracts. |
| A non-software doc or opt-in user-segment review | [Review loop](skills/egm-review-loop/SKILL.md) | Runs chosen reviewers (including opt-in `target_user`) and standards. |

## Try a 60-second review on existing code

Review an existing design document, README, or PR plan against the live code. You do not need to write a new specification. The commands below use the `/egm:` prefix for Antigravity (agy CLI) and Claude Code. In Codex, select the corresponding EGM skill from the skill picker. A review requires a session that can create fresh subagents; see [supported environments and verification limits](docs/harnesses.md#support-status--contributing-other-harnesses).

<img src="skills/egm-review/assets/icon.svg" width="20" height="20" align="top" alt=""> **Review an existing document**

```text
/egm:egm-review docs/designs/webhooks.md
```

Use the path to your design doc, or to a PR plan saved as Markdown. Fresh reviewers check the design, its clarity, its fit with the code, and its implementation plan.

The review runs in stages. Each stage writes its findings to a report file, starting with `zoom_out_report.md`, and the agent gives you the path. Read the report, then choose whether to continue to the next stage, update the document first, or pause the review.

<img src="skills/egm-drift-report/assets/icon.svg" width="20" height="20" align="top" alt=""> **Check for drift**

```text
/egm:egm-drift-report docs/designs/
```

The agent compares each document in the folder with the current source code and writes the differences to a dated file named `YYYY-MM-DD_DRIFT_REPORT.md`. For each difference, you decide whether to update the document or the code.

## Try your first design

Open your project in your coding agent and choose a feature that needs design decisions. This example adds webhook delivery: what should happen when a delivery fails, or the same event arrives twice?

The commands below use the `/egm:` prefix for Antigravity (agy CLI) and Claude Code. On agy CLI 1.4.10 an unprefixed name is completed to the prefixed command ([#220](https://github.com/google/elephant-goldfish-model/issues/220)), but 1.4.8 does not ([#196](https://github.com/google/elephant-goldfish-model/issues/196)), so keep the prefix. In Codex, select the corresponding EGM skill from the skill picker. Brainstorming and review require a session that can create fresh subagents.

<img src="skills/egm-brainstorm/assets/icon.svg" width="20" height="20" align="top" alt=""> **Explore the idea**

```text
/egm:egm-brainstorm Add webhook delivery to this project.
```

Discuss requirements and trade-offs with the agent. Fresh reviewers challenge the proposal, and the agent saves the agreed direction in `concepts_brief.md`. Read the brief and confirm that it matches what you agreed. Then choose to continue to the draft, keep refining the brief, or stop and keep it for later.

<img src="skills/egm-draft/assets/icon.svg" width="20" height="20" align="top" alt=""> **Draft the specification**

```text
/egm:egm-draft
```

The agent turns the brief into `design_draft.md`, pausing after each section for your feedback in chat. Approve each section or ask for changes before the agent writes the next one.

<img src="skills/egm-review/assets/icon.svg" width="20" height="20" align="top" alt=""> **Review the draft**

```text
/egm:egm-review design_draft.md
```

Use the draft path returned by the agent.

Fresh reviewers check the design, its clarity, its fit with the code, and its implementation plan. Each stage writes its findings to a report file and waits for you. Choose which findings to address, either with the agent or by editing the draft yourself. When you approve the design, ask your coding agent to implement it.

See the [workflow guide](docs/getting_started.md) for the full process, including saving approved specifications under `docs/designs/`.

## How it works

<table>
  <thead><tr><th align="left">Role</th><th align="left">Context</th><th align="left">Responsibility</th></tr></thead>
  <tbody>
    <tr valign="top"><td><strong>Elephant</strong></td><td>Your project, requirements, and earlier decisions</td><td>Explore the problem and draft the specification.</td></tr>
    <tr valign="top"><td><strong>Goldfish</strong></td><td>The document and its referenced source material, without the earlier conversation</td><td>Find missing assumptions, unclear requirements, and implementation risks.</td></tr>
    <tr valign="top"><td><strong>You</strong></td><td>The goals and constraints that matter</td><td>Resolve trade-offs, approve the design, and decide what to build.</td></tr>
  </tbody>
</table>

Goldfish reviews require fresh subagent contexts. If your agent cannot create them, EGM stops the review. A review does not replace tests or human judgment. See [supported environments and verification limits](docs/harnesses.md#support-status--contributing-other-harnesses).

## Target User Goldfish (opt-in reviewer)

Target User Goldfish is an opt-in reviewer that walks your user-facing surface as one modeled user segment. It reports where that user stalls, distrusts, or leaves.

- **Advisory only**: Severity is capped at `Advisory Major` (max 5), `Advisory Nit`, or `VALIDATE`. It never becomes a `Blocker`, never blocks convergence or merges, and is excluded from the default review stages.
- **Private by default**: `.gitignore` ignores `docs/users/*` (except `docs/users/_template/`), and plugin packagers exclude private segment folders. See [EGM data handling](docs/privacy.md#private-user-segments-target-user-goldfish).
- **Offline validation**: Run `python3 scripts/validate_segment.py docs/users/<segment>` before a review to check structure, contamination rules, and gitignore status without echoing raw quotes.

`target_user` is included in this repository's installs and packaged runtime archives as an opt-in extension beyond upstream `google/elephant-goldfish-model`.

- Usage guide: [docs/target_user.md](docs/target_user.md)
- Design doc: [docs/designs/target_user_goldfish.md](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/target_user_goldfish.md)

## Choose a skill

You can use each skill when you need it. You do not have to follow the full sequence.

<table>
  <thead><tr><th align="left">Skill</th><th align="left">Use it to…</th><th align="left">Primary output</th></tr></thead>
  <tbody>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-brainstorm/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-brainstorm/SKILL.md">Brainstorm</a></td><td>Test an idea and write a concept brief.</td><td><code>concepts_brief.md</code></td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-draft/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-draft/SKILL.md">Draft</a></td><td>Turn a brief or existing notes into a design document.</td><td><code>design_draft.md</code></td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-resolve/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-resolve/SKILL.md">Resolve</a></td><td>Work through review findings and agree on changes.</td><td><code>goldfish_review_report.md</code> &amp; approved edits</td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-bootstrap/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-bootstrap/SKILL.md">Bootstrap</a></td><td>Create or update documentation for an existing codebase.</td><td>Directory <code>README.md</code> files</td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-lite/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-lite/SKILL.md">Lite</a></td><td>Fast-track small iterations, spec revisions, refactors, and bug fixes.</td><td><code>egm_lite_checklist.md</code> &amp; diff review</td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-review/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-review/SKILL.md">Review</a></td><td>Review a design with fresh agents across five stages.</td><td>Stage reports / <code>consolidated_review_report.md</code></td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-review-loop/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-review-loop/SKILL.md">Review&nbsp;loop</a></td><td>Run a configured group of reviewers for a specific review task.</td><td><code>goldfish_review_report.md</code> &amp; approved edits</td></tr>
    <tr valign="top"><td width="160" valign="top"><img src="skills/egm-drift-report/assets/icon.svg" width="20" height="20" alt="" align="top">&nbsp;<a href="skills/egm-drift-report/SKILL.md">Drift&nbsp;report</a></td><td>Compare checked-in documents with the current source code.</td><td><code>YYYY-MM-DD_DRIFT_REPORT.md</code></td></tr>
  </tbody>
</table>

The OpenAI ZIP (`egm-openai.zip`) also bundles a ninth, conversation-only skill — [`egm-in-chat`](https://github.com/russfranky/elephant-goldfish-model/blob/main/openai/skills/egm-in-chat/SKILL.md) — for same-context review in ChatGPT on web or desktop without a shell.

## Learn more

- [Documentation index](docs/index.md): Diátaxis guide, glossary, harness, and reference map.
- [Getting started](docs/getting_started.md): the workflow and project layout.
- [Troubleshooting common issues](docs/getting_started.md#troubleshooting-common-issues): quick fixes for setup, permissions, and validation errors.
- [Reviewer personas & document standards](resources/README.md): all 11 personas, 5 standards, and 5-stage pipeline reference.
- [Setup](docs/harnesses.md): installation, agent capabilities, and known limits.
- [Architecture](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/architecture.md): how skills and reviewers fit together.
- [Data handling & privacy](docs/privacy.md): local data flow and private segment boundary.
- [Security policy](https://github.com/russfranky/elephant-goldfish-model/blob/main/SECURITY.md): runtime trust model, security boundaries, and vulnerability reporting.
- [Developer CLI scripts](https://github.com/russfranky/elephant-goldfish-model/blob/main/scripts/README.md): offline packaging, release, segment validation, and scenario grading.
- [AI agent index (`llms.txt`)](https://github.com/russfranky/elephant-goldfish-model/blob/main/llms.txt): machine-readable agent instructions and curated links.
- [Testing](https://github.com/russfranky/elephant-goldfish-model/blob/main/TESTING.md): checks, execution records, and verification limits.
- [Dave Rensin’s original essay](https://medium.com/@drensin/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874): the ideas behind EGM.

## Contribute

Submit changes to this repository via [pull requests](https://github.com/russfranky/elephant-goldfish-model/pulls). Read [contributing](https://github.com/russfranky/elephant-goldfish-model/blob/main/CONTRIBUTING.md) for guidelines and the [accessibility statement](https://github.com/russfranky/elephant-goldfish-model/blob/main/ACCESSIBILITY.md) for accessibility goals and known limits.

For the upstream `google/elephant-goldfish-model` community, see upstream [issues](https://github.com/google/elephant-goldfish-model/issues) and [discussions](https://github.com/google/elephant-goldfish-model/discussions).

## License & Attribution

[Apache 2.0](LICENSE). Maintained by russfranky, based on [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) (Copyright 2026 Google LLC). Not affiliated with or officially supported by Google.
