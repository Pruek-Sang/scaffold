# Phase 28I - V6 preliminary structural calculation review packet

**DRAFT FOR ENGINEER REVIEW - NOT FOR CONSTRUCTION.**

Review status: PENDING. This is a delivery of existing calculated work, not an independently reviewed archive record. It does not certify engineering compliance. The original strict acceptance criteria and frozen V6 source are unchanged. No new analysis is claimed.

## 1. Delivery contract

The user directs SCAFFOLD to produce the preliminary design, calculations, drawings and input/method register before human review. External archive absence alone must not prevent generation and delivery of a clearly labelled draft. Keep calculation outcome, completeness of technical evidence and reviewer approval distinct. A numerical FAIL or an unsupported failure mode must remain visible; no fabricated approval or transfer of draft results into the verified rating schedule.

All values in the V6 column are actual frozen comparison-model declarations. The new locked profile is a policy for a future new run, not a retroactive substitution in V6.

## 2. Inputs and provenance

| Quantity | V6 actual input | Residential 2F V1 policy for next design |
|---|---|---|
| Roof geometry | Gable 8650 x 6150 mm; pitch 30 deg; eave 6000 mm; ridge 7775.352 mm | From actual new-run geometry |
| Projected roof area | 53.1975 m2 | Calculate |
| Steel | S355 RHS; declared S355J2 shaft/plate/head | Retain grade defaults; lookup product and stock dependent strengths |
| Steel E / nu | 210000 MPa / 0.30 | Same |
| Steel weight | 76.8333515625 kN/m3 catalog-based; shaft/plate 77 kN/m3 | 7850 kg/m3 nominal; derive weight from selected product |
| Covering / equipment / roof live | 0.50 / 0.25 / 1.00 kN/m2 projected | Same editable defaults; actual larger/applicable loads govern |
| Diagnostic upward load | 1.00 kN/m2 | Diagnostic only, not a wind design action |
| Main structure reference wind | No verified project reference; synthetic QA only | 0.60 kN/m2 if Main Prompt omits wind/exposure, assumed urban/suburban and within simplified <=10 m domain; open/coastal 1.00; explicit valid input overrides |
| Roof surface pressures | Synthetic zones and coefficients, see section 3 | Calculate applicable directional net pressures; never treat 0.60 as universal roof suction |
| Steel section / buckling / weld factors | gamma_M0 1.0, gamma_M1 1.0, gamma_M2 1.25; beta_w 0.90 | Retain in compatible selected EC3 method; no blanket national approval |
| Concrete | Declared cracked C25/30, fck 25 MPa, E 30000 MPa | Same default, verify applicable stiffness |
| Reinforcement | Conditional B400, fyk 400 MPa | Thai SD40 minimum 390 MPa yield, 560 MPa tensile; do not relabel old V6 |
| Concrete/rebar comparison factors | alpha_cc 0.85, gamma_c 1.50, gamma_s 1.15 | Retain in compatible selected method |
| Anchor model | Conditional four D10 headed studs; no product assignment; zero friction | Select applicable product, calculate resistance and geometry |
| Main RHS / eave RHS | HFRHS-200x100x8 / HFRHS-400x200x12.5 mm | Batch B seed only, resize by calculation |
| Lower / upper columns | 350x350 / 575x575 mm | Batch B trial only, not standard residential dimensions |
| Ordinary receiver / RHS weld throat | 12 / 3 mm | Seed only; check actual weld and receiver |
| Receiver FEM mesh | 40 mm nominal | Not a convergence criterion; use validated family method |
| Shaft diameter / length / effective length | 90 / 300 / 600 mm | Seed only; actual restraint and stability to be checked |
| Shaft Fy/Fu | 315 / 470 MPa conditional stock selection | Product lookup |
| Lower plate | 150x150x20 mm, thickness samples 19/20/21 mm; Fy 345 MPa | Seed only |
| Upper head stock | 400 mm plate, Fy 265 / Fu 450 MPa conditional stock selection | Product lookup and actual body verification |
| Annular weld throat / parent Fu | 9 mm; upper 450, lower 470 MPa | Calculate from weaker parent material and actual geometry |
| Stud head / grid / depth | 21 / 66 / 187 mm, nominal effective embedment 180 mm | Geometry/product-dependent |
| Column reinforcement trial | 4 DB20, RB10 at 100 mm, nominal cover 28 mm in upper cage | Calculate actual reinforcement, cover and detailing |
| Ceiling SLS | Plastered ceiling assumption | Select actual usage |
| Acceptance criterion | Utilization <=1 for supported checks | Retain; applicable modes must be checked |

