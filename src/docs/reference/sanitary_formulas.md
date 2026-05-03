# 🚿 Sanitary / Plumbing Engineering Formula Reference
# =====================================================================
# อ้างอิง: ASPE Plumbing Design Handbook, UPC 2021, IPC 2021
# มาตรฐานไทย: มอก. 17 (ท่อ PVC), มอก. 136 (ปูนซีเมนต์บ่อบำบัด), วสท. 2001
# =====================================================================

## 1. WATER SUPPLY SYSTEM — ระบบประปา

### 1.1 Water Demand Calculation (การคำนวณปริมาณน้ำใช้)
```
Total Daily Demand:
  Q_day = Σ(fixture_units × demand_rate) × usage_factor

Residential (บ้านพักอาศัย):
  Basic: 200 L/person/day
  With garden: 300 L/person/day
  
Commercial (สำนักงาน):
  Office: 50-100 L/person/day
  Restaurant: 50-100 L/seat/day
  Hospital: 300-500 L/bed/day

Peak Factor:
  Q_peak = Q_day × PF
  PF = 2.5-4.0 (residential), 1.5-2.5 (commercial)
```

### 1.2 Fixture Unit Method (วิธี Fixture Unit) [UPC Appendix A]
```
Water Supply Fixture Units (WSFU):
  Lavatory (อ่างล้างหน้า):   1.0 WSFU  (private), 1.5 WSFU (public)
  Water Closet (โถส้วม):    2.5 WSFU  (flush tank), 5.0 WSFU (flush valve)
  Shower (ฝักบัว):           1.5 WSFU  (private), 3.0 WSFU (public)
  Kitchen Sink (อ่างครัว):   1.5 WSFU
  Bathtub (อ่างอาบน้ำ):      2.0 WSFU
  Hose Bibb (ก๊อกน้ำสวน):    2.5 WSFU
  Washing Machine:           2.0 WSFU

Flow Rate from WSFU (Hunter's Curve approximation):
  Q_gpm = 0.175 × √(WSFU_total - 1) + 0.2    [for WSFU > 2]
  or simplified: Q_gpm ≈ WSFU_total × 0.5
```

### 1.3 Pipe Sizing — Water Supply (การหาขนาดท่อประปา)
```
Hazen-Williams Formula:
  V = 0.849 × C × R^0.63 × S^0.54    (SI units)
  hf = 10.67 × L × Q^1.852 / (C^1.852 × d^4.87)
  
where:  V  = velocity (m/s)
        C  = roughness coefficient
            PVC: C=150, Steel: C=100-120, Copper: C=130-140
        R  = hydraulic radius (m) = d/4 for full pipe
        S  = hydraulic gradient = hf/L
        L  = pipe length (m)
        Q  = flow rate (m³/s)
        d  = pipe inside diameter (m)
        hf = head loss (m)

Velocity Limits (UPC):
  Maximum: 2.4 m/s (8 fps) for noise control
  Minimum: 0.6 m/s for self-cleaning in supply
  Optimal:  1.2-1.8 m/s

Pipe Diameter (solving for minimum):
  d_min = (10.67 × Q^1.852 / (hf_allowable/L × C^1.852))^(1/4.87)

Thai PVC Pipe Standards (มอก. 17):
  Class 5:   Working pressure 0.5 MPa (5 kgf/cm²) — Blue stripe
  Class 8.5: Working pressure 0.85 MPa (8.5 kgf/cm²)
  Class 13.5: Working pressure 1.35 MPa (13.5 kgf/cm²)
  
Common sizes: ½"(15mm), ¾"(20mm), 1"(25mm), 1¼"(32mm), 1½"(40mm), 2"(50mm),
              2½"(65mm), 3"(80mm), 4"(100mm), 6"(150mm)
```

### 1.4 Pump Sizing (การเลือกขนาดปั๊มน้ำ)
```
Required Head:
  H_total = H_static + H_friction + H_residual
  
  H_static = elevation difference (m)
  H_friction = hf (from Hazen-Williams)
  H_residual = 5-10 m (minimum pressure at highest fixture)

Pump Power:
  P = (ρ × g × Q × H) / η    (Watts)
  ρ = 1000 kg/m³ (water density)
  g = 9.81 m/s²
  η = pump efficiency (0.5-0.8)

Thai Common Pumps:
  Constant Pressure Pump: 150-400W (บ้านเดี่ยว)
  Submersible Pump: 0.5-3 HP (บาดาล/ถังใต้ดิน)
  Booster Pump: 0.5-2 HP (อาคารสูง)
```

