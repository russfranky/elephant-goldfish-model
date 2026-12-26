<!-- Copyright 2026 Google LLC. SPDX-License-Identifier: Apache-2.0 -->

# Developer CLI Scripts

Offline tooling for packaging, releasing, segment validation, and deterministic
scenario evaluation. These scripts require no network access, API keys, or model
calls, and are excluded from packaged runtime plugins.

## Overview

| Script | Purpose | Dependencies |
| :--- | :--- | :--- |
| [`pack_plugin.py`](pack_plugin.py) | Build deterministic Claude and OpenAI runtime plugin ZIP archives | Python 3.10+ stdlib |
| [`prepare_release.py`](prepare_release.py) | Validate release tag/SHA/manifests, stage archives atomically, and emit `SHA256SUMS` | Python 3.10+ stdlib |
| [`validate_segment.py`](validate_segment.py) | Privacy-safe structural, contamination, and gitignore validator for `SOUL.md` / `MEMORY.md` pairs | Python 3.10+ stdlib + `git` |
| [`eval_scenarios.py`](eval_scenarios.py) | Offline `audit`, `export`, and deterministic `grade` runner for co-located `test_scenarios.yaml` suites | Python 3.10+ stdlib + PyYAML |
| [`check_drift.py`](check_drift.py) | Offline deterministic spec-to-code drift verifier (links, missing files, line ranges, symbols) | Python 3.10+ stdlib |

All commands exit `0` on success and non-zero (`1` on validation, drift,
threshold, packaging, or `eval_scenarios.py` argument errors; `2` on invalid
`argparse` CLI arguments or unsafe/unreadable drift inputs) on error.

All five agent-facing CLIs (`check_drift.py`, `eval_scenarios.py`,
`validate_segment.py`, `pack_plugin.py`, and `prepare_release.py`) support
`--describe` to emit a machine-readable JSON contract (flags, subcommands, exit
codes, and JSON output schema) and return structured `--json` error envelopes
(`{"ok": false, "error": {"code", "message", "hint"}}`) — including on
`argparse` errors (exit `2`) — plus actionable `hint` fields on findings.

## Usage

### `pack_plugin.py`

Build a reproducible runtime bundle for either supported archive target:

```sh
python3 scripts/pack_plugin.py --target claude --output "$(mktemp -d)" --json
python3 scripts/pack_plugin.py --target openai --output "$(mktemp -d)" --json
python3 scripts/pack_plugin.py --describe
```

Excludes tests, developer docs, `scripts/`, `site/`, root `llms.txt`, root
`CLAUDE.md`, and private `docs/users/*` segment folders (while bundling
`docs/users/_template/*.md` and `docs/target_user.md`). With `--json`, emits
`ok`, `target`, `folder`, `archive`, `files`, `bytes`, and `sha256` (catching
both `ValueError` and `OSError`).

### `prepare_release.py`

Prepare versioned release archives, `SHA256SUMS`, and draft `RELEASE_NOTES.md`
(deriving the `gh attestation verify` repository slug from `plugin.json`):

```sh
python3 scripts/prepare_release.py --tag v0.2.0 --commit <40-hex-sha> --output "$(mktemp -d)/egm-release" --json
python3 scripts/prepare_release.py --describe
```

Performs best-effort staging cleanup via `shutil.rmtree(..., ignore_errors=True)`
on any exception or interrupt (`BaseException`).

### `validate_segment.py`

Validate a Target User Goldfish segment pair without echoing raw user text:

```sh
# Validate the checked-in templates
python3 scripts/validate_segment.py --allow-template docs/users/_template

# Validate a private local segment pair (requires gitignored, untracked files)
python3 scripts/validate_segment.py docs/users/<segment>

# Structured JSON output (file names, line numbers, categories, and static hints only)
python3 scripts/validate_segment.py --json docs/users/<segment>
```

Flags:
- `--describe`: Print machine-readable JSON CLI contract and exit `0`.
- `--allow-template`: Permit `<placeholder>` markers and skip contamination checks before the first `##` heading (for any directory); bypass git tracking/ignore checks only when the path ends in `docs/users/_template/`.
- `--no-git-check`: Skip `git check-ignore` and tracking checks (useful in non-git fixtures).
- `--json`: Emit machine-readable JSON findings with static privacy-safe `hint` fields and without raw line content.

### `eval_scenarios.py`

Audit, export, and deterministically grade co-located `test_scenarios.yaml`
files under `skills/` and `openai/skills/`:

```sh
# Validate schemas, regexes, ReDoS budget, rule paths, JSON serializability, and negative-assertion floor
python3 scripts/eval_scenarios.py audit --min-negative-per-skill 2 --max-regex-ms 50

# Export validated scenarios as UTF-8 JSONL
python3 scripts/eval_scenarios.py export --skill egm-drift-report --output scenarios.jsonl

# Grade recorded JSONL responses with exact Decimal overall and per-skill thresholds
python3 scripts/eval_scenarios.py grade \
  --responses responses.jsonl \
  --fail-under 100 \
  --per-skill-fail-under 100
```

Each line in `responses.jsonl` must be a JSON object with `skill`,
`scenario_id`, optional positive integer `trial` (default `1`), and either
`response` (single-turn string) or `responses` (list matching turn count).
`--describe` works at the root or after any subcommand and emits the JSON CLI
contract. `--repo-root <path>` works either before or after the subcommand.
`--max-regex-ms` flags unanchored lookahead scans (without `\A`, or `^` when
multiline `(?m)` is off), nested-quantifier patterns, and bounds runtime across
deterministic non-matching probes. `--per-skill-fail-under` checks each skill
present in `--responses`. Pass `--skill <name>` to filter or `--json` for
structured output (`grade --json` includes top-level `"ok"`, `pass@k`, `pass^k`,
assertion partial credit, per-skill rollups, per-scenario records, and
structured error envelopes on `ValueError` or `argparse` errors).