Method references from frozen inputs: EC3 EN 1993-1-1:2005 clauses 6.2.1, 6.3.1 and EN 1993-1-8:2005 weld methods; EN 1992-4:2018 conditional concrete anchor comparison; Thai 2566 gravity load review and 2567 Table 1 SLS diagnostic. See STATE profile for source references, limitations and standards edition selection. No claim that these mixed comparison methods establish a complete approved national design basis.

### Declared fit tolerances in V6 (not universal site tolerances)

| Item | Allowance (mm) |
|---|---:|
| cage_placement | 2 |
| plate_dimension | 3 |
| plate_placement | 2 |
| stud_location | 5 |
| stud_straightness | 3 |
| total_depth | 5 |
| Shaft lateral position | 5 |
| Plate thickness sample bounds | 19 to 21 |

### Conditional flexible-contact model inputs

| Parameter | Actual V6 declaration |
|---|---|
| anchor_axial_n_mm | 87266.46259971647 |
| anchor_shear_n_mm | 33564.02407681403 |
| basis_ref | Nominal elastic comparison E/L springs, hef 180 mm; not validated product stiffness |
| concrete_normal_n_mm3 | 166.66666666666666 |
| gamma_m0 | 1.0 |
| mesh_levels | [[8, 3], [10, 4]] |
| schema | scaffold.civil.embedded_plate_elastic_contact/1 |
| steel_E_mpa | 210000.0 |
| steel_density_kn_m3 | 77.0 |
| steel_fy_mpa | 345.0 |
| steel_nu | 0.3 |

## 3. Loads and combinations actually solved

Wind status: synthetic_qa; no reviewed coefficient domain. The newly locked 0.60 kN/m2 reference is NOT applied in this V6 result.

| Site parameter | V6 comparison value |
|---|---|
| v50_m_s | 25.0 |
| typhoon_factor | 1.0 |
| importance | normal |
| terrain | A |
| building_height_m | 7.7753520777580984 |
| upstream_fetch_m | 0.0 |
| topography_pressure_multiplier | 1.0 |

Each following row groups the actual unique pressure-coefficient tuples in all zones of that case. Exact zone bounds, face IDs and coefficients are in the frozen source receipt. These are diagnostic test loads, not validated roof coefficients.

| Case | Zones | Unique (external q kN/m2, external C, opposite q kN/m2, opposite C) |
|---|---:|---|
| SYNTHETIC_SLS_X_NEG | 12 | (0.278589864, -1.2, 0.278589864, 0.2); (0.278589864, -0.6, 0.278589864, 0.2) |
| SYNTHETIC_SLS_X_POS | 12 | (0.278589864, -1.2, 0.278589864, 0.2); (0.278589864, -0.6, 0.278589864, 0.2) |
| SYNTHETIC_SLS_Y_NEG | 12 | (0.278589864, -1, 0.278589864, 0.2); (0.278589864, 0.4, 0.278589864, -0.2) |
| SYNTHETIC_SLS_Y_POS | 12 | (0.278589864, -1, 0.278589864, 0.2); (0.278589864, 0.4, 0.278589864, -0.2) |
| SYNTHETIC_ULS_X_NEG | 12 | (0.371453152, -1.2, 0.371453152, 0.2); (0.371453152, -0.6, 0.371453152, 0.2) |
| SYNTHETIC_ULS_X_POS | 12 | (0.371453152, -1.2, 0.371453152, 0.2); (0.371453152, -0.6, 0.371453152, 0.2) |
| SYNTHETIC_ULS_Y_NEG | 12 | (0.371453152, -1, 0.371453152, 0.2); (0.371453152, 0.4, 0.371453152, -0.2) |
| SYNTHETIC_ULS_Y_POS | 12 | (0.371453152, -1, 0.371453152, 0.2); (0.371453152, 0.4, 0.371453152, -0.2) |

All 21 actual combinations. D components are shown separately to expose the exact factors.

