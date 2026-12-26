# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Adversarial, boundary, and property tests for validators, packagers, and PR triage."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import runpy
import shutil
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


validator = _load_module("egm_validate_segment_fuzz", ROOT / "scripts/validate_segment.py")
review_pr = _load_module("egm_review_pr_fuzz", ROOT / ".github/scripts/review_pr.py")
pack_build = runpy.run_path(str(ROOT / "scripts/pack_plugin.py"))["build"]
opencode_adapter = runpy.run_path(str(ROOT / "adapters/opencode/install.py"))

BASE_SOUL = (
    "# SOUL.md\n\n"
    + "\n\n".join(
        f"## {section}\nfilled value" for section in validator.REQUIRED_SOUL_SECTIONS
    )
    + "\n"
)
BASE_MEMORY = (
    "# MEMORY.md\n\n"
    + "\n\n".join(
        f"## {section}\nfilled entry" for section in validator.REQUIRED_MEMORY_SECTIONS
    )
    + "\n"
)


def test_validator_rejects_symlinks_oversize_empty_and_binary(tmp_path: Path) -> None:
    # Symlinked directory rejected
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    (real_dir / "SOUL.md").write_text(BASE_SOUL, encoding="utf-8")
    (real_dir / "MEMORY.md").write_text(BASE_MEMORY, encoding="utf-8")
    link_dir = tmp_path / "link"
    link_dir.symlink_to(real_dir, target_is_directory=True)
    res_dir = validator.validate_segment(link_dir, check_git=False)
    assert not res_dir.ok
    assert any(f.category == "invalid_directory" for f in res_dir.findings)

    # Symlinked SOUL.md rejected
    outside = tmp_path / "outside.md"
    outside.write_text(BASE_SOUL, encoding="utf-8")
    seg_sym = tmp_path / "seg_sym"
    seg_sym.mkdir()
    (seg_sym / "SOUL.md").symlink_to(outside)
    (seg_sym / "MEMORY.md").write_text(BASE_MEMORY, encoding="utf-8")
    res_sym = validator.validate_segment(seg_sym, check_git=False)
    assert not res_sym.ok
    assert any(f.category == "symlink_rejected" for f in res_sym.findings)

    # Oversize MEMORY.md (> 1 MiB) rejected without loading unbounded content
    seg_big = tmp_path / "seg_big"
    seg_big.mkdir()
    (seg_big / "SOUL.md").write_text(BASE_SOUL, encoding="utf-8")
    (seg_big / "MEMORY.md").write_bytes(b"a" * (validator.MAX_FILE_BYTES + 1))
    res_big = validator.validate_segment(seg_big, check_git=False)
    assert not res_big.ok
    assert any(f.category == "file_too_large" for f in res_big.findings)

    # Non-UTF-8 binary MEMORY.md rejected cleanly
    seg_bin = tmp_path / "seg_bin"
    seg_bin.mkdir()
    (seg_bin / "SOUL.md").write_text(BASE_SOUL, encoding="utf-8")
    (seg_bin / "MEMORY.md").write_bytes(b"\xff\xfe\x00\x01")
    res_bin = validator.validate_segment(seg_bin, check_git=False)
    assert not res_bin.ok
    assert any(f.category == "invalid_utf8" for f in res_bin.findings)

    # Whitespace-only SOUL.md rejected
    seg_ws = tmp_path / "seg_ws"
    seg_ws.mkdir()
    (seg_ws / "SOUL.md").write_text("  \r\n\t \n", encoding="utf-8")
    (seg_ws / "MEMORY.md").write_text(BASE_MEMORY, encoding="utf-8")
    res_ws = validator.validate_segment(seg_ws, check_git=False)
    assert not res_ws.ok
    assert any(f.category == "empty_file" for f in res_ws.findings)


@pytest.mark.parametrize(
    "line",
    [
        "OUR TEAM DECIDED this in Q4.",
        "Pending ROADMAP priority item.",
        "Tracked in Sprint 14 backlog.",
        "See PR #42 for discussion.",
        "Marked as advisory major earlier.",
        "Copied from GOLDFISH_REVIEW_REPORT.md.",
    ],
)
def test_validator_case_insensitive_contamination_and_json_privacy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    secret = "PRIVATE_TOKEN_88312"
    seg = tmp_path / "seg"
    seg.mkdir()
    soul = BASE_SOUL.replace("\n", "\r\n") + "\n\u202ertl-note\n"
    memory = (BASE_MEMORY + f"\r\n- {secret} {line}\r\n")
    (seg / "SOUL.md").write_text(soul, encoding="utf-8")
    (seg / "MEMORY.md").write_text(memory, encoding="utf-8")

    code = validator.main([str(seg), "--no-git-check", "--json"])
    out = capsys.readouterr().out
    assert code == 1
    payload = json.loads(out)
    assert payload["ok"] is False
    assert any(f["category"].startswith("contamination_") for f in payload["findings"])
    assert secret not in out


