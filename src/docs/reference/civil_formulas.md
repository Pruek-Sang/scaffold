# 📐 Civil/Structural Engineering Formula Reference
# =====================================================================
# อ้างอิง: ACI 318-19, AISC 360-22, ASCE 7-22
# มาตรฐานไทย: วสท. 1008 (คอนกรีตเสริมเหล็ก), วสท. 1007 (เหล็กรูปพรรณ)
# =====================================================================

## 1. CONCRETE BEAM DESIGN (ACI 318) — การออกแบบคานคอนกรีตเสริมเหล็ก

### 1.1 Flexural Strength (กำลังรับแรงดัด)
```
Nominal Moment:  Mn = As × fy × (d - a/2)
where:  a = As × fy / (0.85 × f'c × b)
        As  = area of tension steel (mm²)
        fy  = yield strength of steel (MPa) = 400 MPa (SD40) / 500 MPa (SD50)
        f'c = concrete compressive strength (MPa) = 20-32 MPa typical
        b   = beam width (mm)
        d   = effective depth (mm)

Design Moment:  φMn ≥ Mu   where φ = 0.9 (tension-controlled)

Reinforcement Ratio:  ρ = As / (b × d)
  ρ_min = max(0.25×√f'c/fy, 1.4/fy)  [ACI 9.6.1.2]
  ρ_max = 0.85×β1×f'c/fy × (0.003/(0.003+0.005))  [balanced + strain limit]
  β1 = 0.85 for f'c ≤ 28 MPa, β1 = 0.85 - 0.05×(f'c-28)/7 ≥ 0.65
```

### 1.2 Shear Strength (กำลังรับแรงเฉือน) [ACI 22.5]
```
Concrete Shear:  Vc = 0.17 × λ × √f'c × bw × d   (MPa units)
                 Vc = 2 × λ × √f'c × bw × d       (psi units)

where:  λ = 1.0 (normal weight concrete)
        bw = beam web width (mm)
        d  = effective depth (mm)

Required Stirrups when Vu > φVc/2:
  Vs_req = Vu/φ - Vc   where φ = 0.75
  Spacing: s = Av × fyt × d / Vs_req
  Minimum: Av_min = max(0.062×√f'c×bw×s/fyt, 0.35×bw×s/fyt)
```

### 1.3 Deflection (การแอ่นตัว) [ACI 24.2]
```
Immediate Deflection (uniform load):
  Δ = 5 × w × L⁴ / (384 × Ec × Ie)
  
Effective Moment of Inertia:
  Ie = (Mcr/Ma)³ × Ig + [1 - (Mcr/Ma)³] × Icr ≤ Ig
  Mcr = fr × Ig / yt
  fr = 0.62 × λ × √f'c   (modulus of rupture, MPa)

Long-term Deflection:
  Δ_long = Δ_immediate × λ_Δ
  λ_Δ = ξ / (1 + 50×ρ')   where ξ = 2.0 (5+ years), ρ' = compression steel ratio
```

---

## 2. COLUMN DESIGN (ACI 318) — การออกแบบเสา

### 2.1 Axial Capacity (กำลังรับแรงตามแนวแกน)
```
Spiral Columns:  φPn_max = 0.85 × φ × [0.85×f'c×(Ag - Ast) + fy×Ast]   φ=0.75
Tied Columns:    φPn_max = 0.80 × φ × [0.85×f'c×(Ag - Ast) + fy×Ast]   φ=0.65

Minimum Reinforcement:  ρ_min = 0.01 (1% of gross area)
Maximum Reinforcement:  ρ_max = 0.08 (8% of gross area)
```

