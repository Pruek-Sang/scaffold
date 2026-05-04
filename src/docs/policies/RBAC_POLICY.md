# RBAC Policy

## Overview

SCAFFOLD implements Role-Based Access Control (RBAC) at the global level. Roles are stored in `admin.roles` and assigned to users via `admin.user_roles`. Project-scoped membership is handled through `bim.project_members` (Phase 4).

## Roles

| Role | System Name | Description |
|------|-------------|-------------|
| Owner | `owner` | Full access — can manage users, projects, billing, and system configuration |
| Engineer | `engineer` | Design and calculation access — can create/edit projects, run calculations, generate drawings |
| Contractor | `contractor` | Read and execute — can view project specs, mark items as complete, upload photos |

## Permission Matrix

| Resource | Owner | Engineer | Contractor |
|----------|-------|----------|------------|
| Users (CRUD) | ✓ | ✗ | ✗ |
| Roles (assign) | ✓ | ✗ | ✗ |
| Projects (create) | ✓ | ✓ | ✗ |
| Projects (read) | ✓ | ✓ | ✓ |
| Projects (update) | ✓ | ✓ | ✗ |
| Projects (delete) | ✓ | ✗ | ✗ |
| Specs (CRUD) | ✓ | ✓ | Read only |
| Calculations (run) | ✓ | ✓ | ✗ |
| Calculations (view) | ✓ | ✓ | ✓ |
| Drawings (view) | ✓ | ✓ | ✓ |
| Drawings (export) | ✓ | ✓ | ✗ |
| Catalog (manage) | ✓ | ✓ | ✗ |
| Catalog (view) | ✓ | ✓ | ✓ |
| Audit log | ✓ | ✗ | ✗ |
| System config | ✓ | ✗ | ✗ |

## TOTP Requirement

- **Engineer role**: TOTP 2FA is **mandatory** for the Engineer role due to the write access to design calculations and project specifications.
- **Owner role**: TOTP is strongly recommended but not enforced at the application level.
- **Contractor role**: TOTP is not required.
- Enforcement happens in the auth middleware: after password verification, if the user has the `engineer` role, they must complete TOTP verification before receiving an access token.

## Authorization Flow

1. **Authentication**: JWT access token is validated (see TOKEN_SECURITY_POLICY.md).
2. **Role extraction**: The `role` claim from the JWT provides the user's role names.
3. **Permission check**: Each protected endpoint or service method checks against the permission matrix.
4. **Deny**: If the user's role does not have the required permission, HTTP 403 is returned with code E403001.

## Error Codes

| Code | Meaning |
|------|---------|
| E401000 | Missing authorization header |
| E401001 | Token expired or invalid |
| E401002 | User not found or inactive |
| E401003 | Session revoked — possible token theft |
| E401004 | Refresh token expired or missing |
| E401005 | TOTP required |
| E401006 | Invalid TOTP code |
| E403001 | Insufficient permissions |
| E429001 | Global rate limit exceeded |
| E429002 | Login brute-force limit exceeded |
