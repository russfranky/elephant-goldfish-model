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

All commands exit `0` on success and non-zero (`1` on validation or threshold
failure, `2` on invalid CLI arguments) on error.

## Usage

### `pack_plugin.py`

Build a reproducible runtime bundle for either supported archive target:

```sh
python3 scripts/pack_plugin.py --target claude --output /tmp/egm-claude
python3 scripts/pack_plugin.py --target openai --output /tmp/egm-openai
```

Excludes tests, developer docs, `scripts/`, `site/`, and private `docs/users/*`
segment folders (while bundling `docs/users/_template/*.md` and `docs/target_user.md`).

### `prepare_release.py`

Prepare versioned release archives and `SHA256SUMS` from a checked-out commit:

```sh
python3 scripts/prepare_release.py --tag v0.2.0 --commit <40-hex-sha> --output /tmp/egm-release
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

# Structured JSON output (file names, line numbers, categories only)
python3 scripts/validate_segment.py --json docs/users/<segment>
```

Flags:
- `--allow-template`: Permit `<placeholder>` markers and skip contamination checks before the first `##` heading (for any directory); bypass git tracking/ignore checks only when the path ends in `docs/users/_template/`.
- `--no-git-check`: Skip `git check-ignore` and tracking checks (useful in non-git fixtures).
- `--json`: Emit machine-readable JSON findings without raw line content.

### `eval_scenarios.py`

Audit, export, and deterministically grade co-located `test_scenarios.yaml`
files under `skills/` and `openai/skills/`:

```sh
# Validate schemas, regexes, rule paths, JSON serializability, and negative-assertion floor
python3 scripts/eval_scenarios.py audit --min-negative-per-skill 2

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
`--per-skill-fail-under` checks each skill present in `--responses`.
Pass `--repo-root <path>` to target another checkout, `--skill <name>` to
filter, or `--json` for structured output (`pass@k`, `pass^k`, assertion partial
credit, and per-skill rollups).

## Shared Security Invariants

- Bounded file reads (`validate_segment.py`: 1 MiB cap; `eval_scenarios.py`: 10 MiB cap).
- Leaf symlink rejection (`is_symlink()`, `O_NOFOLLOW`, `ELOOP`/`EMLINK`) plus `O_BINARY` (disabling Windows newline translation) and fd-leak cleanup if `os.fdopen` fails; `eval_scenarios.py` additionally rejects repo-relative parent symlinks via `_has_symlink_component` for scenario discovery, loading, rule, and skill paths.
- Non-blocking opens (`O_NONBLOCK`) in `eval_scenarios.py` to avoid hanging on POSIX FIFOs.
- Literal-LF JSONL splitting so Unicode line separators (`U+2028`, `U+2029`) inside JSON strings stay intact.
- Exact `Decimal` threshold comparisons and strict rejection of duplicate YAML keys, cross-root duplicate `(skill, scenario_id)` keys, and non-standard JSON constants (`NaN`/`Infinity`).

## Related Documentation

- [Testing playbook](../TESTING.md)
- [Security policy](../SECURITY.md)
- [EGM data handling](../docs/privacy.md)
