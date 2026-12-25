---
name: ai-learning-log
description: >
  Use when the user corrects an AI-generated assumption, design,
  or implementation, when the human gives an instruction or makes a
  choice that decides a design or implementation question, or when
  documenting a substantial AI-assisted development session.
  Ask for explicit approval before writing or updating learning records
  in docs/ai. Keep one immutable file per human decision in
  docs/ai/decisions/. Do not
  create decision files for decisions the LLM made alone. Do not log
  routine trivial changes or raw conversations.
---

# AI Learning Log

## Purpose

Capture reusable knowledge from AI-assisted development, and keep a
durable record of **what the human decided**.

Focus on:
- Human decisions: the problem, the options, the choice, the rationale, the impact
- User corrections to AI assumptions
- Incorrect technical reasoning
- Important implementation outcomes

Do not store complete conversations by default.

## Approval before writing (applies to all sections)

Read existing records as needed. Before creating or changing any
learning record, including a correction, decision, session summary,
status change, or cross-reference, follow these steps:

1. Preview each proposed entry in the user's language. Give its target
   file or proposed ID, the action (create, append, or update), and a
   concise summary of what would be recorded. Include related edits
   to older records in the preview.
2. Ask which entries to save and wait for an explicit answer. Batch
   related entries into one question, for example:
   “DEC-0004에 실행 방식 선택을, sessions.md에 검증 결과를 기록해도 될까요?
   둘 다, 결정만, 세션만, 또는 기록 생략 중에서 선택해 주세요.”
3. Write only the approved entries. Approval to implement, a technical
   decision, or a general “go ahead” about development does not authorize
   logging. Approval applies only to the previewed content for this task.
4. If approval is declined, unclear, or absent, skip unapproved writes.
   Continue authorized development independently. Ask again only for
   new entries or materially changed content. Create directories and
   reserve IDs only when writing approved records.

The rules below determine which records to propose. One approval covers
all selected entries in the preview, including any listed follow-up edits.

## 1. Before Relevant Development Work

1. Read relevant entries in docs/ai/corrections.md.
2. Search docs/ai/decisions/ (and the legacy docs/ai/decisions.md) for
   records that touch the area you are about to change. Start with
   `impact: foundation`, then `significant`, then `local`.
3. Identify which records apply to the current task.
4. Prefer `confirmed` decisions over historical suggestions.
   A record with `status: proposed` (legacy LLM-selected records) is
   not binding.
5. If a record conflicts with current requirements, surface the
   conflict before implementation. Do not silently follow or break it.

## 2. Record Corrections

When the user explicitly corrects AI reasoning or implementation:

Propose an entry for docs/ai/corrections.md containing:
- Date
- Topic
- Affected files or modules
- Original AI assumption or mistake
- User correction
- Root cause, if identifiable
- Generalizable prevention rule
- Status: proposed, confirmed, or superseded

Do not invent the user's rationale.

## 3. Record Decisions (one file per human decision)

### 3.1 When to write a decision record

Create a decision file **only** when the human decided. That means one
of these three cases:

1. **Instruction.** The human told you to do something that settles a
   design or implementation question (for example "publish the event
   to Kafka and process it in a consumer").
2. **Selection.** The human chose among options, in an option dialog
   or in free text, including a choice made from options you proposed.
3. **Override.** You recommended one option and the human decided on a
   different one. This is a selection, and `follows_llm_recommendation`
   is `no`.

**Do not create a decision file when:**
- You made the decision yourself and the human did not instruct,
  select, or override. Examples: an internal naming choice, a
  workaround you found, a detail you filled in while implementing,
  a recommendation the human has not answered.
- The human only said "go ahead" or "looks good" to work in general,
  without choosing something specific.
- The work was trivial: typo fixes, formatting, renames with no design
  meaning, pure Q&A, reading or explaining code.
- The human's approval is a reply to a single LLM recommendation and
  nothing else was in question. Record it only if the human states
  that they are deciding it, for example "yes, use that one".

Decisions you made alone still get traced, but not as decision files.
Put them under "Key decisions" in the docs/ai/sessions.md entry, marked
`llm`, and list any that need the human's confirmation under
"Unresolved". If the human later confirms or changes one, that
confirmation is a human decision and gets a decision file (3.5).

**Decisions made while implementing a planned action** are recorded in
that action's decisions.md (implementation-plan skill,
docs/ai/actions/ACT-NNNN-*/), not here. Write a DEC file only when the
human's decision changes a design record (a DEC-, a D-, or a rule in
architecture.md or db-schema.md), and link it from the action's
decisions.md.

One task may produce several records when the human made several
independent decisions. Do not bundle unrelated decisions in one file.
Propose eligible decisions even when code was also changed. A code
change alone is not a reason to propose a decision record.

### 3.2 Location, ID, and file name

- Folder: `docs/ai/decisions/`. Create it if missing.
- File: `DEC-NNNN-short-kebab-slug.md`, for example
  `DEC-0042-token-based-idempotency.md`.
- `NNNN` is a zero-padded sequence. Take the highest number among the
  files in the folder and the retired IDs listed in
  docs/ai/decisions/README.md, plus one. Never reuse or renumber an ID,
  even for a rejected, superseded, or retired record.
- The ID is the stable reference. Cite it from anywhere
  (code comments, docs, sessions.md, commit messages, other records)
  as `DEC-0042`.
