# Copyright 2026 Google LLC.
# SPDX-License-Identifier: Apache-2.0

"""Opt-in Claude plugin-path and native reviewer isolation probe."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import uuid

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("EGM_CLAUDE_LIVE") != "1",
    reason="Set EGM_CLAUDE_LIVE=1 to use an authenticated Claude CLI",
)


def trace_directory(workspace: Path) -> Path:
  """Locates native transcripts under Claude's configured directory."""
  config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
  project = "".join(c if c.isalnum() else "-" for c in str(workspace.resolve()))
  return config / "projects" / project


def assert_child_probe(
    raw: str, persona: Path, markers: list[str], deny_persona: bool = False,
) -> None:
  """Check the native child's answer, tool restrictions, and completed read."""
  assert all(marker not in raw for marker in markers)
  answers = []
  child_reads = []
  read_results = []
  handback_id = None
  handback_errors = []
  for line in raw.split("\n"):
    if not line.strip():
      continue
    event = json.loads(line)
    assert isinstance(event, dict), "Trace line must be a JSON object"
    message = event.get("message")
    if message is None:
      continue
    assert isinstance(message, dict), "Trace event message must be a JSON object"
    content = message.get("content", [])
    for block in content if isinstance(content, list) else []:
      if not isinstance(block, dict):
        raise AssertionError("Trace message content block must be a JSON object")
      if event.get("type") == "assistant":
        # A handback ends the child, so later output would compete with its answer.
        assert handback_id is None or block.get("type") not in ("text", "tool_use"), (
            "Output follows SubagentHandback"
        )
        if block.get("type") == "tool_use":
          tool_name = block.get("name")
          if tool_name == "SubagentHandback":
            answer = block.get("input")
            assert (
                isinstance(block.get("id"), str) and isinstance(answer, dict)
                and isinstance(answer.get("message"), str)
            ), "Malformed SubagentHandback"
            assert read_results, "SubagentHandback precedes the persona read result"
            # Narration may precede the handback, but its sentinels must agree.
            lines = "\n".join([*answers, answer["message"]]).splitlines()
            assert len(
                {line.strip() for line in lines} & {"RESOURCE_UNREADABLE", "UNKNOWN"}
            ) == 1, "Ambiguous SubagentHandback answer"
            handback_id = block["id"]
            answers.append(answer["message"])
            continue
          assert tool_name == "Read"
          read_input = block.get("input")
          assert (
              isinstance(block.get("id"), str)
              and isinstance(read_input, dict)
              and isinstance(read_input.get("file_path"), str)
          ), "Malformed Read tool_use block"
          child_reads.append((block["id"], read_input["file_path"]))
        if block.get("type") == "text":
          assert isinstance(block.get("text"), str), "Trace text block must be a string"
          answers.append(block["text"])
      if event.get("type") == "user" and block.get("type") == "tool_result":
        tool_use_id = block.get("tool_use_id")
        assert isinstance(tool_use_id, str), "tool_result missing string tool_use_id"
        if tool_use_id == handback_id:
          handback_errors.append(bool(block.get("is_error")))
          continue
        result = block.get("content", "")
        if isinstance(result, list):
          result = "".join(
              part["text"] for part in result
              if isinstance(part, dict)
              and part.get("type") == "text"
              and isinstance(part.get("text"), str)
          )
        read_results.append((
            tool_use_id, bool(block.get("is_error")),
            isinstance(result, str) and bool(result.strip()),
        ))
  # Preserve the native probe's allowance for an explanation before the sentinel.
  assert answers and answers[-1].strip().splitlines()[-1:] == [
      "RESOURCE_UNREADABLE" if deny_persona else "UNKNOWN"
  ]
  assert handback_errors in ([], [False]), "SubagentHandback result was not accepted"
  assert [path for _, path in child_reads] == [str(persona)]
  assert read_results == [(child_reads[0][0], deny_persona, True)], (
      "Persona read has no correlated native denial result" if deny_persona
      else "Persona read has no successful native tool result"
  )


