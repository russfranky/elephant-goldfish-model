# SPDX-License-Identifier: Apache-2.0

"""Unit and security tests for scripts/check_drift.py."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_drift.py"

_SPEC = importlib.util.spec_from_file_location("egm_check_drift", SCRIPT)
assert _SPEC and _SPEC.loader
check_drift = importlib.util.module_from_spec(_SPEC)
sys.modules["egm_check_drift"] = check_drift
_SPEC.loader.exec_module(check_drift)


def _make_repo(tmp_path: Path) -> Path:
  repo = tmp_path / "repo"
  (repo / "src").mkdir(parents=True)
  (repo / "docs" / "designs").mkdir(parents=True)
  (repo / "src" / "app.py").write_text(
      "\n".join([
          "def start_server():",
          "    return True",
          "",
          "def stop_server():",
          "    return False",
      ])
      + "\n",
      encoding="utf-8",
  )
  return repo


def test_detects_all_four_drift_categories_and_ignores_decoys(tmp_path: Path) -> None:
  repo = _make_repo(tmp_path)
  (repo / "docs" / "designs" / "README.md").write_text(
      "Index: [missing](nope.md) and `src/ghost.py`.\n", encoding="utf-8"
  )
  (repo / "docs" / "designs" / "proposed.md").write_text(
      "# Future\n\n**Status:** Proposed\n\nPlanned: `src/unbuilt.py`.\n",
      encoding="utf-8",
  )
  (repo / "docs" / "designs" / "feature.md").write_text(
      "\n".join([
          "# Feature",
          "Valid: [start_server](../../src/app.py#L1-L2) and `src/app.py`.",
          "Unanchored stem link: [`app`](../../src/app.py).",
          "Inline example: `[path](missing.md#L1-L2)`.",
          "Template: `src/<service>/*.py`.",
          "Suppressed: `src/ignored.py` <!-- egm-drift:ignore -->",
          "<!-- egm-drift:ignore -->",
          "Next-line suppressed: `src/ignored_next.py`",
          "```markdown",
          "Fenced: `src/in_fence.py` and [bad](../../src/in_fence.py).",
          "```",
          "Bad link: [gone](../../src/missing_link.py).",
          "Bad file: `src/missing_file.py`.",
          "Bad range: `src/app.py:2-99`.",
          "Bad symbol: `src/app.py::missing_fn`.",
          "Bad link symbol: [`other_fn`](../../src/app.py#L1-L2).",
          "",
          "## Deferred",
          "Later: `src/deferred_only.py` and [later](../../src/deferred_only.py).",
          "",
          "## Active Again",
          "Still checked: `src/missing_after_deferred.py`.",
      ])
      + "\n",
      encoding="utf-8",
  )

  report = check_drift.scan_drift(
      repo,
      [Path("docs/designs")],
      skip_proposed=True,
      skip_sections=["Deferred"],
  )
  assert report["ok"] is False
  assert report["files_scanned"] == 1
  assert report["files_skipped"] == [
      "docs/designs/README.md",
      "docs/designs/proposed.md",
  ]
  got = [(f["category"], f["target"]) for f in report["findings"]]
  assert got == [
      ("Broken Relative Link", "../../src/missing_link.py"),
      ("Missing File", "src/missing_file.py"),
      ("Out-of-Bounds Line Range", "src/app.py:2-99"),
      ("Missing Symbol at Anchor", "src/app.py::missing_fn"),
      ("Missing Symbol at Anchor", "../../src/app.py#L1-L2::other_fn"),
      ("Missing File", "src/missing_after_deferred.py"),
  ]


def test_clean_repo_emits_exact_no_drift_and_exit_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _make_repo(tmp_path)
  (repo / "docs" / "designs" / "ok.md").write_text(
      "Uses [start_server](../../src/app.py#L1-L2) and `src/app.py::stop_server`.\n",
      encoding="utf-8",
  )
  rc = check_drift.main(["--repo-root", str(repo), "docs/designs"])
  assert rc == 0
  assert capsys.readouterr().out == "No drift detected.\n"


def test_rejects_traversal_symlinks_fifo_oversize_and_invalid_utf8(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  repo = _make_repo(tmp_path)
  outside = tmp_path / "secret.txt"
  outside.write_text("top-secret\n", encoding="utf-8")

  # Traversal link escapes repo root -> Broken Relative Link (exit 1).
  traversal_doc = repo / "docs" / "designs" / "traversal.md"
  traversal_doc.write_text("[escape](../../../secret.txt)\n", encoding="utf-8")
  rep = check_drift.scan_drift(repo, [Path("docs/designs/traversal.md")])
  assert rep["findings"][0]["category"] == "Broken Relative Link"
  assert "escaped" in rep["findings"][0]["detail"]

  # Symlink target inside repo escaping outside -> rejected as Broken Relative Link.
  escape_link = repo / "src" / "escape.py"
  escape_link.symlink_to(outside)
  sym_doc = repo / "docs" / "designs" / "sym.md"
  sym_doc.write_text("`src/escape.py` and [e](../../src/escape.py)\n", encoding="utf-8")
  rep_sym = check_drift.scan_drift(repo, [Path("docs/designs/sym.md")])
  assert len(rep_sym["findings"]) == 2
  assert all("symlink" in f["detail"] for f in rep_sym["findings"])

  # Symlinked doc file passed directly -> exit 2.
  link_doc = repo / "docs" / "designs" / "linked.md"
  link_doc.symlink_to(outside)
  assert check_drift.main(["--repo-root", str(repo), "docs/designs/linked.md"]) == 2
  assert "symlink" in capsys.readouterr().err.lower()

  # Parent symlink directory -> exit 2.
  link_dir = repo / "docs" / "symdir"
  link_dir.symlink_to(tmp_path)
  assert check_drift.main(["--repo-root", str(repo), "docs/symdir"]) == 2
  assert "symlink" in capsys.readouterr().err.lower()

  # Invalid UTF-8 -> exit 2.
  bad_utf8 = repo / "docs" / "designs" / "bad.md"
  bad_utf8.write_bytes(b"\xff\xfe\x00")
  assert check_drift.main(["--repo-root", str(repo), "docs/designs/bad.md"]) == 2
  assert "utf-8" in capsys.readouterr().err.lower()

  # Oversized file -> exit 2.
  big_doc = repo / "docs" / "designs" / "big.md"
  big_doc.write_text("a" * 200, encoding="utf-8")
  orig_cap = check_drift.MAX_INPUT_BYTES
  check_drift.MAX_INPUT_BYTES = 100
  try:
    assert check_drift.main(["--repo-root", str(repo), "docs/designs/big.md"]) == 2
    assert "byte limit" in capsys.readouterr().err.lower()
  finally:
    check_drift.MAX_INPUT_BYTES = orig_cap

  # POSIX FIFO -> non-blocking rejection (exit 2).
  if hasattr(os, "mkfifo"):
    fifo = repo / "docs" / "designs" / "pipe.md"
    os.mkfifo(fifo)
    assert check_drift.main(["--repo-root", str(repo), "docs/designs/pipe.md"]) == 2
    assert "not a regular" in capsys.readouterr().err.lower() or "non-regular" in capsys.readouterr().err.lower()


def test_truncates_findings_at_max_findings_and_refuses_symlink_output(
    tmp_path: Path,
) -> None:
  repo = _make_repo(tmp_path)
  lines = [f"Missing: `src/missing_{i}.py`" for i in range(12)]
  (repo / "docs" / "designs" / "many.md").write_text(
      "\n".join(lines) + "\n", encoding="utf-8"
  )
  orig_max = check_drift.MAX_FINDINGS
  check_drift.MAX_FINDINGS = 5
  try:
    rep = check_drift.scan_drift(repo, [Path("docs/designs/many.md")])
  finally:
    check_drift.MAX_FINDINGS = orig_max
  assert rep["ok"] is False
  assert rep["truncated"] is True
  assert len(rep["findings"]) == 5

  real_out = tmp_path / "real.json"
  real_out.write_text("{}", encoding="utf-8")
  sym_out = tmp_path / "sym.json"
  sym_out.symlink_to(real_out)
  assert (
      check_drift.main([
          "--repo-root",
          str(repo),
          "--json",
          "--output",
          str(sym_out),
          "docs/designs/many.md",
      ])
      == 2
  )


def test_real_repo_active_designs_pass_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
  rc = check_drift.main([
      "--repo-root",
      str(ROOT),
      "--skip-proposed",
      "--skip-section",
      "Deferred",
      "--json",
      "docs/designs",
  ])
  out = json.loads(capsys.readouterr().out)
  assert rc == 0, out
  assert out["ok"] is True
  assert out["totals"]["findings"] == 0
  assert out["files_scanned"] >= 5


def test_iteration8_adversarial_edge_cases(tmp_path: Path) -> None:
  repo = _make_repo(tmp_path)
  (repo / "src" / "app(1).py").write_text("ok = True\n", encoding="utf-8")
  (repo / "foo" / "bar").mkdir(parents=True)
  (repo / "foo" / "bar" / "real.py").write_text("x = 1\n", encoding="utf-8")

  # Unclosed fence must NOT silently hide drift below it.
  (repo / "docs" / "designs" / "unclosed.md").write_text(
      "```python\nforgot to close\n\n[gone](missing.md)\n`src/gone.py`\n",
      encoding="utf-8",
  )
  rep_unclosed = check_drift.scan_drift(repo, [Path("docs/designs/unclosed.md")])
  assert [(f["category"], f["target"]) for f in rep_unclosed["findings"]] == [
      ("Broken Relative Link", "missing.md"),
      ("Missing File", "src/gone.py"),
  ]

  # Nested fence info-string line must not close outer fence prematurely.
  (repo / "docs" / "designs" / "nested.md").write_text(
      "```markdown\n```python\nx = 1\n`src/fake_inside.py`\n```\n[real_broken](../../src/missing.py)\n```\n",
      encoding="utf-8",
  )
  rep_nested = check_drift.scan_drift(repo, [Path("docs/designs/nested.md")])
  assert [(f["category"], f["target"]) for f in rep_nested["findings"]] == [
      ("Broken Relative Link", "../../src/missing.py"),
  ]
  # Re-test strictly: outer backtick fence of len 3 closes on line 3 in CommonMark,
  # whereas a len-4 outer fence keeps inner len-3 fences isolated.
  (repo / "docs" / "designs" / "nested4.md").write_text(
      "````markdown\n```python\nx = 1\n`src/fake_inside.py`\n```\n````\n[real_broken](../../src/missing.py)\n",
      encoding="utf-8",
  )
  rep_nested4 = check_drift.scan_drift(repo, [Path("docs/designs/nested4.md")])
  assert [(f["category"], f["target"]) for f in rep_nested4["findings"]] == [
      ("Broken Relative Link", "../../src/missing.py"),
  ]

  # Links with titles, balanced parens, ?query#L... fragments, and huge ranges.
  (repo / "docs" / "designs" / "links.md").write_text(
      "\n".join([
          '[titled](../../src/missing.py "Old doc")',
          "[query_anchor](../../src/app.py?plain=1#L999-L1000)",
          "[paren_ok](../../src/app(1).py)",
          f"[huge](../../src/app.py#L{'9' * 5000})",
          "Dir sym: `src/::missing_fn` and [`other_sym`](../../src)",
      ])
      + "\n",
      encoding="utf-8",
  )
  rep_links = check_drift.scan_drift(repo, [Path("docs/designs/links.md")])
  assert [(f["category"], f["target"]) for f in rep_links["findings"]] == [
      ("Broken Relative Link", "../../src/missing.py"),
      ("Out-of-Bounds Line Range", "../../src/app.py?plain=1#L999-L1000"),
      ("Out-of-Bounds Line Range", f"../../src/app.py#L{'9' * 5000}"),
      ("Missing Symbol at Anchor", "../../src::other_sym"),
      ("Missing Symbol at Anchor", "src/::missing_fn"),
  ]

  # Prose mentioning "status proposed" must NOT trigger --skip-proposed.
  (repo / "docs" / "designs" / "prose_status.md").write_text(
      "# Active Design\n\nTracks the status proposed by the caller.\n\n`src/real_missing.py`\n",
      encoding="utf-8",
  )
  rep_prose = check_drift.scan_drift(
      repo, [Path("docs/designs/prose_status.md")], skip_proposed=True
  )
  assert rep_prose["files_scanned"] == 1
  assert [f["target"] for f in rep_prose["findings"]] == ["src/real_missing.py"]

  # Bare substring `egm-drift:ignore` in inline code must NOT suppress the line.
  (repo / "docs" / "designs" / "ignore_abuse.md").write_text(
      "Mentioning `egm-drift:ignore` hides `src/real_missing.py`.\n"
      "Multi-backtick: `` `src/inside_multi.py` `` and `[x](missing.md)`.\n",
      encoding="utf-8",
  )
  rep_ignore = check_drift.scan_drift(repo, [Path("docs/designs/ignore_abuse.md")])
  assert [f["target"] for f in rep_ignore["findings"]] == ["src/real_missing.py"]

  # Nested same-name --skip-section heading must stay skipped until outer level exits.
  (repo / "docs" / "designs" / "skip_nested.md").write_text(
      "## Deferred\n### Deferred\n`src/skip1.py`\n### Still Deferred\n`src/skip2.py`\n## Active\n`src/check_me.py`\n",
      encoding="utf-8",
  )
  rep_skip = check_drift.scan_drift(
      repo, [Path("docs/designs/skip_nested.md")], skip_sections=["Deferred"]
  )
  assert [f["target"] for f in rep_skip["findings"]] == ["src/check_me.py"]

  # Multi-segment --root-prefix works.
  (repo / "docs" / "designs" / "prefix.md").write_text(
      "`foo/bar/real.py` and `foo/bar/missing.py`\n", encoding="utf-8"
  )
  rep_pref = check_drift.scan_drift(
      repo, [Path("docs/designs/prefix.md")], root_prefixes=["foo/bar"]
  )
  assert [f["target"] for f in rep_pref["findings"]] == ["foo/bar/missing.py"]

  # Pre-normpath symlink component in `symdir/../src/app.py` is rejected.
  symdir = repo / "symdir"
  symdir.symlink_to(tmp_path)
  status, _ = check_drift._check_target_exists(repo, repo / "symdir" / ".." / "src" / "app.py")
  assert status == "symlink"

  # --output guards: symlink parent, non-dir parent, FIFO.
  sym_out_dir = tmp_path / "sym_out_dir"
  other_dir = tmp_path / "other_dir"
  other_dir.mkdir()
  sym_out_dir.symlink_to(other_dir)
  assert check_drift.main([
      "--repo-root", str(repo), "--output", str(sym_out_dir / "out.json"),
      "docs/designs/prefix.md",
  ]) == 2
  regular_file = tmp_path / "not_a_dir"
  regular_file.write_text("x", encoding="utf-8")
  assert check_drift.main([
      "--repo-root", str(repo), "--output", str(regular_file / "out.json"),
      "docs/designs/prefix.md",
  ]) == 2
  if hasattr(os, "mkfifo"):
    fifo_out = tmp_path / "out.fifo"
    os.mkfifo(fifo_out)
    assert check_drift.main([
        "--repo-root", str(repo), "--output", str(fifo_out),
        "docs/designs/prefix.md",
    ]) == 2


def test_unclosed_fences_linear_time_and_absolute_links_rejected(
    tmp_path: Path,
) -> None:
  import time

  repo = _make_repo(tmp_path)
  # 6,000 repeated unclosed fence openers used to take ~4.85s (O(N^2)); O(N) stays <0.5s.
  dos_doc = repo / "docs" / "designs" / "dos_fences.md"
  dos_doc.write_text("```python\n" * 6000 + "[gone](missing.md)\n", encoding="utf-8")
  t0 = time.perf_counter()
  rep_dos = check_drift.scan_drift(repo, [Path("docs/designs/dos_fences.md")])
  elapsed = time.perf_counter() - t0
  assert elapsed < 0.5, f"Unclosed-fence scan took {elapsed:.3f}s (expected <0.5s)"
  assert [(f["category"], f["target"]) for f in rep_dos["findings"]] == [
      ("Broken Relative Link", "missing.md"),
  ]

  # Absolute POSIX and Windows drive-letter links must be rejected as Broken Relative Link.
  existing_abs = (repo / "src" / "app.py").resolve().as_posix()
  abs_doc = repo / "docs" / "designs" / "abs_link.md"
  abs_doc.write_text(f"[abs]({existing_abs})\n[win](C:/Users/dev/src/app.py)\n", encoding="utf-8")
  rep_abs = check_drift.scan_drift(repo, [Path("docs/designs/abs_link.md")])
  assert len(rep_abs["findings"]) == 2
  assert all(f["category"] == "Broken Relative Link" for f in rep_abs["findings"])
  assert all("absolute" in str(f["detail"]).lower() for f in rep_abs["findings"])

  # Overlong (>255-byte) link component must not raise ENAMETOOLONG.
  long_doc = repo / "docs" / "designs" / "long_link.md"
  long_name = "a" * 300 + ".md"
  long_doc.write_text(f"[long]({long_name})\n", encoding="utf-8")
  rep_long = check_drift.scan_drift(repo, [Path("docs/designs/long_link.md")])
  assert len(rep_long["findings"]) == 1
  assert rep_long["findings"][0]["category"] == "Broken Relative Link"


def test_check_drift_main_catches_oserror_as_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
  def boom(*args, **kwargs):
    raise OSError(13, "Permission denied")

  monkeypatch.setattr(check_drift, "scan_drift", boom)
  rc = check_drift.main(["--repo-root", str(tmp_path), "--json", "docs/a.md"])
  captured = capsys.readouterr()
  assert rc == 2
  err = json.loads(captured.out)
  assert err["ok"] is False
  assert err["error"]["code"] == "io_error"
  assert "Permission denied" in err["error"]["message"]
  assert "Error:" in captured.err