| Combination | Classification | Factors |
|---|---|---|
| C_SYNTHETIC_SLS_X_NEG | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_SLS_X_NEG=1 |
| C_SYNTHETIC_SLS_X_POS | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_SLS_X_POS=1 |
| C_SYNTHETIC_SLS_Y_NEG | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_SLS_Y_NEG=1 |
| C_SYNTHETIC_SLS_Y_POS | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_SLS_Y_POS=1 |
| C_SYNTHETIC_ULS_X_NEG | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_ULS_X_NEG=1.5 |
| C_SYNTHETIC_ULS_X_POS | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_ULS_X_POS=1.5 |
| C_SYNTHETIC_ULS_Y_NEG | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_ULS_Y_NEG=1.5 |
| C_SYNTHETIC_ULS_Y_POS | DIAGNOSTIC_WIND | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1, SYNTHETIC_ULS_Y_POS=1.5 |
| G | GRAVITY_SERVICE_REFERENCE | COVERING_DEAD=1, EQUIPMENT=1, ROOF_LIVE=1, SELF_WEIGHT=1 |
| SLS_DEAD | GRAVITY_SERVICE_REFERENCE | COVERING_DEAD=1, EQUIPMENT=1, SELF_WEIGHT=1 |
| STR_GRAVITY | GRAVITY_COMPARISON | COVERING_DEAD=1.35, EQUIPMENT=1.35, ROOF_LIVE=1.5, SELF_WEIGHT=1.35 |
| THAI7_GRAVITY | GRAVITY_CODE_ULS | COVERING_DEAD=1.4, EQUIPMENT=1.4, ROOF_LIVE=1.7, SELF_WEIGHT=1.4 |
| THAI7_SYNTHETIC_ULS_X_NEG_COMBINED | DIAGNOSTIC_WIND | COVERING_DEAD=1.05, EQUIPMENT=1.05, ROOF_LIVE=1.275, SELF_WEIGHT=1.05, SYNTHETIC_ULS_X_NEG=1.6 |
| THAI7_SYNTHETIC_ULS_X_NEG_STABILIZING | DIAGNOSTIC_WIND | COVERING_DEAD=0.9, EQUIPMENT=0.9, SELF_WEIGHT=0.9, SYNTHETIC_ULS_X_NEG=1.6 |
| THAI7_SYNTHETIC_ULS_X_POS_COMBINED | DIAGNOSTIC_WIND | COVERING_DEAD=1.05, EQUIPMENT=1.05, ROOF_LIVE=1.275, SELF_WEIGHT=1.05, SYNTHETIC_ULS_X_POS=1.6 |
| THAI7_SYNTHETIC_ULS_X_POS_STABILIZING | DIAGNOSTIC_WIND | COVERING_DEAD=0.9, EQUIPMENT=0.9, SELF_WEIGHT=0.9, SYNTHETIC_ULS_X_POS=1.6 |
| THAI7_SYNTHETIC_ULS_Y_NEG_COMBINED | DIAGNOSTIC_WIND | COVERING_DEAD=1.05, EQUIPMENT=1.05, ROOF_LIVE=1.275, SELF_WEIGHT=1.05, SYNTHETIC_ULS_Y_NEG=1.6 |
| THAI7_SYNTHETIC_ULS_Y_NEG_STABILIZING | DIAGNOSTIC_WIND | COVERING_DEAD=0.9, EQUIPMENT=0.9, SELF_WEIGHT=0.9, SYNTHETIC_ULS_Y_NEG=1.6 |
| THAI7_SYNTHETIC_ULS_Y_POS_COMBINED | DIAGNOSTIC_WIND | COVERING_DEAD=1.05, EQUIPMENT=1.05, ROOF_LIVE=1.275, SELF_WEIGHT=1.05, SYNTHETIC_ULS_Y_POS=1.6 |
| THAI7_SYNTHETIC_ULS_Y_POS_STABILIZING | DIAGNOSTIC_WIND | COVERING_DEAD=0.9, EQUIPMENT=0.9, SELF_WEIGHT=0.9, SYNTHETIC_ULS_Y_POS=1.6 |
| UP | DIAGNOSTIC_UPLIFT | SELF_WEIGHT=1, UPLIFT=1 |

### Independently replayed gravity balance

| Quantity | kN |
|---|---:|
| Self weight: members | 43.119981 |
| Self weight: joints_and_plates | 36.723201 |
| Self weight: links | 0.587823 |
| Downward action: COVERING_DEAD | 26.598750 |
| Downward action: EQUIPMENT | 13.299375 |
| Downward action: ROOF_LIVE | 53.197500 |
| Downward action: SELF_WEIGHT | 80.431006 |
| Factored downward action THAI7_GRAVITY | 258.896534 |

