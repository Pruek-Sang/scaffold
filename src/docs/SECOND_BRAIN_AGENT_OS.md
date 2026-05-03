# SCAFFOLD Agent OS — Second Brain Operating Model

> **Master operating model** for Cipher + SubAgent collective.
> All agents MUST read this before operating on tasks that span multiple tools/contracts/adapters.
>
> **Version:** 1.0 — **Last updated:** 2026-05-01

---

## 1. What This Is

The SCAFFOLD Agent OS is a **3-layer operating model** that turns external tools (Repomix, jcode, ECC, Matt Pocock skills, Obsidian skills) and internal contracts (DeepSeek Role Contract, GPT Reviewer Gate) into a **collective operational workflow**. This is NOT a product feature — this is the OS that runs the agents that build the product.

### The 3 Layers

| Layer | What | Where | Owned By |
|-------|------|-------|----------|
| **L1: Second Brain Docs** | Source of truth for knowledge, workflow rules, ritual definitions | `src/docs/` (especially `50_LLM_WIKI/`) | Cipher |
| **L2: Agent Operating Contracts** | Per-agent behavior rules that each LLM loads at start | `C:\Users\Welcome\.config\opencode\agents\*.md` | Cipher orchestrates, each agent owns its section |
| **L3: Runtime Adapters** | Callable wrappers that validate prerequisites before invoking external tools | `scratch/invoke_*.ps1` | DeepSeek (builds), Cipher (orchestrates) |

---

## 2. Workflow Diagram

