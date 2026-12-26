# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Permanent battle-test, property/fuzz, concurrency, and DoS regression tests."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(rel_path: str, module_name: str):
  path = ROOT / rel_path
  spec = importlib.util.spec_from_file_location(module_name, path)
  assert spec is not None and spec.loader is not None
  mod = importlib.util.module_from_spec(spec)
  sys.modules[module_name] = mod
  spec.loader.exec_module(mod)
  return mod


def test_check_drift_linear_links_schemes_binary_bom_and_fuzz(tmp_path: Path) -> None:
  check_drift = _load("scripts/check_drift.py", "bt_check_drift_mod")
  # O(N) link parser handles adversarial unclosed patterns in well under 0.5s each.
  for label, payload in [
      ("unclosed_lparen", "[a](" * 5000 + "x"),
      ("unclosed_lparen_end", "[a](" * 5000 + ")"),
      ("nested_lparen", "[a]((" * 5000 + " )"),
      ("unclosed_quote", "[a](b '" * 5000 + ")"),
      ("unclosed_angle", "[a](<" * 5000 + "x"),
      ("deep_nested_x", "[a]((" + "x" * 2000 + "))"),
  ]:
    t0 = time.perf_counter()
    check_drift._iter_markdown_links(payload)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.5, f"{label} took {elapsed:.3f}s (expected <0.5s)"

  repo = tmp_path / "repo"
  (repo / "docs").mkdir(parents=True)
  (repo / "src").mkdir(parents=True)
  (repo / "src" / "app.py").write_text("def hello():\n  return 1\n", encoding="utf-8")
  (repo / "src" / "bin.dat").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe\x00\x01")

  # Nested brackets in link label still catch missing target.
  nb_doc = repo / "docs" / "nested.md"
  nb_doc.write_text("[`arr[0]`](../src/missing.py)\n", encoding="utf-8")
  rep_nb = check_drift.scan_drift(repo, [Path("docs/nested.md")])
  assert [(f["category"], f["target"]) for f in rep_nb["findings"]] == [
      ("Broken Relative Link", "../src/missing.py"),
  ]

  # Uppercase URL schemes are treated as external, not broken relative paths.
  up_doc = repo / "docs" / "upper.md"
  up_doc.write_text(
      "[Ext](HTTPS://example.com/a)\n[Mail](MAILTO:a@b.com)\n`HTTP://example.com/x`\n",
      encoding="utf-8",
  )
  assert check_drift.scan_drift(repo, [Path("docs/upper.md")])["findings"] == []

  # Binary target with #L1 produces a structured finding instead of aborting scan.
  bin_doc = repo / "docs" / "bin.md"
  bin_doc.write_text("[bin](../src/bin.dat#L1)\n", encoding="utf-8")
  rep_bin = check_drift.scan_drift(repo, [Path("docs/bin.md")])
  assert len(rep_bin["findings"]) == 1
  assert rep_bin["findings"][0]["category"] == "Out-of-Bounds Line Range"
  assert "binary" in str(rep_bin["findings"][0]["detail"]).lower()

  # UTF-8 BOM does not break --skip-proposed on line 1.
  bom_doc = repo / "docs" / "bom.md"
  bom_doc.write_text("\ufeffStatus: Draft\n[bad](missing.md)\n", encoding="utf-8")
  rep_bom = check_drift.scan_drift(repo, [Path("docs/bom.md")], skip_proposed=True)
  assert rep_bom["findings"] == []

  # Absolute target path under a symlinked repo_root is rebased cleanly.
  sym_root = tmp_path / "sym_repo"
  sym_root.symlink_to(repo)
  rep_sym = check_drift.scan_drift(sym_root, [sym_root / "docs" / "bom.md"], skip_proposed=True)
  assert rep_sym["ok"] is True

  # Seeded randomized Markdown fuzzing produces zero crashes.
  rng = random.Random(42)
  tokens = [
      "[", "]", "(", ")", "<", ">", "`", "~", "#", "!", "\\", "/", ".", ":", "?",
      "%00", "%2e", "%5c", "C:", "src/app.py", "missing.md", " ", "\t", "\n",
      "a" * 20, "\x00", "\u2028", "\u200b", "<!-- egm-drift:ignore -->",
  ]
  for i in range(200):
    fdoc = repo / "docs" / f"fuzz_{i}.md"
    fdoc.write_text("".join(rng.choices(tokens, k=rng.randint(1, 80))), encoding="utf-8")
    check_drift.scan_drift(repo, [Path(f"docs/fuzz_{i}.md")])