Factored global wrench [Fx,Fy,Fz,Mx,My,Mz] kN/kNm: [0.0, 0.0, -258.896533652587, -776.6896009577608, 1032.7437829058497, 0.0].
Frame equilibrium residual: [-2.7284841053187847e-12, -4.035882739117369e-12, 2.8421709430404007e-13, 2.5920599000528455e-11, -1.5916157281026244e-11, -2.1695756302619884e-11]; physical equilibrium residual: [6.6571292749173505e-12, -1.6747754225110434e-11, -2.8421709430404007e-11, 5.4797055781818926e-11, 3.3787728170864284e-10, -6.823065723526867e-11]. Gravity check: PASS; full load basis remains incomplete.

## 4. Solver and results

Engine version 3.2.1; declared_linear_elastic_demands_only; support model coupled_declared_elastic_plates_at_finite_link_contacts. Actual frame axes, physical cuts, self-weight, coupled elastic support plates, finite links, receiver port stiffness and signed simultaneous actions are retained in the source. All 21 cases were solved previously; no new computation here.

| Group | Basic PASS | Strict engineering PASS | Strict incomplete |
|---|---:|---:|---:|
| whole_joint | 42/42 | 0/42 | 42 |
| bearing_link | 4/4 | 0/4 | 4 |
| bearing_contact | 4/4 | 0/4 | 4 |

### Same-revision bearing link numerical evidence

| Node | Shaft offset U | Upper weld U | Lower weld U | Upper head elastic U | Lower plate sampled U | Scope result |
|---|---:|---:|---:|---:|---:|---|
| N0009 | 0.086210 | 0.155697 | 0.095182 | 0.120243 | 0.086950 | PASS |
| N0011 | 0.086233 | 0.155735 | 0.095209 | 0.119245 | 0.086978 | PASS |
| N0023 | 0.263722 | 0.521242 | 0.379082 | 0.317461 | 0.186326 | PASS |
| N0025 | 0.263678 | 0.521169 | 0.379038 | 0.315132 | 0.186328 | PASS |

U = demand/resistance or scoped stress/yield ratio as appropriate; not a full assembly resistance. Offset bound uses fixed nominal wrenches; upper head is nominal discrete elastic FEM, lower plate is three discrete thickness samples. Do not claim recoupled tolerance resistance, fracture, or global restraint proof.

Direct-path SLS utilization 0.187310; diagnostic wind increment 0.039785; unassessed direct-path member IDs: 0. Unverified SLS: ceiling_applicability, actual_wind, hub_interior_deflection, covering_and_support_drift, vibration, support_axis_extrapolation.

## 5. All 50 item outcomes and governing calculated checks

Basic screens are actual results, not certified capacities. Every strict engineering status remains INCOMPLETE. The item IDs below are the canonical qualification inventory.

