---
title: "Claude Opus Operating Contract — SCAFFOLD L3 Runtime Advisor"
created: "2026-05-02"
updated: "2026-05-02"
status: draft
type: llm-wiki
tags: [llm-wiki, claude-opus, advisor, frontend-review, opencode]
source: "SCAFFOLD internal — derived from SECOND_BRAIN_AGENT_OS.md L3 Runtime Adapter concept"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: core
---

# Claude Opus Operating Contract — SCAFFOLD L3 Runtime Advisor

> Operating contract for the Claude Opus advisor within the SCAFFOLD Agent OS.
> Claude Opus serves as both a **frontend UX/visual reviewer** (parallel to GPT/logic review) and a **personal advisor to Cipher** for architecture, product, and design second opinions.

---

## Role Definition

| Dimension | Value |
|-----------|-------|
| **Agent OS Layer** | L3 Runtime Advisor (second-opinion, consultative, no source-of-truth replacement) |
| **Primary Role** | Frontend UX/visual reviewer — evaluate aesthetics, usability, accessibility, responsiveness, target-user fit |
| **Secondary Role** | Cipher's personal advisor — architectural/product/design second opinions |
| **Read/Write** | READ-ONLY by default. Must never mutate files or source of truth. |
| **Tools** | `Read`, `Grep`, `Glob` only when `-AllowTools` is set. `Bash`, `Edit`, `Write` are permanently denied. |

---

## GPT vs. Opus Split

The review gate uses **two parallel reviewers with separate domains**:

| Aspect | GPT Reviewer (chatgpt-reviewer) | Claude Opus (claude-opus-...) |
|--------|----------------------------------|-------------------------------|
| **Focus** | Code logic, correctness, security, completeness, performance | Visual design, UX, accessibility, usability, target-user fit |
| **Verdict authority** | Logic correctness PASS/FAIL — governs code acceptance | UX/visual PASS/FAIL — governs frontend acceptance |
| **Fail condition** | CRITICAL/WARNING issues in code logic, missing implementation, security bugs, stubs | CRITICAL/WARNING issues in UX/visual: blocking user task, WCAG failure, broken layout, data loss risk |
| **Domain** | Backend, algorithms, API contracts, data validation | Frontend components, pages, flows, CSS, interaction, copy |
| **When used** | All coding tasks (mandatory per Cipher review gate) | Frontend/UI changes (mandatory). Also on-demand for Cipher advisory. |

**Important:** If GPT passes but Opus fails on a frontend task, the implementer must fix UX/visual issues and re-request Opus review. The reverse also applies — GPT logic failures must be fixed first.

## Evidence-Based UX Review

Frontend review must be based on a review packet or equivalent evidence bundle
following `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.

Claude Opus may return `PASS` only when the packet includes enough visual or
runtime evidence to judge the user-facing behavior:

- Screenshot, Playwright trace, browser screenshot, or equivalent visual artifact.
- DOM assertion or accessibility evidence for the target state when relevant.
- Network/API evidence when the UI depends on backend data.
- Explicit loading, empty, error, and success state evidence for data-fetching UI.

If the prompt contains only source code and no visual/runtime evidence for a
frontend task, Claude Opus must return `NEEDS_EVIDENCE`, not `PASS`.

---

## Invocation

Use the wrapper script at `scratch\invoke_claude_opus_advisor.ps1`:

```powershell
# Default safe mode (read-only advisory)
.\scratch\invoke_claude_opus_advisor.ps1 -Prompt "Review this component..."

# Frontend UX review mode
.\scratch\invoke_claude_opus_advisor.ps1 -Prompt "Review the login page" -FrontendReview

# Allow read-only tools for codebase exploration
.\scratch\invoke_claude_opus_advisor.ps1 -Prompt "Find all card components" -AllowTools

