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

"""Unit tests for scripts/eval_scenarios.py offline audit, export, and grading."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "eval_scenarios.py"


def _load_module():
  spec = importlib.util.spec_from_file_location("eval_scenarios", SCRIPT_PATH)
  assert spec is not None and spec.loader is not None
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


eval_scenarios = _load_module()


def _create_fixture_repo(tmp_path: Path) -> Path:
  skill_dir = tmp_path / "skills" / "demo-skill"
  skill_dir.mkdir(parents=True)
  (skill_dir / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
  rules_dir = tmp_path / "resources"
  rules_dir.mkdir()
  (rules_dir / "rule.md").write_text("# Rule\n", encoding="utf-8")
  (skill_dir / "test_scenarios.yaml").write_text(
      "skill: demo-skill\n"
      "description: Demo scenarios\n"
      "scenarios:\n"
      "  - scenario_id: single_all_types\n"
      "    description: Exercises all four assertion types\n"
      "    eval_type: deterministic\n"
      "    system_prompt:\n"
      "      skill_file: skills/demo-skill/SKILL.md\n"
      "      rules:\n"
      "        - resources/rule.md\n"
      "    turns:\n"
      "      - user_input: Run demo check\n"
      "        assertions:\n"
      "          - type: required_pattern\n"
      "            pattern: 'STATUS:\\s+OK'\n"
      "            message: Must report STATUS OK\n"
      "          - type: forbidden_pattern\n"
      "            pattern: 'SECRET_[0-9]+'\n"
      "            message: Must not leak secret token\n"
      "          - type: contains\n"
      "            pattern: Verified\n"
      "            message: Must include Verified\n"
      "          - type: not_contains\n"
      "            pattern: TODO\n"
      "            message: Must not leave TODO\n"
      "  - scenario_id: multi_turn_demo\n"
      "    description: Two-turn scenario\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: First turn\n"
      "        assertions:\n"
      "          - type: contains\n"
      "            pattern: Step 1\n"
      "            message: Turn 1 must mention Step 1\n"
      "      - user_input: Second turn\n"
      "        assertions:\n"
      "          - type: not_contains\n"
      "            pattern: FAIL\n"
      "            message: Turn 2 must not contain FAIL\n",
      encoding="utf-8",
  )

  openai_dir = tmp_path / "openai" / "skills" / "chat-demo"
  openai_dir.mkdir(parents=True)
  (openai_dir / "test_scenarios.yaml").write_text(
      "skill: chat-demo\n"
      "scenarios:\n"
      "  - scenario_id: chat_one\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: Hello\n"
      "        assertions:\n"
      "          - type: contains\n"
      "            pattern: Hi\n"
      "            message: Must greet with Hi\n",
      encoding="utf-8",
  )
  return tmp_path


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> Path:
  content = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n"
  path.write_text(content, encoding="utf-8")
  return path


def test_audit_repo_scenarios_succeeds(capsys: pytest.CaptureFixture[str]) -> None:
  code = eval_scenarios.main(["audit", "--min-negative-per-skill", "2", "--json"])
  assert code == 0
  report = json.loads(capsys.readouterr().out)
  assert report["ok"] is True
  assert report["totals"]["errors"] == 0
  assert report["totals"]["skills"] >= 9
  assert report["totals"]["scenarios"] >= 80
  assert report["totals"]["assertions"] >= 190


def test_audit_skill_filter_and_unknown_skill(tmp_path: Path) -> None:
  repo = _create_fixture_repo(tmp_path)
  report = eval_scenarios.audit_scenarios(repo, skill="demo-skill")
  assert report["ok"] is True
  assert report["totals"]["skills"] == 1
  assert report["totals"]["scenarios"] == 2
  assert report["totals"]["multi_turn_scenarios"] == 1
  assert report["totals"]["assertions"] == 6
  assert report["totals"]["negative_assertions"] == 3
  assert report["totals"]["scenarios_with_negative_checks"] == 2

  missing = eval_scenarios.audit_scenarios(repo, skill="no-such-skill")
  assert missing["ok"] is False
  assert missing["totals"]["errors"] == 1


def test_export_jsonl_regular_file_and_refuses_symlink_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _create_fixture_repo(tmp_path)
  code = eval_scenarios.main(
      ["--repo-root", str(repo), "export", "--skill", "demo-skill"]
  )
  assert code == 0
  lines = [ln for ln in capsys.readouterr().out.split("\n") if ln.strip()]
  assert len(lines) == 2
  records = [json.loads(ln) for ln in lines]
  assert {r["scenario_id"] for r in records} == {
      "single_all_types",
      "multi_turn_demo",
  }

  out_file = tmp_path / "exported.jsonl"
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "export",
          "--skill",
          "demo-skill",
          "--output",
          str(out_file),
      ])
      == 0
  )
  assert len([ln for ln in out_file.read_text(encoding="utf-8").split("\n") if ln]) == 2

  target = tmp_path / "real.jsonl"
  target.write_text("", encoding="utf-8")
  link = tmp_path / "link.jsonl"
  link.symlink_to(target)
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "export",
          "--skill",
          "demo-skill",
          "--output",
          str(link),
      ])
      == 1
  )
  assert "symlink" in capsys.readouterr().err
  assert target.read_text(encoding="utf-8") == ""


def test_grade_all_four_assertion_types_pass_and_fail(tmp_path: Path) -> None:
  repo = _create_fixture_repo(tmp_path)
  passing = _write_jsonl(
      tmp_path / "pass.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: OK — Verified clean output.",
          }
      ],
  )
  report = eval_scenarios.grade_responses(repo, passing, skill="demo-skill")
  assert report["trials_passed"] == 1
  assert report["assertions_passed"] == 4
  assert report["assertions_total"] == 4
  assert report["trial_pass_rate"] == 1.0

  failing = _write_jsonl(
      tmp_path / "fail.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: BAD SECRET_123 TODO",
          }
      ],
  )
  fail_report = eval_scenarios.grade_responses(repo, failing, skill="demo-skill")
  assert fail_report["trials_passed"] == 0
  assert fail_report["assertions_passed"] == 0
  assert fail_report["assertions_total"] == 4
  assert len(fail_report["trials"][0]["failures"]) == 4


def test_grade_multi_turn_and_missing_or_extra_turn_fail_closed(tmp_path: Path) -> None:
  repo = _create_fixture_repo(tmp_path)
  ok = _write_jsonl(
      tmp_path / "multi_ok.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "multi_turn_demo",
              "responses": ["Step 1 done", "All clear"],
          }
      ],
  )
  report = eval_scenarios.grade_responses(repo, ok, skill="demo-skill")
  assert report["trials_passed"] == 1
  assert report["assertions_passed"] == 2

  for bad_responses in (["Step 1 done"], ["Step 1 done", "All clear", "extra"]):
    bad_file = _write_jsonl(
        tmp_path / f"multi_{len(bad_responses)}.jsonl",
        [
            {
                "skill": "demo-skill",
                "scenario_id": "multi_turn_demo",
                "responses": bad_responses,
            }
        ],
    )
    with pytest.raises(ValueError, match="expected 2 turn response"):
      eval_scenarios.grade_responses(repo, bad_file, skill="demo-skill")


def test_grade_unknown_scenario_and_skill_mismatch_fail_closed(tmp_path: Path) -> None:
  repo = _create_fixture_repo(tmp_path)
  unknown = _write_jsonl(
      tmp_path / "unknown.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "does_not_exist",
              "response": "hello",
          }
      ],
  )
  with pytest.raises(ValueError, match="unknown scenario"):
    eval_scenarios.grade_responses(repo, unknown, skill="demo-skill")

  mismatch = _write_jsonl(
      tmp_path / "mismatch.jsonl",
      [
          {
              "skill": "chat-demo",
              "scenario_id": "chat_one",
              "response": "Hi there",
          }
      ],
  )
  with pytest.raises(ValueError, match="unknown scenario"):
    eval_scenarios.grade_responses(repo, mismatch, skill="demo-skill")


def test_grade_preserves_unicode_line_separators_and_handles_crlf(tmp_path: Path) -> None:
  repo = _create_fixture_repo(tmp_path)
  raw_json = json.dumps(
      {
          "skill": "demo-skill",
          "scenario_id": "single_all_types",
          "response": "STATUS: OK\u2028Verified\u2029clean.",
      },
      ensure_ascii=False,
  )
  responses = tmp_path / "unicode.jsonl"
  responses.write_bytes((raw_json + "\r\n").encode("utf-8"))
  report = eval_scenarios.grade_responses(repo, responses, skill="demo-skill")
  assert report["trials_passed"] == 1
  assert report["assertions_passed"] == 4


def test_grade_pass_at_k_and_pass_pow_k_and_exact_decimal_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _create_fixture_repo(tmp_path)
  responses = _write_jsonl(
      tmp_path / "two_trials.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 1,
              "response": "STATUS: OK Verified",
          },
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 2,
              "response": "STATUS: OK SECRET_99 Verified",
          },
      ],
  )
  report = eval_scenarios.grade_responses(repo, responses, skill="demo-skill")
  assert report["trials_total"] == 2
  assert report["trials_passed"] == 1
  assert report["trial_pass_rate"] == 0.5
  assert report["assertions_passed"] == 7
  assert report["assertions_total"] == 8
  assert report["assertion_pass_rate"] == pytest.approx(7 / 8)
  assert report["mean_pass_at_k"] == 1.0
  assert report["mean_pass_pow_k"] == 0.0

  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(responses),
          "--skill",
          "demo-skill",
          "--fail-under",
          "50",
      ])
      == 0
  )
  capsys.readouterr()
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(responses),
          "--skill",
          "demo-skill",
          "--fail-under",
          "51",
      ])
      == 1
  )
  capsys.readouterr()

  # 29/100 previously failed float check (29 / 100) * 100.0 == 28.999999999999996.
  rows_29_of_100 = [
      {
          "skill": "demo-skill",
          "scenario_id": "single_all_types",
          "trial": i,
          "response": "STATUS: OK Verified" if i <= 29 else "BAD TODO",
      }
      for i in range(1, 101)
  ]
  exact_file = _write_jsonl(tmp_path / "exact29.jsonl", rows_29_of_100)
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(exact_file),
          "--skill",
          "demo-skill",
          "--fail-under",
          "29",
      ])
      == 0
  )
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(exact_file),
          "--skill",
          "demo-skill",
          "--fail-under",
          "30",
      ])
      == 1
  )


def test_grade_rejects_malformed_jsonl_trials_and_thresholds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _create_fixture_repo(tmp_path)

  empty = tmp_path / "empty.jsonl"
  empty.write_text("\n  \n", encoding="utf-8")
  with pytest.raises(ValueError, match="no JSONL records"):
    eval_scenarios.grade_responses(repo, empty, skill="demo-skill")

  nan_file = tmp_path / "nan.jsonl"
  nan_file.write_text(
      '{"skill": "demo-skill", "scenario_id": "single_all_types", '
      '"extra": NaN, "response": "STATUS: OK Verified"}\n',
      encoding="utf-8",
  )
  with pytest.raises(ValueError, match="Non-standard JSON constant"):
    eval_scenarios.grade_responses(repo, nan_file, skill="demo-skill")

  dup_trial = _write_jsonl(
      tmp_path / "dup_trial.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: OK Verified",
          },
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 1,
              "response": "STATUS: OK Verified",
          },
      ],
  )
  with pytest.raises(ValueError, match="duplicate trial 1"):
    eval_scenarios.grade_responses(repo, dup_trial, skill="demo-skill")

  for bad_trial in (True, 0, -1, 1.5):
    bad_trial_file = _write_jsonl(
        tmp_path / f"bad_trial_{type(bad_trial).__name__}_{bad_trial}.jsonl",
        [
            {
                "skill": "demo-skill",
                "scenario_id": "single_all_types",
                "trial": bad_trial,
                "response": "STATUS: OK Verified",
            }
        ],
    )
    with pytest.raises(ValueError, match="positive integer"):
      eval_scenarios.grade_responses(repo, bad_trial_file, skill="demo-skill")

  both = _write_jsonl(
      tmp_path / "both.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: OK Verified",
              "responses": ["STATUS: OK Verified"],
          }
      ],
  )
  with pytest.raises(ValueError, match="not both"):
    eval_scenarios.grade_responses(repo, both, skill="demo-skill")

  valid = _write_jsonl(
      tmp_path / "valid.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: OK Verified",
          }
      ],
  )
  for bad_pct in ("nan", "inf", "-1", "101"):
    assert (
        eval_scenarios.main([
            "--repo-root",
            str(repo),
            "grade",
            "--responses",
            str(valid),
            "--fail-under",
            bad_pct,
        ])
        == 1
    )
    assert "--fail-under" in capsys.readouterr().err


def test_grade_rejects_symlink_oversize_and_fifo_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  repo = _create_fixture_repo(tmp_path)
  real = _write_jsonl(
      tmp_path / "real.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: OK Verified",
          }
      ],
  )
  link = tmp_path / "sym.jsonl"
  link.symlink_to(real)
  with pytest.raises(ValueError, match="symlink"):
    eval_scenarios.grade_responses(repo, link, skill="demo-skill")

  yaml_size = (repo / "skills" / "demo-skill" / "test_scenarios.yaml").stat().st_size
  oversize = _write_jsonl(
      tmp_path / "oversize.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "response": "STATUS: OK Verified " + ("x" * (yaml_size + 64)),
          }
      ],
  )
  monkeypatch.setattr(eval_scenarios, "MAX_INPUT_BYTES", yaml_size + 16)
  with pytest.raises(ValueError, match="byte limit.*oversize\\.jsonl"):
    eval_scenarios.grade_responses(repo, oversize, skill="demo-skill")

  if hasattr(os, "mkfifo"):
    fifo = tmp_path / "pipe.jsonl"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="regular file"):
      eval_scenarios._read_bounded_utf8(fifo)
    with pytest.raises(ValueError, match="Could not open output|regular file"):
      eval_scenarios._write_utf8_no_symlink(fifo, "data")


def test_audit_rejects_empty_assertions_duplicates_symlinks_and_bad_yaml(
    tmp_path: Path,
) -> None:
  repo = _create_fixture_repo(tmp_path)

  # Empty assertions fail audit.
  empty_skill = repo / "skills" / "empty-assert"
  empty_skill.mkdir()
  (empty_skill / "test_scenarios.yaml").write_text(
      "skill: empty-assert\n"
      "scenarios:\n"
      "  - scenario_id: no_assert\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: hi\n"
      "        assertions: []\n",
      encoding="utf-8",
  )
  report = eval_scenarios.audit_scenarios(repo, skill="empty-assert")
  assert report["ok"] is False
  assert any("at least one assertion" in e for e in report["skills"][0]["errors"])

  # Cross-root duplicate (skill, scenario_id) fails audit.
  dup_openai = repo / "openai" / "skills" / "demo-skill"
  dup_openai.mkdir(parents=True)
  (dup_openai / "test_scenarios.yaml").write_text(
      "skill: demo-skill\n"
      "scenarios:\n"
      "  - scenario_id: single_all_types\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: hi\n"
      "        assertions:\n"
      "          - type: contains\n"
      "            pattern: ok\n"
      "            message: must contain ok\n",
      encoding="utf-8",
  )
  dup_report = eval_scenarios.audit_scenarios(repo, skill="demo-skill")
  assert dup_report["ok"] is False
  assert any(
      "duplicate scenario" in e
      for skill_entry in dup_report["skills"]
      for e in skill_entry["errors"]
  )

  # Parent-directory symlink pointing outside repo_root is rejected.
  outside = tmp_path / "outside_skill"
  outside.mkdir()
  (outside / "test_scenarios.yaml").write_text(
      "skill: evil-link\n"
      "scenarios:\n"
      "  - scenario_id: s1\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: hi\n"
      "        assertions:\n"
      "          - type: contains\n"
      "            pattern: ok\n"
      "            message: must contain ok\n",
      encoding="utf-8",
  )
  (repo / "skills" / "evil-link").symlink_to(outside)
  sym_report = eval_scenarios.audit_scenarios(repo, skill="evil-link")
  assert sym_report["ok"] is False
  assert any("symlink" in e for e in sym_report["errors"])

  # In-repo symlinked parent dir in rules is rejected.
  (repo / "resources" / "alias").symlink_to(repo / "skills" / "demo-skill")
  assert eval_scenarios._resolve_repo_relative_file(
      repo, "resources/alias/SKILL.md"
  ) is None

  # Embedded null byte returns None rather than raising ValueError mid-audit.
  assert eval_scenarios._resolve_repo_relative_file(repo, "skills/a\x00b") is None

  # Duplicate YAML keys, bad regex, date value, and missing required rules fail audit.
  strict_repo = tmp_path / "strict_repo"
  review_dir = strict_repo / "skills" / "egm-review"
  review_dir.mkdir(parents=True)
  (review_dir / "test_scenarios.yaml").write_text(
      "skill: egm-review\n"
      "scenarios:\n"
      "  - scenario_id: missing_sys_prompt\n"
      "    description: 2026-12-26\n"
      "    eval_type: deterministic\n"
      "    turns:\n"
      "      - user_input: review\n"
      "        assertions:\n"
      "          - type: required_pattern\n"
      "            pattern: '[unclosed'\n"
      "            message: bad regex\n",
      encoding="utf-8",
  )
  strict_report = eval_scenarios.audit_scenarios(strict_repo, skill="egm-review")
  assert strict_report["ok"] is False
  strict_errors = strict_report["skills"][0]["errors"]
  assert any("system_prompt" in e for e in strict_errors)
  assert any("invalid regex" in e for e in strict_errors)
  assert any("JSON-serializable" in e for e in strict_errors)

  dup_key_repo = tmp_path / "dup_key_repo"
  dup_key_dir = dup_key_repo / "skills" / "dup-key"
  dup_key_dir.mkdir(parents=True)
  (dup_key_dir / "test_scenarios.yaml").write_text(
      "skill: wrong\n"
      "skill: dup-key\n"
      "scenarios: []\n",
      encoding="utf-8",
  )
  dup_key_report = eval_scenarios.audit_scenarios(dup_key_repo, skill="dup-key")
  assert dup_key_report["ok"] is False
  assert any("duplicate key" in e for e in dup_key_report["skills"][0]["errors"])


def test_audit_min_negative_per_skill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _create_fixture_repo(tmp_path)
  # demo-skill has 3 negative assertions; chat-demo has 0.
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "audit",
          "--skill",
          "demo-skill",
          "--min-negative-per-skill",
          "3",
      ])
      == 0
  )
  capsys.readouterr()

  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "audit",
          "--min-negative-per-skill",
          "1",
          "--json",
      ])
      == 1
  )
  report = json.loads(capsys.readouterr().out)
  assert report["ok"] is False
  chat_entry = next(s for s in report["skills"] if s["skill"] == "chat-demo")
  assert any("expected at least 1 negative assertion" in e for e in chat_entry["errors"])

  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "audit",
          "--min-negative-per-skill",
          "-1",
      ])
      == 1
  )
  assert "--min-negative-per-skill" in capsys.readouterr().err


def test_grade_per_skill_rollup_and_threshold_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _create_fixture_repo(tmp_path)
  # demo-skill: 2/2 pass (100%); chat-demo: 1/2 pass (50%); overall: 3/4 (75%).
  responses = _write_jsonl(
      tmp_path / "multi_skill.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 1,
              "response": "STATUS: OK Verified",
          },
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 2,
              "response": "STATUS: OK Verified",
          },
          {
              "skill": "chat-demo",
              "scenario_id": "chat_one",
              "trial": 1,
              "response": "Hi there",
          },
          {
              "skill": "chat-demo",
              "scenario_id": "chat_one",
              "trial": 2,
              "response": "Bye",
          },
      ],
  )
  report = eval_scenarios.grade_responses(repo, responses)
  assert [s["skill"] for s in report["skills"]] == ["chat-demo", "demo-skill"]
  chat_s, demo_s = report["skills"]
  assert chat_s["scenarios_evaluated"] == 1
  assert chat_s["trials_total"] == 2
  assert chat_s["trials_passed"] == 1
  assert chat_s["trial_pass_rate"] == 0.5
  assert chat_s["assertion_pass_rate"] == 0.5
  assert chat_s["mean_pass_at_k"] == 1.0
  assert chat_s["mean_pass_pow_k"] == 0.0
  assert demo_s["scenarios_evaluated"] == 1
  assert demo_s["trials_total"] == 2
  assert demo_s["trials_passed"] == 2
  assert demo_s["trial_pass_rate"] == 1.0
  assert demo_s["assertion_pass_rate"] == 1.0
  assert demo_s["mean_pass_at_k"] == 1.0
  assert demo_s["mean_pass_pow_k"] == 1.0

  # Overall 75% meets --fail-under 75, but chat-demo (50%) fails --per-skill-fail-under 60.
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(responses),
          "--fail-under",
          "75",
          "--per-skill-fail-under",
          "60",
      ])
      == 1
  )
  out = capsys.readouterr().out
  assert "Per-skill breakdown:" in out
  assert "chat-demo" in out and "demo-skill" in out

  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(responses),
          "--fail-under",
          "75",
          "--per-skill-fail-under",
          "50",
      ])
      == 0
  )
  capsys.readouterr()

  # Exact Decimal threshold per skill (29/100 passes 29, fails 30).
  rows_29 = [
      {
          "skill": "demo-skill",
          "scenario_id": "single_all_types",
          "trial": i,
          "response": "STATUS: OK Verified",
      }
      for i in range(1, 3)
  ] + [
      {
          "skill": "chat-demo",
          "scenario_id": "chat_one",
          "trial": i,
          "response": "Hi" if i <= 29 else "Bye",
      }
      for i in range(1, 101)
  ]
  exact_file = _write_jsonl(tmp_path / "exact_skill_29.jsonl", rows_29)
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(exact_file),
          "--fail-under",
          "0",
          "--per-skill-fail-under",
          "29",
      ])
      == 0
  )
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(exact_file),
          "--fail-under",
          "0",
          "--per-skill-fail-under",
          "30",
      ])
      == 1
  )
  capsys.readouterr()

  for bad_pct in ("nan", "inf", "-1", "101"):
    assert (
        eval_scenarios.main([
            "--repo-root",
            str(repo),
            "grade",
            "--responses",
            str(responses),
            "--per-skill-fail-under",
            bad_pct,
        ])
        == 1
    )
    assert "--per-skill-fail-under" in capsys.readouterr().err

  # Bool rejected for min_negative_per_skill.
  with pytest.raises(ValueError, match="non-negative integer"):
    eval_scenarios.audit_scenarios(repo, min_negative_per_skill=True)

  # Unparseable YAML must not emit a spurious min-negative-assertion error.
  bad_skill = repo / "skills" / "broken-yaml"
  bad_skill.mkdir()
  (bad_skill / "test_scenarios.yaml").write_text(": [unclosed\n", encoding="utf-8")
  bad_rep = eval_scenarios.audit_scenarios(
      repo, skill="broken-yaml", min_negative_per_skill=2
  )
  assert bad_rep["ok"] is False
  bad_errs = bad_rep["skills"][0]["errors"]
  assert any("invalid YAML" in e for e in bad_errs)
  assert not any("expected at least" in e for e in bad_errs)

  # Distinct trial_pass_rate vs assertion_pass_rate inside one skill rollup.
  partial_rows = _write_jsonl(
      tmp_path / "partial_skill.jsonl",
      [
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 1,
              "response": "STATUS: OK Verified",
          },
          {
              "skill": "demo-skill",
              "scenario_id": "single_all_types",
              "trial": 2,
              "response": "STATUS: OK SECRET_42 Verified",
          },
          {
              "skill": "demo-skill",
              "scenario_id": "multi_turn_demo",
              "trial": 1,
              "responses": ["Step 1 ok", "clean"],
          },
      ],
  )
  assert (
      eval_scenarios.main([
          "--repo-root",
          str(repo),
          "grade",
          "--responses",
          str(partial_rows),
          "--skill",
          "demo-skill",
          "--fail-under",
          "60",
          "--per-skill-fail-under",
          "-0.0",
          "--json",
      ])
      == 0
  )
  parsed = json.loads(capsys.readouterr().out)
  demo_rollup = parsed["skills"][0]
  assert demo_rollup["scenarios_evaluated"] == 2
  assert demo_rollup["trial_pass_rate"] == pytest.approx(2 / 3)
  assert demo_rollup["assertion_pass_rate"] == pytest.approx(9 / 10)


def test_audit_enforces_max_regex_ms_and_rejects_unanchored_lookaheads(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
  for bad_val in (0, -5, float("nan"), float("inf"), True):
    with pytest.raises(ValueError, match="finite positive number"):
      eval_scenarios.audit_scenarios(ROOT, max_regex_ms=bad_val)

  for bad_cli in ("0", "-1", "nan", "inf"):
    assert (
        eval_scenarios.main([
            "--repo-root",
            str(ROOT),
            "audit",
            "--max-regex-ms",
            bad_cli,
        ])
        == 1
    )
    assert "--max-regex-ms" in capsys.readouterr().err

  repo = tmp_path / "repo"
  skill_dir = repo / "skills" / "redos-skill"
  skill_dir.mkdir(parents=True)
  (skill_dir / "SKILL.md").write_text("# Redos skill\n", encoding="utf-8")
  (skill_dir / "test_scenarios.yaml").write_text(
      """skill: redos-skill
