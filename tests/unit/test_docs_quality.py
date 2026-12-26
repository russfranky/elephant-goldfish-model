# SPDX-License-Identifier: Apache-2.0

"""Unit tests enforcing documentation hierarchy, completeness, and hygiene."""

from __future__ import annotations

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[2]

EXPECTED_SKILL_PAGE_HEADINGS = [
    "What it does",
    "When to use it",
    "What you get",
    "Example",
    "Full instructions",
]


def _extract_headings(path: Path) -> list[tuple[int, int, str]]:
  """Return (line_no, level, text) outside YAML frontmatter and code fences."""
  lines = path.read_text(encoding="utf-8").splitlines()
  headings: list[tuple[int, int, str]] = []
  in_frontmatter = False
  fence_char = ""
  fence_len = 0
  for lineno, line in enumerate(lines, start=1):
    if lineno == 1 and line.strip() == "---":
      in_frontmatter = True
      continue
    if in_frontmatter:
      if line.strip() == "---":
        in_frontmatter = False
      continue
    stripped = line.lstrip()
    fence_match = re.match(r"^(`{3,}|~{3,})", stripped)
    if fence_match:
      marker = fence_match.group(1)
      if not fence_char:
        fence_char = marker[0]
        fence_len = len(marker)
      elif (
          marker[0] == fence_char
          and len(marker) >= fence_len
          and stripped[len(marker):].strip() == ""
      ):
        fence_char = ""
        fence_len = 0
      continue
    if fence_char:
      continue
    match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
    if match:
      headings.append((lineno, len(match.group(1)), match.group(2)))
  return headings


def test_no_skipped_heading_levels() -> None:
  """Verifies core human docs never skip heading levels (WCAG navigation)."""
  targets = [
      ROOT / "README.md",
      ROOT / "CONTRIBUTING.md",
      ROOT / "SECURITY.md",
      ROOT / "TESTING.md",
      ROOT / "ACCESSIBILITY.md",
      ROOT / "AGENTS.md",
      ROOT / "scripts" / "README.md",
      ROOT / "resources" / "README.md",
      ROOT / "site" / "README.md",
      *sorted((ROOT / "docs").glob("*.md")),
      *sorted((ROOT / "docs" / "site").rglob("*.md")),
  ]
  violations: list[str] = []
  for path in targets:
    headings = _extract_headings(path)
    if not headings:
      continue
    prev_level = headings[0][1]
    for lineno, level, title in headings[1:]:
      if level > prev_level + 1:
        rel = path.relative_to(ROOT).as_posix()
        violations.append(
            f"{rel}:{lineno}: H{prev_level} -> H{level} ({title})"
        )
      prev_level = level
  assert not violations, "Skipped heading levels:\n" + "\n".join(violations)


def test_resources_readme_lists_all_agents_and_standards() -> None:
  """Verifies resources/README.md indexes every persona and standard file."""
  text = (ROOT / "resources" / "README.md").read_text(encoding="utf-8")
  agents = sorted((ROOT / "agents").glob("*.md"))
  assert len(agents) == 11
  for agent_path in agents:
    assert agent_path.name in text, (
        f"resources/README.md missing agent file: {agent_path.name}"
    )
    meta = yaml.safe_load(
        agent_path.read_text(encoding="utf-8").split("---", 2)[1]
    )
    name = meta["name"]
    assert name in text, (
        f"resources/README.md missing agent subagent name: {name}"
    )

  standards = sorted((ROOT / "resources" / "document_standards").glob("*.md"))
  assert len(standards) == 5
  for std_path in standards:
    assert std_path.name in text, (
        f"resources/README.md missing standard file: {std_path.name}"
    )


def test_docs_index_uses_diataxis_and_glossary() -> None:
  """Verifies docs/index.md has Diátaxis quadrants, glossary, and no dupes."""
  text = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
  for marker in (
      "Tutorials",
      "How-to",
      "Reference",
      "Explanation",
      "## Core terminology",
  ):
    assert marker in text, f"docs/index.md missing {marker!r}"
  assert "## Documentation & Guides" not in text, (
      "docs/index.md should not duplicate the top Diátaxis map"
  )


def test_llms_txt_has_agent_instructions_and_optional_section() -> None:
  """Verifies root llms.txt includes agent instructions and Optional index."""
  text = (ROOT / "llms.txt").read_text(encoding="utf-8")
  assert "## Instructions for AI Agents" in text
  assert "## Optional" in text


def test_site_skill_pages_follow_section_contract() -> None:
  """Verifies docs/site/skills/*.md omit H1 and keep exact 5 H2 headings."""
  pages = sorted((ROOT / "docs" / "site" / "skills").glob("*.md"))
  assert len(pages) == 8
  for page in pages:
    headings = _extract_headings(page)
    h1s = [title for _, level, title in headings if level == 1]
    assert not h1s, f"{page.name}: body must not contain H1 headings: {h1s}"
    h2s = [title for _, level, title in headings if level == 2]
    assert h2s == EXPECTED_SKILL_PAGE_HEADINGS, (
        f"{page.name}: expected H2s {EXPECTED_SKILL_PAGE_HEADINGS}, got {h2s}"
    )


def test_docs_hygiene_no_hardcoded_tmp_or_stale_muse_count() -> None:
  """Verifies no hardcoded /tmp scratch paths and current Muse wording."""
  for rel in ("TESTING.md", "site/README.md"):
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert "/tmp/" not in text, f"{rel} contains hardcoded /tmp/ scratch path"
  muse_text = (ROOT / "docs" / "muse.md").read_text(encoding="utf-8")
  assert "The plugin validates with all seven skills" not in muse_text