### 2.2 Slenderness / Buckling (การโก่งเดาะ) [ACI 6.2.5]
```
Slenderness Ratio:  k×lu / r
  k = effective length factor (1.0 pinned, 0.5 fixed-fixed, 2.0 cantilever)
  lu = unsupported length (mm)
  r = radius of gyration = 0.3×h (rectangular) or 0.25×D (circular)

Slender if:  k×lu/r > 22 (non-sway) or k×lu/r > 34-12(M1/M2) (sway)

Euler Buckling Load:
  Pc = π² × EI / (k×lu)²
  EI = 0.4×Ec×Ig / (1 + βdns)   [ACI 6.6.4.4]

Moment Magnification (non-sway):
  δ = Cm / (1 - Pu/(0.75×Pc)) ≥ 1.0
  Cm = 0.6 + 0.4×(M1/M2) ≥ 0.4
```

---

## 3. STEEL BEAM DESIGN (AISC 360) — การออกแบบคานเหล็ก

### 3.1 Flexure (กำลังรับแรงดัด)
```
Plastic Moment:  Mp = Zx × Fy
Yield Moment:    My = Sx × Fy

Nominal Flexural Strength:
  Compact (Lb ≤ Lp):  Mn = Mp
  Non-compact:        Mn = Mp - (Mp - 0.7×Fy×Sx) × (λ - λpf)/(λrf - λpf)
  Slender:            Mn = Fcr × Sx  (elastic LTB)

where:  Zx = plastic section modulus (mm³)
        Sx = elastic section modulus (mm³)
        Fy = yield strength (MPa) = 250 MPa (SS400), 345 MPa (SS490), 420 MPa (SM520)
        Lb = unbraced length (mm)
        Lp = 1.76 × ry × √(E/Fy)
```

### 3.2 Shear
```
Nominal Shear:  Vn = 0.6 × Fy × Aw × Cv
  Aw = d × tw (web area)
  Cv = 1.0 for h/tw ≤ 1.10×√(kv×E/Fy)
```

### 3.3 Deflection
```
Δ_max_allowable:
  Live Load:  L/360 (typical), L/240 (roof)
  Total Load: L/240

Δ = 5×w×L⁴/(384×E×I)  [uniform load, simply supported]
Δ = P×L³/(48×E×I)      [point load at center]
```

---

## 4. LOAD COMBINATIONS (ASCE 7-22) — การรวมแรง

### 4.1 Strength Design (LRFD)
```
1.  1.4D
2.  1.2D + 1.6L + 0.5(Lr or S or R)
3.  1.2D + 1.6(Lr or S or R) + (L or 0.5W)
4.  1.2D + 1.0W + L + 0.5(Lr or S or R)
5.  0.9D + 1.0W
6.  1.2D + 1.0E + L + 0.2S
7.  0.9D + 1.0E

where: D=Dead, L=Live, Lr=Roof Live, W=Wind, E=Earthquake, S=Snow, R=Rain
```

### 4.2 Dead Loads (น้ำหนักบรรทุกคงที่)
```
Concrete:     24 kN/m³
Steel:        78.5 kN/m³
Brick wall:   2.5-3.5 kN/m² (100mm), 4.5-5.5 kN/m² (200mm)
Floor finish: 1.0-1.5 kN/m²
Ceiling+MEP:  0.5-1.0 kN/m²
```

### 4.3 Live Loads (น้ำหนักบรรทุกจร) [วสท. 1001]
```
Residential floors:  2.0 kN/m²
Office:              2.5-3.0 kN/m²
Stairways:           4.0-5.0 kN/m²
Balcony:             3.0-5.0 kN/m²
Parking (light):     2.5 kN/m²
Roof (flat):         1.5 kN/m²
```

### 4.4 Wind Load (แรงลม) [ASCE 7 Ch.27]
```
Velocity Pressure:  qz = 0.613 × Kz × Kzt × Kd × Ke × V²  (Pa)
Design Wind Pressure:  p = q × G × Cp - qi × (GCpi)

Simplified Thai Standard (วสท. 1003):
  Wind Zone 1 (กรุงเทพฯ):  V = 25 m/s (90 km/h)
  Wind Zone 2 (ชายทะเล):   V = 27-30 m/s
```

---

## 5. PILE FOUNDATION — การออกแบบเสาเข็ม