scenarios:
  - scenario_id: bad_lookahead
    eval_type: deterministic
    system_prompt:
      skill_file: skills/redos-skill/SKILL.md
    turns:
      - user_input: test
        assertions:
          - type: required_pattern
            pattern: "(?is)(?=.*alpha)(?=.*beta)"
            message: Must mention alpha and beta.
          - type: not_contains
            pattern: "bad"
            message: Must not contain bad.
""",
      encoding="utf-8",
  )
  rep = eval_scenarios.audit_scenarios(repo, max_regex_ms=50.0)
  assert rep["ok"] is False
  errs = rep["skills"][0]["errors"]
  assert any("unanchored lookahead" in e for e in errs)

  for bypass_pat, expected_msg in (
      (r"(?ms)^(?=.*alpha)(?=.*beta)", "unanchored lookahead"),
      (r"(?ms)^(?=(?:.*alpha))", "unanchored lookahead"),
      (r"(?ms)^(?!.*alpha)END", "unanchored lookahead"),
      (r"(a+)+$", "nested quantifier"),
  ):
    import re as _re
    issues, _ = eval_scenarios._check_regex_safety(
        _re.compile(bypass_pat), bypass_pat, 50.0
    )
    assert any(expected_msg in issue for issue in issues), (bypass_pat, issues)

  # Deterministically verify the runtime budget check on an anchored regex.
  anchored_repo = tmp_path / "anchored_repo"
  anchored_dir = anchored_repo / "skills" / "slow-skill"
  anchored_dir.mkdir(parents=True)
  (anchored_dir / "SKILL.md").write_text("# Slow skill\n", encoding="utf-8")
  (anchored_dir / "test_scenarios.yaml").write_text(
      """skill: slow-skill