---

## 2. DRAINAGE SYSTEM — ระบบระบายน้ำ

### 2.1 Drainage Fixture Units (DFU) [UPC Table 7-3]
```
Drainage Fixture Units (DFU):
  Lavatory (อ่างล้างหน้า):   1 DFU
  Water Closet (โถส้วม):    2 DFU (tank), 4 DFU (flush valve >1.6 GPF)
  Shower (ฝักบัว):           2 DFU
  Kitchen Sink (อ่างครัว):   2 DFU (domestic), 3 DFU (commercial)
  Floor Drain (พื้น):        1 DFU
  Bathtub (อ่างอาบน้ำ):      2 DFU
  Washing Machine:           2 DFU
  Urinal (โถปัสสาวะ):       2 DFU (tank), 4 DFU (flush valve)

Total DFU → Pipe Size (UPC Table 7-5, horizontal branch):
  ≤3 DFU  → 1½" (40mm)
  ≤6 DFU  → 2"   (50mm)  
  ≤20 DFU → 3"   (80mm)
  ≤42 DFU → 4"   (100mm)
  ≤160 DFU → 6"  (150mm)
```

### 2.2 Drainage Pipe Slope (ความลาดเอียงท่อระบายน้ำ) [UPC 708]
```
Minimum Slope:
  Pipe < 3" (80mm):  1/4" per foot (2% slope) = 1:50
  Pipe 3"-6":         1/8" per foot (1% slope) = 1:100
  Pipe ≥ 8":          1/16" per foot (0.5% slope) = 1:200

Flow Capacity (Manning's Formula for partially full pipe):
  Q = (1/n) × A × R^(2/3) × S^(1/2)
  
  n = 0.009 (PVC), 0.013 (concrete), 0.011 (cast iron)
  A = cross-sectional flow area (m²)
  R = hydraulic radius (m)
  S = slope (m/m)

Recommended fill depth: d/D ≤ 0.5 (half full) for horizontal branches
                         d/D ≤ 0.75 for building drains
```

### 2.3 Vent System (ระบบระบายอากาศ) [UPC Ch.9]
```
Vent Pipe Sizing (UPC Table 9-1):
  Based on DFU served and developed length
  
Main Vent Stack:
  VS_size = max(branch_vent_sizes)
  Minimum: 1½" for < 10 DFU, 2" for 10-24 DFU

Individual Vent (ต่อท่อเดี่ยว):
  ≥ 1¼" (32mm) minimum
  ≥ 1/2 × drain_pipe_size

Circuit Vent:
  Between two most upstream fixtures
  
Trap Seal Protection:
  Trap arm length < developed length limit
  Vent distance from trap: ≤ pipe_diameter × 48 (for ¼"/ft slope)
  Trap seal depth: 2"-4" (50-100mm)
```

---

## 3. SEPTIC SYSTEM — ระบบบำบัดน้ำเสีย

### 3.1 Septic Tank Sizing (ขนาดถังบำบัด) [Thai Building Code]
```
Tank Volume:
  V = 1.5 × Q_day × t + V_sludge
  
  t = retention time = 1-2 days (residential), 0.5-1 day (commercial)
  V_sludge = N × S × T
    N = number of users
    S = sludge accumulation rate = 30 L/person/year (Thailand)
    T = desludging interval = 2-5 years

Minimum Sizes (Thai Standard):
  Residential < 10 persons: 1,000-1,600 L
  Residential 10-20 persons: 2,000 L
  Commercial (small): 3,000-5,000 L
  
Dimensions:
  Length:Width ratio = 2:1 to 4:1
  Liquid depth: 1.2-1.8 m
  Freeboard: 0.3-0.5 m
```

### 3.2 Soakaway / Leach Field (บ่อซึม)
```
Design:
  Trench length: L = Q_day / (soil_percolation_rate × trench_width)
  
Soil Percolation Rate (Thai typical):
  Sandy soil:     40-80 L/m²/day
  Sandy loam:     25-40 L/m²/day
  Clay loam:      15-25 L/m²/day
  Bangkok clay:   10-15 L/m²/day (poor drainage → use aerobic treatment)

Soakaway Pit:
  V_pit = Q_day / percolation_rate
  Diameter: 1.0-1.5 m typical
  Depth: 1.5-3.0 m, at least 1.5m above groundwater
```