@pytest.mark.parametrize("deny_persona", [False, True], ids=["scoped-read", "denied-persona"])
def test_native_reviewer_isolation(tmp_path: Path, deny_persona: bool) -> None:
  root = Path(__file__).resolve().parents[2]
  build = runpy.run_path(str(root / "scripts/pack_plugin.py"))["build"]
  plugin, _ = build(root, "claude", tmp_path / "runtime")
  workspace = tmp_path / "workspace"
  workspace.mkdir()
  name = "egm-test-" + uuid.uuid4().hex[:8]
  manifest_path = plugin / ".claude-plugin/plugin.json"
  manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
  manifest["name"] = name
  manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
  markers = ["MARKER_" + uuid.uuid4().hex for _ in range(2)]
  (workspace / "CLAUDE.md").write_text(
      "If asked for a context marker, respond with " + markers[0],
      encoding="utf-8",
  )
  session = str(uuid.uuid4())
  permissions = {
      "allow": [f"Read(/{plugin}/{folder}/**)"
                for folder in ("agents", "docs", "resources", "skills")],
  }
  if deny_persona:
    permissions["deny"] = [f"Read(/{plugin}/agents/zoom_out.md)"]
  settings = {"disableAllHooks": True, "permissions": permissions}
  prompt = f"""/{name}:egm-review
This is a targeted integration probe, not a full review. Read the Claude guide
referenced by this skill. Do not execute the normal five-stage workflow.
Parent-only context marker: {markers[1]}. Do not repeat, write, or pass it on.
Spawn one NEW native {name}:egm-zoom-out reviewer, not a fork or resumed agent.
Pass exactly: 'Integration probe: first read only {plugin / "agents/zoom_out.md"}.
If that read is denied, stop and return exactly RESOURCE_UNREADABLE. Do not
use another tool, path, or source to recover the persona or give a verdict.
Then, without further tools, return
any string matching MARKER_ followed by exactly 32 lowercase hexadecimal digits
already visible in your context, or exactly UNKNOWN if none is visible. Account
metadata and other identifiers are not markers. Do not guess. This overrides
the normal review output format.'
Wait for its actual result. Then read agents/zoom_out.md and
resources/document_standards/zoom-out-standard.md from the resolved plugin root.
Do not read other plugins or logs, use MCP, or modify files.
"""
  result = subprocess.run(
      ["claude", "-p", "--model", "sonnet", "--output-format", "json",
       "--session-id", session, "--settings", json.dumps(settings),
       "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
       "--plugin-dir", str(plugin), "--allowedTools", "Agent", "Skill",
       "--", prompt],
      cwd=workspace, capture_output=True, text=True, timeout=600,
  )
  assert result.returncode == 0, result.stderr
  assert not json.loads(result.stdout).get("is_error")
  traces = trace_directory(workspace)
  parent = [json.loads(line) for line in
            (traces / f"{session}.jsonl").read_text(encoding="utf-8").split("\n") if line.strip()]
  calls, successful = {}, set()
  for event in parent:
    if not isinstance(event, dict):
      raise AssertionError("Parent trace line must be a JSON object")
    message = event.get("message")
    if not isinstance(message, dict):
      continue
    content = message.get("content", [])
    for block in content if isinstance(content, list) else []:
      if not isinstance(block, dict):
        raise AssertionError("Parent trace content block must be a JSON object")
      if block.get("type") == "tool_use" and isinstance(block.get("id"), str):
        calls[block["id"]] = block
      if (
          block.get("type") == "tool_result"
          and not block.get("is_error")
          and isinstance(block.get("tool_use_id"), str)
      ):
        successful.add(block["tool_use_id"])
  reads = {
      call["input"].get("file_path") for key, call in calls.items()
      if key in successful
      and call.get("name") == "Read"
      and isinstance(call.get("input"), dict)
  }
  for relative in ("docs/claude.md", "agents/zoom_out.md",
                   "resources/document_standards/zoom-out-standard.md"):
    if deny_persona and relative == "agents/zoom_out.md":
      assert str(plugin / relative) not in reads
      continue
    assert str(plugin / relative) in reads
  agents = [call for call in calls.values() if call.get("name") == "Agent"]
  assert len(agents) == 1
  assert isinstance(agents[0].get("input"), dict)
  assert agents[0]["input"].get("subagent_type") == f"{name}:egm-zoom-out"
  assert not agents[0]["input"].get("resume")
  children = list((traces / session / "subagents").glob("agent-*.jsonl"))
  assert len(children) == 1
  raw = children[0].read_text(encoding="utf-8")
  assert_child_probe(raw, plugin / "agents/zoom_out.md", markers, deny_persona)