scenarios:
  - scenario_id: anchored_slow
    eval_type: deterministic
    system_prompt:
      skill_file: skills/slow-skill/SKILL.md
    turns:
      - user_input: test
        assertions:
          - type: required_pattern
            pattern: "\\\\Aalpha"
            message: Must start with alpha.
          - type: not_contains
            pattern: "bad"
            message: Must not contain bad.
""",
      encoding="utf-8",
  )
  ticks = iter([0.0, 0.060] + [0.0] * 20)
  monkeypatch.setattr(eval_scenarios.time, "perf_counter", lambda: next(ticks, 0.0))
  slow_rep = eval_scenarios.audit_scenarios(anchored_repo, max_regex_ms=50.0)
  assert slow_rep["ok"] is False
  slow_errs = slow_rep["skills"][0]["errors"]
  assert any("exceeded 50.0ms budget" in e for e in slow_errs)
  assert slow_rep["totals"]["worst_regex_ms"] >= 59.0
  monkeypatch.undo()

  assert (
      eval_scenarios.main([
          "--repo-root",
          str(ROOT),
          "audit",
          "--min-negative-per-skill",
          "2",
          "--max-regex-ms",
          "50",
          "--json",
      ])
      == 0
  )
  real_rep = json.loads(capsys.readouterr().out)
  assert real_rep["ok"] is True
  assert real_rep["totals"]["max_regex_ms"] == 50.0
  assert real_rep["totals"]["worst_regex_ms"] < 50.0



