# 04 Formula Reference Cards

> ไฟล์นี้อธิบายสูตรและตัวแปร ไม่ใช่ code คำนวณ ค่า final ต้องมาจาก deterministic calculation engine เท่านั้น

## FORM-ELEC-LOAD-001 — Preliminary Electrical Load Aggregation

```yaml
id: FORM_ELEC_LOAD_001
category: formula_reference
discipline: electrical
summary: "อธิบายการรวมโหลดไฟฟ้าเบื้องต้นจากอุปกรณ์/วงจร/ห้อง"
calculation_owner: deterministic_engine
variables:
  connected_load:
    unit: "W | kW | VA"
    description: "โหลดรวมที่ติดตั้งหรือระบุในอุปกรณ์"
  demand_factor:
    unit: "ratio"
    description: "ตัวประกอบความต้องการใช้งานพร้อมกัน ต้องมาจาก rule/config ที่ตรวจแล้ว"
  circuit_load:
    unit: "A | VA"
    description: "โหลดของวงจรหลังแปลงตามระบบแรงดัน/เฟส"
required_inputs:
  - appliance_list
  - rated_power_or_current
  - voltage_profile
  - circuit_grouping
limitations:
  - "ห้ามให้ LLM เดา demand factor"
  - "ถ้าข้อมูลอุปกรณ์ไม่ครบให้ mark provisional"
```

## FORM-ELEC-VD-001 — Voltage Drop Reference

```yaml
id: FORM_ELEC_VD_001
category: formula_reference
discipline: electrical
summary: "อธิบายแนวคิดแรงดันตกที่สัมพันธ์กับกระแส ระยะสาย และคุณสมบัติของตัวนำ"
calculation_owner: deterministic_engine
variables:
  load_current:
    symbol: I
    unit: A
    description: "กระแสโหลดของวงจร"
  circuit_length:
    symbol: L
    unit: m
    description: "ระยะทางเดินสายตาม routing จริงหรือ estimate ที่ยืนยันแล้ว"
  conductor_property:
    unit: "ohm/m or impedance reference"
    description: "ค่าคุณสมบัติของสายตามชนิด/ขนาด/วิธีติดตั้ง"
  voltage_drop:
    unit: "V or %"
    description: "ค่าที่คำนวณได้จาก engine"
required_inputs:
  - load_current
  - circuit_length
  - conductor_material
  - cable_size
  - phase_type
  - voltage_profile
limitations:
  - "ไม่ระบุ limit เป็นตัวเลขในไฟล์นี้จนกว่าจะ map กับ standard clause ที่ verified"
  - "ต้องตรวจ method of installation และ derating ใน rule engine แยกต่างหาก"
```

## FORM-AREA-001 — Area Schedule Aggregation

```yaml
id: FORM_AREA_001
category: formula_reference
discipline: architectural
summary: "อธิบายการรวมพื้นที่จาก room geometry เพื่อใช้ room schedule, BOQ, และ concept pack"
calculation_owner: deterministic_engine
variables:
  room_area:
    unit: "m2"
    description: "พื้นที่ห้องที่คำนวณจาก geometry"
  gross_floor_area:
    unit: "m2"
    description: "พื้นที่รวมต่อชั้น ตาม policy ที่กำหนด"
required_inputs:
  - room_geometry
  - floor_index
  - area_policy
limitations:
  - "ต้องแยก net/gross/semi-outdoor ตาม policy"
```

## FORM-PLUMB-FIXTURE-001 — Fixture Count Reference

```yaml
id: FORM_PLUMB_FIXTURE_001
category: formula_reference
discipline: plumbing_sanitary
summary: "อธิบายว่าจำนวนสุขภัณฑ์มีผลต่อ pipe schedule, fixture schedule, BOQ และ review checklist"
calculation_owner: deterministic_engine
variables:
  fixture_count:
    unit: "count"
    description: "จำนวนสุขภัณฑ์แต่ละชนิด"
  fixture_type:
    unit: "enum"
    description: "ชนิดสุขภัณฑ์ เช่น toilet, basin, shower, sink"
required_inputs:
  - room_type
  - fixture_type
  - fixture_count
limitations:
  - "ห้ามเดาจำนวน fixture สำหรับเอกสาร review-ready"
  - "pipe sizing rule ต้องอยู่ใน engine และต้องมี standard source แยก"
```

## FORM-SOLAR-PRELIM-001 — Solar Preliminary Sizing Reference

```yaml
id: FORM_SOLAR_PRELIM_001
category: formula_reference
discipline: solar
summary: "อธิบายหลักคิดการ sizing solar เบื้องต้นจาก load profile, roof area, orientation และ output intent"
calculation_owner: deterministic_engine
variables:
  daily_energy_use:
    unit: "kWh/day"
    description: "พลังงานใช้ต่อวันจาก load profile หรือ bill estimate"
  roof_area_available:
    unit: "m2"
    description: "พื้นที่หลังคาที่ใช้ติดตั้งได้หลังหัก obstruction และ access"
  system_capacity:
    unit: "kWp"
    description: "ขนาดระบบเบื้องต้นจาก engine"
required_inputs:
  - load_profile_or_electric_bill
  - roof_area
  - roof_orientation
  - shading_condition
  - grid_or_backup_intent
limitations:
  - "preliminary เท่านั้นถ้าไม่มี shading analysis และข้อกำหนด utility"
```

## FORM-MTO-001 — Material Takeoff Reference

```yaml
id: FORM_MTO_001
category: formula_reference
discipline: document_quantity
summary: "อธิบายการถอดปริมาณวัสดุจาก model object, room schedule, fixture schedule และ rule assumptions"
calculation_owner: deterministic_engine
variables:
  object_quantity:
    unit: "count | m | m2 | m3"
    description: "ปริมาณจาก BIM/model objects"
  waste_factor:
    unit: "ratio"
    description: "factor เผื่อสูญเสีย ต้องมาจาก policy/config ที่ตรวจแล้ว"
required_inputs:
  - model_objects
  - material_catalog
  - measurement_policy
limitations:
  - "ราคาไม่ควรอยู่ใน RAG ต้องอยู่ DB พร้อม timestamp"
  - "BOQ draft ต้องแยก assumption และ exclusion"
```