def test_pack_plugin_rejects_symlink_in_docs_users_template(tmp_path: Path) -> None:
    src = tmp_path / "source"
    src.mkdir()
    for name in ("plugin.json", "LICENSE", "README.md"):
        shutil.copyfile(ROOT / name, src / name)
    for name in ("skills", "openai", "agents", "resources", "docs", "assets",
                 ".claude-plugin", ".codex-plugin"):
        shutil.copytree(ROOT / name, src / name)
    nested_private = src / "docs/users/a/b/c/SOUL.md"
    nested_private.parent.mkdir(parents=True)
    nested_private.write_text("nested private secret", encoding="utf-8")

    _, archive = pack_build(src, "claude", tmp_path / "out-ok")
    with zipfile.ZipFile(archive) as zf:
        assert "docs/users/a/b/c/SOUL.md" not in zf.namelist()

    # Now symlink docs/users/_template/SOUL.md outside source tree
    target = src / "docs/users/_template/SOUL.md"
    outside = tmp_path / "outside_soul.md"
    shutil.move(str(target), outside)
    target.symlink_to(outside)
    with pytest.raises(ValueError, match="Symlink"):
        pack_build(src, "claude", tmp_path / "out-sym")


def test_opencode_adapter_excludes_nested_private_and_unicode_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_root = tmp_path / "repo"
    fake_root.mkdir()
    for directory in ("skills", "agents", "resources", "docs"):
        shutil.copytree(ROOT / directory, fake_root / directory)
    for filename in ("plugin.json", "LICENSE", "README.md", "TESTING.md"):
        shutil.copy2(ROOT / filename, fake_root / filename)
    nested = fake_root / "docs/users/café-team/nested"
    nested.mkdir(parents=True)
    (nested / "notes.md").write_text("PRIVATE CAFÉ NOTE", encoding="utf-8")
    (fake_root / "docs/users/loose-file.txt").write_text("LOOSE SECRET", encoding="utf-8")

    monkeypatch.setitem(opencode_adapter["install"].__globals__, "ROOT", fake_root)
    dest = tmp_path / "inst"
    opencode_adapter["install"](dest)
    identity = json.loads((dest / "installation.json").read_text(encoding="utf-8"))
    assert not any("café-team" in k or "loose-file.txt" in k for k in identity["sha256"])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (True, 0),
        (False, 0),
        (None, 0),
        (-5, 0),
        (0, 0),
        (42, 42),
        (" 17 ", 17),
        ("1.5", 0),
        ("NaN", 0),
        ("abc", 0),
        ([], 0),
        ({}, 0),
    ],
)
def test_review_pr_coerce_positive_line_adversarial(raw: object, expected: int) -> None:
    assert review_pr._coerce_positive_line(raw) == expected


def test_review_pr_neutralizes_mentions_after_fenced_block_with_stray_backtick() -> None:
    text = (
        "```sh\necho \"it's `weird\"\n```\n"
        "Please ping @security-team and @org/reviewers, not `@safe-code`.\n"
    )
    cleaned = review_pr.sanitize_comment_body(text)
    assert "`@security-team`" in cleaned
    assert "`@org/reviewers`" in cleaned
    assert "``@safe-code``" not in cleaned


@pytest.mark.parametrize(
    "body",
    [
        "",
        "## Contribution Type\nTrack: Invalid Track\n## Verification\nok\n",
        "## Summary of Key Changes\nx\n## Contribution Type\nTrack: Bug Fix / Minor Patch\n"
        "Track: Feature / Architectural Change -- Stage 1: Design Doc PR\n"
        "## Verification\nok\n## Human Accountability Affirmation\n"
        "- [x] I am a human contributor.\n",
    ],
)
def test_review_pr_template_validation_rejects_malformed_bodies(body: str) -> None:
    assert review_pr.validate_pr_template(body)


def test_review_pr_write_github_output_rejects_control_chars_in_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_file = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out_file))
    for bad_key in ("", "1bad", "a b", "a=b", "a\nb", "a\rb"):
        with pytest.raises(ValueError, match="Invalid GITHUB_OUTPUT key"):
            review_pr._write_github_output({bad_key: "ok"})
    assert not out_file.exists()

    # Valid key followed by invalid key must write nothing (atomic pre-validation).
    with pytest.raises(ValueError, match="Invalid GITHUB_OUTPUT key"):
        review_pr._write_github_output({"valid_key": "ok", "bad=key": "nope"})
    assert not out_file.exists()


