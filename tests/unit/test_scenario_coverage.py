# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests verifying behavioral scenario coverage across all skills."""

import pathlib
import re
from typing import List

import yaml

ALLOWED_ASSERTION_TYPES = frozenset({
    "contains",
    "forbidden_pattern",
    "not_contains",
    "required_pattern",
})


def _validate_scenarios_file(
    skill_path: pathlib.Path,
    repo_root: pathlib.Path,
) -> None:
  scenarios_file = skill_path / "test_scenarios.yaml"
  assert scenarios_file.exists(), (
      f"Missing required co-located test_scenarios.yaml in {skill_path}"
  )

  data = yaml.safe_load(scenarios_file.read_text(encoding="utf-8"))
  assert isinstance(data, dict), f"{scenarios_file} must parse as a dictionary"
  assert data.get("skill") == skill_path.name, (
      f"'skill' in {scenarios_file} ({data.get('skill')}) must match "
      f"directory name {skill_path.name}"
  )

  scenarios = data.get("scenarios", [])
  assert scenarios, f"{scenarios_file} must define at least one scenario"
  seen_ids: set[str] = set()
  for sc in scenarios:
    scenario_id = sc.get("scenario_id")
    assert isinstance(scenario_id, str) and scenario_id.strip(), (
        f"Scenario in {scenarios_file} missing non-empty 'scenario_id'"
    )
    assert scenario_id not in seen_ids, (
        f"Duplicate scenario_id '{scenario_id}' in {scenarios_file}"
    )
    seen_ids.add(scenario_id)
    assert "eval_type" in sc, (
        f"Scenario '{scenario_id}' in {scenarios_file} missing 'eval_type'"
    )
    turns = sc.get("turns")
    assert isinstance(turns, list) and turns, (
        f"Scenario '{scenario_id}' in {scenarios_file} missing non-empty 'turns'"
    )
    for turn in turns:
      for assertion in turn.get("assertions", []):
        a_type = assertion.get("type")
        assert a_type in ALLOWED_ASSERTION_TYPES, (
            f"Scenario '{scenario_id}' in {scenarios_file} has unsupported "
            f"assertion type {a_type!r}"
        )
        pattern = assertion.get("pattern")
        assert isinstance(pattern, str) and pattern, (
            f"Scenario '{scenario_id}' in {scenarios_file} missing non-empty "
            "'pattern'"
        )
        message = assertion.get("message")
        assert isinstance(message, str) and message.strip(), (
            f"Scenario '{scenario_id}' in {scenarios_file} missing non-empty "
            "'message'"
        )
        if a_type in {"required_pattern", "forbidden_pattern"}:
          try:
            re.compile(pattern)
          except re.error as exc:
            raise AssertionError(
                f"Invalid regex {pattern!r} in {scenarios_file} "
                f"({scenario_id}): {exc}"
            ) from exc
    system_prompt = sc.get("system_prompt")
    if isinstance(system_prompt, dict):
      skill_file = system_prompt.get("skill_file")
      assert skill_file and (repo_root / skill_file).is_file(), (
          f"Scenario '{scenario_id}' in {scenarios_file} missing valid "
          f"system_prompt.skill_file: {skill_file!r}"
      )
      rules = system_prompt.get("rules", [])
      if skill_path.name in {"egm-bootstrap", "egm-review"}:
        assert "resources/execution_instructions.md" in rules, (
            f"Scenario '{scenario_id}' in {scenarios_file} must include "
            "'resources/execution_instructions.md' in system_prompt.rules"
        )
      for rule_path in rules:
        assert (repo_root / rule_path).is_file(), (
            f"Scenario '{scenario_id}' in {scenarios_file} references "
            f"missing rule file '{rule_path}'"
        )


def test_all_skills_have_co_located_test_scenarios(
    discovered_skills: List[pathlib.Path],
    repo_root: pathlib.Path,
) -> None:
  """Verifies every skill (including openai/skills/) has valid test_scenarios.yaml."""
  openai_skills = sorted(
      p
      for p in (repo_root / "openai" / "skills").iterdir()
      if p.is_dir() and not p.name.startswith((".", "_"))
  )
  for skill_path in [*discovered_skills, *openai_skills]:
    _validate_scenarios_file(skill_path, repo_root)


def test_scenario_validator_rejects_invalid_regex_and_duplicate_ids(
    tmp_path: pathlib.Path,
) -> None:
  """Verifies regex compile and duplicate scenario_id checks actually fail."""
  skill_dir = tmp_path / "demo-skill"
  skill_dir.mkdir()
  (skill_dir / "test_scenarios.yaml").write_text(
      "skill: demo-skill\n"
      "scenarios:\n"
      "  - scenario_id: s1\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: hi\n"
      "        assertions:\n"
      "          - type: required_pattern\n"
      "            pattern: '[unclosed'\n"
      "            message: bad regex\n",
      encoding="utf-8",
  )
  try:
    _validate_scenarios_file(skill_dir, tmp_path)
  except AssertionError as exc:
    assert "Invalid regex" in str(exc)
  else:
    raise AssertionError("Expected invalid regex to fail validation")

  (skill_dir / "test_scenarios.yaml").write_text(
      "skill: demo-skill\n"
      "scenarios:\n"
      "  - scenario_id: dup\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: a\n"
      "  - scenario_id: dup\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: b\n",
      encoding="utf-8",
  )
  try:
    _validate_scenarios_file(skill_dir, tmp_path)
  except AssertionError as exc:
    assert "Duplicate scenario_id" in str(exc)
  else:
    raise AssertionError("Expected duplicate scenario_id to fail validation")