- Preserve existing project decision IDs. On a fresh project with no
  records or retired IDs, start at `DEC-0001`. Treat missing log files
  as empty and create them only when recording a relevant entry.

### 3.3 Template

```markdown
---
id: DEC-0000
title: <short decision title>
date: YYYY-MM-DD
impact: foundation | significant | local
problem_raised_by: human | llm
decided_by: human
decision_kind: instruction | selection | override
follows_llm_recommendation: yes | no | none
status: confirmed | rejected | superseded
supersedes: []        # IDs this record replaces
superseded_by: []     # filled in later, see 3.5
related: []           # IDs, files, modules, requirements
---

# DEC-0000 · <title>

## Problem
<What had to be decided, and why. State who raised it in one clause,
for example "Raised by the user: ..." or "Found by the LLM while ...".>

## Options considered
| # | Option | Proposed by | Pros | Cons |
|---|---|---|---|---|
| 1 | ... | human / llm | ... | ... |
| 2 | ... | human / llm | ... | ... |

## LLM recommendation
<The option you recommended and why, or "None: the human instructed
directly". If the human chose differently, say so here.>

## Decision
<The option the human chose, and how: the dialog answer, the
instruction, or a quote of their words.>

## Rationale
<The human's reasons, quoted or closely paraphrased and attributed to
them. If they gave none, write "No reason given", then list the
tradeoffs you presented, labelled as the LLM's. Do not invent the
human's rationale.>

## Impact
- **Level:** foundation | significant | local
- **Why this level:** <one sentence>
- **Affected:** <components, files, other decisions>
- **Tradeoffs and follow-ups:** <accepted downsides, open questions>

## Status history
- YYYY-MM-DD · <status> · <who and what changed it>
```

### 3.4 Field rules

**Who decided.**
- `decided_by` is always `human`. A record exists only because the
  human decided, so there is no `llm` value.
- `decision_kind`: `instruction`, `selection`, or `override` (3.1).
- `follows_llm_recommendation`: `yes` if the human chose what you
  recommended, `no` if they chose something else, `none` if you had
  no recommendation (for example a direct instruction).
- `problem_raised_by`: `human` if the user stated or asked for the
  problem. `llm` if you found it (a gap, a conflict, an edge case)
  and brought it to the human.
- Never write a record without evidence in the conversation of the
  human's instruction or choice. Quote or cite it in Decision.
- `status`: `confirmed` by default. Use `rejected` when the human
  considered and turned down an option as a standalone decision that
  needs remembering. `superseded` is set later (3.5).

**Impact level.** Pick the highest level that applies.

| Level | Meaning | Examples |
|---|---|---|
| `foundation` | Decisions at the root of the spec or system. Reversing it means rework across the product. | Framework or language choice, core data model, consistency or idempotency strategy, the core domain flow |
| `significant` | Affects several parts of the system, but not the root. | A cross-cutting rule, an API convention, a shared module's contract, an error model |
| `local` | Affects a single unit, and can change without touching others. | One class's internal approach, a query, a naming or formatting choice in one module |

If unsure between two levels, take the higher one and say why in
"Why this level".

**Options.** List the options actually considered, including ones the
human proposed or rejected. Do not invent weak options to make the
choice look better. Rejected options stay in the table; that is the
point.

### 3.5 Immutability

A decision record is never deleted and its content is never rewritten.

Allowed edits to an existing record:
- Append a line to `Status history`.
- Update `status`, and fill `superseded_by`, when a later record
  replaces it.
- Fix a broken link or a typo that does not change meaning.

To change a decision, create a **new** record with its own ID,
list the old ID in `supersedes`, and explain what changed in Problem.
Then update the old record as described above. This applies only when
the human decides the change (3.1). If you think an old decision
should change, raise it with the human; do not write the new record
until they decide.
If a decision was wrong, record that in the new record, not by editing
the old one.

**Legacy records.** Records written before this rule may have
`selected_by: llm` and `status: proposed`. They are kept as they are.
When the human confirms one, write a new record with
`decision_kind: selection`, list the old ID in `related`, and add a
Status history line to the old record pointing at the new one.

## 4. Record Development Sessions

For substantial completed tasks, propose a short summary for
docs/ai/sessions.md containing:
- Date
- Task summary
- Relevant changed files
- Key decisions: links to human decision IDs (`DEC-NNNN`), plus the
  decisions you made alone, each marked `llm` with a one-line reason
- Verification performed
- Unresolved issues, including every `llm` decision that needs the
  human's confirmation
- Links to relevant corrections

Do not log every prompt or routine change.
A session summary does not replace decision records. Details of a
human choice belong in docs/ai/decisions/.

## 5. Maintenance Rules

- Append new records instead of silently rewriting history.
- Use stable IDs to reference records.
- Mark outdated decisions as superseded through a new record (3.5).
- Keep records concise and searchable. Use the frontmatter fields
  so that `grep -r "impact: foundation" docs/ai/decisions` works.
- Do not duplicate the same correction or decision unnecessarily.
  If a record already covers it, reference its ID instead.
- Never store credentials, tokens, secrets, or personal data.
- Explicitly identify confidential business information in the approval
  request before including it in a record.

## 6. Completion

When records are updated, report:
- Which decision files were added, by ID, with impact level, decision
  kind, and whether the human followed your recommendation
- Which decisions you made alone (in sessions.md, not as files), and
  which of them need the human's confirmation
- Why the information is reusable
- Whether new persistent project rules are needed
