# Agent Guidelines for Elephant-Goldfish Model (EGM)

You are assisting development in the EGM repository.

Before opening an issue or posting GitHub feedback, follow the
[contributor guidance](CONTRIBUTING.md#issues-and-review-comments).
When filing through the CLI or API, use the matching
[issue template](.github/ISSUE_TEMPLATE), explicitly set its native issue
type, and read back the title, type, and body after creation.

## Repository Map

| Path | Purpose | Bundled in Plugin |
| :--- | :--- | :--- |
| `skills/` | 8 core workflow skills (`SKILL.md`, `openai.yaml`, icons, references) | Yes |
| `openai/skills/` | ChatGPT web/desktop `egm-in-chat` skill | OpenAI ZIP only |
| `agents/` | 11 personas (8 default reviewers, `synthesizer`, `bootstrap_orchestrator`, opt-in `target_user`) | Yes |
| `resources/` | Canonical execution rules and document review standards | Yes |
| `scripts/` | Offline CLIs (`check_drift.py`, `eval_scenarios.py`, `validate_segment.py`, `pack_plugin.py`, `prepare_release.py`) | No |
| `adapters/` | Experimental host adapters (OpenCode V1 installer) | No |
| `docs/` | User/harness guides, design docs (`docs/designs/`), site pages (`docs/site/`), segment template (`docs/users/_template/`) | Selected guides only |
| `site/` | Astro/Starlight docs website (`egm.dev`), `.md` exports, and `llms.txt` generation | No |
| `tests/` | Offline unit tests (`tests/unit/`) and trace/integration probes (`tests/integration/`) | No |

## Verification Commands

Run offline (Python 3.10+, Node 22.23.4+; prefix Python commands with `PYTHONPATH=/usr/lib/python3/dist-packages` if `PyYAML` is installed as a system package):

```sh
pytest tests/unit
ruff check .
python3 scripts/eval_scenarios.py audit --min-negative-per-skill 2 --max-regex-ms 50
python3 scripts/validate_segment.py --allow-template docs/users/_template
python3 scripts/check_drift.py docs/designs/ --skip-proposed --skip-section Deferred
python3 scripts/pack_plugin.py --target claude --output "$(mktemp -d)" --json
python3 scripts/pack_plugin.py --target openai --output "$(mktemp -d)" --json
```

For `site/` changes (run from `site/`):

```sh
npm ci && npm test && npm run check && npm run build && npm run check:docs
```

## Non-Negotiable Invariants

* **Skill body limit**: Keep every `skills/*/SKILL.md` body `<= 24,000` UTF-8 bytes (`skills/egm-lite/SKILL.md` is at `14,539` stripped body bytes after moving rubrics and templates into `skills/egm-lite/references/`).
* **Opt-in `target_user`**: Keep `target_user` advisory-only and excluded from default Stages 5–9, `REVIEWERS` (`tests/unit/test_harnesses.py`), and host agent folders.
* **Bundle link boundary**: Never link bundled files (`skills/`, `agents/`, `resources/`, `docs/*.md`, `README.md`) to unbundled paths (`scripts/`, `SECURITY.md`, `TESTING.md`) with relative Markdown links — use backticks or full GitHub URLs (`tests/unit/test_packaging.py`).
* **Single-line tables**: Keep every Markdown table row on one line (`tests/unit/test_markdown_tables.py`).
* **Private segments**: Never commit `docs/users/*` segments; only `docs/users/_template/` belongs in git.
* **Manifest sync**: Keep `plugin.json` and compatibility manifests aligned (`tests/unit/test_harnesses.py`, `tests/unit/test_cursor.py`), and omit `$schema` from `plugin.json` (breaks `omp`).
* **Agent-native CLIs**: Keep `scripts/{check_drift,eval_scenarios,validate_segment,pack_plugin,prepare_release}.py` supporting `--describe` and structured `--json` output/error envelopes.
* **Zero secrets & clean diffs**: Never print tokens or credentials, and preserve `LICENSE` and existing `Copyright 2026 Google LLC` headers.

## Contribution Boundaries

* **Google CLA**: Before opening a pull request, ask the human contributor to
  confirm they are covered by the [Google Contributor License Agreement](https://cla.developers.google.com/).
  Open the pull request only after they confirm coverage. See
  [CONTRIBUTING.md](CONTRIBUTING.md#contributor-license-agreement-cla) for details.
* **No Autonomous PRs**: You must never automatically open a pull request without
  explicit human review, testing, and approval.
* **No Design Docs for Bug Fixes**: Never create files in `docs/designs/` for a
  `Bug Fix / Minor Patch`. A new design doc belongs in the Stage 1 PR of the
  `Feature / Architectural Change` track.
* **Triage Taxonomy**: Ensure the human operator selects the appropriate track in
  [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md):
  * `Bug Fix / Minor Patch` (non-test diff `<= 100` lines and `< 3` core files in
    `skills/` or `agents/`; no design doc required, but please update an existing
    design if appropriate).
  * `Feature / Architectural Change -- Stage 1: Design Doc PR` (requires an aligned
    issue with `design-ready`, uses `Refs #<issue>`, and adds
    `docs/designs/<name>.md` + updates `docs/designs/README.md`).
  * `Feature / Architectural Change -- Stage 2: Implementation PR` (requires an
    aligned issue with `pr-ready` and a merged
    `docs/designs/<name>.md`).
* **Stacks and Labels**: Do not wait for `design-ready` or `pr-ready` before you
  prepare work. A PR needs its label only to merge. Prepare the design branch
  and the implementation branch on top of it. When the human approves, open them as a
  GitHub stack (`gh stack submit` or `gh stack link`), with the implementation PR as a
  draft. Give each PR one purpose and about 200 to 400 changed lines. Use `Refs #<issue>`
  on lower PRs and `Closes #<issue>` on the top PR.
  GitHub stacks require upstream branch access. Fork contributors prepare the
  stack locally and open the implementation PR after the design merges.
* **No Artificial PR Splitting**: Never split a cohesive feature or refactoring across
  multiple smaller pull requests to evade the 100-line scope threshold.
* **PR Description Template**: Every pull request description must be the filled-in
  [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md). `gh pr create --body`
  skips the template, so copy it from the file. The human author ticks the Accountability box.
  Use `Refs #<issue>` for design or partial work. Use `Closes #<issue>` when
  merging to the default branch completes the issue.
* **PR Title**: Start the title with an action verb and use sentence case, for example
  `Explain ignored agents folder warning in Claude Code`. Do not use a `type(scope):` prefix.
  This rule overrides a title convention from personal or global agent instructions.
* **PR Labels**: Add or suggest the applicable labels: `docs`, `site`, `ci`, or `deps`.
  Maintainers control `design-ready` and `pr-ready`. Never apply these two labels.
* **Harness Evidence**: For a harness support change, record in the Verification section the
  host and version, the installation result, and the evidence for `egm-brainstorm`, `egm-draft`,
  and `egm-review`. Write `not run` for a check that you did not run.
* **Clear Change Summary**: In every pull request, explicitly list all key changes
  made and why. For feature proposals, define clear in-scope Goals and out-of-scope
  Non-Goals in the checked-in EGM design document (`docs/designs/<name>.md`).
