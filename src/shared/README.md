# Shared Layer — SCAFFOLD

## Purpose
Shared libraries, types, utilities, and constants used by multiple layers
(frontend, backend, AI, database scripts, deploy scripts).

## Structure

```
shared/
├── types/             # Shared TypeScript/Python type definitions
├── utils/             # Pure utility functions (no side effects)
└── constants/         # Shared constants (enums, magic numbers, config keys)
```

## Rules
- `src/shared/` MUST NOT import from any other `src/` subdirectory
- All code must be pure (no I/O, no side effects)
- Python: use `shared/` as a namespace package or installable via pyproject.toml
