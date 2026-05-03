---
title: "Matt Pocock Skill Selection for DeepSeek + GPT Reviewer"
created: "2026-05-01"
updated: "2026-05-01"
status: reviewed
type: llm-wiki
tags: [llm-wiki, matt-pocock, skills, deepseek, review, opencode]
source: "https://github.com/mattpocock/skills (README, selected skills as of 2026-05-01)"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: medium
---

# Matt Pocock Skill Selection for DeepSeek + GPT Reviewer

> Select minimal skills from Matt Pocock's skills repository that map directly to SCAFFOLD's DeepSeek and GPT Reviewer workflows. NOT wholesale import.

## Source Repository Facts

| Attribute | Value |
|-----------|-------|
| Repository | https://github.com/mattpocock/skills |
| License | MIT |
| Decision | **Selective adoption** — 6 skills out of the collection, mapped to specific agent workflows |

## Selected Skills (6 of N)

### 1. `grill-me` — DeepSeek Pre-Implementation

**Purpose:** Stress-test assumptions before writing code. DeepSeek asks clarifying questions.

**SCAFFOLD mapping:**

| grill-me Step | DeepSeek Behavior |
|---------------|-------------------|
| Identify ambiguous requirements | If task description is unclear, DeepSeek stops and asks Cipher |
| List assumptions | DeepSeek includes "Assumptions" section in output before code |
| Edge cases | DeepSeek enumerates edge cases before implementing |

**Applied in:** `deepseek-coder.md` — "Brain/clarify/grill for ambiguity"

### 2. `grill-with-docs` — DeepSeek Context-Aware Implementation

**Purpose:** Read existing codebase/docs before implementing, to avoid breaking existing patterns.

**SCAFFOLD mapping:**

| grill-with-docs Step | DeepSeek Behavior |
|----------------------|-------------------|
| Read AGENTS.md | Mandatory execution contract step 1 |
| Read relevant docs | Mandatory before any change |
| Use repomix context | If provided as read-only input, use it |
| Learn codebase patterns | Match existing conventions |

**Applied in:** `deepseek-coder.md` — execution contract + "Use provided repomix context"

### 3. `tdd` — DeepSeek Test-Driven Development

**Purpose:** Write tests before implementation (RED → GREEN → REFACTOR).

**SCAFFOLD mapping:**

| tdd Step | DeepSeek Behavior |
|----------|-------------------|
| RED: write failing test | For new features with test expectations |
| GREEN: implement to pass | Minimal implementation that passes |
| REFACTOR: clean up | After green, refactor for quality |

**Applied in:** `deepseek-coder.md` — "TDD/diagnose loop if applicable"

### 4. `diagnose` — DeepSeek Bug-Fix Workflow

**Purpose:** Systematic debugging: reproduce → isolate → fix → verify.

**SCAFFOLD mapping:**

| diagnose Step | DeepSeek Behavior |
|---------------|-------------------|
| Understand the symptom | Read error logs, user reports |
| Reproduce | Create minimal reproduction |
| Isolate root cause | Binary search / hypothesis testing |
| Fix | Surgical fix, no scope creep |
| Verify | Re-run tests, confirm fix |

**Applied in:** `deepseek-coder.md` — "TDD/diagnose loop"

### 5. `improve-codebase-architecture` — DeepSeek Refactoring Guide

**Purpose:** Safe refactoring: extract, rename, restructure without breaking.

**SCAFFOLD mapping:**

| improve-architecture Step | DeepSeek Behavior |
|---------------------------|-------------------|
| Understand current architecture | Read structure + repomix context |
| Identify improvement | Extract: deduplicate; Rename: clarify; Restructure: decouple |
| Verify no behavior change | Tests pass, no side effects |

**Applied in:** `deepseek-coder.md` — "Keep changes minimal, safe, and aligned"

### 6. `zoom-out` — GPT Reviewer Code Review

**Purpose:** See the big picture: does this change fit the system architecture?

**SCAFFOLD mapping:**

| zoom-out Step | GPT Reviewer Behavior |
|---------------|-----------------------|
| System context | Check the change in context of the whole codebase |
| Architecture fit | Does this drift from the existing architecture? |
| Long-term maintainability | Will this create technical debt? |

**Applied in:** `chatgpt-reviewer.md` — "Review architecture drift, missing tests"

## Skills NOT Selected

| Skill | Reason for Skipping |
|-------|---------------------|
| `write-readable-code` | Already covered by DeepSeek's "typed clean code" rule |
| `create-pull-request` | Cipher handles PR workflow via GSD |
| `write-ts-types` | SCAFFOLD is not TypeScript-centric; Python/FastAPI is primary |
| `write-docs` | Covered by Documentation Specialist role |
| `write-rfc` | Covered by GSD spec-phase / discuss-phase |
| `get-buy-in` | Out of scope for technical agents |

## Source

- *Source:* https://github.com/mattpocock/skills (README, selected skill files)
- *License:* MIT
- *Date retrieved:* 2026-05-01

## Related Notes

- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
- [[ecc-to-scaffold-workflows]] — ECC ritual conversion
- [[DEEPSEEK_ROLE_CONTRACT]] — DeepSeek role definitions (annex references these skills)
