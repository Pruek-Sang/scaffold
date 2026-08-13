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

## Deployed Native Closure

The deployed baseline at main `858b97a45b1fad3bf25b12dfce04f405b76266f4`
was downloaded from CD `31713595283` and audited with AutoCAD 2026:

- project `02db37b5-fcf6-4899-a8b2-79570b5cce54`
- design run `f18af84c-8bd5-4f37-9b48-8b6aa2124523`
- DXF export `4475e277-78dc-4986-bad8-df6b00ed757b`
- floor 1 source DXF SHA-256
  `eb167eb8354d2de49401923fa38e77fc6b32237ecc479be1d74f04ff712a1a7e`
- floor 2 source DXF SHA-256
  `35fbc00efe39c95dc70adf8e65189e1adc854139d6da53535aa8dc057ee02ac8`
- floor 1 saved DWG SHA-256
  `f988427e155d3fc17c679f815411543020dfbab23d55bf1c608b5076c5143118`
- floor 2 saved DWG SHA-256
  `53de7648fddfb871cd6d0bfd8b542e42bf5f7d86a0f7a139d8658302371f0a31`
- floor 1: `1300` objects, open/audit/save/reopen, `0 found / 0 fixed`
- floor 2: `800` objects, open/audit/save/reopen, `0 found / 0 fixed`

## Verdict And Limits

`NATIVE_DEPLOYED_PASS` for the evidence-bound baseline bytes above.

The later SLD/XLSX refinement merged at `0536838` did not modify the DXF
generator, so a native rerun was not required for that change. Native proof must
be repeated when DXF generator behavior or deployed DXF bytes change. AutoCAD
compatibility does not establish engineering approval, layer usability,
coordination/clash freedom or construction fitness; manual engineer review is
still required.
