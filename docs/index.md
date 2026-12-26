# Elephant-Goldfish Model (EGM)

## Find the right document

| Quadrant | Documents | Use when… |
| :--- | :--- | :--- |
| **Tutorials** | [Getting started](getting_started.md) and [First design walkthrough](../README.md#try-your-first-design) | Learning EGM end to end on your first feature or document. |
| **How-to guides** | [Harnesses](harnesses.md), [Claude](claude.md), [Codex](codex.md), [Target User Goldfish](target_user.md), [Releases](releases.md), [Troubleshooting](getting_started.md#troubleshooting-common-issues), and experimental/dev guides ([OpenCode](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/opencode.md), [Cursor](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/cursor.md), [Copilot](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/copilot.md), [Muse](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/muse.md), [Directory packages](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/directory.md)) | Installing on a host, running an opt-in segment review, preparing a release, or fixing a setup problem. |
| **Reference** | [Shared runtime resources](../resources/README.md), [Core terminology](#core-terminology), [Developer CLI scripts](https://github.com/russfranky/elephant-goldfish-model/blob/main/scripts/README.md), [Testing playbook](https://github.com/russfranky/elephant-goldfish-model/blob/main/TESTING.md), [AI agent index (`llms.txt`)](https://github.com/russfranky/elephant-goldfish-model/blob/main/llms.txt), and [Agent guidelines (`AGENTS.md`)](https://github.com/russfranky/elephant-goldfish-model/blob/main/AGENTS.md) | Looking up personas, document standards, CLI flags, exit codes, verification commands, or exact terms. |
| **Explanation & governance** | [Philosophy](#elephant-goldfish-philosophy), [FAQ](faq.md), [Data handling & privacy](privacy.md), [Architecture](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/architecture.md), [Design documents](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/README.md), [Security policy](https://github.com/russfranky/elephant-goldfish-model/blob/main/SECURITY.md), [Contributing](https://github.com/russfranky/elephant-goldfish-model/blob/main/CONTRIBUTING.md), [AI policy](https://github.com/russfranky/elephant-goldfish-model/blob/main/AI_POLICY.md), and [Accessibility](https://github.com/russfranky/elephant-goldfish-model/blob/main/ACCESSIBILITY.md) | Understanding design rationale, trade-offs, privacy boundaries, review cost, or contribution policies. |

`docs/` explains the system to contributors and users. `resources/` contains
rules that the runtime reads. Link to those rules when explaining them here;
keep requirements in their canonical resource files.

AI has changed software development. Everything is different now and we all know
it.

The **Elephant-Goldfish Model** (EGM) is one way teams are adapting to the
change. It is a protocol for shipping high quality software quickly, wrapped in
a metaphor to make it easy to remember. This repository is maintained by
`russfranky` and extends upstream
[google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model)
under Apache 2.0. Dave Rensin's article,
[Elephants, Goldfish, and the New Golden Age of Software Engineering](https://medium.com/@drensin/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874),
goes into the philosophy in depth. If you haven't read that, start there!

## Elephant-Goldfish Philosophy

### The Elephant

The **Elephant** remembers everything.

Sometimes we want LLMs to know all about our systems. Their history, the user
journeys, the logical components, and so on. And we want to be able to discuss
how all this fits together naturally.

That isn't possible by looking at code alone. We need to make all of this
information available to LLMs in a way they can navigate cheaply. When we do,
we can ask questions, challenge assumptions, and force ourselves to justify
decisions fast, which makes changing the system that much easier.

When we give LLMs access to a context-rich description of our systems and ask
them to explore our problems, we call that an **Elephant**.

### The Goldfish

**Goldfish** have three-second memories [^not-really].

LLMs are not deterministic. Sometimes they hallucinate, resulting in plans or
code that is obviously broken. Trusting LLMs to build our systems without
checking for hallucinations is a recipe for a bad time.

Naively, we could have humans review every change. It works, but it is
expensive and quickly becomes a bottleneck. Another way is to have one LLM
review another. If we ask LLMs to review plans, code, or other artifacts
*without* access to how those things were generated, we reduce hallucinations.

When we ask LLMs to review output this way, limiting the context they have
access to, we call that a **Goldfish**.

### The Humans

Imagine you have to say this to your manager: *"Sorry! My AI tool just pushed
broken code to production..."*. It's not the tool that did that, it was you that
did that.

Or maybe a different scenario: *"The AI did my project! Promote me!"*. This is
just as silly.

AI is a tool, not a decision-maker. Developers must actively guide design
discussions, challenge suggestions, and make decisions rather than letting AI
drive.

EGM leans into this: **Humans** own the outcomes.

### Benefits

EGM emphasizes learning how to use LLMs as a tool and explains how to navigate
their strengths and weaknesses.

*   **Velocity Gains:** Features ship faster. Front-loading alignment into design
    specifications significantly reduces downstream rework and review comment
    loops.
*   **Accuracy:** Investment in front-loaded design discussions creates deep,
    verified guidelines that reduce LLM hallucinations. Being specific and
    detailed about exactly what we want to be implemented gives AI an explicit
    reference to check against.
*   **Team Benefits:** Project handoffs, onboarding, issue triage, and all the
    other human processes that may require a whiteboard get easier. When LLMs
    know where features are, how they're built, and the intent behind them,
    humans can learn about and contribute to systems quickly.

## Core terminology

| Term | Definition |
| :--- | :--- |
| **Elephant** | The context-rich drafting session that holds project history, constraints, and requirements to explore problems and author specifications. |
| **Goldfish** | A reviewer subagent started in a fresh conversation context without prior deliberation, auditing supplied artifacts and rubrics for blind spots. |
| **`GoldfishContext`** | The explicit set of files, workspace links, or user-approved saved pages supplied to Goldfish reviewers alongside the target document. |
| **Artifact directory** | The folder where EGM writes briefs, drafts, and reports (defaults to the working directory or host artifact storage; overridable with `EGM artifact directory: <path>`). |
| **Semantic split** | The boundary detected by `egm-review` separating high-level design (`FeatureRange`) from execution steps (`DetailedRange`). |
| **Review stages (5–9)** | The five sequential `egm-review` passes: Initial Zoom Out (5), Comprehension (6), Critic Review (7), Intermediate Zoom Out (8), and Implementation Readiness (9). |
| **`Blocker` / `Major` / `Nit`** | Severity tiers for core Goldfish reviewers, distinguishing release-stopping gaps, significant risks or omissions, and minor polish. |
| **Target User Goldfish** | Opt-in, advisory-only reviewer (`egm-target-user`) that walks a user-facing surface using one private `SOUL.md`/`MEMORY.md` segment pair. |
| **`Advisory Major` / `VALIDATE`** | Capped severity tiers for `egm-target-user` findings (max 5 `Advisory Major` per session, never `Blocker`, never blocking merges); `VALIDATE` requests a concrete real-user test. |
| **`Target Scope & File Boundary`** | Explicit list of repository-relative files a plan may create, modify, or delete during Phase 5 implementation. |
| **Drift** | Verified divergence between checked-in design documents or READMEs and the live source code (missing features, stale references, out-of-bounds line ranges, or missing symbols). |

[^not-really]: It's a
    [myth](https://www.biology.ox.ac.uk/article/goldfish-show-a-keen-ability-to-estimate-distances)
    that Goldfish have three-second memories. But that would ruin the metaphor!