| Item | Basic screen | Maximum U | Governing check | Strict status | Unresolved groups |
|---|---|---:|---|---|---:|
| bearing_contact:5ffa2f36-2128-572d-8032-7a79d5848e89 | PASS | 0.764559 | THAI7_SYNTHETIC_ULS_Y_POS_COMBINED:edge_tolerance | INCOMPLETE | 10 |
| bearing_contact:95262f94-a0dd-56d9-be02-168ef53f2fcd | PASS | 0.764586 | THAI7_SYNTHETIC_ULS_Y_NEG_COMBINED:edge_tolerance | INCOMPLETE | 10 |
| bearing_contact:a89af2fe-98e3-5b61-a611-297644af9a48 | PASS | 0.614025 | THAI7_SYNTHETIC_ULS_Y_NEG_COMBINED:edge_tolerance | INCOMPLETE | 10 |
| bearing_contact:c6876e88-010e-56ed-b0c1-a9f7a8043fdd | PASS | 0.614032 | THAI7_SYNTHETIC_ULS_Y_POS_COMBINED:edge_tolerance | INCOMPLETE | 10 |
| bearing_link:5ffa2f36-2128-572d-8032-7a79d5848e89 | PASS | 0.836372 | C_SYNTHETIC_SLS_X_NEG:lower_landing | INCOMPLETE | 3 |
| bearing_link:95262f94-a0dd-56d9-be02-168ef53f2fcd | PASS | 0.836372 | C_SYNTHETIC_SLS_X_NEG:lower_landing | INCOMPLETE | 3 |
| bearing_link:a89af2fe-98e3-5b61-a611-297644af9a48 | PASS | 0.836372 | C_SYNTHETIC_SLS_X_NEG:lower_landing | INCOMPLETE | 3 |
| bearing_link:c6876e88-010e-56ed-b0c1-a9f7a8043fdd | PASS | 0.836372 | C_SYNTHETIC_SLS_X_NEG:lower_landing | INCOMPLETE | 3 |
| whole_joint:N0000 | PASS | 0.103043 | N0000:bf38933b-8612-565b-b511-803960b502ad:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0001 | PASS | 0.131147 | N0001:33de6642-8914-5739-add6-a4be188324e7:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0002 | PASS | 0.142224 | N0002:27ae60dd-453f-5e46-b84c-670388a22e7e:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0003 | PASS | 0.121133 | N0003:ea6ae55b-9060-5592-a99b-752af4b0865e:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0004 | PASS | 0.142204 | N0004:27ae60dd-453f-5e46-b84c-670388a22e7e:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0005 | PASS | 0.131069 | N0005:3ae60f3c-4d65-508b-a237-ccb92af69eb5:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0006 | PASS | 0.102888 | N0006:dff9103c-22e1-59bd-99d7-3d5ebe1e87e9:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0007 | PASS | 0.140730 | N0007:ed93ec74-2501-50ac-8157-072cf265c91c:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0008 | PASS | 0.204768 | N0008:0355a3fa-8c30-5fce-987a-839a923efe19:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0009 | PASS | 0.570430 | N0009:0355a3fa-8c30-5fce-987a-839a923efe19:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0010 | PASS | 0.324874 | N0010:a874285f-a2dd-5ce8-abcc-9c286f892109:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0011 | PASS | 0.570558 | N0011:468dc378-fd1a-5479-a4c5-b2804787f182:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0012 | PASS | 0.204776 | N0012:468dc378-fd1a-5479-a4c5-b2804787f182:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0013 | PASS | 0.140818 | N0013:b0ca2a27-25b2-5b0d-9f97-2afb020f7d05:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0014 | PASS | 0.177002 | N0014:1c3de131-1693-57ed-a493-ed468ade9217:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0015 | PASS | 0.195121 | N0015:e0952c54-640e-557e-be88-99b1b6004770:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0016 | PASS | 0.424252 | N0016:3c3553b1-07e3-5859-90ae-2969a148e747:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0017 | PASS | 0.279785 | N0017:e528d5be-99b2-5392-bf66-1fba72e67218:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0018 | PASS | 0.424170 | N0018:fe31dd5d-d542-5986-884c-7d20a6c489e1:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0019 | PASS | 0.195108 | N0019:9dbeb6e4-3a56-5a8f-a67f-6bfd4f3caa6e:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0020 | PASS | 0.177140 | N0020:8c046536-e406-558a-8ef3-996bdd95e8e2:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0021 | PASS | 0.291269 | N0021:38bc4e71-7034-5421-bdf9-b979952eddd4:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0022 | PASS | 0.311806 | N0022:82d047c8-0f21-5c5a-8d27-0a0501c082c4:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0023 | PASS | 0.679475 | N0023:b31523b8-e18b-5788-a0cc-f5c932011c61:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0024 | PASS | 0.241122 | N0024:4ed4fbea-709a-5d85-bf24-0d248df104eb:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0025 | PASS | 0.679571 | N0025:b6bea5f6-dec3-5bfa-98db-1143e737893b:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0026 | PASS | 0.311814 | N0026:e9a65a84-1efa-5972-865d-b1126b598382:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0027 | PASS | 0.291329 | N0027:1a07b268-c800-520b-85bd-88c03ccbb10a:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0028 | PASS | 0.221881 | N0028:5b7c5971-bca1-5c3f-8e8c-e4e8caf099b3:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0029 | PASS | 0.268118 | N0029:e7b9b1b7-e557-5278-b077-c6c4c96ee6f1:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0030 | PASS | 0.590337 | N0030:bebc4f3a-cae3-5c19-93fd-476e48774618:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0031 | PASS | 0.352937 | N0031:8282b946-8f2d-5103-bcee-8a63508b5986:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0032 | PASS | 0.590244 | N0032:63d0157b-ef89-511a-869a-7821f13cec81:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0033 | PASS | 0.268218 | N0033:6d358f58-ece9-5732-917d-74e96499e161:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0034 | PASS | 0.221999 | N0034:5c9055ab-4ac4-5138-ac01-27bd04d631a7:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0035 | PASS | 0.175710 | N0035:5b7c5971-bca1-5c3f-8e8c-e4e8caf099b3:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0036 | PASS | 0.181140 | N0036:e7b9b1b7-e557-5278-b077-c6c4c96ee6f1:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0037 | PASS | 0.236281 | N0037:7f505562-c630-5de6-8f7e-84d25ee8f892:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0038 | PASS | 0.242599 | N0038:0e792926-3e35-5850-803b-e1377298d3a6:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0039 | PASS | 0.236224 | N0039:c7466d47-b0c2-5721-889e-40bac04ad33c:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0040 | PASS | 0.181058 | N0040:6d358f58-ece9-5732-917d-74e96499e161:THAI7_GRAVITY:weld | INCOMPLETE | 5 |
| whole_joint:N0041 | PASS | 0.175792 | N0041:5c9055ab-4ac4-5138-ac01-27bd04d631a7:THAI7_GRAVITY:weld | INCOMPLETE | 5 |

