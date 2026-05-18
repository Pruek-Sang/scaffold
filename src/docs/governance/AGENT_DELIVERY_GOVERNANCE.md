# Agent Delivery Governance

Status: active governance flow.
Owner: Cipher / Artesia.

This document defines the delivery path for multi-agent work in SCAFFOLD. It is
additive to `AGENTS.md`, `src/docs/governance/constitution.md`, and GSD.

## Delivery Flow

```text
User request or GSD phase
-> Acceptance contract
-> Worker implementation
-> Agent handoff
-> Review packet
-> Packet validation
-> GPT/GLM logic review
-> Claude UX review when frontend is touched
-> Cipher final gate
-> User delivery
```

## Cipher Responsibilities

- Convert the request or GSD phase into a numbered acceptance contract.
- Provide workers exact scope, allowed folders, forbidden folders, references, and
  verification expectations.
- Reject handoff that lacks a review packet.
- Validate the packet before reviewer invocation.
- Route `FAIL` or `NEEDS_EVIDENCE` back to the worker with the missing proof.
- Report final delivery with reviewer status and remaining risks.

## Worker Responsibilities

- Read the authority chain before edits.
- Stay inside assigned scope.
- Implement the smallest complete change that satisfies the acceptance contract.
- Run the verification ladder required for the touched subsystem.
- Produce an agent handoff and review packet.
- Mark all unverified items honestly.

## Reviewer Responsibilities

- Review against the acceptance contract, not only code style.
- Use `NEEDS_EVIDENCE` when proof is missing.
- Do not PASS a user-visible frontend change without visual/runtime evidence.
- Do not PASS protected backend behavior without auth/ownership evidence.
- Do not PASS document/export behavior without file validity evidence.

## When To Use Claude UX Review

Invoke Claude Opus frontend review when changed files include:

- `src/frontend/`
- CSS, design tokens, page layout, components, or visual interaction code
- Screenshots or browser artifacts attached to the packet

Claude review is advisory for logic but authoritative for visual/UX acceptance in
frontend work. GPT remains the logic/security reviewer.

## When To Use Phase-Specific Contract Scripts

Use specific scripts such as `scratch/review_wave_2_3_contract.py` when a phase
has a locked machine-readable contract. Then include that output in the generic
review packet under `Verification Log` and `Evidence Matrix`.

## Formal Gates vs. Advisory CLI

| Role | Wrapper | Gating authority | Evidence verdict |
|------|---------|------------------|------------------|
| **GLM** (L1) | `scratch/invoke_glm_reviewer.ps1` | Formal — blocks delivery on FAIL | `PASS\|FAIL\|NEEDS_EVIDENCE` |
| **GPT / Codex CLI** (L2) | `scratch/invoke_gpt_reviewer.ps1` | Formal — blocks delivery on FAIL/NEEDS_EVIDENCE | `PASS\|FAIL\|NEEDS_EVIDENCE` |
| **Claude Opus** (L2B — frontend UX) | `scratch/invoke_claude_opus_advisor.ps1` | Formal — blocks delivery on FAIL/NEEDS_EVIDENCE for frontend work | `PASS\|FAIL\|NEEDS_EVIDENCE` |
| **Copilot CLI** (advisory) | `scratch/invoke_copilot_advisor.ps1` | Advisory only — cannot override formal verdict | Informational; `NEEDS_EVIDENCE` reported as advisory concern |
| **Jcode/other CLI** (advisory) | External | Advisory only — never a PASS/FAIL gate | Informational |

- **Copilot CLI invoked via `run_governance_review.ps1 -CopilotAdvisor`** runs only after packet validation passes. Its output is labeled `ADVISORY_ONLY` and is never treated as a formal PASS/FAIL gate.
- **Cipher** is the final orchestrator. Cipher may consider advisory output when routing revision loops, but advisory output alone cannot block or clear delivery.
- For `Reviewer = 'all'`, the script invokes GPT/Codex CLI (formal) + Claude Opus (formal, with `-FrontendReview` if `-Frontend` is set) + Copilot CLI (advisory only if `-CopilotAdvisor` is set).

## File Placement

| Artifact | Location |
|---|---|
| Governance policy | `src/docs/governance/` |
| LLM reviewer behavior | `src/docs/50_LLM_WIKI/` |
| Phase contract and review packets | `.planning/phases/<phase>/` |
| Reusable templates | `.planning/templates/` |
| Helper scripts and fixtures | `scratch/governance/` |
