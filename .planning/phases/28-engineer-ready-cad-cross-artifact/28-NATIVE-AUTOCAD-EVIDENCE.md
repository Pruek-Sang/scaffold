# Phase 28 Native AutoCAD Evidence

Date: 2026-08-13 (Asia/Bangkok)

## Source Artifact

- generator: current local Phase 28 worktree HEAD
- scenario: 2 floors, 4 bedrooms, 3 bathrooms, 3-phase, solar,
  `wet_core_left`
- package SHA-256:
  `d0d076c56d0eff3fc6670f63927a01a81a4201b1122d432f9b8299888c046eb0`
- drawing set model hash:
  `63ec874272f4bc2a362515d86f37b7d26b8fd0a7cfca3b5e9f741077ed04784d`

| File | Bytes | SHA-256 |
|---|---:|---|
| `dxf/floor-1.dxf` | 197296 | `e856be74c96fa0c0508380f23c724ec42ae824be35778d0670893d2005eba73a` |
| `dxf/floor-2.dxf` | 213173 | `3bc9e0c8dd277b0520a2bf985764683e246ee73ebf81807c0314c6868caab748` |

The local CAD quality verifier returned no errors. Its final verdict remained
`NEEDS_EVIDENCE`, as required before deployed/native proof.

## Native Procedure

Executable: `C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe`

For each floor:

1. open the exact generated DXF
2. execute `AUDIT` with repair enabled
3. save as AutoCAD 2018 DWG
4. close and reopen the DWG
5. execute `AUDIT` again and save

## Results

| File stage | Objects audited | Errors found | Errors fixed | Exit |
|---|---:|---:|---:|---:|
| floor 1 generated DXF | 600 | 0 | 0 | 0 |
| floor 1 reopened DWG | 600 | 0 | 0 | 0 |
| floor 2 generated DXF | 600 | 0 | 0 | 0 |
| floor 2 reopened DWG | 600 | 0 | 0 | 0 |

## Verdict And Limits

`NATIVE_LOCAL_PASS` for open/audit/save/reopen compatibility.

This is not the final Phase 28 native gate. After deployment, the exact DXF ZIP
downloaded from the live export must be hashed, audited with the same procedure
and reconciled with its live manifest/export IDs. Manual engineering/visual
review is still required for layer usability, drafting quality and design
fitness.