### Remaining technical evidence (not reviewer sign-off)

**whole_joint**

| Unresolved group | Affected items |
|---|---:|
| body_yield_fracture_and_local_instability | 42 |
| fabrication_tolerance_and_assembly_fit | 42 |
| independent_mesh_and_multiport_stiffness_verification | 42 |
| material_thickness_and_applicable_design_resistance | 42 |
| seams_welds_parent_wall_and_receiving_face_resistance | 42 |

**bearing_link**

| Unresolved group | Affected items |
|---|---:|
| fabrication_tolerance_and_assembly_fit | 4 |
| material_and_complete_shaft_strength_and_stability | 4 |
| upper_and_lower_weld_and_receiving_plate_failure_modes | 4 |

**bearing_contact**

| Unresolved group | Affected items |
|---|---:|
| actual_column_stack_strength_stiffness_foundation_and_other_actions | 4 |
| actual_product_material_exposure_and_national_basis | 4 |
| actual_support_own_weight_and_column_load_path | 4 |
| edge_resistance_actual_detail_and_tolerance_qualification | 4 |
| independent_support_stiffness_verification | 4 |
| recoupled_full_support_and_assembly_stiffness | 4 |
| splitting_rebar_anchorage_and_crack_control | 4 |
| stud_weld_lever_arm_and_actual_plate_concrete_interface | 4 |
| tolerance_bound_resistance_and_combined_concrete_actions | 4 |
| verified_flexible_plate_springs_mesh_and_local_stress | 4 |

## 6. Review and release disposition

- Deliver this draft without requiring prior external review. Reviewer may accept, revise assumptions or request a rerun. A review decision must be separately recorded and attributable to the reviewer.
- New preliminary result generation must be based on the locked profile, applicable roof wind method, calculated resistance and explicit remaining gaps. No synthetic-to-qualified relabeling.
- Existing CAD strict consumer replay and Original Batch B remain open; last verified Original Batch B 0/2. This packet is not a new CAD export, test run or release acceptance.
- Next: implement the new-run profile and source-bound calculation path, deliver CAD/calculation artifacts with visible design assumptions, then review. Keep technical failure checks and the separate verified approval state intact.

## 7. Frozen evidence

| File (worktree-relative) | SHA-256 |
|---|---|
| scratch/phase28i-lateral-link-fit-v6-canonical-20261128.json | 42797db7bf231555d4bc9a542e880f3a0bf655d6d38a0bfc2761e4eed2c79ef0 |
| scratch/phase28i-v6-bearing-link-preliminary-case-20261128.json | 86b439910d86355f54f78ea60569ff3b25554a48a565dc4033879b8f759d16b6 |
| scratch/phase28i-preliminary-gravity-load-basis-20261128.json | 53e08fb4bb8f4c27cd991d9c91ff0407c224c815b01224a07c9820612ce8c96f |
| Frame source digest | 2ba6745f01f7e7d4219528062a330a5fbeaac1f1692cba09dbf50e69a08236c0 |
| Physical response digest | 39da824dab6104e30403c7d9a57f49a8a8712ddef4bf9c727675d2fb31195cbd |

The full JSON records retain per-case geometry, load sources, signed forces, stiffness, utilization and evidence hashes. No additional archive or reviewed record is created.
