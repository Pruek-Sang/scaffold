# 🔀 BIM Edge Case Reference — Combined Scenarios
# =====================================================================
# Real construction site scenarios that require coordination between
# Electrical + Civil/Structural + Sanitary/Plumbing disciplines
# =====================================================================

## 1. BEAM-PIPE CLASH (คานชนท่อ)
**Problem:** Plumbing pipe passes through reinforced concrete beam
**Solution:** Sleeve (ปลอกสวม) through beam at specified location
**Rule:** Sleeve diameter ≤ 1/3 beam depth, located in middle third of span
         Sleeve must be cast in place, not core-drilled after
**Ref:** ACI 318 Section 6.3 (Conduits and pipes embedded in concrete)

## 2. SLAB OPENING (การเจาะพื้น)
**Problem:** Opening for pipe/duct too close to column
**Rule:** Minimum distance from column face = 2× slab thickness
         Maximum opening = 1/3 of slab span
         Additional reinforcement around opening required
**Ref:** ACI 318 Section 8.5

## 3. CEILING VOID (พื้นที่บนฝ้า)
**Problem:** MEP services (duct, pipe, conduit) don't fit in ceiling void
**Rule:** Total service space = Σ(pipe diameters) + clearances
         Minimum 300mm for residential, 500mm for commercial
         Beam depth affects available void → may need to upsize floor height
**Ref:** BIM Execution Plan (BEP) standards

## 4. WATER TANK ON ROOF (ถังน้ำบนดาดฟ้า)
**Problem:** Structural slab must support water tank + water weight
**Rule:** 1L water = 1 kg, tank dead load = water weight × 1.15
         Load must be included in structural analysis
         Slab may need thickening or additional beams
**Ref:** ASCE 7 Load combinations

## 5. ELECTRICAL ROOM (ห้องไฟฟ้า)
**Problem:** MDB room sizing, ventilation, structural requirements
**Rule:** MEA/PEA: minimum 2.5×2.5m for <500kVA
         Ventilation: natural or mechanical (min 6 air changes/hour)
         Floor loading: 500 kg/m² for heavy equipment
**Ref:** MEA/PEA Regulations, NEC 110.26

## 6. SEPTIC TANK SETBACK (ระยะถอยร่นถังบำบัด)
**Problem:** Septic tank too close to building or water source
**Rule:** Building: 2-5m, Water source: 30m, Property line: 2m
         Must be accessible for desludging truck (minimum 4m road width)
**Ref:** Thai Building Code, Ministry of Public Health Regulation

## 7. TRENCH COORDINATION (การฝังท่อร่วมร่อง)
**Problem:** Multiple services in same underground trench
**Rule:** Horizontal separation: water-sanitary ≥ 3m (UPC)
         Vertical order (top to bottom): Electrical → Water → Sanitary
         Electrical conduit must be ≥ 300mm above water pipe
**Ref:** UPC 312.2, NEC 300.5

## 8. FLOOR-TO-FLOOR HEIGHT (ความสูงระหว่างชั้น)
**Problem:** Insufficient clear height after structure+MEP
**Rule:** Residential clear height ≥ 2.40m (Thai Building Code)
         F2F = Clear Height + Beam + Slab + Ceiling Void + Floor Finish
         Typical: F2F = 2600 + 500 + 150 + 400 + 100 = 3750mm
**Ref:** Thai Building Code, Ministerial Regulation No.55

## 9. FIRE PROTECTION CLEARANCE (ระยะหัวสปริงเกอร์)
**Problem:** Sprinkler heads blocked by structural beams
**Rule:** Distance from beam edge ≥ 2× beam depth for spray pattern
         Sprinkler spacing ≤ 4.6m for light hazard (NFPA 13)
         Beam depth > 350mm may require additional sprinklers below beam
**Ref:** NFPA 13, Thai Fire Code

## 10. MEP SHAFT (ปล่องท่อรวม)
**Problem:** Shaft too small for all services
**Rule:** Shaft area = Σ(service areas) × 1.3 (30% spare)
         Minimum access door: 600×1200mm
         Fire stopping at each floor level (UL 1479)
**Ref:** ASHRAE, NFPA 101

## 11. PUMP VIBRATION (แรงสั่นสะเทือนจากปั๊ม)
**Problem:** Pump vibration transmitted to structure
**Rule:** Dynamic Amplification Factor (DAF) = 1.5-2.0
         Effective load = static weight × DAF
         Use inertia base + spring isolators for pumps > 5HP
**Ref:** ASHRAE Applications, Chapter 48

## 12. CONSTRUCTABILITY CHECKLIST (รายการตรวจสอบความพร้อมก่อสร้าง)
1. [ ] All beam openings coordinated with MEP drawings
2. [ ] Slab depressions for bathrooms at correct locations
3. [ ] Electrical room floor loading checked
4. [ ] Water tank support beams designed
5. [ ] Septic tank accessible for maintenance
6. [ ] Ceiling void accommodates largest duct/pipe
7. [ ] Sprinkler layout coordinated with beam layout
8. [ ] Shaft sizes accommodate all risers
9. [ ] Underground services separated correctly
10. [ ] Floor heights provide adequate clear height
