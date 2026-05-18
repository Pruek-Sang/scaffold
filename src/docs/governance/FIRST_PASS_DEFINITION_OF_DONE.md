# First-Pass Definition Of Done

Status: active governance contract.
Owner: Cipher / Artesia.

First-pass quality means a worker's first handoff is good enough for a strict
reviewer to verify without guessing, rebuilding the requirement from chat, or
asking Cipher for missing context.

## Required Before Handoff

Every code/config deliverable must include:

1. Acceptance contract with numbered requirements.
2. Changed-file list with scope justification.
3. Evidence matrix tying each requirement to code and verification.
4. Verification log with command, cwd, exit code, and summary.
5. Runtime or visual proof for user-visible behavior.
6. Explicit unverified items.
7. No secrets, credentials, or unredacted tokens.

## What Does Not Count

These are not enough for first-pass acceptance:

- "Build passed" with no requirement trace.
- "Tests passed" with no command, cwd, or exit code.
- Static UI screenshots with no network/API evidence when the feature depends on data.
- Mock-only tests while claiming live behavior works.
- Reviewer PASS with no packet or no evidence matrix.
- Prose handoff that does not map to the user's actual requested behavior.

## Hard Stops

Return to the worker before reviewer invocation when:

- The review packet is missing.
- A `MUST` requirement has no evidence row.
- A frontend task has no visual/runtime evidence.
- A backend auth or data-isolation task has no isolation evidence.
- A documents/export task has no file-open or content verification evidence.
- Changed files exceed the assigned scope without a recorded reason.

## Minimal Acceptable Evidence

| Area | Minimal proof |
|---|---|
| Frontend | Test output plus screenshot or DOM/network evidence for the target page. |
| Backend | Targeted tests plus auth/ownership/validation proof. |
| AI/RAG | Real retrieval/governance logs and cited source paths. |
| Documents | Preview/download proof and file validity evidence. |
| Deploy | Build/deploy log and health or smoke result. |

## First-Pass Review Goal

The first review should focus on real risks, not reconstructing what the agent was
supposed to do. If the reviewer cannot tell whether the work meets the contract,
the correct verdict is `NEEDS_EVIDENCE`.