```
┌──────────────────────────────────────────────────────────────────────────┐
│                        USER / GSD REQUEST                                │
└────────────────────────────────┬─────────────────────────────────────────┘
                                 │
                                 ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  L2: CIPHER (orchestrator)                                               │
│  - Reads SECOND_BRAIN_AGENT_OS.md for workflow                           │
│  - Checks if task needs context packing → L3: repomix                   │
│  - Checks if task needs second opinion  → L3: jcode / copilot           │
│  - Delegates implementation             → L2: DeepSeek                  │
└──────────────────────────┬───────────────────────┬───────────────────────┘
                           │                       │
              ┌────────────▼────┐          ┌────────▼────────────┐
              │ Context Heavy?  │          │ Simple / Clear?     │
              │ → L3: repomix   │          │ → Skip context pack │
              │ → feed to agent │          │ → direct dispatch   │
              └────────┬────────┘          └────────┬────────────┘
                       │                            │
                       └──────────┬─────────────────┘
                                  │
                                  ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  L2: DEEPSEEK CODER (implementation worker)                              │
│  - Reads DEEPSEEK_ROLE_CONTRACT.md (annex: ECC + Matt Pocock rituals)    │
│  - Brain/clarify/grill before editing                                    │
│  - Plan → Execute with typed clean code                                  │
│  - TDD/diagnose loop if applicable                                       │
│  - Uses repomix context as read-only if provided                         │
│  - Produces handoff evidence                                             │
└────────────────────────────────┬─────────────────────────────────────────┘
                                 │
                                 ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  L2: CHATGPT REVIEWER (review gate)                                      │
│  - Reads 50_LLM_WIKI/gpt-reviewer-operating-contract.md                   │
│  - Reviews: architecture drift, missing tests, placeholders, security   │
│  - Checks: did DeepSeek follow Brain→Plan→Execute→Review?               │
│  - Verdict: PASS/FAIL — convey to Cipher                                │
└────────────────────────────────┬─────────────────────────────────────────┘
                                 │
                                 ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  L1: SECOND BRAIN (hermes / memory sync)                                 │
│  - Capture decisions + handoff evidence to src/docs/                    │
│  - Sync to Hermes memory via Sync-Opencode-To-Hermes.ps1                │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Workflow Table (by Task Type)

Use this table to determine which L2/L3 resources to invoke for a given task:

| Task Type | Context Pack? | Advisor? | Implementation | Review | Memory Sync |
|-----------|--------------|----------|----------------|--------|-------------|
| **Simple docs / knowledge** | Optional | No | DeepSeek as Doc Specialist | ChatGPT reviewer (if code/config involved) | Yes |
| **Complex code implementation** | Yes — repomix | Optional — jcode | DeepSeek (matching role) | ChatGPT reviewer (mandatory) | Yes |
| **Architecture decision** | Yes — repomix | Yes — copilot + jcode | N/A (doc only) | ChatGPT reviewer (if doc changes) | Yes |
| **Bug fix** | Yes — repomix | Optional | DeepSeek (matching role) | ChatGPT reviewer (mandatory) | Yes |
| **Code review** | Yes — repomix | Optional — jcode | N/A (review only) | ChatGPT reviewer (mandatory) | Yes |
| **GSD phase execution** | As needed | As needed | DeepSeek per plan | ChatGPT reviewer (mandatory for code phases) | Yes |

---

## 4. External Tool Mapping

| Tool | Type | SCAFFOLD Role | Invocation |
|------|------|---------------|------------|
| **Repomix** | Context packer | Pack codebase + docs → LLM context | `npx repomix@latest` via `scratch/invoke_repomix_context.ps1` |
| **jcode** | Second-opinion advisor | Semantic memory + code queries | `jcode run` via `scratch/invoke_jcode_advisor.ps1` |
| **Copilot** | Second-opinion advisor | Architecture/design reviews | `gh copilot` via `scratch/invoke_copilot_advisor.ps1` |
| **ECC** | Workflow source | Selective rituals only (Brain→Plan→Execute→Review) | Docs reference only — not wholesale installed |
| **Matt Pocock skills** | Workflow source | Selected: grill-me, grill-with-docs, tdd, diagnose, improve-codebase-architecture, zoom-out | Docs reference in `50_LLM_WIKI/matt-pocock-skill-selection.md` |
| **Obsidian skills** | Knowledge pattern | Markdown/CLI/defuddle patterns selectively | See §4.1 below for operational mapping |

### 4.1 Obsidian Skills Operational Mapping

The `kepano/obsidian-skills` repository defines five agent skills. SCAFFOLD maps them to concrete docs and scripts as follows:

| Obsidian Skill | SCAFFOLD Mapping | When Used |
|----------------|------------------|-----------|
| **obsidian-markdown** | Wikilinks/embeds/callouts/properties/tags documented in `src/docs/OBSIDIAN_OPENCODE_SECOND_BRAIN.md` §9. Full Markdown reference in `src/docs/50_LLM_WIKI/`. Agents are guided by AGENTS.md §Naming Conventions — not by SKILL.md files. | Always — agents produce Obsidian-markdown-compatible docs. |
| **obsidian-cli** | Companion quickref at `src/docs/50_LLM_WIKI/obsidian-cli-quickref.md` (generated from crosscheck). Agents check prerequisites via `Get-Command obsidian` before any CLI invocation. | Only when task requires direct Obsidian vault manipulation (e.g., batch frontmatter updates). |
| **json-canvas** | Deferred — not currently needed for BIM workflows. If .canvas files become required, create `src/docs/50_LLM_WIKI/json-canvas-quickref.md` from upstream reference. | Not used. |
| **obsidian-bases** | Deferred — BIM data is managed via PostgreSQL/FastAPI. If Bases become needed, document in `src/docs/50_LLM_WIKI/`. | Not used. |
| **defuddle** | Selective — SCAFFOLD normally uses the `webfetch` tool for web content extraction. If webfetch is unavailable and `defuddle` CLI is installed, agents may use defuddle as fallback. No SKILL.md installed. | Fallback only. |

**Key principles:**
- SCAFFOLD does NOT install SKILL.md files from upstream. Agent behavior is governed by AGENTS.md + `src/docs/` + agent operating contracts (`C:\Users\Welcome\.config\opencode\agents\*.md`).
- Crosscheck document: `src/docs/50_LLM_WIKI/obsidian-skills-crosscheck-2026-05-01.md` is the single source of truth for alignment decisions.
- Any upstream changes detected in a future crosscheck are documented there, not auto-applied.

---

## 5. Invocation Protocol

### 5.1 Before using any L3 adapter

```powershell
# Check if prerequisite is installed
if (-not (Get-Command <tool> -ErrorAction SilentlyContinue)) {
    Write-Host 'DEPENDENCY MISSING: <tool> is not installed.'
    Write-Host 'This is NOT an error in the wrapper — it is a prerequisite check.'
    Write-Host 'Install with: <install-command>'
    exit 1
}
```

All adapters follow this pattern. They NEVER auto-install.

### 5.2 Repomix Context Pack (for complex tasks)

```
Cipher:
  - Before delegating to DeepSeek for complex code/docs review,
    invoke: scratch\invoke_repomix_context.ps1 -TargetPath D:\Linux_Work\SCAFFOLD -Include "src/**" -Compress
  - Feed the repomix output file to DeepSeek as read-only context.