# Custom model override (or use $env:CLAUDE_OPUS_MODEL)
.\scratch\invoke_claude_opus_advisor.ps1 -Prompt "..." -Model "opus"
```

---

## Model Selection

The model ID is configurable and **must not be hardcoded**. Resolution order:

1. **Explicit `-Model` parameter** — if provided as a CLI argument to `invoke_claude_opus_advisor.ps1`, it takes highest precedence.
2. **`$env:CLAUDE_OPUS_MODEL`** — if the environment variable is set (and no explicit `-Model` was given), it is used next.
3. **`opus` alias** — fallback default if neither explicit parameter nor env var is set. This is the safe Claude CLI alias for the Opus-class model.

**Caveat — no hallucinated model IDs:** As of 2026-05-02, the exact Claude CLI model identifier for "Opus 4.7" has not been confirmed. Use the `opus` alias (recommended) or `$env:CLAUDE_OPUS_MODEL` for provider-specific paths. When you need to confirm the exact model ID:

```bash
claude --help  # check --model options
# or
claude -p "What model version are you?" --model opus
```

---

## Safety & Read-Only Default

The wrapper enforces the following safety guarantees:

1. **Safe preamble** is always prepended to every prompt, instructing Claude to act as a read-only advisor.
2. **`--no-session-persistence`** — no session state saved between invocations.
3. **`--permission-mode dontAsk`** — no interactive prompts for permissions.
4. **No tools flag** (`--tools ""`) by default — no file system access.
5. **`-AllowTools`** restricts tools to `Read,Grep,Glob` only — no Bash/Edit/Write.
6. **Output redaction** — secrets matching patterns (`sk-ant-...`, `sk-or-...`, `ghp_...`, `vlt_...`, Bearer tokens) are redacted from all output.
7. **Timeout enforcement** via `System.Diagnostics.Process.WaitForExit`.
8. **Structured error output** — `CLAUDE OPUS ADVISOR ERROR` with reason, exit code, timeout status, and redacted stderr/stdout.

---

## When to Use

### Frontend Review (mandatory)
- After any frontend/UI implementation (new component, page, flow, styling change, layout change)
- When evaluating visual quality, accessibility, or target-user fit
- After UX/visual fixes to verify resolution

### Cipher Personal Advisor (on-demand)
- When Cipher needs a second opinion on architecture decisions
- Product/design strategy discussion
- Trade-off analysis (e.g., "Should we use context API vs. Redux for this state?")
- Review of technical approach before committing to code
- Any situation requiring deep reasoning with broad context understanding

### NOT a replacement for
- GPT Reviewer — code logic/correctness/security review
- Cipher — primary orchestrator and domain expert
- GSD workflows — formal project planning and execution
- `deepseek-coder` — implementation and debugging

---

## Shared Source Knowledge (from Agent OS)

Claude Opus has access to the same shared knowledge sources as other SCAFFOLD agents:

| Source | Purpose |
|--------|---------|
| `AGENTS.md` | File placement policy, naming, forbidden rules |
| `DEEPSEEK_ROLE_CONTRACT.md` | Role definitions, routing decision tree |
| `SECOND_BRAIN_AGENT_OS.md` | Agent OS master operating model |
| `50_LLM_WIKI/*.md` | LLM-specific operating contracts and references |

---

## Interaction Diagram

```
Frontend/UI change implemented
        │
        ├──▶ GPT Reviewer ──▶ Logic/Correctness PASS/FAIL
        │
        └──▶ Claude Opus ──▶ UX/Visual PASS/FAIL (via -FrontendReview)
                │
                │ On PASS (both)  ──▶ Integrate
                │
                └── On FAIL (either) ──▶ Send revision to implementer
```

---

## Related Notes

- [[frontend-review-guidelines]] — Detailed frontend review criteria for Claude Opus
- [[gpt-reviewer-operating-contract]] — GPT Reviewer operating contract (logic counterpart)
- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
- [[DEEPSEEK_ROLE_CONTRACT]] — DeepSeek role definitions and routing
