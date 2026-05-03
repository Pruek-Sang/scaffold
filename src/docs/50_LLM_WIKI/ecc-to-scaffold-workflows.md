---
title: "ECC-to-SCAFFOLD Workflow Conversion"
created: "2026-05-01"
updated: "2026-05-01"
status: reviewed
type: llm-wiki
tags: [llm-wiki, ecc, workflow, ritual, opencode]
source: "https://github.com/affaan-m/everything-claude-code (README, workflow docs as of 2026-05-01)"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: high
---

# ECC-to-SCAFFOLD Workflow Conversion

> Selective adoption of ECC (everything-claude-code) rituals into SCAFFOLD's Agent OS — NOT wholesale import.

## Source Repository Facts

| Attribute | Value |
|-----------|-------|
| Repository | https://github.com/affaan-m/everything-claude-code |
| License | MIT |
| Scope | Massive collection of Claude Code workflows, prompts, and rituals |
| Decision | **Do NOT install or clone wholesale.** Convert 4 core rituals into SCAFFOLD-specific workflow rules. |

## Adopted Rituals: Brain → Plan → Execute → Review

ECC's core methodology centers on a before/after workflow. SCAFFOLD maps this to the existing GSD cycle plus our Agent OS:

### Ritual 1: Brain (CLARIFY before acting)

**ECC original:** Before any code change, think through requirements & constraints.

**SCAFFOLD mapping:**

| ECC Step | SCAFFOLD Equivalent |
|----------|---------------------|
| Brain / Clarify | Cipher analyzes task → selects role from Routing Decision Tree (DEEPSEEK_ROLE_CONTRACT.md §2) |
| Check ambiguity threshold | If >1 possible interpretation, DeepSeek MUST stop and ask Cipher for clarification |
| Surface assumptions | DeepSeek lists assumptions before writing code |

**Implementation in agent configs:**

- DeepSeek-coder.md: "Brain/clarify/grill for ambiguity before editing"
- ChatGPT-reviewer.md: "Check whether DeepSeek followed Brain→Plan→Execute→Review"

### Ritual 2: Plan (STRUCTURE before execution)

**ECC original:** Break work into tasks, define success criteria.

**SCAFFOLD mapping:**

| ECC Step | SCAFFOLD Equivalent |
|----------|---------------------|
| Plan | For GSD phases: `discuss-phase` → `plan-phase` → `execute-phase` |
| Task breakdown | For non-GSD tasks: Cipher decomposes in prompt, DeepSeek confirms before coding |
| Success criteria | Verification policy in DEEPSEEK_ROLE_CONTRACT.md §6 |

**Implementation in agent configs:**

- DeepSeek-coder.md: "Plan before edit — confirm task breakdown with Cipher"

### Ritual 3: Execute (CODE with discipline)

**ECC original:** Implement with testing, type safety, no shortcuts.

**SCAFFOLD mapping:**

| ECC Step | SCAFFOLD Equivalent |
|----------|---------------------|
| Write code | DeepSeek in designated role per DEEPSEEK_ROLE_CONTRACT.md |
| Use types | DeepSeek execution contract: explicit typing when possible |
| No placeholders | Forbidden per AGENTS.md + DeepSeek contract |
| Test while coding | Syntax gate + review gate + role-appropriate verification |

### Ritual 4: Review (VERIFY before delivery)

**ECC original:** Two-stage review: spec compliance → code quality.

**SCAFFOLD mapping:**

| ECC Step | SCAFFOLD Equivalent |
|----------|---------------------|
| Spec compliance | ChatGPT reviewer checks: completeness, logic, standards |
| Code quality | ChatGPT reviewer checks: robustness, performance, security |
| Evidence-based verdict | Structured PASS/FAIL with issue list |

## Rejected ECC Patterns

| ECC Feature | Rejection Reason |
|-------------|------------------|
| Wholesale `CUSTOM.md` injection | SCAFFOLD uses per-agent config files, not a single custom.md |
| Claude Code-specific hooks | SCAFFOLD uses OpenCode — different CLI, different hooks |
| MCP server scripts (Python/JS) | SCAFFOLD builds MCP in `src/ai/mcp/` when needed — not wholesale |
| 100+ file install | Overhead not justified for SCAFFOLD's current phase 0 |

## Source

- *Source:* https://github.com/affaan-m/everything-claude-code (README, workflow docs)
- *License:* MIT
- *Date retrieved:* 2026-05-01

## Related Notes

- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
- [[matt-pocock-skill-selection]] — Matt Pocock skill mapping
- [[DEEPSEEK_ROLE_CONTRACT]] — DeepSeek role definitions (annex references ECC rituals)