```

### 5.3 jcode / Copilot Second Opinion (when uncertain)

```
Cipher:
  - When uncertain about an approach or needing a second
    architecture opinion, invoke jcode or Copilot advisor.
  - Never treat advisor output as authoritative over GSD
    or existing contracts.
```

---

## 6. File Index

| File | Layer | Purpose |
|------|-------|---------|
| `src/docs/SECOND_BRAIN_AGENT_OS.md` | L1 | **This file** — Master operating model |
| `src/docs/DEEPSEEK_ROLE_CONTRACT.md` | L1 | Per-role definition + ECC/Matt Pocock annex |
| `src/docs/OBSIDIAN_OPENCODE_SECOND_BRAIN.md` | L1 | Second Brain vault operational guide |
| `src/docs/REPO_INTEGRATION_PLAN.md` | L1 | Integration plan (Supersedes GSD phase 0) |
| `src/docs/50_LLM_WIKI/repomix-context-packer.md` | L1 | Repomix usage policy + verified commands |
| `src/docs/50_LLM_WIKI/jcode-runtime-adapter.md` | L1 | jcode install/status/callable workflow |
| `src/docs/50_LLM_WIKI/ecc-to-scaffold-workflows.md` | L1 | ECC ritual conversion |
| `src/docs/50_LLM_WIKI/matt-pocock-skill-selection.md` | L1 | Matt Pocock skill mapping |
| `src/docs/50_LLM_WIKI/in-house-code-muncher-design.md` | L1 | jcodemunch replacement design |
| `src/docs/50_LLM_WIKI/gpt-reviewer-operating-contract.md` | L1 | GPT Reviewer operating contract |
| `C:\Users\Welcome\.config\opencode\agents\cipher.md` | L2 | Cipher agent operating contract |
| `C:\Users\Welcome\.config\opencode\agents\deepseek-coder.md` | L2 | DeepSeek agent operating contract |
| `C:\Users\Welcome\.config\opencode\agents\chatgpt-reviewer.md` | L2 | GPT Reviewer agent operating contract |
| `scratch/invoke_repomix_context.ps1` | L3 | Repomix runtime adapter |
| `scratch/invoke_jcode_advisor.ps1` | L3 | jcode runtime adapter |
| `scratch/invoke_copilot_advisor.ps1` | L3 | Copilot runtime adapter (pre-existing) |

---

## 7. Failure Mode Protocol

| Failure | Response |
|---------|----------|
| Tool not installed | Wrapper exits with readable error + install command. Cipher logs to user. |
| Repomix fails mid-pack | Error block with stderr. Cipher retries with different flags or manual context assembly. |
| jcode returns unexpected output | Error block with stderr. Cipher falls back to manual context or repomix. |
| Agent contract conflicts | Cipher is final arbiter. `AGENTS.md` is the single source of truth. |
| Review gate rejects | DeepSeek revises per issues. Max 2 cycles, then escalate to user. |

---

## 8. Change Log

| Date | Change | Author |
|------|--------|--------|
| 2026-05-01 | Initial version — Agent OS wiring for collective operational workflow | DeepSeek Coder (Documentation Specialist) |

---

## 9. Related Documents

- [AGENTS.md](../../AGENTS.md) — Agent Constitution
- [DEEPSEEK_ROLE_CONTRACT.md](./DEEPSEEK_ROLE_CONTRACT.md) — DeepSeek role definitions
- [OBSIDIAN_OPENCODE_SECOND_BRAIN.md](./OBSIDIAN_OPENCODE_SECOND_BRAIN.md) — Second Brain vault guide
- [REPO_INTEGRATION_PLAN.md](./REPO_INTEGRATION_PLAN.md) — Repo integration plan
