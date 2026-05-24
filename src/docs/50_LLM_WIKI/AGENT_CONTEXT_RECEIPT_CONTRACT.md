# Agent Context Receipt Contract

Purpose: stop agents from claiming context without proving what they read.

This contract applies before planning, implementation, review, post-deploy acceptance, or handoff work in SCAFFOLD.

## Required Receipt

Every agent must produce this receipt before editing:

```text
CONTEXT_RECEIPT
Task:
Selected route from CONTEXT_ROUTER.md:

Docs read:
- <path> -> facts:
  1. <requirement/fact>
  2. <requirement/fact>
  3. <requirement/fact>

Code inspected:
- <path> -> current behavior:
  1. <observed behavior>
  2. <gap/risk>

Tests/evidence inspected:
- <path or run id> -> proves:
  1. <what it proves>
  2. <what it does not prove>

Requirement mapping:
| Requirement | Source doc | Code path | Test/evidence | Verdict |
|---|---|---|---|---|
| ... | ... | ... | ... | PASS/FAIL/NEEDS_EVIDENCE/@future |

Unknowns / blockers:
- <unknown or blocker>

Forbidden shortcuts checked:
- <shortcut> -> avoided / not applicable

Next action:
- <implementation/test/review step>
```

## Acceptance Rules

- A receipt with only file names and no extracted facts is invalid.
- A receipt that lists docs not actually read is invalid.
- A receipt that maps a current requirement to no test/evidence must mark it `NEEDS_EVIDENCE`.
- A receipt cannot use `CI green` as final acceptance for Brief, Canvas, Documents, export/package, auth isolation, or review packet work.
- Current requirements cannot be skipped as success.
- Preview/preliminary output cannot satisfy construction-grade acceptance.

## Reviewer Enforcement

Reviewers must fail a deliverable when:

- The route was not selected.
- The required docs for the route were not read.
- The code path was not inspected.
- The test/evidence path was not inspected.
- The agent claims PASS without artifact-backed proof.
- The agent claims Graph/Obsidian/LLM Wiki use without referencing `generated/scaffold_docs_graph.json`, `generated/scaffold_docs_graph.mmd`, or `generated/scaffold_docs_graph_index.md`.
