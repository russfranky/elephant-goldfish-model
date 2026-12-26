#!/usr/bin/env python3
# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Offline audit, export, and deterministic grading for skill test scenarios.

Supports three subcommands without network access or model calls:
  * audit:  Validate scenario YAML schemas, regexes, paths, and assertion mix.
  * export: Emit scenario definitions as UTF-8 JSONL for external harnesses.
  * grade:  Score recorded JSONL model responses deterministically (pass@k, pass^k).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Hashable, Sequence
from decimal import Decimal
import errno
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import tempfile
import time

import yaml

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_INPUT_BYTES = 10 * 1024 * 1024  # 10 MiB cap per input file.

_INLINE_FLAGS_RE = re.compile(r"^(?:\(\?([aiLmsux]+)(?:-([imsx]+))?\))+")
_LOOKAHEAD_SCAN_RE = re.compile(
    r"\(\?[=!](?:\(\?:)?(?:\.|\[(?:\\s\\S|\\S\\s|\\d\\D|\\w\\W)\])[*+]"
)
_NESTED_QUANTIFIER_RE = re.compile(
    r"\((?:\?:)?[^()\\]*(?:\\.|[^()\\])*(?:[*+]|\{\d+,\})[^()]*\)(?:[*+]|\{\d+,\})"
)
_REDOS_PROBES: tuple[tuple[str, str], ...] = (
    ("spaces", "a " * 12000 + "END"),
    ("words", "review finding blocker major " * 1000 + "END"),
    ("single_line_prose", "design spec section step review wait approve " * 600 + "END"),
    ("lines", "Line: example text without trigger\n" * 800),
    ("digits", "1234567890 " * 2500),
    ("punct", "(foo) [bar] **baz** `qux` : - / " * 800),
    ("runs", "a" * 28 + "!"),
)


def _has_multiline_flag(pattern: str) -> bool:
  multiline = False
  pos = 0
  while True:
    m = re.match(r"\(\?([aiLmsux]+)(?:-([imsx]+))?\)", pattern[pos:])
    if not m:
      break
    pos_flags, neg_flags = m.group(1), m.group(2) or ""
    if "m" in pos_flags:
      multiline = True
    if "m" in neg_flags:
      multiline = False
    pos += m.end()
  return multiline


def _check_regex_safety(
    compiled: re.Pattern[str],
    pattern: str,
    max_regex_ms: float,
) -> tuple[list[str], float]:
  """Check regex for unanchored lookahead scans, nested quantifiers, and latency."""
  import signal
  import threading

  issues: list[str] = []
  body = _INLINE_FLAGS_RE.sub("", pattern)
  multiline = _has_multiline_flag(pattern) or bool(compiled.flags & re.MULTILINE)
  is_anchored = body.startswith(r"\A") or (body.startswith("^") and not multiline)
  # Flag unanchored lookahead scans (positive, negative, grouped, char-class).
  if _LOOKAHEAD_SCAN_RE.search(body) and not is_anchored:
    issues.append(f"unanchored lookahead scan in regex {pattern!r} (prefix with \\A)")
  if _NESTED_QUANTIFIER_RE.search(body):
    issues.append(f"nested quantifier risk in regex {pattern!r}")
  if issues:
    return issues, 0.0

  use_alarm = (
      hasattr(signal, "SIGALRM")
      and hasattr(signal, "setitimer")
      and threading.current_thread() is threading.main_thread()
  )
  alarm_secs = max(max_regex_ms * 4.0, 250.0) / 1000.0

  def _on_timeout(_signum: int, _frame: object) -> None:
    raise TimeoutError(f"regex timed out after {alarm_secs * 1000.0:.0f}ms")

  worst_ms = 0.0
  for probe_name, payload in _REDOS_PROBES:
    prev_handler = None
    t0 = time.perf_counter()
    try:
      if use_alarm:
        prev_handler = signal.signal(signal.SIGALRM, _on_timeout)
        signal.setitimer(signal.ITIMER_REAL, alarm_secs)
      compiled.search(payload)
    except TimeoutError:
      elapsed_ms = (time.perf_counter() - t0) * 1000.0
      worst_ms = max(worst_ms, elapsed_ms)
      issues.append(
          f"regex exceeded {max_regex_ms:.1f}ms budget (timed out at {elapsed_ms:.1f}ms on "
          f"{probe_name!r} probe): {pattern!r}"
      )
      break
    finally:
      if use_alarm:
        signal.setitimer(signal.ITIMER_REAL, 0.0)
        if prev_handler is not None:
          signal.signal(signal.SIGALRM, prev_handler)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if elapsed_ms > worst_ms:
      worst_ms = elapsed_ms
    if elapsed_ms > max_regex_ms:
      issues.append(
          f"regex exceeded {max_regex_ms:.1f}ms budget ({elapsed_ms:.1f}ms on "
          f"{probe_name!r} probe): {pattern!r}"
      )
  return issues, worst_ms

ALLOWED_ASSERTION_TYPES = frozenset({
    "contains",
    "forbidden_pattern",
    "not_contains",
    "required_pattern",
})
NEGATIVE_ASSERTION_TYPES = frozenset({
    "forbidden_pattern",
    "not_contains",
})
REGEX_ASSERTION_TYPES = frozenset({
    "forbidden_pattern",
    "required_pattern",
})
RULES_REQUIRED_SKILLS = frozenset({
    "egm-bootstrap",
    "egm-review",
})
SCENARIO_ROOTS: tuple[tuple[str, ...], ...] = (
    ("skills",),
    ("openai", "skills"),
)