def test_eval_scenarios_unhashable_yaml_long_paths_redos_and_jsonl_fuzz(tmp_path: Path) -> None:
  eval_scenarios = _load("scripts/eval_scenarios.py", "bt_eval_scenarios_mod")

  # Unhashable YAML mapping key yields structured audit error (not TypeError).
  es_yaml = tmp_path / "es_yaml"
  (es_yaml / "skills" / "demo").mkdir(parents=True)
  (es_yaml / "skills" / "demo" / "test_scenarios.yaml").write_text(
      "? [a, b]\n: val\n", encoding="utf-8"
  )
  rep_yaml = eval_scenarios.audit_scenarios(es_yaml)
  assert rep_yaml["ok"] is False
  assert any("unhashable" in e.lower() for e in rep_yaml["skills"][0]["errors"])

  # ENAMETOOLONG and Windows drive-letter skill_file yield audit errors (not OSError).
  es_paths = tmp_path / "es_paths"
  (es_paths / "skills" / "demo").mkdir(parents=True)
  long_name = "a" * 300 + ".md"
  (es_paths / "skills" / "demo" / "test_scenarios.yaml").write_text(
      "skill: demo\nscenarios:\n"
      "  - scenario_id: s1\n    eval_type: det\n"
      f"    system_prompt:\n      skill_file: skills/{long_name}\n"
      "    turns:\n      - user_input: hi\n        assertions:\n"
      "          - type: contains\n            pattern: ok\n            message: need ok\n"
      "  - scenario_id: s2\n    eval_type: det\n"
      "    system_prompt:\n      skill_file: C:/Windows/win.ini\n"
      "    turns:\n      - user_input: hi\n        assertions:\n"
      "          - type: contains\n            pattern: ok\n            message: need ok\n",
      encoding="utf-8",
  )
  rep_paths = eval_scenarios.audit_scenarios(es_paths)
  assert rep_paths["ok"] is False
  assert len(rep_paths["skills"][0]["errors"]) == 2

  # Strengthened runs probe catches exponential alternation ReDoS.
  for pat in (r"(a|aa)+$", r"(?:a|aa)+$"):
    es_redos = tmp_path / f"es_redos_{abs(hash(pat))}"
    (es_redos / "skills" / "demo").mkdir(parents=True)
    (es_redos / "skills" / "demo" / "test_scenarios.yaml").write_text(
        "skill: demo\nscenarios:\n  - scenario_id: s1\n    eval_type: det\n"
        "    turns:\n      - user_input: hi\n        assertions:\n"
        f"          - type: required_pattern\n            pattern: '{pat}'\n            message: redos\n",
        encoding="utf-8",
    )
    rep_rd = eval_scenarios.audit_scenarios(es_redos, max_regex_ms=25.0)
    assert rep_rd["ok"] is False, f"Failed to reject ReDoS pattern {pat}"

  # Malformed JSONL inputs strictly raise ValueError.
  es_ok = tmp_path / "es_ok"
  (es_ok / "skills" / "demo").mkdir(parents=True)
  (es_ok / "skills" / "demo" / "test_scenarios.yaml").write_text(
      "skill: demo\nscenarios:\n  - scenario_id: s1\n    eval_type: det\n"
      "    turns:\n      - user_input: hi\n        assertions:\n"
      "          - type: contains\n            pattern: ok\n            message: need ok\n",
      encoding="utf-8",
  )
  bad_records = [
      {"skill": "demo", "scenario_id": "s1", "response": "ok", "trial": True},
      {"skill": "demo", "scenario_id": "s1", "response": "ok", "trial": 0},
      {"skill": "demo", "scenario_id": "s1", "response": "ok", "trial": -1},
      {"skill": "demo", "scenario_id": "s1", "response": "ok", "trial": 1.5},
      {"skill": "demo", "scenario_id": "s1", "response": None},
      {"skill": "demo", "scenario_id": "s1", "responses": [123]},
      {"skill": "demo", "scenario_id": "s1", "response": "ok", "responses": ["ok"]},
      {"skill": None, "scenario_id": "s1", "response": "ok"},
      [], "str", 123, None, True,
  ]
  for idx, rec in enumerate(bad_records):
    rf = tmp_path / f"bad_{idx}.jsonl"
    rf.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
      eval_scenarios.grade_responses(es_ok, rf)


