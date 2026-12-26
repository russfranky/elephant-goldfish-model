# Elephant-Goldfish Model (EGM)

## Find the right document

| Category | Location | Purpose |
| --- | --- | --- |
| Guides & Onboarding | [Getting started](getting_started.md) and [FAQ](faq.md) | Installation, core workflow, review cost, and everyday use. |
| Platform Integration | [Harnesses](harnesses.md), [Claude](claude.md), and [Codex](codex.md) | Host-specific installation, delegation, and isolation behavior. |
| Opt-in Reviewer | [Target User Goldfish](target_user.md) | Advisory-only segment review setup, validation, and limits. |
| Reference & Standards | [Shared runtime resources](../resources/README.md) | Authoritative execution rules and document review standards. |
| Developer Tooling | [Developer CLI scripts](https://github.com/russfranky/elephant-goldfish-model/blob/main/scripts/README.md) | Offline packaging, release, segment validation, and scenario evaluation. |
| Trust, Privacy & Security | [Data handling & privacy](privacy.md) and [Security policy](https://github.com/russfranky/elephant-goldfish-model/blob/main/SECURITY.md) | Local data flow, private segment boundaries, and vulnerability reporting. |
| Architecture & Specs | [Design documents](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/README.md) | System architecture, workflow rationale, and design history. |
| Verification | [Testing playbook](https://github.com/russfranky/elephant-goldfish-model/blob/main/TESTING.md) and [upstream PR #103 reports](https://github.com/google/elephant-goldfish-model/pull/103) | Offline checks, evidence requirements, and harness test records. |
| Accessibility | [Accessibility statement](https://github.com/russfranky/elephant-goldfish-model/blob/main/ACCESSIBILITY.md) | Accessibility goals, known limits, and reporting barriers. |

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

## Documentation & Guides

*   [Getting Started](getting_started.md): Installation and core workflow.
*   [Harnesses](harnesses.md), [Codex](codex.md), and [Claude Code](claude.md): Host setup and isolated reviewers.
*   [Target User Goldfish](target_user.md): Opt-in advisory segment review.
*   [Data Handling & Privacy](privacy.md): Local data flow and private segment boundaries.
*   [Security Policy](https://github.com/russfranky/elephant-goldfish-model/blob/main/SECURITY.md): Runtime trust model and vulnerability reporting.
*   [Developer CLI Scripts](https://github.com/russfranky/elephant-goldfish-model/blob/main/scripts/README.md): Offline packaging, release, validation, and scenario grading.
*   [Frequently Asked Questions (FAQ)](faq.md): Common questions and answers.
*   [Framework Architecture](https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/designs/architecture.md): Detailed component
    design and lifecycle.
*   [Contributing Guidelines](https://github.com/russfranky/elephant-goldfish-model/blob/main/CONTRIBUTING.md): How to contribute new skills,
    personas, and standards.

[^not-really]: It's a
    [myth](https://www.biology.ox.ac.uk/article/goldfish-show-a-keen-ability-to-estimate-distances)
    that Goldfish have three-second memories. But that would ruin the metaphor!
