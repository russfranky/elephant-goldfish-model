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
| Segment validation (`scripts/validate_segment.py`) | Offline validator enforces a 1 MiB file cap, rejects leaf symlinks (`is_symlink()`, `O_NOFOLLOW`, `ELOOP`/`EMLINK`), opens with `O_BINARY` and fd-leak cleanup on `os.fdopen` failure, checks gitignore/untracked status (fail-closed on `git` errors), and never echoes raw user quotes. |
| Offline scenario evaluator (`scripts/eval_scenarios.py`) | Enforces a 10 MiB input cap, rejects leaf symlinks (`is_symlink()`, `O_NOFOLLOW`, `ELOOP`/`EMLINK`) plus repo-relative parent symlinks for discovery/rule/skill paths (`_has_symlink_component`), uses `O_NONBLOCK` to avoid blocking on POSIX FIFOs and `O_BINARY`/fd-leak cleanup, rejects duplicate YAML keys, cross-root duplicate IDs, non-standard JSON constants (`NaN`/`Infinity`), and zero-assertion trials, parses JSONL on literal LF, and compares `--fail-under` thresholds with exact `Decimal` arithmetic. |
| Documentation link rewriting (`site/src/lib/repository-markdown.mjs`) | Rejects null bytes, decoded backslashes, malformed URI escapes, and lexical or symlink escapes outside `repoRoot` by comparing `realpathSync` results while preserving `ENOENT` on missing files. |
| Release and PR automation | `scripts/prepare_release.py` catches `BaseException` to perform best-effort staging cleanup via `shutil.rmtree(..., ignore_errors=True)` on interrupts or errors; `.github/scripts/review_pr.py` validates all `GITHUB_OUTPUT` keys before appending and sanitizes CR/LF in output values. |
| Trace and probe parsers | `tests/integration/opencode_native_probe.py` and `tests/integration/copilot_controlled_probe.py` split JSONL strictly on literal LF (preserving Unicode line separators inside strings) and accept top-level JSON objects only (`opencode_native_probe.py` checks `isinstance(..., dict)`; `copilot_controlled_probe.py` filters `line.startswith('{')`); `tests/integration/cursor_child_reads.py` closes SQLite handles via `contextlib.closing` and validates dict shapes on every nested tool-result field. |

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