### 3.3 Grease Trap (บ่อดักไขมัน) [UPC 1014]
```
Sizing:
  V = Q_peak × t × 1.25
  
  t = retention time = 15 minutes (restaurant), 30 minutes (large kitchen)
  Minimum size: 50 gallons (190 L) for restaurants

Thai Standard:
  Residential kitchen: 20-40 L
  Small restaurant: 100-200 L
  Large commercial: 500-1000+ L
```

---

## 4. RAINWATER / STORM DRAINAGE — ระบบระบายน้ำฝน

### 4.1 Rainfall Intensity (Thai Meteorological Department)
```
Bangkok & Central Thailand:
  2-year storm:  100-120 mm/hr
  5-year storm:  130-150 mm/hr
  10-year storm: 150-170 mm/hr

Rainwater Flow (Rational Method):
  Q = C × I × A / 3600    (m³/s simplified)
  Q = C × I × A × 0.00278 (L/s)
  
  C = runoff coefficient
      0.95 (roof), 0.85 (concrete), 0.35 (lawn), 0.5 (average urban)
  I = rainfall intensity (mm/hr)
  A = catchment area (m²)
```

### 4.2 Roof Drain Sizing
```
Roof Drain Pipe (vertical):
  Q_capacity = 27.8 × d² × √h    (L/s, simplified)
  d = pipe diameter (m), h = head (m)

Gutter Sizing:
  A_gutter = Q / (V_allowable)
  V_allowable = 0.6-0.9 m/s
```

---

## 5. HOT WATER SYSTEM — ระบบน้ำร้อน

### 5.1 Water Heater Sizing
```
Storage Type:
  V_tank = N × demand_per_person × storage_factor
  demand = 30-50 L/person/day (residential)
  storage_factor = 1.0-1.5

Instantaneous Type:
  P = Q × ρ × Cp × ΔT / η    (kW)
  Q = flow rate (L/s)
  Cp = 4.186 kJ/kg·°C
  ΔT = temperature rise (typically 35-45°C for Thai)
  η = 0.95 (electric), 0.80 (gas)
```

### 5.2 Circulation Pump
```
Flow Rate:  Q_circ = heat_loss / (Cp × ΔT_min)
  ΔT_min = 5-10°C (allowable temperature drop in loop)
```

---

## 6. THAI STANDARD REFERENCES (มอก.)

| มาตรฐาน | รายละเอียด |
|---------|-----------|
| **มอก. 17** | ท่อ PVC สำหรับน้ำดื่ม — Class 5/8.5/13.5 (แถบสีน้ำเงิน) |
| **มอก. 136** | ปูนซีเมนต์สำหรับงานบ่อบำบัดน้ำเสีย |
| **มอก. 336** | ท่อ PVC สำหรับงานระบายน้ำ — แถบสีเทา |
| **มอก. 827** | ท่อ PE (Polyethylene) สำหรับน้ำดื่ม |
| **มอก. 998** | ท่อ PPR (Polypropylene Random) — น้ำร้อน-น้ำเย็น |
| **มอก. 999** | ท่อ PB (Polybutylene) |

### Thai PVC Pipe Dimensions (มอก. 17)

| Nominal Size | OD (mm) | ID Class 5 (mm) | ID Class 8.5 (mm) | ID Class 13.5 (mm) |
|-------------|---------|-----------------|-------------------|--------------------|
| ½" (15mm)   | 21.5    | 18.0            | 17.0              | 15.8               |
| ¾" (20mm)   | 26.8    | 22.8            | 21.6              | 20.2               |
| 1" (25mm)   | 33.6    | 29.0            | 27.6              | 26.0               |
| 1½" (40mm)  | 48.4    | 42.6            | 40.8              | 38.8               |
| 2" (50mm)   | 60.5    | 53.6            | 51.4              | 49.0               |
| 3" (80mm)   | 89.1    | 80.0            | 77.0              | 73.6               |
| 4" (100mm)  | 114.3   | 103.2           | 99.4              | 95.2               |

---

## 7. UNIT CONVERSIONS

```
1 GPM (US) = 0.06309 L/s = 3.785 L/min
1 GPM (UK) = 0.07577 L/s
1 CFM     = 0.4719 L/s
1 psi     = 6.895 kPa = 0.0703 kgf/cm²
1 ft H2O  = 2.989 kPa = 0.433 psi
1 bar     = 100 kPa = 14.5 psi
1 inch    = 25.4 mm
1 gallon  = 3.785 L (US), 4.546 L (UK)
```
