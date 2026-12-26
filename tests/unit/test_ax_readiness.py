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
      assert "llms.txt" not in zf.namelist(), f"Root llms.txt leaked into {target} bundle"


def test_all_skills_have_positive_and_negative_routing_cues() -> None:
  skill_files = sorted((ROOT / "skills").glob("*/SKILL.md"))
  assert len(skill_files) == 8
  for skill_file in skill_files:
    raw = skill_file.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    assert len(parts) >= 3
    meta = yaml.safe_load(parts[1])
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
])
def test_all_four_clis_support_describe(
    script_name: str, capsys: pytest.CaptureFixture[str]
) -> None:
  mod = _load_script(script_name)
  rc = mod.main(["--describe"])
  assert rc == 0
  payload = json.loads(capsys.readouterr().out)
  assert payload["tool"] == f"{script_name}.py"
  assert payload["schema_version"] == "1.0"
  assert isinstance(payload.get("exit_codes"), dict) and payload["exit_codes"]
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