### `check_drift.py`

Run deterministic spec-to-code drift checks against local Markdown documents:

```sh
# Scan active design docs, skipping Proposed/Draft RFCs and Deferred sections
python3 scripts/check_drift.py docs/designs/ --skip-proposed --skip-section Deferred

# Structured JSON output
python3 scripts/check_drift.py docs/designs/ --skip-proposed --skip-section Deferred --json
```

Flags:
- `--describe`: Print machine-readable JSON CLI contract and exit `0`.
- `--repo-root PATH`: Repository root directory (default: repo containing `scripts/`).
- `--skip-proposed`: Skip documents whose first 30 lines declare `Status:` as `Draft`, `Proposed`, `Proposal`, `Not planned`, `RFC`, `Deprecated`, or `Superseded`.
- `--skip-section NAME`: Repeatable, case-insensitive heading name to skip (for example `Deferred`).
- `--root-prefix DIR`: Additional top-level directory prefix to recognize in backticked paths.
- `--json`: Emit structured JSON report (`ok`, `findings` with `hint`, `files_scanned`, `files_skipped`, `truncated`, `totals`) or error envelope on unsafe input or invalid CLI arguments.
- `--output PATH`: Optional output file path (refuses symlinks and non-regular files).

Checks `Broken Relative Link` (including rejecting absolute local paths),
`Missing File`, `Out-of-Bounds Line Range`, and `Missing Symbol at Anchor`
(using an O(N) fence scanner and skipping index files `README.md`, `SITEMAP.md`,
`INDEX.md`, fenced code blocks, inline backticked markdown link examples, and
lines annotated with `<!-- egm-drift:ignore -->`). Exit `0` means `No drift
detected.`; exit `1` means drift was detected; exit `2` means invalid CLI args
or unsafe/unreadable input.

## Shared Security Invariants

- Bounded file reads (`validate_segment.py`: 1 MiB cap; `eval_scenarios.py` and `check_drift.py`: 10 MiB cap; `check_drift.py` also caps scans at 2,000 files, 1,000 findings, and 500 cached source files).
- Leaf symlink and junction rejection (`_is_symlink_or_junction`, `O_NOFOLLOW`, `ELOOP`/`EMLINK`) plus `O_BINARY` (disabling Windows newline translation) and fd-leak cleanup if `os.fdopen` fails; `eval_scenarios.py` and `check_drift.py` additionally reject parent symlinks/junctions on reads/writes and truncate outputs only after `S_ISREG`.
- Non-blocking opens (`O_NONBLOCK`, mapping `ENXIO`) in `validate_segment.py`, `eval_scenarios.py`, and `check_drift.py` to avoid hanging on POSIX FIFOs.
- Literal-LF JSONL splitting so Unicode line separators (`U+2028`, `U+2029`) inside JSON strings stay intact.
- Exact `Decimal` threshold comparisons and strict rejection of duplicate YAML keys, cross-root duplicate `(skill, scenario_id)` keys, and non-standard JSON constants (`NaN`/`Infinity`).
- UTF-8 `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` across all five CLIs and explicit UTF-8 decoding in `validate_segment.py` `git` subprocess calls.

## Exit codes and JSON envelopes

| Script | Exit `0` | Exit `1` | Exit `2` | `error.code` values |
| :--- | :--- | :--- | :--- | :--- |
| `pack_plugin.py` | Bundle built | Packaging or I/O error | Invalid CLI arguments | `packaging_error`, `invalid_arguments` |
| `prepare_release.py` | Release staged | Validation, packaging, or I/O error | Invalid CLI arguments | `release_error`, `invalid_arguments` |
| `validate_segment.py` | Segment valid | Validation failure | Invalid CLI arguments | `invalid_arguments` |
| `eval_scenarios.py` | Audit/export/grade passed | Threshold/audit failure, `ValueError`, or `OSError` | Invalid CLI arguments | `invalid_input`, `io_error`, `invalid_arguments` |
| `check_drift.py` | `No drift detected.` | Drift findings reported | Invalid CLI args, unsafe input, or `OSError` | `unsafe_input`, `io_error`, `invalid_arguments` |

Error envelope emitted on stdout when `--json` is passed (a human-readable `Error:` line also prints to stderr):

```json
{
  "ok": false,
  "error": {
    "code": "unsafe_input",
    "message": "Input path does not exist",
    "hint": "Verify the target path relative to --repo-root."
  }
}
```

Discover live flags, subcommands, exit codes, and JSON schemas with `--describe`:

```sh
python3 scripts/check_drift.py --describe
```

## Troubleshooting CLI errors

| Symptom / error | Cause | Fix |
| :--- | :--- | :--- |
| `ModuleNotFoundError: No module named 'yaml'` | `PyYAML` is installed as a system package or missing from `.venv` | Prefix commands with `PYTHONPATH=/usr/lib/python3/dist-packages` or run `python -m pip install --group test`. |
| `Output must be outside the source tree` | `--output` points inside (or contains) the repository root | Pass a fresh temp directory such as `--output "$(mktemp -d)"`. |
| `Symlink in runtime path` | A bundled file or directory is a symlink or junction | Remove stray symlinked scratch directories (for example `.venv/`) or run from a clean checkout. |
| `git check-ignore` fails outside a git worktree | `validate_segment.py` checks gitignore and tracking status by default | Pass `--no-git-check` for non-git test fixtures (keep git checks enabled for real segments). |

## Related Documentation

- [Testing playbook](../TESTING.md)
- [Security policy](../SECURITY.md)
- [EGM data handling](../docs/privacy.md)