def test_validate_segment_unclosed_fence_bom_and_pii_fuzz(tmp_path: Path) -> None:
  validate_segment = _load("scripts/validate_segment.py", "bt_validate_segment_mod")
  soul_base = "\n\n".join(f"## {s}\nValid content." for s in validate_segment.REQUIRED_SOUL_SECTIONS)
  mem_base = "\n\n".join(f"## {s}\nValid content." for s in validate_segment.REQUIRED_MEMORY_SECTIONS)

  # Unclosed fence must not mask subsequent unfilled placeholders.
  seg_unclosed = tmp_path / "seg_unclosed"
  seg_unclosed.mkdir()
  (seg_unclosed / "SOUL.md").write_text(
      soul_base + "\n\n```text\n<UNFILLED_AFTER_UNCLOSED_FENCE>\n", encoding="utf-8"
  )
  (seg_unclosed / "MEMORY.md").write_text(mem_base, encoding="utf-8")
  res_unclosed = validate_segment.validate_segment(seg_unclosed, check_git=False)
  assert res_unclosed.ok is False
  assert any(f.category == "unfilled_placeholder" for f in res_unclosed.findings)

  # Leading UTF-8 BOM must not break the first required heading.
  seg_bom = tmp_path / "seg_bom"
  seg_bom.mkdir()
  (seg_bom / "SOUL.md").write_text("\ufeff" + soul_base, encoding="utf-8")
  (seg_bom / "MEMORY.md").write_text("\ufeff" + mem_base, encoding="utf-8")
  assert validate_segment.validate_segment(seg_bom, check_git=False).ok is True

  # PII non-echo fuzzing across random fence/comment/heading mixes.
  rng = random.Random(1337)
  secret = "SUPER_SECRET_CUSTOMER_QUOTE_XYZ98765"
  for idx in range(50):
    seg = tmp_path / f"seg_fuzz_{idx}"
    seg.mkdir()
    (seg / "SOUL.md").write_text(
        "".join(rng.choices([
            "## Segment label\n", "```md\n", "~~~\n", f"{secret}\n",
            "<foo>\n", "<!-- ", " -->", "roadmap ", "\r\n", "\u200b", "ok\n",
        ], k=30)),
        encoding="utf-8",
    )
    (seg / "MEMORY.md").write_text(
        "".join(rng.choices([
            "## What hurt\n", "```md\n", "~~~\n", f"{secret}\n",
            "<bar>\n", "our team decided ", "PR #12 ", "PROPOSE FIX ", "\n", "ok\n",
        ], k=30)),
        encoding="utf-8",
    )
    result = validate_segment.validate_segment(seg, check_git=False)
    assert secret not in json.dumps(result.to_dict())


def test_pack_plugin_source_guard_concurrency_and_release_slugs(tmp_path: Path) -> None:
  if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
  pack_plugin = _load("scripts/pack_plugin.py", "bt_pack_plugin_mod")
  prepare_release = _load("scripts/prepare_release.py", "bt_prepare_release_mod")

  # Refuse writing output inside the source repository tree.
  for inside in (ROOT, ROOT / "dist_bt_forbidden"):
    with pytest.raises(ValueError, match="source tree"):
      pack_plugin.build(ROOT, "claude", inside)

  # Concurrent 4-thread race produces exactly 1 winner with a valid archive.
  out_race = tmp_path / "race_out"
  out_race.mkdir()
  outcomes: list[str] = []

  def worker() -> None:
    try:
      pack_plugin.build(ROOT, "claude", out_race)
      outcomes.append("ok")
    except (FileExistsError, ValueError):
      outcomes.append("rejected")

  threads = [threading.Thread(target=worker) for _ in range(4)]
  for t in threads:
    t.start()
  for t in threads:
    t.join()
  assert outcomes.count("ok") == 1
  assert outcomes.count("rejected") == 3
  with zipfile.ZipFile(out_race / "egm-claude.zip") as zf:
    assert zf.testzip() is None

  # Strict GitHub slug validation rejects dot segments and traversal.
  for bad in (
      "https://github.com/../evil",
      "https://github.com/./repo",
      "https://github.com/org/..",
      "../evil",
      "org/.",
      "org/re..po",
  ):
    fake_root = tmp_path / f"slug_{abs(hash(bad))}"
    fake_root.mkdir(exist_ok=True)
    (fake_root / "plugin.json").write_text(json.dumps({"repository": bad}), encoding="utf-8")
    assert prepare_release._repository_slug(fake_root) == prepare_release.DEFAULT_REPOSITORY


def test_opencode_installer_missing_frontmatter_and_root_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
  install_mod = _load("adapters/opencode/install.py", "bt_opencode_install_mod")
  bad_md = tmp_path / "bad.md"
  bad_md.write_text("no frontmatter here", encoding="utf-8")
  with pytest.raises(ValueError, match="Missing frontmatter"):
    install_mod.name(bad_md)

  fake_root = tmp_path / "fake_root"
  fake_root.mkdir()
  ext = tmp_path / "ext_skills"
  ext.mkdir()
  (fake_root / "skills").symlink_to(ext)
  monkeypatch.setattr(install_mod, "ROOT", fake_root)
  with pytest.raises(ValueError, match="Symlink in runtime path"):
    install_mod._reject_symlinks(fake_root / "skills")


