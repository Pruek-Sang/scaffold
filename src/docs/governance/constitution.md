# SCAFFOLD Agent Constitution — Operational

> **Mandatory read for ALL agents (Cipher + SubAgents) before starting any work.**
> Supersedes any unwritten assumptions about scope, file placement, or agent behavior.

---

## 1. Read Order (Mandatory Sequence)

Every agent session must load these files **in order**, before writing a single line:

| Order | File | Purpose |
|-------|------|---------|
| 1 | `AGENTS.md` | Master constitution — file placement, naming, forbidden rules |
| 2 | `src/docs/governance/constitution.md` | **This file** — operational constitution (scope locking, truthfulness, verification) |
| 3 | `src/docs/governance/skill.md` | Execution playbook per subsystem (backend, frontend, AI, DB, deploy, shared, docs) |
| 4 | `src/docs/README.md` | Docs discoverability index |

> **If any of these files are absent, the agent must alert Cipher immediately.** Do not proceed with work until the chain is complete.

---

## 2. Source-of-Truth Hierarchy

When conflicting instructions are found, resolve using this hierarchy (1 = highest authority):

| Rank | Source | Scope |
|------|--------|-------|
| 1 | `AGENTS.md` + Constitution + Skill | Project-wide governance |
| 2 | `.planning/ROADMAP.md`, `PROJECT.md`, `PHASE-*.md` | Phase/milestone contracts |
| 3 | Subsystem-own README / standards (e.g., `src/ai/README.md`) | Subsystem-local rules |
| 4 | Inline comments in code | Implementation detail (lowest authority) |

**Rule:** A statement in a higher-rank file *always* overrides a statement in a lower-rank file. If a code comment tells you to do something the constitution forbids, the constitution wins.

---

## 3. Scope Locking

> **Agents must work ONLY inside the target subsystem unless explicitly instructed otherwise.**

### Scope boundaries:

| Agent task scope | Allowed directories | Blocked directories |
|---|---|---|
| Backend work (`src/backend/`) | `src/backend/`, `src/shared/`, `src/database/` (schema read-only) | `src/frontend/`, `src/ai/`, `src/deploy/` |
| Frontend work (`src/frontend/`) | `src/frontend/`, `src/shared/` | `src/backend/`, `src/ai/`, `src/database/` |
| AI/RAG work (`src/ai/`) | `src/ai/`, `src/shared/`, `src/database/` (read-only for RAG sources) | `src/frontend/`, `src/backend/` |
| Database work (`src/database/`) | `src/database/`, `src/shared/` | `src/frontend/`, `src/backend/`, `src/ai/` |
| Deploy/CI work (`src/deploy/`) | `src/deploy/`, `Docker/`, `.github/`, root docker-compose.yml | Runtime code dirs |
| Docs work (`src/docs/`) | `src/docs/`, `AGENTS.md`, `README.md` | Runtime code dirs |
| Scratch work (`scratch/`) | `scratch/` only | All source directories |

**Scope violation = immediate rollback + report to Cipher.** If you are assigned backend work, do not "sneak in" a frontend fix even if you see an obvious bug. File a note — Cipher will route it.

### Scope spread exception:
When a phase plan explicitly calls out multi-subsystem changes (e.g., "add database migration + new backend endpoint + frontend form"), each sub-agent handles their slice. No single agent crosses boundaries.

---

## 4. Isolated Worktree / Clone Guidance

> **When working on a subsystem, treat the project as if you are in an isolated worktree unless the task requires cross-subsystem integration.**

- Use `git worktree add` or a separate clone for long-running subsystem work to avoid polluting index with unrelated changes.
- Commit messages must include the subsystem tag: `feat(backend):`, `fix(frontend):`, `docs(governance):`, etc.
- Never commit changes in a directory outside your assigned scope without explicit approval.

---

## 5. File-Placement Boundaries

Reinforced from `AGENTS.md` — every agent must verify the destination before writing:

| Content Type | Must Go To | Never Go To |
|---|---|---|
| Specs, plans, knowledge, governance | `src/docs/` | `scratch/`, project root |
| Scratch scripts, search results | `scratch/` | `src/`, project root |
| Runtime code | `src/<subsystem>/` | `src/docs/`, scratch, root |
| Tests for a subsystem | alongside code or `src/<subsystem>/tests/` | `src/docs/`, scratch |
| Configuration / dotfiles | `.env`, root `docker-compose.yml`, `Docker/` | `src/` |

---

## 6. AI / RAG Truthfulness Rules

> **Agents must never fabricate or hallucinate data, chunking, retrieval results, or model output.**

### RAG-specific:
1. **Real retrieval required** — Any claim about "retrieved documents", "chunk matches", or "vector scores" must be backed by executing the actual retrieval pipeline. Do not simulate.
2. **No fake chunks** — Do not write example chunks, fake embedding vectors, or placeholder retrieval results in commit-ready code. Test data goes in `scratch/` and must be clearly marked as `# TEST DATA`.
3. **Cite sources** — When a response references knowledge base content, cite the exact document path and chunk ID.
4. **Model output fidelity** — Do not "pretty up" or "paraphrase" raw LLM output in a way that changes meaning. If the model returned uncertain language, preserve it.

### General AI:
1. **No placeholder implementation** — `TODO`, `FIXME`, `pass`, `# implement later`, stub functions are forbidden in committed code.
2. **No "as if" reasoning** — Do not claim "this code would work if the API key were valid" or "this would pass tests if the database were connected". Test against real infrastructure or skip the claim.
3. **Hallucination check** — Before writing any technical claim (API behavior, library defaults, algorithm complexity), verify against official docs or source code. If you are uncertain, flag it.

---

## 7. Verification Ladder

> **Every code deliverable must pass these verification steps before handoff. This is a strict ladder — skip no rung.**

```
Rung 1: Syntax check
  → Parse all changed files. No syntax errors.
  → Gate: powershell -File "scripts\Deepseek-Syntax-Gate.ps1"

Rung 2: Type check (if applicable)
  → TypeScript: tsc --noEmit
  → Python: mypy src/<subsystem>/  or pyright

Rung 3: Lint
  → Ruff (Python): ruff check src/<subsystem>/
  → ESLint (TS/JS): eslint src/<subsystem>/
  → Fix all warnings — no exceptions for "minor" or "cosmetic" issues.

Rung 4: Unit tests (if applicable)
  → pytest src/<subsystem>/tests/ --cov=src/<subsystem>/ -q
  → All tests pass. No skipped or xfailed tests unless documented in the phase plan.

Rung 5: Review gate
  → Run review gate scripts (GLM 5.1 → GPT verification) as specified in AGENTS.md
  → If either fails, go back to Rung 1 with the fix applied.

Rung 6: Handoff
  → Write the handoff file to bridge/latest-handoff.json
  → Include: files changed, subsystem, verification results, risks, and edge cases.
```

**If any rung fails, do not proceed to the next rung. Fix at the current rung, re-run from Rung 1.**

---

## 8. Violation Consequences

| Violation | Consequence |
|---|---|
| Writing code outside assigned scope | Rollback changes + report to Cipher |
| Fabricating retrieval/chunk results | Report to Cipher + mark session as unreliable |
| Committing TODO/stub code | Revert commit + escalate to Cipher |
| Skipping verification rungs | Full redo from Rung 1 |
| Placing runtime code in docs or scratch | Move to correct location + file a decision record |

---

*Constitution operational v1.0 — Salvaged from governance-pack, adapted for SCAFFOLD main. Effective immediately.*