def test_review_pr_config_bool_and_matching_quotes(tmp_path: Path) -> None:
    assert review_pr._strip_matching_quotes('"abc"') == "abc"
    assert review_pr._strip_matching_quotes("'abc'") == "abc"
    assert review_pr._strip_matching_quotes("\"abc'") == "\"abc'"
    assert review_pr._parse_bool_scalar("false") is False
    assert review_pr._parse_bool_scalar("'false'") is False
    assert review_pr._parse_bool_scalar("true") is True
    assert review_pr._parse_bool_scalar(True) is True

    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "code_review:\n"
        "  max_review_comments: 4\n"
        "  pull_request_opened:\n"
        "    include_drafts: 'false'\n",
        encoding="utf-8",
    )
    assert review_pr.load_repo_config(cfg_path).include_drafts is False


def test_opencode_adapter_rejects_symlink_in_docs_users_template(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_root = tmp_path / "repo"
    fake_root.mkdir()
    for directory in ("skills", "agents", "resources", "docs"):
        shutil.copytree(ROOT / directory, fake_root / directory)
    for filename in ("plugin.json", "LICENSE", "README.md", "TESTING.md"):
        shutil.copy2(ROOT / filename, fake_root / filename)
    private_soul = tmp_path / "outside_secret.md"
    private_soul.write_text("EXTERNAL SECRET", encoding="utf-8")
    template_soul = fake_root / "docs/users/_template/SOUL.md"
    template_soul.unlink()
    template_soul.symlink_to(private_soul)

    monkeypatch.setitem(opencode_adapter["install"].__globals__, "ROOT", fake_root)
    dest = tmp_path / "inst-sym"
    with pytest.raises(ValueError, match="Symlink in runtime path"):
        opencode_adapter["install"](dest)
    assert not dest.exists()


def test_validator_fenced_and_heading_contamination_and_unclosed_fence(
    tmp_path: Path,
) -> None:
    seg = tmp_path / "seg"
    seg.mkdir()
    (seg / "SOUL.md").write_text(BASE_SOUL, encoding="utf-8")
    memory = (
        BASE_MEMORY
        + "\n## Roadmap\n"
        + "```\n"
        + "our team decided to ship PR #42\n"
        + "<should_still_catch_placeholder_below_unclosed_fence>\n"
    )
    (seg / "MEMORY.md").write_text(memory, encoding="utf-8")
    res = validator.validate_segment(seg, check_git=False)
    assert not res.ok
    cats = {f.category for f in res.findings}
    assert "contamination_team_rationale" in cats
    assert "contamination_prior_review_artifact" in cats

    # Early unclosed fence in SOUL.md fails closed (sections below it are rejected)
    (seg / "SOUL.md").write_text("# SOUL.md\n\n```\n" + BASE_SOUL, encoding="utf-8")
    res_unclosed_soul = validator.validate_segment(seg, check_git=False)
    assert not res_unclosed_soul.ok
    assert any(f.category == "missing_section" for f in res_unclosed_soul.findings)

    # Properly closed 3-backtick fence followed by placeholder catches placeholder
    soul_closed = BASE_SOUL + "\n```md\ncode line\n```\n<after_fence>\n"
    (seg / "SOUL.md").write_text(soul_closed, encoding="utf-8")
    res_closed = validator.validate_segment(seg, check_git=False)
    assert any(
        f.category == "unfilled_placeholder" and f.file == "SOUL.md"
        for f in res_closed.findings
    )


def test_validator_dangling_symlink_empty_section_and_placeholder_precision(
    tmp_path: Path,
) -> None:
    dangling = tmp_path / "dangling"
    dangling.symlink_to(tmp_path / "nonexistent")
    res_dangling = validator.validate_segment(dangling, check_git=False)
    assert not res_dangling.ok
    assert res_dangling.findings[0].category == "invalid_directory"

    seg = tmp_path / "seg"
    seg.mkdir()
    soul_clean_notes = (
        BASE_SOUL
        + "\n<!-- comment note -->\n"
        + "Reference: <https://example.com>\n"
        + "Constraint: latency < 2s and size > 5MB\n"
    )
    (seg / "SOUL.md").write_text(soul_clean_notes, encoding="utf-8")
    (seg / "MEMORY.md").write_text(BASE_MEMORY, encoding="utf-8")
    res_clean = validator.validate_segment(seg, check_git=False)
    assert res_clean.ok, res_clean.findings

    empty_sec_soul = BASE_SOUL.replace("## Calibration status\nfilled value", "## Calibration status\n   ")
    (seg / "SOUL.md").write_text(empty_sec_soul, encoding="utf-8")
    res_empty = validator.validate_segment(seg, check_git=False)
    assert any(
        f.category == "empty_section" and "Calibration status" in f.message
        for f in res_empty.findings
    )


def test_validator_git_check_fail_closed_and_template_bypass_scoped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A directory named _template outside docs/users/_template/ must NOT bypass git check
    sneaky = tmp_path / "docs" / "users" / "acme" / "_template"
    sneaky.mkdir(parents=True)
    (sneaky / "SOUL.md").write_text(BASE_SOUL, encoding="utf-8")
    (sneaky / "MEMORY.md").write_text(BASE_MEMORY, encoding="utf-8")
    assert not validator._is_repo_template_dir(sneaky.resolve())

    def fail_git(*args, **kwargs):
        raise OSError("git unavailable")

    monkeypatch.setattr(validator.subprocess, "run", fail_git)
    res = validator.validate_segment(sneaky, allow_template=True, check_git=True)
    assert not res.ok
    assert any(f.category == "git_check_failed" for f in res.findings)


def test_copied_templates_pass_after_filling_and_removing_memory_rules(
    tmp_path: Path,
) -> None:
    import re

    seg = tmp_path / "my-segment"
    seg.mkdir()
    soul_tpl = (ROOT / "docs/users/_template/SOUL.md").read_text(encoding="utf-8")
    mem_tpl = (ROOT / "docs/users/_template/MEMORY.md").read_text(encoding="utf-8")
    soul_filled = re.sub(r"<[^<>\r\n]+>", "sample value", soul_tpl)
    mem_no_rules = "# MEMORY.md\n\n" + mem_tpl[mem_tpl.index("## ") :]
    mem_filled = re.sub(r"<[^<>\r\n]+>", "sample entry", mem_no_rules)
    (seg / "SOUL.md").write_text(soul_filled, encoding="utf-8")
    (seg / "MEMORY.md").write_text(mem_filled, encoding="utf-8")
    res = validator.validate_segment(seg, check_git=False)
    assert res.ok, res.findings


def test_validator_reports_read_error_separately_from_invalid_utf8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seg = tmp_path / "seg"
    seg.mkdir()
    (seg / "SOUL.md").write_text(BASE_SOUL, encoding="utf-8")
    (seg / "MEMORY.md").write_text(BASE_MEMORY, encoding="utf-8")

    real_open = validator.os.open

    def deny_soul(path, flags):
        if Path(path).name == "SOUL.md":
            raise PermissionError(13, "Permission denied")
        return real_open(path, flags)

    monkeypatch.setattr(validator.os, "open", deny_soul)
    res = validator.validate_segment(seg, check_git=False)
    assert not res.ok
    assert any(f.category == "read_error" and f.file == "SOUL.md" for f in res.findings)


def _load_script_module(name: str, rel_path: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_integration_probe_jsonl_parsers_preserve_unicode_separators() -> None:
    import json

    opencode_probe = _load_script_module(
        "opencode_native_probe", "tests/integration/opencode_native_probe.py"
    )
    copilot_probe = _load_script_module(
        "copilot_controlled_probe", "tests/integration/copilot_controlled_probe.py"
    )

    event_one = {"type": "log", "text": "a\u2028b\u2029c\u0085d\x0be\x0cf"}
    event_two = {"type": "done", "text": "ok"}
    raw_opencode = (
        json.dumps(event_one, ensure_ascii=False)
        + "\r\n   \t  \n"
        + json.dumps(event_two, ensure_ascii=False)
        + "\n"
    )
    assert opencode_probe.parse_jsonl(raw_opencode) == [event_one, event_two]
    with pytest.raises(json.JSONDecodeError):
        opencode_probe.parse_jsonl("{not-json\n")
    with pytest.raises(ValueError, match="Expected JSON object"):
        opencode_probe.parse_jsonl("123\n")

    raw_copilot = (
        "diagnostic prefix line\r\n"
        + "  {\"ignored\": true}\n"
        + json.dumps(event_one, ensure_ascii=False)
        + "\r\n"
        + "non-json notice\n"
        + json.dumps(event_two, ensure_ascii=False)
        + "\n"
    )
    assert copilot_probe.parse_json_events(raw_copilot) == [event_one, event_two]
    with pytest.raises(json.JSONDecodeError):
        copilot_probe.parse_json_events("{bad\n")

