# AI Layer — SCAFFOLD

## Purpose
All artificial intelligence, RAG, agentic, chain-of-thought, and NLP code lives here.
Strictly separated from backend API code — never mix AI logic into `src/backend/`.

## Structure

```
ai/
├── rag/               # Retrieval-Augmented Generation pipelines
├── mcp/               # Model Context Protocol implementations
├── parsers/           # LLM output parsers
├── knowledge/         # Knowledge base management
└── pipelines/         # Multi-step AI pipelines (COT, agentic flows)
```

## Rules
- AI code MUST NOT import from `src/backend/app/` (business logic layer)
- AI code MAY import from `src/shared/` (common types, constants)
- Every module must have typed public interfaces
