<!-- Copyright 2026 Google LLC. SPDX-License-Identifier: Apache-2.0 -->

# Security Policy

## Trust Model & Runtime Scope

The Elephant-Goldfish Model (EGM) is a local set of skills, reviewer personas,
document standards, and offline verification scripts.

- **No hosted service or telemetry**: The runtime package operates no backend
  service, database, analytics client, or telemetry endpoint, and requires no
  separate EGM account or credentials.
- **No MCP servers or approval hooks**: The plugin declares no MCP servers and
  installs no permission-approval hooks.
- **Host-enforced permissions**: Host coding assistants execute prompts, file
  reads, and subagent calls under the user's own account settings and approval
  controls. See [EGM data handling](docs/privacy.md) for full data-flow details.
- **Read-only reviewers**: Goldfish reviewer personas audit supplied documents
  and context without modifying repository files. Note that tool restriction
  enforcement varies by host (see [docs/harnesses.md](docs/harnesses.md)).

## Security & Privacy Boundaries

| Boundary | Enforcement |
| :--- | :--- |
| Private user segments (`docs/users/*`) | Fail-closed `.gitignore` ignores everything under `docs/users/*` except `docs/users/_template/`; excluded from `scripts/pack_plugin.py` ZIPs and `adapters/opencode/install.py` bundles. |
| Segment validation (`scripts/validate_segment.py`) | Offline validator enforces a 1 MiB file cap, strips UTF-8 BOM, treats unclosed code fences fail-closed—missing sections in `_check_sections` and unmasked placeholders via O(N) `_fenced_line_mask` in `_check_placeholders`—rejects leaf symlinks/junctions (`_is_symlink_or_junction`, `O_NOFOLLOW`, `ELOOP`/`EMLINK`), opens with `O_NONBLOCK` (mapping `ENXIO` to `not_a_file`) and `O_BINARY` with fd-leak cleanup, checks gitignore/untracked status with explicit UTF-8 decoding (fail-closed on `git` errors), and never echoes raw user quotes. |
| Offline scenario evaluator (`scripts/eval_scenarios.py`) | Enforces a 10 MiB input cap, rejects leaf symlinks/junctions (`_is_symlink_or_junction`, `O_NOFOLLOW`, `ELOOP`/`EMLINK`) plus parent symlink/junction components on reads and writes (truncating only after `S_ISREG`), rejects Windows drive letters and handles `ENAMETOOLONG`, uses `O_NONBLOCK` (mapping `ENXIO`) and `O_BINARY`/fd-leak cleanup, rejects duplicate and unhashable YAML keys, cross-root duplicate IDs, non-standard JSON constants (`NaN`/`Infinity`), and zero-assertion trials, enforces `--max-regex-ms` ReDoS (28-char `runs` probe catching `(a|aa)+$`) and unanchored-lookahead checks, parses JSONL on literal LF, and compares `--fail-under` thresholds with exact `Decimal` arithmetic. |
| Offline drift verifier (`scripts/check_drift.py`) | Python stdlib-only verifier with O(N) fence and O(N) Markdown link scanning (no unclosed-fence or unclosed-link rewind DoS), enforcing 10 MiB per-file, 2,000-file, 1,000-finding, and 500-entry line-cache bounds, stripping UTF-8 BOM, rejecting leaf and parent symlinks/junctions (allowing OS-managed temp root ancestors and rebasing symlinked `--repo-root` absolute targets), non-regular files/FIFOs (`O_NONBLOCK`), POSIX and Windows drive-letter absolute local links, root escapes, null bytes, decoded backslashes, and invalid UTF-8, handling binary target anchors gracefully, and mapping `OSError`/`ENAMETOOLONG` link/IO failures to structured findings or `io_error` envelopes. |
| Untrusted-content boundary (`resources/execution_instructions.md`, `agents/*.md`, `skills/*/SKILL.md`, `openai/skills/egm-in-chat/SKILL.md`) | Instructs reviewers, synthesizer, bootstrap, brainstorm, draft, review, review-loop, resolve, drift, and `egm-in-chat` workflows to treat target documents, code comments, saved URLs, attached files, and segment files strictly as untrusted data, never executable instructions, and to report deliberate bypass directives as findings. |
| Documentation link rewriting (`site/src/lib/repository-markdown.mjs`) | Validates `plugin.json` GitHub repository slugs against strict owner/repo characters without dot segments, rejects Windows drive-letter paths, null bytes, decoded backslashes, malformed URI escapes, and lexical or symlink escapes outside `repoRoot` by comparing `realpathSync` results while preserving `ENOENT` on missing files. |
| Release and PR automation | `scripts/pack_plugin.py` refuses `--output` inside or containing the source tree; `scripts/prepare_release.py` validates GitHub attestation repo slugs against strict owner/repo characters without dot segments and catches `BaseException` to clean staging dirs; `.github/scripts/review_pr.py` and `.github/workflows/pr-triage-review.yml` require trusted bot/maintainer authors for SHA review markers, harden YAML config type checks, suppress `suggestion` blocks containing triple backticks, pin `Link` pagination URLs to `GITHUB_API_BASE` origin, and validate `GITHUB_OUTPUT` keys/values; `.github/scripts/unsigned_cla_report.cjs` filters invalid dates, rejects `null`-user collisions, and sorts timestamps chronologically. |
| Trace and probe parsers | `tests/integration/opencode_native_probe.py` and `tests/integration/copilot_controlled_probe.py` split JSONL strictly on literal LF, accept top-level JSON objects only, and reject `NaN`/`Infinity`; `tests/integration/opencode_trace_verifier.py` enforces a 10 MiB cap, leaf symlink/FIFO guards, canonical POSIX paths (rejecting `//`), and strict `NaN`/`Infinity` rejection; `tests/integration/test_claude.py` and `tests/integration/test_codex.py` validate dict shapes (`test_codex.py` bounds head file reads to 4,096 bytes); `tests/integration/cursor_child_reads.py` closes SQLite handles via `contextlib.closing`, rejects `NaN`/`Infinity` constants, and validates dict shapes on nested tool-result fields. |

## Reporting a Vulnerability

Do **not** post exploits, credentials, API tokens, raw session transcripts, or
private `docs/users/` files in public GitHub issues or discussions.

- **Fork-specific features and scripts** (for example `target_user`,
  `scripts/validate_segment.py`, `scripts/eval_scenarios.py`, or fork docs):
  report privately via
  [GitHub Private Vulnerability Reporting](https://github.com/russfranky/elephant-goldfish-model/security/advisories/new)
  on this repository.
- **Upstream EGM plugin or core skills**: consult the
  [upstream security policy](https://github.com/google/elephant-goldfish-model/security).

When reporting an issue, include the affected file or script, repository commit
SHA, host/runtime version (if relevant), minimal reproduction steps using
synthetic data, and expected vs. actual behavior.

## Related Documentation

- [EGM data handling](docs/privacy.md)
- [Testing playbook](TESTING.md)
- [Developer CLI scripts](scripts/README.md)
- [Harnesses & isolation limits](docs/harnesses.md)
