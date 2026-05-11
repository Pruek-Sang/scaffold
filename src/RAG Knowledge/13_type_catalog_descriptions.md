# 13 Type Catalog Descriptions

> ไฟล์นี้อธิบาย type ที่ระบบอนุญาตให้ใช้ ไม่ใช่ให้ AI สร้าง type ใหม่เอง

## Room Types

### bedroom
- ไทย: ห้องนอน
- ใช้เมื่อ: ต้องการพื้นที่พักอาศัยส่วนตัว
- required data: floor, approximate area, occupants, window/ventilation preference
- linked outputs: room schedule, electrical point estimate, door/window schedule, BOQ

### bathroom
- ไทย: ห้องน้ำ
- ใช้เมื่อ: มีพื้นที่สุขภัณฑ์/อาบน้ำ/ล้างหน้า
- required data: fixture list, wet/dry zone, floor drain, ventilation, water heater if any
- linked rules: PLUMB_FIXTURE_COUNT_001, ACCESS_ELDER_PROFILE_001 if elderly profile
- warning: ห้ามเดาจำนวน fixture สำหรับ review-ready document

### kitchen
- ไทย: ครัว
- variants: light_cooking, heavy_cooking, thai_kitchen_separate, open_kitchen
- required data: cooking intensity, sink count, ventilation, appliance list
- linked outputs: plumbing fixture schedule, electrical load schedule, material takeoff

### elder_rest_area
- ไทย: พื้นที่พัก/ห้องพักผู้สูงอายุ
- ใช้เมื่อ: lifestyle/accessibility profile มีผู้สูงอายุ
- required data: mobility level, proximity to bathroom, floor level
- linked rules: ACCESS_ELDER_PROFILE_001

## Fixture Types

### toilet
- ไทย: โถสุขภัณฑ์
- discipline: plumbing_sanitary
- required data: count, location, drainage connection placeholder
- output: fixture schedule, sanitary notes, BOQ

### basin
- ไทย: อ่างล้างหน้า
- discipline: plumbing_sanitary
- required data: count, water supply, waste connection placeholder

### shower
- ไทย: จุดอาบน้ำ/shower
- discipline: plumbing_sanitary/electrical if water heater
- required data: count, floor drain relation, water heater yes/no

### floor_drain
- ไทย: ตะแกรงระบายน้ำพื้น
- discipline: sanitary
- required data: count, room relation, slope direction if known

### sink
- ไทย: อ่างล้างจาน/ซิงก์
- discipline: plumbing_sanitary
- required data: count, kitchen type, grease control placeholder if heavy cooking

## Electrical Components

### lighting_point
- ไทย: จุดโคมไฟ
- required data: room, quantity, switching intent
- output: electrical point schedule, lighting layout notes

### receptacle
- ไทย: เต้ารับ
- required data: room, quantity, appliance relation if dedicated
- warning: wet area/outdoor placement requires review

### dedicated_appliance
- ไทย: เครื่องใช้ไฟฟ้าที่ควรแยกวงจร
- required data: rated power/current, location, usage profile
- output: load schedule, circuit schedule

### distribution_board
- ไทย: ตู้ไฟ/ตู้เมน/ตู้ย่อย
- required data: service profile, circuit list, location placeholder
- warning: final design requires electrical engineer review

## BIM Object Types

### bim_wall
- purpose: wall object for geometry/schedule/export
- required data: thickness, height, material profile, level
- output: area/quantity/material schedule

### bim_door
- purpose: door object for schedule/accessibility review
- required data: width, height, room relation, swing if known

### bim_window
- purpose: window object for daylight/ventilation/shading concepts
- required data: width, height, orientation, room relation

### bim_fixture
- purpose: fixture object for plumbing/electrical/BOQ relation
- required data: fixture_type, room_id, count or instance placement

## Solar Components

### pv_panel
- required data: target capacity or available roof area, roof orientation, obstruction/shading
- warning: preliminary unless roof survey and utility requirement confirmed

### inverter
- required data: system capacity, grid/off-grid/hybrid intent
- warning: final equipment selection requires specialist review

### battery
- required data: backup intent, critical loads, autonomy target
- warning: cost and safety implications must be reviewed