### 5.1 Bearing Capacity (กำลังรับน้ำหนัก)
```
Ultimate Capacity (Static Formula):
  Qu = Qb + Qs
  Qb = Ab × (c×Nc + q'×Nq + 0.5×γ×B×Nγ)  [tip bearing]
  Qs = Σ(α×cu×As + β×σv'×As×tanδ)         [skin friction]

Allowable Capacity:
  Qa = Qu / FS   where FS = 2.5-3.0

Simplified (Bored Pile in Bangkok Clay):
  Qa = (Ab × Nc × cu) / FS   [end bearing only, conservative]
  cu = undrained shear strength (kPa) from SPT N-value: cu ≈ N × 5-7 kPa
```

### 5.2 Pile Group
```
Efficiency (Converse-Labarre):
  η = 1 - θ/90 × [(n-1)×m + (m-1)×n] / (m×n)
  θ = arctan(d/s) in degrees
  d = pile diameter, s = pile spacing

Group Capacity:
  Qg = η × n_piles × Qa
```

### 5.3 Settlement
```
Immediate (Elastic):  Si = q×B×(1-ν²)×If / Es
Consolidation:        Sc = Cc×H/(1+e0) × log((σv0'+Δσ)/σv0')
```

---

## 6. STRESS/STRAIN — เค้น/เครียด

### 6.1 Hooke's Law
```
σ = E × ε
  σ = stress (MPa)
  E = modulus of elasticity (MPa)
  ε = strain (mm/mm)
  
  Concrete:  Ec = 4700 × √f'c  (MPa)  [ACI 19.2.2.1]
  Steel:     Es = 200,000 MPa
```

### 6.2 Thermal Stress
```
σ_thermal = E × α × ΔT
  α_concrete = 10×10⁻⁶ /°C
  α_steel = 12×10⁻⁶ /°C
```

### 6.3 Creep & Shrinkage
```
Creep Strain:  ε_cr = C_cr × ε_elastic
  C_cr = 2.35 (typical for Thai climate)

Shrinkage Strain (ACI 209R):
  ε_sh(t) = t/(35+t) × ε_sh_u
  ε_sh_u = 780×10⁻⁶ (moist cured)
```

---

## 7. THAI STANDARD UNITS & CONVERSIONS

```
1 MPa  = 10.197 kgf/cm²  = 145.038 psi
1 kN   = 101.97 kgf
1 ton  = 9.807 kN
1 kip  = 4.448 kN
1 ft   = 0.3048 m
1 inch = 25.4 mm

Typical Thai Steel Grades:
  SD30: fy=300 MPa, SD40: fy=400 MPa, SD50: fy=500 MPa
  RB6, RB9, RB12: Round bars (SR24: 240 MPa)
  DB10-DB32: Deformed bars

Typical Concrete Strength (Thai):
  Cylinder:  f'c = 18, 21, 24, 28, 32, 35 MPa
  Cube:      fcu ≈ 1.25 × f'c
```

---

## 8. SLAB DESIGN — แผ่นพื้น

### 8.1 One-way Slab
```
Minimum thickness (ACI Table 7.3.1.1):
  Simply supported:    L/20
  One end continuous:  L/24
  Both ends continuous: L/28
  Cantilever:          L/10

Moment (simplified, uniform load w):
  M_pos = w×L²/11  (end span positive)
  M_neg = w×L²/10  (first interior negative)
```

### 8.2 Two-way Slab
```
Direct Design Method (ACI 8.10):
  Total Static Moment:  Mo = wu×L2×Ln²/8
  
Column Strip:  75% of Mo (negative), 60% (positive)
Middle Strip:  25% of Mo (negative), 40% (positive)

Minimum thickness (ACI 8.3.1.1):
  h_min = Ln × (0.8 + fy/1400) / (36 + 9×β)
  ≥ 125 mm for slabs with drop panels
  ≥ 100 mm for slabs without drop panels
```
