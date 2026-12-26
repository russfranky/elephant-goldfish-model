# Shared runtime resources

These files are the authoritative instructions and rubrics loaded by EGM
skills and reviewers. Update the rules here; link to them from human guides
instead of maintaining separate summaries of their requirements.

## Core execution instructions

- [Execution instructions](execution_instructions.md): Canonical runtime rules covering host delegation, the untrusted-content boundary, human approval gates, and artifact-first UX.

## Document standards

| Standard | Shortname | What it enforces | Primary use |
| :--- | :--- | :--- | :--- |
| [Feature Specification Standard](document_standards/feature-spec-standard.md) | `feature-spec-standard` | Mandatory evaluation of alternatives, risks and limits, trust boundaries, and bounded resources. | Stage 7 Critic Review (`egm-design`, `egm-structural`) |
| [Heilmeier Catechism Standard](document_standards/heilmeier-standard.md) | `heilmeier-standard` | All eight Heilmeier Catechism questions answered clearly without jargon. | Early project proposals via `egm-review-loop` |
| [Implementation Readiness Standard](document_standards/implementation-readiness-standard.md) | `implementation-readiness-standard` | Zero-Decision Rule, incremental phases, explicit `Target Scope & File Boundary`, and verification/rollback. | Stage 9 Implementation Readiness (`egm-implementation-readiness`, `egm-codebase-details`) |
| [Re-Implementation Standard](document_standards/re-implementation-standard.md) | `re-implementation-standard` | Zero-Assumption Rule for documenting live codebase contracts and observable behavior. | `egm-bootstrap` and codebase documentation (never Stage 6 `FeatureRange`) |
| [Zoom Out Standard](document_standards/zoom-out-standard.md) | `zoom-out-standard` | Context sufficiency prerequisite, root-problem focus, YAGNI simplicity, and existing-code reuse. | Stages 5 and 8 (`egm-zoom-out`) |

## Reviewer personas and orchestrators

| Subagent name | Persona file | Role & lens | Default stage(s) | Standard |
| :--- | :--- | :--- | :--- | :--- |
| `egm-zoom-out` | [`agents/zoom_out.md`](../agents/zoom_out.md) | Skeptical Architect (YAGNI, simplicity, reuse) | Stages 5, 8 (and brainstorm) | `zoom-out-standard` |
| `egm-inventive-catalyst` | [`agents/inventive_catalyst.md`](../agents/inventive_catalyst.md) | TRIZ Contradiction Solver (eliminates false compromises) | Stage 5 (and brainstorm) | None (persona rubric) |
| `egm-comprehension` | [`agents/comprehension.md`](../agents/comprehension.md) | Naive Reader (paraphrase test, undefined jargon) | Stage 6 (direct dispatch) | None (tests self-containment) |
| `egm-design` | [`agents/design_critic.md`](../agents/design_critic.md) | Hostile Design Critic (architecture, scale, economics, risk) | Stage 7 (and brainstorm) | `feature-spec-standard` |
| `egm-structural` | [`agents/structural.md`](../agents/structural.md) | Document Architect (heading hierarchy, template compliance) | Stage 7 | `feature-spec-standard` |
| `egm-style` | [`agents/style.md`](../agents/style.md) | Technical Copy Editor (clarity, brevity, defensive-prose calibration) | Stages 7, 9 | None (persona rubric) |
| `egm-implementation-readiness` | [`agents/implementation_readiness.md`](../agents/implementation_readiness.md) | Pragmatic Tech Lead (Zero-Decision execution readiness) | Stage 9 | `implementation-readiness-standard` |
| `egm-codebase-details` | [`agents/codebase_details.md`](../agents/codebase_details.md) | Pedantic Code Auditor (exact APIs, paths, reuse vs live code) | Stage 9 | `implementation-readiness-standard` |
| `egm-synthesizer` | [`agents/synthesizer.md`](../agents/synthesizer.md) | Swarm Aggregator (deduplicates findings, preserves minority evidence) | Stages 5, 7, 8, 9 (when host supports nesting; never Stage 6) | Per-reviewer |
| `egm-bootstrap-orchestrator` | [`agents/bootstrap_orchestrator.md`](../agents/bootstrap_orchestrator.md) | Documentation Coordinator (partitions subtrees, caps parallel workers) | `egm-bootstrap` | `re-implementation-standard` |
| `egm-target-user` | [`agents/target_user.md`](../agents/target_user.md) | **Opt-in, advisory-only** modeled user segment (stall, distrust, quit points; never `Blocker`; templates [`SOUL.md`](../docs/users/_template/SOUL.md) & [`MEMORY.md`](../docs/users/_template/MEMORY.md); [Target User guide](../docs/target_user.md)) | Opt-in via `egm-review-loop` only (excluded from Stages 5–9) | None (persona file is the standard) |

## Five-stage review pipeline (`egm-review`)

Authoritative stage rules live in [`skills/egm-review/SKILL.md`](../skills/egm-review/SKILL.md).

| Stage | Target & context | Reviewers | Output report |
| :--- | :--- | :--- | :--- |
| **5: Initial Zoom Out Review** | Full file + `GoldfishContext` | `egm-zoom-out` (`zoom-out-standard`), `egm-inventive-catalyst` (`Mode: REVIEW`) | `zoom_out_report.md` |
| **6: Comprehension Test** | `FeatureRange` & `DetailedRange` (no `GoldfishContext`) | `egm-comprehension` (direct dispatch, no standard) | `comprehension_report.md` |
| **7: Critic Review** | `FeatureRange` + `GoldfishContext` | `egm-design`, `egm-structural` (`feature-spec-standard`), `egm-style` | `critic_report.md` |
| **8: Intermediate Zoom Out** | Full file + `GoldfishContext` + `zoom_out_report.md` | `egm-zoom-out` (`zoom-out-standard`) | `intermediate_zoom_out_report.md` |
| **9: Implementation Readiness Test** | `DetailedRange` + `GoldfishContext` | `egm-implementation-readiness`, `egm-codebase-details` (`implementation-readiness-standard`), `egm-style` | `implementation_readiness_report.md` |

For installation, usage, and design rationale, see the
[documentation index](../docs/index.md). Workflow definitions live in
[`skills/`](../skills/), and reviewer personas live in [`agents/`](../agents/).
