# SPDX-License-Identifier: Apache-2.0

"""Unit tests for repository, skill routing, and offline CLI Agent Experience (AX)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import sys
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str):
  path = ROOT / "scripts" / f"{name}.py"
  spec = importlib.util.spec_from_file_location(f"egm_ax_{name}", path)
  assert spec is not None and spec.loader is not None
  module = importlib.util.module_from_spec(spec)
  sys.modules[spec.name] = module
  spec.loader.exec_module(module)
  return module


def test_agents_md_contains_ax_sections_and_stays_concise() -> None:
  text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
  lines = text.splitlines()
  assert len(lines) <= 160, f"AGENTS.md grew too long ({len(lines)} lines)"
  for heading in (
      "## Repository Map",
      "## Verification Commands",
      "## Non-Negotiable Invariants",
      "## Contribution Boundaries",
  ):
    assert heading in text, f"Missing heading: {heading}"
  for cmd in (
      "pytest tests/unit",
      "ruff check .",
      "scripts/eval_scenarios.py audit",
      "scripts/validate_segment.py --allow-template",
      "scripts/check_drift.py docs/designs/",
      "scripts/pack_plugin.py --target claude",
  ):
    assert cmd in text, f"Missing verification command: {cmd}"


def test_root_llms_txt_structure_links_and_bundle_exclusion(tmp_path: Path) -> None:
  llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
  lines = llms.splitlines()
  assert lines[0].startswith("# ")
  assert any(line.startswith("> ") for line in lines[:5])
  for _, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", llms):
    if target.startswith(("http://", "https://", "mailto:", "#")):
      continue
    resolved = (ROOT / target).resolve()
    assert resolved.is_relative_to(ROOT) and resolved.exists(), f"Broken llms.txt link: {target}"

  pack_plugin = _load_script("pack_plugin")
  for target in ("claude", "openai"):
    out_dir = tmp_path / target
    _, archive = pack_plugin.build(ROOT, target, out_dir)
    with zipfile.ZipFile(archive) as zf:
      names = set(zf.namelist())
      assert "llms.txt" not in names, f"Root llms.txt leaked into {target} bundle"
      assert "CLAUDE.md" not in names, f"Root CLAUDE.md leaked into {target} bundle"

  claude_md = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
  assert "@AGENTS.md" in claude_md


def test_all_skills_have_positive_and_negative_routing_cues() -> None:
  skill_files = sorted((ROOT / "skills").glob("*/SKILL.md"))
  assert len(skill_files) == 8
  extra_skills = [ROOT / "openai" / "skills" / "egm-in-chat" / "SKILL.md"]
  for skill_file in skill_files + extra_skills:
    raw = skill_file.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    assert len(parts) >= 3
    meta = yaml.safe_load(parts[1])
    assert meta.get("license") == "Apache-2.0", f"{skill_file.parent.name}: missing Apache-2.0 license"
    desc = meta["description"]
    assert isinstance(desc, str)
    assert "use when" in desc.lower(), f"{skill_file.parent.name}: missing 'Use when' cue"
    assert "don't use" in desc.lower(), f"{skill_file.parent.name}: missing \"Don't use\" cue"
    body_bytes = len(parts[2].strip().encode("utf-8"))
    assert body_bytes <= 24_000, f"{skill_file.parent.name}: {body_bytes} > 24000 bytes"


@pytest.mark.parametrize("script_name", [
    "check_drift",
    "eval_scenarios",
    "validate_segment",
    "pack_plugin",
    "prepare_release",
])
def test_all_five_clis_support_describe(
    script_name: str, capsys: pytest.CaptureFixture[str]
) -> None:
  if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
  mod = _load_script(script_name)
  rc = mod.main(["--describe"])
  assert rc == 0
  payload = json.loads(capsys.readouterr().out)
  assert payload["tool"] == f"{script_name}.py"
  assert payload["schema_version"] == "1.0"
  assert isinstance(payload.get("exit_codes"), dict) and payload["exit_codes"]
  assert "2" in payload["exit_codes"]
  assert payload.get("flags") or payload.get("subcommands")


def test_cli_json_error_envelopes_and_actionable_hints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  # check_drift.py: drift findings carry hint; unsafe input emits JSON error envelope.
  check_drift = _load_script("check_drift")
  repo = tmp_path / "repo"
  (repo / "docs").mkdir(parents=True)
  (repo / "docs" / "a.md").write_text("[bad](missing.md)\n", encoding="utf-8")
  rc_drift = check_drift.main(["--repo-root", str(repo), "--json", "docs/a.md"])
  assert rc_drift == 1
  drift_out = json.loads(capsys.readouterr().out)
  assert drift_out["findings"][0]["hint"].strip()

  rc_err = check_drift.main(["--repo-root", str(repo), "--json", "docs/nope.md"])
  captured = capsys.readouterr()
  assert rc_err == 2
  err_json = json.loads(captured.out)
  assert err_json["ok"] is False
  assert err_json["error"]["code"] == "unsafe_input"
  assert err_json["error"]["hint"].strip()
  assert "Error:" in captured.err

  # eval_scenarios.py: ValueError with --json emits structured error envelope.
  eval_scenarios = _load_script("eval_scenarios")
  rc_eval = eval_scenarios.main(["--repo-root", str(ROOT), "audit", "--max-regex-ms", "0", "--json"])
  captured = capsys.readouterr()
  assert rc_eval == 1
  eval_err = json.loads(captured.out)
  assert eval_err["ok"] is False
  assert eval_err["error"]["code"] == "invalid_input"
  assert eval_err["error"]["hint"].strip()
  assert "Error:" in captured.err

  # validate_segment.py: static privacy-safe hints never echo private quotes.
  validate_segment = _load_script("validate_segment")
  secret = "PRIVATE_USER_QUOTE_AX_91827"
  seg = tmp_path / "seg"
  seg.mkdir()
  (seg / "SOUL.md").write_text(f"# SOUL\n\n## Segment label\n{secret}\n", encoding="utf-8")
  (seg / "MEMORY.md").write_text(
      f"# MEMORY\n\n## What hurt\n{secret}: our team decided roadmap\n",
      encoding="utf-8",
  )
  rc_val = validate_segment.main([str(seg), "--no-git-check", "--json"])
  captured = capsys.readouterr()
  assert rc_val == 1
  assert secret not in captured.out
  assert secret not in captured.err
  val_out = json.loads(captured.out)
  assert val_out["ok"] is False
  assert val_out["findings"]
  assert all(isinstance(f.get("hint"), str) and f["hint"].strip() for f in val_out["findings"])

  # pack_plugin.py: --json success and collision error envelope.
  pack_plugin = _load_script("pack_plugin")
  out_dir = tmp_path / "pack"
  rc_pack = pack_plugin.main(["--target", "claude", "--output", str(out_dir), "--json"])
  assert rc_pack == 0
  pack_out = json.loads(capsys.readouterr().out)
  assert pack_out["ok"] is True
  assert pack_out["files"] > 0 and pack_out["bytes"] > 0
  assert len(pack_out["sha256"]) == 64

  rc_dup = pack_plugin.main(["--target", "claude", "--output", str(out_dir), "--json"])
  captured = capsys.readouterr()
  assert rc_dup == 1
  dup_err = json.loads(captured.out)
  assert dup_err["ok"] is False
  assert dup_err["error"]["code"] == "packaging_error"
  assert dup_err["error"]["hint"].strip()
  assert "Error:" in captured.err


def test_iteration10_cli_ax_contracts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

  # All 5 CLIs emit JSON error envelopes on argparse errors when --json is passed.
  cases = [
      ("check_drift", ["--json"]),
      ("eval_scenarios", ["grade", "--json"]),
      ("validate_segment", ["--json"]),
      ("pack_plugin", ["--json"]),
      ("prepare_release", ["--json"]),
  ]
  for name, argv in cases:
    mod = _load_script(name)
    rc = mod.main(argv)
    captured = capsys.readouterr()
    assert rc == 2, f"{name}: expected exit 2, got {rc}"
    err = json.loads(captured.out)
    assert err["ok"] is False
    assert err["error"]["code"] == "invalid_arguments"
    assert err["error"]["hint"].strip()
    assert "Error:" in captured.err

  # eval_scenarios.py: subcommand --describe, subcommand --repo-root, grade ok & schema parity.
  eval_scenarios = _load_script("eval_scenarios")
  for sub in ("audit", "export", "grade"):
    assert eval_scenarios.main([sub, "--describe"]) == 0
    desc = json.loads(capsys.readouterr().out)
    assert desc["tool"] == "eval_scenarios.py"

  assert eval_scenarios.main(["audit", "--repo-root", str(ROOT), "--json"]) == 0
  audit_out = json.loads(capsys.readouterr().out)
  assert audit_out["ok"] is True

  # Minimal valid scenario + responses for grade --json schema & ok parity.
  demo_repo = tmp_path / "demo_repo"
  sc_dir = demo_repo / "skills" / "demo-skill"
  sc_dir.mkdir(parents=True)
  (sc_dir / "test_scenarios.yaml").write_text(
      "skill: demo-skill\n"
      "scenarios:\n"
      "  - scenario_id: s1\n"
      "    eval_type: smoke\n"
      "    turns:\n"
      "      - user_input: hello\n"
      "        assertions:\n"
      "          - type: contains\n"
      "            pattern: ok\n"
      "            message: must contain ok\n",
      encoding="utf-8",
  )
  pass_resp = tmp_path / "pass.jsonl"
  pass_resp.write_text(
      json.dumps({"skill": "demo-skill", "scenario_id": "s1", "response": "ok"}) + "\n",
      encoding="utf-8",
  )
  assert eval_scenarios.main([
      "grade", "--repo-root", str(demo_repo), "--responses", str(pass_resp), "--json",
  ]) == 0
  grade_pass = json.loads(capsys.readouterr().out)
  assert grade_pass["ok"] is True
  expected_keys = set(eval_scenarios.CLI_DESCRIPTOR["json_output_schema"]["grade"].keys())
  assert set(grade_pass.keys()) == expected_keys

  fail_resp = tmp_path / "fail.jsonl"
  fail_resp.write_text(
      json.dumps({"skill": "demo-skill", "scenario_id": "s1", "response": "nope"}) + "\n",
      encoding="utf-8",
  )
  assert eval_scenarios.main([
      "grade", "--repo-root", str(demo_repo), "--responses", str(fail_resp), "--json",
  ]) == 1
  grade_fail = json.loads(capsys.readouterr().out)
  assert grade_fail["ok"] is False

  # _write_utf8_no_symlink rejects symlink parent directory.
  real_dir = tmp_path / "real_dir"
  real_dir.mkdir()
  target_file = real_dir / "target.jsonl"
  target_file.write_text("KEEP", encoding="utf-8")
  sym_parent = tmp_path / "sym_parent"
  sym_parent.symlink_to(real_dir)
  with pytest.raises(ValueError, match="symlink parent"):
    eval_scenarios._write_utf8_no_symlink(sym_parent / "target.jsonl", "OVERWRITE")
  assert target_file.read_text(encoding="utf-8") == "KEEP"

  # pack_plugin.py catches OSError with JSON envelope instead of uncaught traceback.
  pack_plugin = _load_script("pack_plugin")
  not_dir = tmp_path / "file_not_dir"
  not_dir.write_text("x", encoding="utf-8")
  assert pack_plugin.main([
      "--target", "claude", "--output", str(not_dir / "sub"), "--json",
  ]) == 1
  captured = capsys.readouterr()
  os_err = json.loads(captured.out)
  assert os_err["ok"] is False
  assert os_err["error"]["code"] == "packaging_error"
  assert "Error:" in captured.err

  # prepare_release.py emits JSON error envelope on invalid tag.
  prepare_release = _load_script("prepare_release")
  assert prepare_release.main([
      "--tag", "bad", "--commit", "a" * 40, "--output", str(tmp_path / "rel"), "--json",
  ]) == 1
  captured = capsys.readouterr()
  rel_err = json.loads(captured.out)
  assert rel_err["ok"] is False
  assert rel_err["error"]["code"] == "release_error"
  assert rel_err["error"]["hint"].strip()


def test_iteration11_ax_and_error_contracts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
  if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

  # egm-lite progressive disclosure keeps SKILL.md stripped body well below 24,000 bytes.
  lite_raw = (ROOT / "skills" / "egm-lite" / "SKILL.md").read_text(encoding="utf-8")
  lite_body = lite_raw.split("---", 2)[2].strip()
  assert len(lite_body.encode("utf-8")) <= 18_500

  # eval_scenarios.py descriptor marks --responses required_for=["grade"] and catches OSError.
  eval_scenarios = _load_script("eval_scenarios")
  resp_flag = next(
      f for f in eval_scenarios.CLI_DESCRIPTOR["flags"] if f["name"] == "--responses"
  )
  assert resp_flag["required_for"] == ["grade"]

  def eval_boom(*args, **kwargs):
    raise OSError(5, "Simulated I/O failure")

  monkeypatch.setattr(eval_scenarios, "audit_scenarios", eval_boom)
  assert eval_scenarios.main(["audit", "--repo-root", str(ROOT), "--json"]) == 1
  captured = capsys.readouterr()
  eval_err = json.loads(captured.out)
  assert eval_err["ok"] is False
  assert eval_err["error"]["code"] == "io_error"
  assert "Simulated I/O failure" in eval_err["error"]["message"]

  # validate_segment.py maps OSError during segment_dir inspection to read_error.
  validate_segment = _load_script("validate_segment")

  def stat_boom(self):
    raise OSError(13, "Permission denied")

  seg = tmp_path / "unreadable_seg"
  monkeypatch.setattr(validate_segment.Path, "exists", stat_boom)
  result = validate_segment.validate_segment(seg, check_git=False)
  assert result.ok is False
  assert result.findings[0].category == "read_error"
  monkeypatch.undo()

  # prepare_release.py catches malformed/missing SHA256SUMS inside JSON envelope.
  prepare_release = _load_script("prepare_release")
  bad_out = tmp_path / "bad_rel"
  bad_out.mkdir()
  (bad_out / "SHA256SUMS").write_text("malformed-line-no-double-space\n", encoding="utf-8")
  monkeypatch.setattr(prepare_release, "prepare", lambda *args, **kwargs: None)
  assert prepare_release.main([
      "--tag", "v0.2.0", "--commit", "a" * 40, "--output", str(bad_out), "--json",
  ]) == 1
  captured = capsys.readouterr()
  rel_err = json.loads(captured.out)
  assert rel_err["ok"] is False
  assert rel_err["error"]["code"] == "release_error"