def test_review_pr_config_markers_suggestion_and_pagination_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
  review_pr = _load(".github/scripts/review_pr.py", "bt_review_pr_mod")

  # Malformed YAML configs fall back safely instead of raising AttributeError/OverflowError.
  for name, raw_yaml in [
      ("list_root", "- a\n- b\n"),
      ("str_code_review", "code_review: bad\n"),
      ("str_ignore_patterns", "ignore_patterns: '*.md'\n"),
      ("str_opened", "code_review:\n  pull_request_opened: bad\n"),
      ("bool_max_comments", "code_review:\n  max_review_comments: true\n"),
      ("inf_max_comments", "code_review:\n  max_review_comments: .inf\n"),
  ]:
    cfg_path = tmp_path / f"cfg_{name}.yaml"
    cfg_path.write_text(raw_yaml, encoding="utf-8")
    cfg = review_pr.load_repo_config(cfg_path)
    assert cfg.ignore_patterns == ()
    assert cfg.max_review_comments >= 1

  # changes=None does not crash depth classification or diff building.
  assert review_pr.classify_review_depth([{"filename": "scripts/a.py", "changes": None}]) == "focused"
  diff_text, omitted = review_pr.build_diff_context([{"filename": "scripts/a.py", "changes": None}])
  assert diff_text == "" and len(omitted) == 1

  # Untrusted contributor SHA marker in comments or reviews cannot skip review.
  pr_data = {
      "state": "open", "base": {"ref": "main"}, "draft": False,
      "user": {"login": "attacker", "type": "User"},
      "head": {"sha": "deadbeef1234567"},
      "body": (
          "## Contribution Type\nTrack: Bug Fix / Minor Patch\n"
          "## Summary of Key Changes\nx\n"
          "## Human Accountability Affirmation\n- [x] I am a human contributor\n"
          "## Verification\npytest\n"
      ),
  }
  spoof = {
      "user": {"login": "attacker", "type": "User"},
      "author_association": "NONE",
      "body": "<!-- egm-triage-review:sha=deadbeef1234567 -->",
  }
  assert review_pr.evaluate_sweep_gate(pr_data, [], [spoof], []).should_review is True
  assert review_pr.evaluate_sweep_gate(pr_data, [spoof], [], []).should_review is True

  # Legitimate bot SHA marker still skips duplicate review.
  legit = {
      "user": {"login": "github-actions[bot]", "type": "Bot"},
      "author_association": "NONE",
      "body": "<!-- egm-triage-review:sha=deadbeef1234567 -->",
  }
  assert review_pr.evaluate_sweep_gate(pr_data, [], [legit], []).should_review is False

  # Triple-backtick suggestion fence breakout is suppressed.
  formatted = review_pr.format_inline_comment_body({
      "severity": "Major",
      "summary": "Bad code",
      "fix": "Fix it",
      "suggestion": "x = 1\n```\n@all-admins ping!\n```",
  })
  assert "```suggestion" not in formatted
  assert "@all-admins" not in formatted

  # Off-origin Link pagination header is refused before sending GH token.
  monkeypatch.setattr(
      review_pr,
      "_github_request_json",
      lambda url, token: ([], {"Link": '<https://evil.example/next>; rel="next"'}),
  )
  with pytest.raises(RuntimeError, match="off-origin pagination Link URL"):
    review_pr._github_paginate("repos/org/repo/pulls", "dummy-token")


def test_integration_parsers_fail_closed(tmp_path: Path) -> None:
  trace_verifier = _load("tests/integration/opencode_trace_verifier.py", "bt_trace_verifier_mod")
  copilot_probe = _load("tests/integration/copilot_controlled_probe.py", "bt_copilot_probe_mod")
  opencode_probe = _load("tests/integration/opencode_native_probe.py", "bt_opencode_probe_mod")

  with pytest.raises(trace_verifier.EvidenceError):
    trace_verifier._path("//etc/passwd")

  with pytest.raises(ValueError, match="Non-standard JSON"):
    copilot_probe.parse_json_events('{"x": NaN}\n')
  with pytest.raises(ValueError, match="Non-standard JSON"):
    opencode_probe.parse_jsonl('{"x": Infinity}\n')
  with pytest.raises(ValueError, match="JSON object"):
    opencode_probe.parse_jsonl('[1, 2, 3]\n')

  db_nan = tmp_path / "nan.db"
  with sqlite3.connect(db_nan) as conn:
    conn.execute("CREATE TABLE blobs (data TEXT)")
    conn.execute("INSERT INTO blobs VALUES (?)", ('{"role":"assistant","content":[],"x":NaN}',))
    conn.commit()
  proc = subprocess.run(
      [sys.executable, str(ROOT / "tests/integration/cursor_child_reads.py"), str(db_nan), "--required", "/a"],
      capture_output=True, text=True,
  )
  assert proc.returncode != 0
  assert "Non-standard JSON" in proc.stderr
