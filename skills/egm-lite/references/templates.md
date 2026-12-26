# EGM-Lite Artifact & Response Templates

Canonical formatting templates for artifacts and chat gates referenced by
[SKILL.md](../SKILL.md).

## `egm_lite_checklist.md` Template (Section 2A)

```markdown
# EGM-Lite Checklist: <Task Title>

**Review Baseline:** `<starting-commit-or-non-git-snapshot>`
**Pre-Existing Unrelated Changes:** `<list or None>`

## Targets & Tasks

- [ ] [<file.py>](file:///path/to/file.py#L10-L25) — <brief rationale>
- [ ] Run `<test command>` to verify <behavior>

## Deferred Empirical Tests & Unverified Risks

- [ ] `[⏳ ACK]` <empirical test or boundary check> (omit section if none)

## Pre-Review Exclusions

- <user-agreed exclusion recorded during critique/planning, or None>

## Accepted CONTEST Rationales

- <finding summary — concrete evidence why current code/spec is correct, or None>

---

### 🔍 Assumption Lifecycle Legend:
- `[⚠️ UNVERIFIED]`: Siloed external contract. Requires indisputable evidence to verify.
- `[⏳ ACK]`: Acknowledged assumption. Factual evidence unavailable; risk accepted and opaque-box empirical test strictly scheduled.
```

When re-reviewing after Section 5 spec triage, omit or remove any existing
`**Spec Review Status:**` line whenever tasks change. After a clean spec
review `[✅ LGTM]` (or all findings contested/dismissed), stamp:

`**Spec Review Status:** Verified [✅ LGTM]`

## `egm_lite_alternatives.md` Template (Section 1)

Use only when multiple viable approaches exist; omit for single-path or trivial
tasks. Link the artifact in chat without discussing alternatives inline.

```markdown
> **BLUF:** <recommended option in plain English and primary trade-off.>

---

## Alternatives Considered

### Option A: <Name>
- **Pros:** ...
- **Cons / Risks:** ...

### Option B: <Name>
- **Pros:** ...
- **Cons / Risks:** ...
```

## Chat `> **BLUF:**` Gate Templates

Every `> **BLUF:**` is one plain-English paragraph followed by `---`, without
raw IDs, code literals, or line links inside the blockquote.

### Graceful Recovery Advisory

```markdown
> **BLUF:** **[State Advisory]** Cannot execute <action> in <state>. Recommended action: <valid_command>.

---

<Brief guidance listing valid next commands.>
```

### Section 5 Findings Triage

```markdown
> **BLUF:** **[🛠️ X FIX | 🛡️ Y CONTEST]** <Plain-English summary of triaged findings and recommended next command.>

---

### PROPOSE FIX
- `[1] [P0]` <Verified defect summary and proposed patch with clickable file/line link.>

### CONTEST
- `[2] [P3]` <Claim — concrete evidence why current code or spec is correct.>
```

### Section 5 Clean `[✅ LGTM]`

- **Spec Review**:
  `> **BLUF:** **[✅ LGTM]** <Plain-English confirmation that the checklist passed spec review and is ready to execute.>`
- **Diff Review**:
  `> **BLUF:** **[✅ LGTM]** <Plain-English confirmation that the diff passed review, followed by modified files and passing test targets.>`