class _UniqueKeySafeLoader(yaml.SafeLoader):
  """YAML SafeLoader that rejects duplicate keys within any mapping."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[object, object]:
  mapping: dict[object, object] = {}
  for key_node, value_node in node.value:
    key = loader.construct_object(key_node, deep=deep)
    if not isinstance(key, Hashable):
      raise yaml.constructor.ConstructorError(
          "while constructing a mapping",
          node.start_mark,
          "found unhashable key",
          key_node.start_mark,
      )
    if key in mapping:
      raise yaml.constructor.ConstructorError(
          "while constructing a mapping",
          node.start_mark,
          f"found duplicate key {key!r}",
          key_node.start_mark,
      )
    mapping[key] = loader.construct_object(value_node, deep=deep)
  return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _reject_json_constant(value: str) -> None:
  raise ValueError(f"Non-standard JSON constant {value!r} is not allowed")


def _is_symlink_or_junction(path: Path) -> bool:
  return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _read_bounded_utf8(path: Path, max_bytes: int | None = None) -> str:
  """Read a regular UTF-8 file safely without following symlinks or exceeding max_bytes."""
  limit = MAX_INPUT_BYTES if max_bytes is None else max_bytes
  if _is_symlink_or_junction(path):
    raise ValueError(f"Refusing symlink input: {path}")
  flags = (
      os.O_RDONLY
      | getattr(os, "O_NOFOLLOW", 0)
      | getattr(os, "O_NONBLOCK", 0)
      | getattr(os, "O_BINARY", 0)
  )
  try:
    fd = os.open(path, flags)
  except OSError as exc:
    if exc.errno in {errno.ELOOP, getattr(errno, "EMLINK", -1)}:
      raise ValueError(f"Refusing symlink input: {path}") from exc
    if exc.errno == errno.ENXIO:
      raise ValueError(f"Input path must be a regular file: {path}") from exc
    raise ValueError(f"Could not open {path}: {exc.strerror or exc}") from exc

  try:
    handle = os.fdopen(fd, "rb")
  except OSError as exc:
    os.close(fd)
    raise ValueError(f"Could not read {path}: {exc.strerror or exc}") from exc

  with handle:
    info = os.fstat(handle.fileno())
    if not stat.S_ISREG(info.st_mode):
      raise ValueError(f"Input path must be a regular file: {path}")
    if info.st_size > limit:
      raise ValueError(f"Input file exceeds {limit}-byte limit: {path}")
    raw = handle.read(limit + 1)

  if len(raw) > limit:
    raise ValueError(f"Input file exceeds {limit}-byte limit: {path}")
  try:
    return raw.decode("utf-8")
  except UnicodeDecodeError as exc:
    raise ValueError(f"Input file is not valid UTF-8: {path}: {exc}") from exc


def _trusted_temp_ancestors() -> frozenset[Path]:
  """Allow OS-managed temp root symlinks (e.g. macOS /var -> /private/var)."""
  ancestors = set(Path(tempfile.gettempdir()).parents)
  tmp = Path("/tmp")
  if tmp.is_symlink():
    ancestors.add(tmp)
  return frozenset(ancestors)


def _write_utf8_no_symlink(path: Path, content: str) -> None:
  """Write UTF-8 text to a regular file without following symlink targets or parents."""
  if _is_symlink_or_junction(path):
    raise ValueError(f"Refusing symlink output: {path}")
  anchor = Path(path.anchor) if path.anchor else Path(".")
  trusted_ancestors = _trusted_temp_ancestors()
  for parent in path.parents:
    if parent == anchor or str(parent) in ("", "."):
      break
    if parent in trusted_ancestors:
      continue
    if _is_symlink_or_junction(parent):
      raise ValueError(f"Refusing symlink parent in output path: {parent}")
  flags = (
      os.O_WRONLY
      | os.O_CREAT
      | getattr(os, "O_NOFOLLOW", 0)
      | getattr(os, "O_NONBLOCK", 0)
      | getattr(os, "O_BINARY", 0)
  )
  try:
    fd = os.open(path, flags, 0o644)
  except OSError as exc:
    if exc.errno in {errno.ELOOP, getattr(errno, "EMLINK", -1)}:
      raise ValueError(f"Refusing symlink output: {path}") from exc
    if exc.errno == errno.ENXIO:
      raise ValueError(f"Output path must be a regular file: {path}") from exc
    raise ValueError(f"Could not open output {path}: {exc.strerror or exc}") from exc

  try:
    handle = os.fdopen(fd, "wb")
  except OSError as exc:
    os.close(fd)
    raise ValueError(f"Could not write output {path}: {exc.strerror or exc}") from exc

  with handle:
    info = os.fstat(handle.fileno())
    if not stat.S_ISREG(info.st_mode):
      raise ValueError(f"Output path must be a regular file: {path}")
    handle.truncate(0)
    handle.write(content.encode("utf-8"))


def _has_symlink_component(base: Path, rel_path: Path) -> bool:
  """Return True if any path component strictly below base is a symlink or junction."""
  current = base
  for part in rel_path.parts:
    current = current / part
    if _is_symlink_or_junction(current):
      return True
  return False


def _resolve_repo_relative_file(repo_root: Path, rel_path: str) -> Path | None:
  """Return the resolved path if rel_path stays inside repo_root with no symlinks."""
  if "\x00" in rel_path:
    return None
  candidate_rel = Path(rel_path)
  win_rel = PureWindowsPath(rel_path)
  if candidate_rel.is_absolute() or bool(win_rel.drive) or win_rel.is_absolute():
    return None
  try:
    if _has_symlink_component(repo_root, candidate_rel):
      return None
    root_resolved = repo_root.resolve()
    resolved = (repo_root / candidate_rel).resolve()
    resolved.relative_to(root_resolved)
    if not resolved.is_file():
      return None
  except (ValueError, OSError):
    return None
  return resolved


def _discover_scenario_files_with_errors(
    repo_root: Path,
) -> tuple[list[Path], list[str]]:
  """Discover test_scenarios.yaml paths while rejecting symlinked parent directories."""
  discovered: list[Path] = []
  errors: list[str] = []
  root_resolved = repo_root.resolve()
  for parts in SCENARIO_ROOTS:
    rel_parent = Path(*parts)
    if _has_symlink_component(repo_root, rel_parent):
      errors.append(
          f"Refusing symlink directory under repo root: {rel_parent.as_posix()}"
      )
      continue
    parent = repo_root / rel_parent
    if not parent.is_dir():
      continue
    for skill_dir in sorted(parent.iterdir()):
      if skill_dir.name.startswith((".", "_")):
        continue
      if _is_symlink_or_junction(skill_dir):
        errors.append(
            f"Refusing symlink skill directory: "
            f"{_display_path(repo_root, skill_dir)}"
        )
        continue
      if not skill_dir.is_dir():
        continue
      scenarios_file = skill_dir / "test_scenarios.yaml"
      if not _is_symlink_or_junction(scenarios_file):
        try:
          scenarios_file.resolve().relative_to(root_resolved)
        except ValueError:
          errors.append(
              f"Refusing scenario path outside repo root: "
              f"{_display_path(repo_root, scenarios_file)}"
          )
          continue
      discovered.append(scenarios_file)
  return sorted(discovered), errors


def discover_scenario_files(repo_root: Path) -> list[Path]:
  """Discover co-located test_scenarios.yaml paths under skills/ and openai/skills/."""
  discovered, _ = _discover_scenario_files_with_errors(repo_root)
  return discovered


def _display_path(repo_root: Path, path: Path) -> str:
  try:
    return path.relative_to(repo_root).as_posix()
  except ValueError:
    return str(path)


def _check_json_serializable(value: object) -> str | None:
  try:
    json.dumps(value, ensure_ascii=False, allow_nan=False)
  except (TypeError, ValueError) as exc:
    return str(exc)
  return None


def _load_and_validate_skill(
    repo_root: Path,
    scenarios_file: Path,
    max_regex_ms: float | None = None,
) -> tuple[dict[str, object] | None, dict[str, object]]:
  skill_dir = scenarios_file.parent
  skill_name = skill_dir.name
  rel_display = _display_path(repo_root, scenarios_file)
  errors: list[str] = []
  summary: dict[str, object] = {
      "skill": skill_name,
      "file": rel_display,
      "scenarios": 0,
      "multi_turn_scenarios": 0,
      "assertions": 0,
      "negative_assertions": 0,
      "scenarios_with_negative_checks": 0,
      "errors": errors,
  }
  if max_regex_ms is not None:
    summary["worst_regex_ms"] = 0.0

  try:
    rel_file = scenarios_file.relative_to(repo_root)
  except ValueError:
    errors.append(f"{rel_display}: scenario path escapes repository root")
    return None, summary
  if _has_symlink_component(repo_root, rel_file):
    errors.append(f"{rel_display}: refusing symlink in scenario path")
    return None, summary

  try:
    raw_text = _read_bounded_utf8(scenarios_file)
  except ValueError as exc:
    errors.append(str(exc))
    return None, summary

  try:
    data = yaml.load(raw_text, Loader=_UniqueKeySafeLoader)
  except yaml.YAMLError as exc:
    errors.append(f"{rel_display}: invalid YAML: {exc}")
    return None, summary

  if not isinstance(data, dict):
    errors.append(f"{rel_display}: top-level YAML value must be a mapping")
    return None, summary

  if data.get("skill") != skill_name:
    errors.append(
        f"{rel_display}: 'skill' ({data.get('skill')!r}) must match directory "
        f"name {skill_name!r}"
    )

  scenarios = data.get("scenarios")
  if not isinstance(scenarios, list) or not scenarios:
    errors.append(f"{rel_display}: must define a non-empty 'scenarios' list")
    return None, summary

  seen_ids: set[str] = set()
  scenario_count = 0
  multi_turn_count = 0
  assertion_count = 0
  negative_count = 0
  scenarios_with_negative = 0
  worst_regex_ms = 0.0

  for index, scenario in enumerate(scenarios, start=1):
    if not isinstance(scenario, dict):
      errors.append(f"{rel_display}: scenario #{index} must be a mapping")
      continue
    scenario_id = scenario.get("scenario_id")
    if not isinstance(scenario_id, str) or not scenario_id.strip():
      errors.append(
          f"{rel_display}: scenario #{index} missing non-empty 'scenario_id'"
      )
      label = f"#{index}"
    else:
      label = scenario_id
      if scenario_id in seen_ids:
        errors.append(f"{rel_display}: duplicate scenario_id {scenario_id!r}")
      seen_ids.add(scenario_id)

    eval_type = scenario.get("eval_type")
    if not isinstance(eval_type, str) or not eval_type.strip():
      errors.append(
          f"{rel_display} ({label}): missing non-empty 'eval_type'"
      )

    turns = scenario.get("turns")
    if not isinstance(turns, list) or not turns:
      errors.append(
          f"{rel_display} ({label}): missing non-empty 'turns' list"
      )
      turns = []

    scenario_has_negative = False
    scenario_assertion_count = 0
    for turn_idx, turn in enumerate(turns, start=1):
      if not isinstance(turn, dict):
        errors.append(
            f"{rel_display} ({label} turn {turn_idx}): turn must be a mapping"
        )
        continue
      user_input = turn.get("user_input")
      if not isinstance(user_input, str) or not user_input.strip():
        errors.append(
            f"{rel_display} ({label} turn {turn_idx}): missing non-empty "
            "'user_input'"
        )
      assertions = turn.get("assertions", [])
      if not isinstance(assertions, list):
        errors.append(
            f"{rel_display} ({label} turn {turn_idx}): 'assertions' must be a list"
        )
        continue
      for a_idx, assertion in enumerate(assertions, start=1):
        if not isinstance(assertion, dict):
          errors.append(
              f"{rel_display} ({label} turn {turn_idx} assertion {a_idx}): "
              "must be a mapping"
          )
          continue
        a_type = assertion.get("type")
        if not isinstance(a_type, str) or a_type not in ALLOWED_ASSERTION_TYPES:
          errors.append(
              f"{rel_display} ({label} turn {turn_idx} assertion {a_idx}): "
              f"unsupported assertion type {a_type!r}"
          )
          continue
        pattern = assertion.get("pattern")
        if not isinstance(pattern, str) or not pattern:
          errors.append(
              f"{rel_display} ({label} turn {turn_idx} assertion {a_idx}): "
              "missing non-empty 'pattern'"
          )
        elif a_type in REGEX_ASSERTION_TYPES:
          try:
            compiled = re.compile(pattern)
          except re.error as exc:
            errors.append(
                f"{rel_display} ({label} turn {turn_idx} assertion {a_idx}): "
                f"invalid regex {pattern!r}: {exc}"
            )
          else:
            if max_regex_ms is not None:
              safety_issues, elapsed_ms = _check_regex_safety(
                  compiled, pattern, max_regex_ms
              )
              if elapsed_ms > worst_regex_ms:
                worst_regex_ms = elapsed_ms
              for issue in safety_issues:
                errors.append(
                    f"{rel_display} ({label} turn {turn_idx} assertion "
                    f"{a_idx}): {issue}"
                )
        message = assertion.get("message")
        if not isinstance(message, str) or not message.strip():
          errors.append(
              f"{rel_display} ({label} turn {turn_idx} assertion {a_idx}): "
              "missing non-empty 'message'"
          )
        assertion_count += 1
        scenario_assertion_count += 1
        if a_type in NEGATIVE_ASSERTION_TYPES:
          negative_count += 1
          scenario_has_negative = True

    if turns and scenario_assertion_count == 0:
      errors.append(
          f"{rel_display} ({label}): must define at least one assertion"
      )

    system_prompt = scenario.get("system_prompt")
    if system_prompt is None:
      if skill_name in RULES_REQUIRED_SKILLS:
        errors.append(
            f"{rel_display} ({label}): must include 'system_prompt' with "
            "'resources/execution_instructions.md' in rules"
        )
    elif not isinstance(system_prompt, dict):
      errors.append(
          f"{rel_display} ({label}): 'system_prompt' must be a mapping"
      )
    else:
      skill_file = system_prompt.get("skill_file")
      if (
          not isinstance(skill_file, str)
          or not skill_file.strip()
          or _resolve_repo_relative_file(repo_root, skill_file) is None
      ):
        errors.append(
            f"{rel_display} ({label}): invalid or missing "
            f"system_prompt.skill_file {skill_file!r}"
        )
      rules = system_prompt.get("rules", [])
      if not isinstance(rules, list):
        errors.append(
            f"{rel_display} ({label}): system_prompt.rules must be a list"
        )
      else:
        if (
            skill_name in RULES_REQUIRED_SKILLS
            and "resources/execution_instructions.md" not in rules
        ):
          errors.append(
              f"{rel_display} ({label}): must include "
              "'resources/execution_instructions.md' in system_prompt.rules"
          )
        for rule_path in rules:
          if (
              not isinstance(rule_path, str)
              or not rule_path.strip()
              or _resolve_repo_relative_file(repo_root, rule_path) is None
          ):
            errors.append(
                f"{rel_display} ({label}): missing or invalid rule file "
                f"{rule_path!r}"
            )

    export_record = {
        "skill": skill_name,
        "scenario_id": scenario.get("scenario_id"),
        "description": scenario.get("description", ""),
        "eval_type": scenario.get("eval_type"),
        "system_prompt": system_prompt,
        "turns": turns,
    }
    json_error = _check_json_serializable(export_record)
    if json_error is not None:
      errors.append(
          f"{rel_display} ({label}): scenario is not strictly JSON-serializable: "
          f"{json_error}"
      )

    scenario_count += 1
    if len(turns) > 1:
      multi_turn_count += 1
    if scenario_has_negative:
      scenarios_with_negative += 1

  summary["scenarios"] = scenario_count
  summary["multi_turn_scenarios"] = multi_turn_count
  summary["assertions"] = assertion_count
  summary["negative_assertions"] = negative_count
  summary["scenarios_with_negative_checks"] = scenarios_with_negative
  if max_regex_ms is not None:
    summary["worst_regex_ms"] = round(worst_regex_ms, 3)
  return (data if not errors else None), summary


def _select_scenario_files(
    repo_root: Path,
    skill: str | None = None,
) -> tuple[list[Path], list[str]]:
  files, discovery_errors = _discover_scenario_files_with_errors(repo_root)
  if skill is None:
    if not files and not discovery_errors:
      return [], [f"No scenario files found under {repo_root}"]
    return files, discovery_errors
  matched = [path for path in files if path.parent.name == skill]
  relevant_errors = [
      err for err in discovery_errors if err.endswith(f"/{skill}") or "under repo root" in err
  ]
  if not matched:
    if relevant_errors:
      return [], relevant_errors
    return [], [f"Unknown skill: {skill!r}"]
  return matched, relevant_errors


def audit_scenarios(
    repo_root: Path,
    skill: str | None = None,
    min_negative_per_skill: int = 0,
    max_regex_ms: float | None = None,
) -> dict[str, object]:
  """Audit discovered scenario YAML files and return structured counts and errors."""
  if (
      isinstance(min_negative_per_skill, bool)
      or not isinstance(min_negative_per_skill, int)
      or min_negative_per_skill < 0
  ):
    raise ValueError("--min-negative-per-skill must be a non-negative integer")
  if max_regex_ms is not None:
    if (
        isinstance(max_regex_ms, bool)
        or not isinstance(max_regex_ms, (int, float))
        or not math.isfinite(max_regex_ms)
        or max_regex_ms <= 0
    ):
      raise ValueError("--max-regex-ms must be a finite positive number")
    max_regex_ms = float(max_regex_ms)

  selected, global_errors = _select_scenario_files(repo_root, skill=skill)
  skills_report: list[dict[str, object]] = []
  totals: dict[str, object] = {
      "skills": 0,
      "scenarios": 0,
      "multi_turn_scenarios": 0,
      "assertions": 0,
      "negative_assertions": 0,
      "scenarios_with_negative_checks": 0,
      "errors": len(global_errors),
  }
  if max_regex_ms is not None:
    totals["max_regex_ms"] = max_regex_ms
    totals["worst_regex_ms"] = 0.0
  seen_cross_file: dict[tuple[str, str], str] = {}

  for scenarios_file in selected:
    data, summary = _load_and_validate_skill(
        repo_root, scenarios_file, max_regex_ms=max_regex_ms
    )
    if data is not None:
      skill_name = str(data["skill"])
      rel_display = str(summary["file"])
      for scenario in data["scenarios"]:  # type: ignore[index]
        scenario_id = str(scenario["scenario_id"])
        key = (skill_name, scenario_id)
        if key in seen_cross_file:
          summary["errors"].append(  # type: ignore[union-attr]
              f"{rel_display}: duplicate scenario ({skill_name!r}, "
              f"{scenario_id!r}) already defined in {seen_cross_file[key]}"
          )
        else:
          seen_cross_file[key] = rel_display
    if (
        min_negative_per_skill > 0
        and int(summary["scenarios"]) > 0
        and int(summary["negative_assertions"]) < min_negative_per_skill
    ):
      summary["errors"].append(  # type: ignore[union-attr]
          f"{summary['file']}: expected at least {min_negative_per_skill} "
          f"negative assertion(s), found {summary['negative_assertions']}"
      )
    skills_report.append(summary)
    totals["skills"] = int(totals["skills"]) + 1
    totals["scenarios"] = int(totals["scenarios"]) + int(summary["scenarios"])
    totals["multi_turn_scenarios"] = int(totals["multi_turn_scenarios"]) + int(
        summary["multi_turn_scenarios"]
    )
    totals["assertions"] = int(totals["assertions"]) + int(summary["assertions"])
    totals["negative_assertions"] = int(totals["negative_assertions"]) + int(
        summary["negative_assertions"]
    )
    totals["scenarios_with_negative_checks"] = int(
        totals["scenarios_with_negative_checks"]
    ) + int(summary["scenarios_with_negative_checks"])
    if max_regex_ms is not None:
      totals["worst_regex_ms"] = max(
          float(totals["worst_regex_ms"]),
          float(summary.get("worst_regex_ms", 0.0)),
      )
    totals["errors"] = int(totals["errors"]) + len(summary["errors"])  # type: ignore[arg-type]

  return {
      "ok": totals["errors"] == 0,
      "skills": skills_report,
      "totals": totals,
      "errors": global_errors,
  }


def _load_validated_records(
    repo_root: Path,
    skill: str | None = None,
) -> list[dict[str, object]]:
  selected, global_errors = _select_scenario_files(repo_root, skill=skill)
  if global_errors:
    raise ValueError("; ".join(global_errors))

  records: list[dict[str, object]] = []
  all_errors: list[str] = []
  seen_keys: dict[tuple[str, str], str] = {}
  for scenarios_file in selected:
    data, summary = _load_and_validate_skill(repo_root, scenarios_file)
    if summary["errors"]:
      all_errors.extend(summary["errors"])  # type: ignore[arg-type]
      continue
    assert data is not None
    skill_name = str(data["skill"])
    rel_display = str(summary["file"])
    for scenario in data["scenarios"]:  # type: ignore[index]
      scenario_id = str(scenario["scenario_id"])
      key = (skill_name, scenario_id)
      if key in seen_keys:
        all_errors.append(
            f"{rel_display}: duplicate scenario ({skill_name!r}, "
            f"{scenario_id!r}) already defined in {seen_keys[key]}"
        )
        continue
      seen_keys[key] = rel_display
      records.append({
          "skill": skill_name,
          "scenario_id": scenario_id,
          "description": scenario.get("description", ""),
          "eval_type": scenario["eval_type"],
          "system_prompt": scenario.get("system_prompt"),
          "turns": scenario["turns"],
      })

  if all_errors:
    raise ValueError("; ".join(all_errors))
  return records


def export_scenarios(
    repo_root: Path,
    skill: str | None = None,
) -> list[dict[str, object]]:
  """Return validated scenario records ready for JSONL export."""
  return _load_validated_records(repo_root, skill=skill)


def _evaluate_assertion(assertion: dict[str, object], text: str) -> bool:
  a_type = str(assertion["type"])
  pattern = str(assertion["pattern"])
  if a_type == "required_pattern":
    return re.search(pattern, text) is not None
  if a_type == "forbidden_pattern":
    return re.search(pattern, text) is None
  if a_type == "contains":
    return pattern in text
  if a_type == "not_contains":
    return pattern not in text
  raise ValueError(f"Unsupported assertion type: {a_type!r}")


def grade_responses(
    repo_root: Path,
    responses_path: Path,
    skill: str | None = None,
) -> dict[str, object]:
  """Grade recorded JSONL responses deterministically against scenario assertions."""
  scenario_records = _load_validated_records(repo_root, skill=skill)
  index: dict[tuple[str, str], dict[str, object]] = {
      (str(rec["skill"]), str(rec["scenario_id"])): rec
      for rec in scenario_records
  }

  raw_text = _read_bounded_utf8(responses_path)
  # Split strictly on literal LF so valid Unicode separators (e.g. U+2028/U+2029)
  # inside JSON strings remain intact.
  raw_lines = raw_text.split("\n")

  trials: list[dict[str, object]] = []
  seen_trials: set[tuple[str, str, int]] = set()
  by_scenario: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)

  assertions_total = 0
  assertions_passed = 0

  for lineno, raw_line in enumerate(raw_lines, start=1):
    line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
    if not line.strip():
      continue
    try:
      record = json.loads(line, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
      raise ValueError(f"Line {lineno}: invalid JSON: {exc}") from exc
    if not isinstance(record, dict):
      raise ValueError(f"Line {lineno}: JSONL record must be an object")

    rec_skill = record.get("skill")
    rec_id = record.get("scenario_id")
    if not isinstance(rec_skill, str) or not rec_skill.strip():
      raise ValueError(f"Line {lineno}: missing non-empty 'skill'")
    if not isinstance(rec_id, str) or not rec_id.strip():
      raise ValueError(f"Line {lineno}: missing non-empty 'scenario_id'")

    key = (rec_skill, rec_id)
    scenario = index.get(key)
    if scenario is None:
      raise ValueError(
          f"Line {lineno}: unknown scenario ({rec_skill!r}, {rec_id!r})"
      )

    trial = record.get("trial", 1)
    if isinstance(trial, bool) or not isinstance(trial, int) or trial < 1:
      raise ValueError(f"Line {lineno}: 'trial' must be a positive integer")
    trial_key = (rec_skill, rec_id, trial)
    if trial_key in seen_trials:
      raise ValueError(
          f"Line {lineno}: duplicate trial {trial} for {rec_skill}/{rec_id}"
      )
    seen_trials.add(trial_key)

    has_responses = "responses" in record
    has_response = "response" in record
    if has_responses and has_response:
      raise ValueError(
          f"Line {lineno}: specify either 'responses' or 'response', not both"
      )
    if has_responses:
      turn_responses = record["responses"]
      if not isinstance(turn_responses, list) or not all(
          isinstance(item, str) for item in turn_responses
      ):
        raise ValueError(
            f"Line {lineno}: 'responses' must be a list of strings"
        )
    elif has_response:
      single = record["response"]
      if not isinstance(single, str):
        raise ValueError(f"Line {lineno}: 'response' must be a string")
      turn_responses = [single]
    else:
      raise ValueError(
          f"Line {lineno}: missing 'responses' or 'response' field"
      )

    turns = scenario["turns"]
    assert isinstance(turns, list)
    if len(turn_responses) != len(turns):
      raise ValueError(
          f"Line {lineno}: expected {len(turns)} turn response(s) for "
          f"{rec_skill}/{rec_id}, got {len(turn_responses)}"
      )

    trial_assertions_total = 0
    trial_assertions_passed = 0
    failures: list[dict[str, object]] = []
    for turn_idx, (turn, response_text) in enumerate(
        zip(turns, turn_responses), start=1
    ):
      for assertion in turn.get("assertions", []):
        trial_assertions_total += 1
        assertions_total += 1
        if _evaluate_assertion(assertion, response_text):
          trial_assertions_passed += 1
          assertions_passed += 1
        else:
          failures.append({
              "turn": turn_idx,
              "type": assertion["type"],
              "pattern": assertion["pattern"],
              "message": assertion["message"],
          })

    if trial_assertions_total == 0:
      raise ValueError(
          f"Line {lineno}: scenario {rec_skill}/{rec_id} has zero assertions"
      )

    trial_result = {
        "skill": rec_skill,
        "scenario_id": rec_id,
        "trial": trial,
        "passed": not failures,
        "assertions_total": trial_assertions_total,
        "assertions_passed": trial_assertions_passed,
        "failures": failures,
    }
    trials.append(trial_result)
    by_scenario[key].append(trial_result)

  if not trials:
    raise ValueError("Responses file contains no JSONL records")

  trials_total = len(trials)
  trials_passed = sum(1 for item in trials if item["passed"])
  trial_pass_rate = trials_passed / trials_total
  assertion_pass_rate = (
      assertions_passed / assertions_total if assertions_total > 0 else 0.0
  )

  per_scenario: list[dict[str, object]] = []
  for rec_skill, rec_id in sorted(by_scenario):
    scenario_trials = by_scenario[(rec_skill, rec_id)]
    k = len(scenario_trials)
    passed_count = sum(1 for item in scenario_trials if item["passed"])
    per_scenario.append({
        "skill": rec_skill,
        "scenario_id": rec_id,
        "k": k,
        "trials_passed": passed_count,
        "pass_at_k": 1.0 if passed_count > 0 else 0.0,
        "pass_pow_k": 1.0 if passed_count == k else 0.0,
    })

  mean_pass_at_k = sum(float(s["pass_at_k"]) for s in per_scenario) / len(
      per_scenario
  )
  mean_pass_pow_k = sum(float(s["pass_pow_k"]) for s in per_scenario) / len(
      per_scenario
  )

  per_skill_trials: dict[str, list[dict[str, object]]] = defaultdict(list)
  for trial_item in trials:
    per_skill_trials[str(trial_item["skill"])].append(trial_item)
  per_skill_scenarios: dict[str, list[dict[str, object]]] = defaultdict(list)
  for sc_item in per_scenario:
    per_skill_scenarios[str(sc_item["skill"])].append(sc_item)

  per_skill: list[dict[str, object]] = []
  for skill_name in sorted(per_skill_trials):
    skill_trials = per_skill_trials[skill_name]
    skill_scenarios = per_skill_scenarios[skill_name]
    s_trials_total = len(skill_trials)
    s_trials_passed = sum(1 for item in skill_trials if item["passed"])
    s_assert_total = sum(int(item["assertions_total"]) for item in skill_trials)
    s_assert_passed = sum(
        int(item["assertions_passed"]) for item in skill_trials
    )
    per_skill.append({
        "skill": skill_name,
        "scenarios_evaluated": len(skill_scenarios),
        "trials_total": s_trials_total,
        "trials_passed": s_trials_passed,
        "trial_pass_rate": s_trials_passed / s_trials_total,
        "assertions_total": s_assert_total,
        "assertions_passed": s_assert_passed,
        "assertion_pass_rate": (
            s_assert_passed / s_assert_total if s_assert_total > 0 else 0.0
        ),
        "mean_pass_at_k": (
            sum(float(s["pass_at_k"]) for s in skill_scenarios)
            / len(skill_scenarios)
        ),
        "mean_pass_pow_k": (
            sum(float(s["pass_pow_k"]) for s in skill_scenarios)
            / len(skill_scenarios)
        ),
    })

  return {
      "trials_total": trials_total,
      "trials_passed": trials_passed,
      "trial_pass_rate": trial_pass_rate,
      "assertions_total": assertions_total,
      "assertions_passed": assertions_passed,
      "assertion_pass_rate": assertion_pass_rate,
      "mean_pass_at_k": mean_pass_at_k,
      "mean_pass_pow_k": mean_pass_pow_k,
      "skills": per_skill,
      "scenarios": per_scenario,
      "trials": trials,
  }


def _meets_threshold(
    trials_passed: int,
    trials_total: int,
    fail_under: float,
) -> bool:
  """Compare exact trial pass percentage against fail_under using Decimal."""
  return (
      Decimal(trials_passed * 100)
      >= Decimal(str(fail_under)) * Decimal(trials_total)
  )


def _format_audit_text(report: dict[str, object]) -> str:
  lines = ["Skill scenario audit:"]
  for item in report["skills"]:  # type: ignore[union-attr]
    err_count = len(item["errors"])  # type: ignore[arg-type]
    status = "OK" if err_count == 0 else f"FAIL ({err_count} error(s))"
    lines.append(
        f"  - {item['skill']}: {item['scenarios']} scenarios "
        f"({item['multi_turn_scenarios']} multi-turn), "
        f"{item['assertions']} assertions "
        f"({item['negative_assertions']} negative across "
        f"{item['scenarios_with_negative_checks']} scenarios) [{status}]"
    )
    for err in item["errors"]:  # type: ignore[union-attr]
      lines.append(f"      ERROR: {err}")
  for err in report["errors"]:  # type: ignore[union-attr]
    lines.append(f"  ERROR: {err}")
  totals = report["totals"]
  regex_suffix = ""
  if "max_regex_ms" in totals:  # type: ignore[operator]
    regex_suffix = (
        f", worst regex {float(totals['worst_regex_ms']):.3f}ms"  # type: ignore[index]
        f" / {float(totals['max_regex_ms']):.1f}ms budget"  # type: ignore[index]
    )
  lines.append(
      f"Totals: {totals['skills']} skills, {totals['scenarios']} scenarios "  # type: ignore[index]
      f"({totals['multi_turn_scenarios']} multi-turn), "  # type: ignore[index]
      f"{totals['assertions']} assertions "  # type: ignore[index]
      f"({totals['negative_assertions']} negative across "  # type: ignore[index]
      f"{totals['scenarios_with_negative_checks']} scenarios){regex_suffix}, "  # type: ignore[index]
      f"{totals['errors']} error(s)"  # type: ignore[index]
  )
  return "\n".join(lines)


def _format_grade_text(
    report: dict[str, object],
    fail_under: float,
    per_skill_fail_under: float | None = None,
) -> str:
  trial_pct = float(report["trial_pass_rate"]) * 100.0
  assert_pct = float(report["assertion_pass_rate"]) * 100.0
  threshold_desc = f"threshold {fail_under:.2f}%"
  if per_skill_fail_under is not None:
    threshold_desc += f"; per-skill {per_skill_fail_under:.2f}%"
  lines = [
      "Scenario grading summary:",
      (
          f"  Trials:     {report['trials_passed']}/{report['trials_total']} "
          f"({trial_pct:.2f}% pass rate; {threshold_desc})"
      ),
      (
          f"  Assertions: {report['assertions_passed']}/{report['assertions_total']} "
          f"({assert_pct:.2f}% partial credit)"
      ),
      (
          f"  mean pass@k: {float(report['mean_pass_at_k']):.3f} | "
          f"mean pass^k: {float(report['mean_pass_pow_k']):.3f}"
      ),
  ]
  skills = report.get("skills", [])
  if skills:
    lines.append("  Per-skill breakdown:")
    for item in skills:  # type: ignore[union-attr]
      s_trial_pct = float(item["trial_pass_rate"]) * 100.0
      s_assert_pct = float(item["assertion_pass_rate"]) * 100.0
      lines.append(
          f"    - {item['skill']}: "
          f"{item['trials_passed']}/{item['trials_total']} trials "
          f"({s_trial_pct:.2f}%), "
          f"{s_assert_pct:.2f}% assertions, "
          f"pass@k={float(item['mean_pass_at_k']):.3f}, "
          f"pass^k={float(item['mean_pass_pow_k']):.3f}"
      )
  for trial in report["trials"]:  # type: ignore[union-attr]
    if not trial["passed"]:
      lines.append(
          f"  FAIL {trial['skill']}/{trial['scenario_id']} "
          f"(trial {trial['trial']}):"
      )
      for failure in trial["failures"]:
        lines.append(
            f"    - turn {failure['turn']} [{failure['type']}] "
            f"{failure['message']}"
        )
  return "\n".join(lines)


class _DescribeRequested(Exception):
  """Raised by --describe to emit the machine-readable CLI contract."""


class _DescribeAction(argparse.Action):
  def __init__(self, option_strings, dest, help=None):
    super().__init__(option_strings=option_strings, dest=dest, nargs=0, help=help)

  def __call__(self, parser, namespace, values, option_string=None):
    raise _DescribeRequested()


class _AgentArgumentError(Exception):
  """Raised by _AgentArgumentParser to emit structured errors cleanly."""

  def __init__(self, message: str) -> None:
    super().__init__(message)
    self.message = message


def _argv_wants_json(argv: Sequence[str]) -> bool:
  for token in argv:
    if token == "--":
      return False
    if token == "--json":
      return True
  return False


class _AgentArgumentParser(argparse.ArgumentParser):
  def error(self, message: str):
    raise _AgentArgumentError(message)


CLI_DESCRIPTOR: dict[str, object] = {
    "tool": "eval_scenarios.py",
    "schema_version": "1.0",
    "description": __doc__.strip().splitlines()[0] if __doc__ else "",
    "usage": "python3 scripts/eval_scenarios.py [--repo-root PATH] {audit,export,grade} [--repo-root PATH] [flags]",
    "subcommands": {
        "audit": "Validate scenario YAML schemas, regex safety, rule paths, and negative-assertion floor.",
        "export": "Export validated scenarios as UTF-8 JSONL.",
        "grade": "Deterministically score recorded JSONL responses (pass@k, pass^k, partial credit).",
    },
    "flags": [
        {"name": "--describe", "required": False, "commands": ["root", "audit", "export", "grade"], "type": "flag", "description": "Print this JSON contract and exit 0."},
        {"name": "--repo-root", "required": False, "commands": ["root", "audit", "export", "grade"], "type": "path", "description": "Repository root containing skills/ and openai/skills/."},
        {"name": "--skill", "required": False, "commands": ["audit", "export", "grade"], "type": "str", "description": "Filter to one skill name."},
        {"name": "--min-negative-per-skill", "required": False, "commands": ["audit"], "type": "int", "description": "Minimum negative assertions per skill (audit)."},
        {"name": "--max-regex-ms", "required": False, "commands": ["audit"], "type": "float", "description": "Max probe latency (ms) and ReDoS static check (audit)."},
        {"name": "--responses", "required": False, "required_for": ["grade"], "commands": ["grade"], "type": "path", "description": "Input JSONL responses file (required for grade)."},
        {"name": "--fail-under", "required": False, "commands": ["grade"], "type": "float", "description": "Minimum overall trial pass percentage 0-100 (grade)."},
        {"name": "--per-skill-fail-under", "required": False, "commands": ["grade"], "type": "float", "description": "Minimum per-skill trial pass percentage 0-100 (grade)."},
        {"name": "--output", "required": False, "commands": ["export"], "type": "path", "description": "Output JSONL path (export, refuses symlinks)."},
        {"name": "--json", "required": False, "commands": ["audit", "grade"], "type": "flag", "description": "Emit JSON output or error envelope (audit, grade)."},
    ],
    "exit_codes": {"0": "Audit passed, export succeeded, grade met thresholds, or --describe emitted.", "1": "Validation failure, threshold miss, or invalid argument value.", "2": "Invalid argparse CLI syntax."},
    "json_output_schema": {
        "audit": {"ok": "bool", "skills": "list[dict]", "totals": "dict", "errors": "list[str]"},
        "grade": {
            "ok": "bool",
            "trials_total": "int",
            "trials_passed": "int",
            "trial_pass_rate": "float",
            "assertions_total": "int",
            "assertions_passed": "int",
            "assertion_pass_rate": "float",
            "mean_pass_at_k": "float",
            "mean_pass_pow_k": "float",
            "skills": "list[dict]",
            "scenarios": "list[dict]",
            "trials": "list[dict]",
        },
        "error": {"ok": False, "error": {"code": "invalid_input | invalid_arguments", "message": "str", "hint": "str"}},
    },
}


def _hint_for_value_error(message: str) -> str:
  low = message.lower()
  if "--max-regex-ms" in low:
    return "Pass a finite positive number (for example --max-regex-ms 50)."
  if "--fail-under" in low or "--per-skill-fail-under" in low:
    return "Pass a finite percentage between 0 and 100."
  if "--min-negative-per-skill" in low:
    return "Pass a non-negative integer (for example --min-negative-per-skill 2)."
  if "no jsonl records" in low:
    return "Provide at least one JSON object line in --responses matching the export schema."
  if "unknown scenario" in low:
    return "Run `eval_scenarios.py export` and match both `skill` and `scenario_id`."
  if "turn response" in low:
    return "Provide a `responses` list with length matching the scenario turn count."
  if "duplicate trial" in low:
    return "Give each repeated trial for the same (skill, scenario_id) a unique positive integer `trial`."
  if "symlink" in low:
    return "Replace the symlink with a regular file inside a trusted path."
  if "byte limit" in low:
    return "Split or trim the input file below the 10 MiB limit."
  if "non-standard json constant" in low:
    return "Replace NaN, Infinity, or -Infinity with standard JSON values."
  return "Run `python3 scripts/eval_scenarios.py --describe` to inspect valid flags and schemas."


def build_parser() -> _AgentArgumentParser:
  parser = _AgentArgumentParser(description=__doc__)
  parser.add_argument(
      "--describe",
      action=_DescribeAction,
      help="Print machine-readable CLI schema as JSON and exit 0.",
  )
  parser.add_argument(
      "--repo-root",
      type=Path,
      default=DEFAULT_REPO_ROOT,
      help="Repository root containing skills/ and openai/skills/.",
  )
  subparsers = parser.add_subparsers(
      dest="command", required=True, parser_class=_AgentArgumentParser
  )

  audit_parser = subparsers.add_parser(
      "audit", help="Validate scenario schemas, regexes, paths, and coverage."
  )
  audit_parser.add_argument(
      "--describe",
      action=_DescribeAction,
      help="Print machine-readable CLI schema as JSON and exit 0.",
  )
  audit_parser.add_argument(
      "--repo-root",
      type=Path,
      default=argparse.SUPPRESS,
      help="Repository root containing skills/ and openai/skills/.",
  )
  audit_parser.add_argument("--skill", help="Filter to a single skill name.")
  audit_parser.add_argument(
      "--min-negative-per-skill",
      type=int,
      default=0,
      help="Minimum negative assertions required per skill (default 0).",
  )
  audit_parser.add_argument(
      "--max-regex-ms",
      type=float,
      default=None,
      help=(
          "Optional max allowed latency (ms) per regex across deterministic "
          "non-matching probes; also rejects unanchored lookahead scans."
      ),
  )
  audit_parser.add_argument(
      "--json", action="store_true", help="Emit JSON output."
  )

  export_parser = subparsers.add_parser(
      "export", help="Export validated scenarios as JSONL."
  )
  export_parser.add_argument(
      "--describe",
      action=_DescribeAction,
      help="Print machine-readable CLI schema as JSON and exit 0.",
  )
  export_parser.add_argument(
      "--repo-root",
      type=Path,
      default=argparse.SUPPRESS,
      help="Repository root containing skills/ and openai/skills/.",
  )
  export_parser.add_argument("--skill", help="Filter to a single skill name.")
  export_parser.add_argument(
      "--output", type=Path, help="Optional output JSONL path (defaults to stdout)."
  )

  grade_parser = subparsers.add_parser(
      "grade", help="Grade recorded JSONL responses deterministically."
  )
  grade_parser.add_argument(
      "--describe",
      action=_DescribeAction,
      help="Print machine-readable CLI schema as JSON and exit 0.",
  )
  grade_parser.add_argument(
      "--repo-root",
      type=Path,
      default=argparse.SUPPRESS,
      help="Repository root containing skills/ and openai/skills/.",
  )
  grade_parser.add_argument(
      "--responses", type=Path, required=True, help="Input JSONL responses file."
  )
  grade_parser.add_argument("--skill", help="Filter to a single skill name.")
  grade_parser.add_argument(
      "--json", action="store_true", help="Emit JSON output."
  )
  grade_parser.add_argument(
      "--fail-under",
      type=float,
      default=100.0,
      help="Minimum required trial pass percentage (0-100, default 100.0).",
  )
  grade_parser.add_argument(
      "--per-skill-fail-under",
      type=float,
      default=None,
      help=(
          "Optional minimum required trial pass percentage for each skill "
          "present in --responses (0-100)."
      ),
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
  raw_argv = list(sys.argv[1:] if argv is None else argv)
  parser = build_parser()
  try:
    args = parser.parse_args(raw_argv)
  except _DescribeRequested:
    print(json.dumps(CLI_DESCRIPTOR, indent=2, ensure_ascii=False, allow_nan=False))
    return 0
  except _AgentArgumentError as exc:
    if _argv_wants_json(raw_argv):
      print(json.dumps({
          "ok": False,
          "error": {
              "code": "invalid_arguments",
              "message": exc.message,
              "hint": "Run with --describe to inspect valid flags and usage.",
          },
      }, indent=2, ensure_ascii=False, allow_nan=False))
    print(f"Error: {exc.message}", file=sys.stderr)
    return 2
  repo_root = args.repo_root

  try:
    if args.command == "audit":
      report = audit_scenarios(
          repo_root,
          skill=args.skill,
          min_negative_per_skill=args.min_negative_per_skill,
          max_regex_ms=args.max_regex_ms,
      )
      if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
      else:
        print(_format_audit_text(report))
      return 0 if report["ok"] else 1

    if args.command == "export":
      records = export_scenarios(repo_root, skill=args.skill)
      payload = (
          "\n".join(
              json.dumps(rec, ensure_ascii=False, allow_nan=False)
              for rec in records
          )
          + "\n"
          if records
          else ""
      )
      if args.output is not None:
        _write_utf8_no_symlink(args.output, payload)
      else:
        sys.stdout.write(payload)
      return 0

    if args.command == "grade":
      if not math.isfinite(args.fail_under) or not (0.0 <= args.fail_under <= 100.0):
        raise ValueError("--fail-under must be between 0 and 100")
      if args.fail_under == 0.0:
        args.fail_under = 0.0
      if args.per_skill_fail_under is not None:
        if not math.isfinite(args.per_skill_fail_under) or not (
            0.0 <= args.per_skill_fail_under <= 100.0
        ):
          raise ValueError("--per-skill-fail-under must be between 0 and 100")
        if args.per_skill_fail_under == 0.0:
          args.per_skill_fail_under = 0.0
      report = grade_responses(repo_root, args.responses, skill=args.skill)
      overall_ok = _meets_threshold(
          int(report["trials_passed"]),
          int(report["trials_total"]),
          args.fail_under,
      )
      per_skill_ok = True
      if args.per_skill_fail_under is not None:
        per_skill_ok = all(
            _meets_threshold(
                int(item["trials_passed"]),
                int(item["trials_total"]),
                args.per_skill_fail_under,
            )
            for item in report["skills"]  # type: ignore[union-attr]
        )
      report["ok"] = overall_ok and per_skill_ok
      if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
      else:
        print(
            _format_grade_text(
                report,
                args.fail_under,
                per_skill_fail_under=args.per_skill_fail_under,
            )
        )
      return 0 if report["ok"] else 1
  except (ValueError, OSError) as exc:
    if getattr(args, "json", False):
      print(json.dumps({
          "ok": False,
          "error": {
              "code": "invalid_input" if isinstance(exc, ValueError) else "io_error",
              "message": str(exc),
              "hint": _hint_for_value_error(str(exc)),
          },
      }, indent=2, ensure_ascii=False, allow_nan=False))
    print(f"Error: {exc}", file=sys.stderr)
    return 1

  parser.error(f"Unknown command: {args.command}")
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
