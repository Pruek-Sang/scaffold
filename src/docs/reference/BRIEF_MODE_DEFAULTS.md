# Brief Mode Defaults — Thai Residential BIM Reference

> **ไฟล์อ้างอิงค่าเริ่มต้น (Smart Defaults)** สำหรับระบบ Brief Mode
> ทุกค่าอ้างอิงมาตรฐานไทย: วสท. (EIT), มยผ. (DPT), พ.ร.บ.ควบคุมอาคาร,
> มอก. (TIS), กฟผ. (EGAT), กพร. (DEDE), และข้อกำหนดเฉพาะท้องที่

---

## Table of Contents

1. [Architecture (~35 entries)](#1-architecture)
2. [Electrical (~40 entries)](#2-electrical)
3. [Sanitary/Plumbing (~30 entries)](#3-sanitaryplumbing)
4. [Civil/Structural (~30 entries)](#4-civilstructural)
5. [Building Code / Legal (~15 entries)](#5-building-code--legal)
6. [Solar/Energy (~25 entries)](#6-solarenergy)
7. [HVAC (~15 entries)](#7-hvac)
8. [Kitchen (~15 entries)](#8-kitchen)
9. [Edge Cases / Special Equipment (~50 entries)](#9-edge-cases--special-equipment)

---

## Legend

| Column | Description |
|--------|-------------|
| **Key** | Dot-notation key used in `spec_json` and default lookup |
| **Default Value** | The smart default value |
| **Unit** | Measurement unit |
| **Data Type** | Python/JSON data type |
| **Discipline** | Engineering discipline (arch/elec/sanitary/civil/solar/hvac/legal) |
| **Subcategory** | Functional sub-group |
| **Source Standard** | Thai standard code or name |
| **Source Article** | Specific section/article within the standard |
| **Applicability** | `always` = default for all projects; otherwise conditional |
| **Confidence** | `high` = directly from standard; `medium` = common practice; `low` = estimate |
| **Notes (TH)** | Thai explanation |
| **Engineer Only** | `true` = requires engineer override to change |

---

## 1. Architecture

### 1.1 Walls

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.wall.thickness_interior` | 100 | mm | int | walls | วสท. 1008-38 §3.1 / มยผ. 2101 | ข้อ 3.1 ผนังภายใน | always | high | ผนังก่ออิฐครึ่งแผ่น + ฉาบ 2 ด้าน (อิฐ 70mm + ฉาบ 15mm × 2) | false |
| `architecture.wall.thickness_exterior` | 200 | mm | int | walls | วสท. 1008-38 §3.1 / มยผ. 2101 | ข้อ 3.1 ผนังภายนอก | always | high | ผนังก่ออิฐเต็มแผ่น + ฉาบ 2 ด้าน (อิฐ 170mm + ฉาบ 15mm × 2) | false |
| `architecture.wall.plaster_thickness` | 15 | mm | int | walls | มยผ. 2101 | ข้อ 5.2.3 | always | high | ความหนาฉาบปูน 1 ด้าน (ไม่รวมใน thickness) | false |
| `architecture.wall.height_default` | 2700 | mm | int | walls | พ.ร.บ.ควบคุมอาคาร 2522 | มาตรา 29 (ความสูงชั้น) | always | high | ความสูงผนัง = ความสูงเพดานโล่ง อย่างน้อย 2.60m ตามกฎหมาย + เผื่อ | false |
| `architecture.wall.retaining_max_before_eng` | 3.0 | m | float | walls | วสท. 2101 | §5.1 | always | medium | กำแพงกันดินสูงเกิน 3m ต้องวิศวกรรับรอง | true |

### 1.2 Doors

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.door.width_interior` | 800 | mm | int | doors | พ.ร.บ.ควบคุมอาคาร 2522 | มาตรา 29 / กฎกระทรวง ฉ.55 ข้อ 6 | always | high | ความกว้างประตูภายในไม่น้อยกว่า 80cm | false |
| `architecture.door.width_main_entrance` | 1000 | mm | int | doors | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 6 | always | high | ประตูทางเข้าหลักควรกว้าง 1.0m | false |
| `architecture.door.width_bathroom` | 700 | mm | int | doors | มยผ. 2101 | §4.2 | always | medium | ประตูห้องน้ำ 0.70m เป็นขนาดมาตรฐาน | false |
| `architecture.door.height_default` | 2000 | mm | int | doors | มยผ. 2101 | §4.2 | always | high | ความสูงประตูมาตรฐาน 2.0m | false |
| `architecture.door.type_default` | hollow_core | — | str | doors | ทั่วไป | — | always | medium | ประตูไม้อัดภายใน (hollow core) ราคาประหยัด | false |

### 1.3 Windows

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.window.width_default` | 1500 | mm | int | windows | มยผ. 2101 | §4.3 | always | medium | หน้าต่างกว้าง 1.5m เป็นขนาดมาตรฐานทั่วไป | false |
| `architecture.window.height_default` | 1100 | mm | int | windows | มยผ. 2101 | §4.3 | always | medium | หน้าต่างสูง 1.1m เป็นขนาดมาตรฐานทั่วไป | false |
| `architecture.window.sill_height` | 900 | mm | int | windows | มยผ. 2101 | §4.3 | always | high | ระดับขอบล่างหน้าต่าง 0.9m จากพื้น | false |
| `architecture.window.type_default` | sliding | — | str | windows | ทั่วไป | — | always | high | หน้าต่างบานเลื่อนอลูมิเนียม เป็นที่นิยมในไทย | false |
| `architecture.window.glass_type_default` | clear_6mm | — | str | windows | มอก. 965-2551 | §4.1 | always | medium | กระจกใส 6mm ราคาประหยัด (SHGC ~0.82, U 5.8) | false |

### 1.4 Stairs

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.stair.width_min` | 800 | mm | int | stairs | กฎกระทรวง ฉ.55 (2543) | ข้อ 23 | residential; applicability review required | inspected authority | ความกว้างสุทธิตามข้อ 23; ไม่ใช่ระยะรวมผนัง/ราว | false |
| `architecture.stair.rise_max` | 200 | mm | int | stairs | กฎกระทรวง ฉ.55 (2543) | ข้อ 23 | residential; applicability review required | inspected authority | ความสูงลูกตั้งไม่เกิน 20cm | false |
| `architecture.stair.tread_min` | 220 | mm | int | stairs | กฎกระทรวง ฉ.55 (2543) | ข้อ 23 | residential; applicability review required | inspected authority | ลูกนอนสุทธิหลังหักส่วนเหลื่อม | false |
| `architecture.stair.headroom_min` | 1900 | mm | int | stairs | กฎกระทรวง ฉ.55 (2543) | ข้อ 23 | residential; applicability review required | inspected authority | ต้องวัดจาก geometry เหนือขั้น/ชานพักจริง; ค่า default ไม่ใช่ผลตรวจผ่าน | false |
| `architecture.stair.railing_height` | 900 | mm | int | stairs | preliminary design choice | profile v1 | preliminary centreline only | needs engineer review | ไม่ใช่ข้อกำหนดราวกันตกที่ตรวจยืนยันแล้ว | false |
| `architecture.stair.rise_default` | 175 | mm | int | stairs | preliminary design choice | profile v1 | residential preliminary solver | medium | ค่าเป้าหมาย; ลูกตั้งจริงเท่ากันทุกขั้นและหารจากระดับชั้นจริง | false |
| `architecture.stair.tread_default` | 260 | mm | int | stairs | preliminary design choice | profile v1 | residential preliminary solver | medium | ลูกนอนสุทธิที่เลือก ไม่อ้างเป็นข้อบังคับ วสท. | false |
| `architecture.stair.width_default` | 1000 | mm | int | stairs | preliminary design choice | profile v1 | residential preliminary solver | medium | ความกว้างสุทธิที่เลือก ไม่ใช่ความกว้างขั้นต่ำตามกฎหมาย | false |

Authority correction (2026-10-08): the inspected [BMA compilation, PDF p.5,
clause 23](https://webportal.bangkok.go.th/public/user_files_editor/95/ITA2566/O4/CI/ci-11.pdf)
also limits each flight's vertical rise to 3m and requires access/landing
dimensions at least the stair clear width. Clause 14 concerns sign supports,
not stairs. This correction is not a complete current local-permit/legal
assessment. Historical migration/seed metadata is NOT silently rewritten or
claimed migrated by this document edit.

The preliminary U-stair source uses
`SCAFFOLD-RESIDENTIAL-PRELIMINARY-STAIR/1` in
`app/services/calculators/stair_geometry.py`, not unverified historical
catalog citations. It records actual treads/risers/landings, source provenance
and unresolved headroom/guard/structure/finish/access gaps. A 900mm rail
centreline is not a designed guard assembly. Do not derive timber patterns,
structural thickness, material quantities or BOQ from that line.

### 1.5 Roof

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.roof.pitch_angle` | 30 | deg | int | roof | มยผ. 2101 | §5.1 | always | high | หลังคาบ้านไทยทั่วไป 30° (พิทช์ 6/12) | false |
| `architecture.roof.overhang` | 1000 | mm | int | roof | ทั่วไป | — | always | high | ชายคายื่น 1.0m กันแดดฝนตามคติไทย | false |
| `architecture.roof.type_default` | gable | — | str(enum) | roof | ทั่วไป | — | always | high | หลังคาทรงจั่วนิยมมากที่สุดในบ้านไทย | false |
| `architecture.roof.gutter_size` | 125 | mm | int | roof | มยผ. 3101-51 | §5.7 | always | medium | รางน้ำฝน PVC ขนาด 5" (125mm) | false |
| `architecture.roof.downpipe_size` | 75 | mm | int | roof | มยผ. 3101-51 | §5.7 | always | medium | ท่อระบายน้ำฝน PVC ขนาด 3" (75mm) | false |
| `architecture.roof.material_default` | csp_roofing | — | str | roof | มอก. 380-2530 | §3 | always | high | หลังคาเมทัลชีท (CSP) เหล็กเคลือบสังกะสี | false |

### 1.6 Floor

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.floor.thickness_ground` | 150 | mm | int | floor | วสท. 1008-38 | §4.1 | always | high | พื้นคอนกรีตชั้นล่างหนา 15cm (รวมพื้นทรายอัด) | false |
| `architecture.floor.thickness_upper` | 125 | mm | int | floor | วสท. 1008-38 | §4.1 | always | high | พื้นคอนกรีตชั้นบนหนา 12.5cm | false |
| `architecture.floor.finish_thickness` | 10 | mm | int | floor | มยผ. 2101 | §5.2 | always | medium | ความหนากระเบื้อง + ปูนกาว ~10mm | false |
| `architecture.floor.tile_size_default` | 400x400 | mm | str | floor | มอก. 2398-2560 | §4 | always | high | กระเบื้องเซรามิกขนาด 40×40cm นิยมที่สุด | false |

### 1.7 Ceiling

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.ceiling.height_default` | 2700 | mm | int | ceiling | พ.ร.บ.ควบคุมอาคาร 2522 | มาตรา 29 | always | high | เพดานสูง 2.70m (กฎหมายขั้นต่ำ 2.60m) | false |
| `architecture.ceiling.material_default` | gypsum_board | — | str | ceiling | ทั่วไป | — | always | high | ฝ้ายิปซัม 9mm ทาสีขาว นิยมที่สุดในไทย | false |

### 1.8 Balcony

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.balcony.depth_min` | 1200 | mm | int | balcony | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 22 | always | medium | ระเบียงลึก 1.2m ใช้เป็นพื้นที่นั่งเล่นได้ | false |
| `architecture.balcony.railing_height` | 1100 | mm | int | balcony | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 16 | always | high | ราวระเบียงสูงไม่น้อยกว่า 1.10m | false |
| `architecture.balcony.drainage_slope` | 1.0 | % | float | balcony | มยผ. 2101 | §5.3 | always | medium | ความลาดพื้นระเบียงอย่างน้อย 1% | false |

### 1.9 Parking and Fence

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `architecture.parking.carport_size_width` | 3000 | mm | int | parking | ทั่วไป | — | always | high | ที่จอดรถกว้าง 3.0m | false |
| `architecture.parking.carport_size_length` | 6000 | mm | int | parking | ทั่วไป | — | always | high | ที่จอดรถยาว 6.0m | false |
| `architecture.fence.height_front` | 2000 | mm | int | fence | มยผ. 2101 | §6.1 | always | high | รั้วหน้าบ้านสูง 2.0m | false |
| `architecture.fence.thickness` | 100 | mm | int | fence | มยผ. 2101 | §6.1 | always | medium | รั้วก่ออิฐหนา 100mm | false |

---

## 2. Electrical

### 2.1 Supply

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.supply.voltage` | 220 | V | int | supply | กฟผ. / วสท. 2001-56 | §4.1 | always | high | แรงดันไฟฟ้าบ้าน 220V 1 เฟส | false |
| `electrical.supply.frequency` | 50 | Hz | int | supply | กฟผ. / วสท. 2001-56 | §4.1 | always | high | ความถี่ 50Hz | false |
| `electrical.supply.phases` | 1 | — | int | supply | กฟผ. | — | always | high | บ้านพักอาศัยใช้ไฟฟ้า 1 เฟส (220V) | false |

### 2.2 Main Panel

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.main_panel.breaker_main_rating` | 63 | A | int | main_panel | วสท. 2001-56 | §5.2 | always | high | เซฟตี้คัทเอาท์ / เมนเบรกเกอร์ 63A สำหรับบ้านทั่วไป | true |
| `electrical.main_panel.mcb_type` | C_curve | — | str | main_panel | วสท. 2001-56 | §5.3 | always | high | MCB Type C (IEC 60898-1) สำหรับบ้านพักอาศัย | false |
| `electrical.main_panel.location` | ground_floor | — | str | main_panel | วสท. 2001-56 | §6.2 | always | medium | แผงเมนวางชั้นล่าง ใกล้ทางเข้า | false |
| `electrical.main_panel.enclosure_rating` | IP54 | — | str | main_panel | IEC 60529 | — | always | medium | ตู้เมนกันน้ำกันฝุ่นระดับ IP54 ภายนอกอาคาร | false |

### 2.3 Wiring

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.wire.size_lighting` | 2.5 | mm² | float | wiring | วสท. 2001-56 | §8.3.1 | always | high | สายไฟวงจรแสงสว่าง THW 1×2.5mm² (อย่างน้อย 1.5mm² แต่ 2.5mm² safe) | false |
| `electrical.wire.size_power` | 4.0 | mm² | float | wiring | วสท. 2001-56 | §8.3.2 | always | high | สายไฟวงจรเต้าเสียบ THW 1×4.0mm² | false |
| `electrical.wire.size_main` | 16.0 | mm² | float | wiring | วสท. 2001-56 | §8.3.1 | always | high | สายไฟเมนจากมิเตอร์ถึงตู้ THW 16mm² (สำหรับบ้าน 63A) | true |
| `electrical.wire.material` | copper_THW | — | str | wiring | มอก. 11-2553 | §3 | always | high | สายทองแดง THW หุ้มฉนวน PVC | false |
| `electrical.wire.conduit_type` | PVC_conduit | — | str | wiring | มอก. 107-2533 | §3 | always | high | ท่อร้อยสาย PVC | false |
| `electrical.wire.conduit_size` | 20 | mm | int | wiring | ทั่วไป | — | always | medium | ท่อ PVC ขนาด 20mm (3/4") สำหรับสายทั่วไป | false |

### 2.4 Circuits

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.circuit.max_outlets_per_circuit` | 8 | — | int | circuits | วสท. 2001-56 | §9.5.1 | always | high | ต่อเต้าเสียบได้ไม่เกิน 8 จุดต่อวงจรสำหรับบ้าน | false |
| `electrical.circuit.max_lights_per_circuit` | 10 | — | int | circuits | วสท. 2001-56 | §9.5.2 | always | high | ต่อดวงโคมได้ไม่เกิน 10 จุดต่อวงจร | false |
| `electrical.circuit.dedicated_ac` | true | — | bool | circuits | วสท. 2001-56 | §9.6.1 | always | high | แอร์ต้องมีวงจรเฉพาะ (dedicated circuit) | true |
| `electrical.circuit.dedicated_water_heater` | true | — | bool | circuits | วสท. 2001-56 | §9.6.2 | always | high | เครื่องทำน้ำอุ่นต้องมีวงจรเฉพาะ | true |
| `electrical.circuit.dedicated_kitchen_appliances` | true | — | bool | circuits | วสท. 2001-56 | §9.6.3 | always | medium | เตาไฟฟ้า/เตาอบ ต้องมีวงจรเฉพาะ | true |

### 2.5 Outlets

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.outlets.per_bedroom` | 4 | — | int | outlets | วสท. 2001-56 | §9.4.1 | always | medium | เต้าเสียบห้องนอน 4 จุด ตามคู่มือ วสท. | false |
| `electrical.outlets.per_bathroom` | 1 | — | int | outlets | วสท. 2001-56 | §9.4.2 | always | medium | เต้าเสียบห้องน้ำ 1 จุด (แบบกันน้ำ GFCI/RCD) | false |
| `electrical.outlets.per_kitchen` | 8 | — | int | outlets | วสท. 2001-56 | §9.4.3 | always | medium | เต้าเสียบครัว 8 จุด สำหรับเครื่องใช้ไฟฟ้า | false |
| `electrical.outlets.per_living_room` | 6 | — | int | outlets | วสท. 2001-56 | §9.4.4 | always | medium | เต้าเสียบห้องนั่งเล่น 6 จุด | false |
| `electrical.outlets.per_hallway` | 2 | — | int | outlets | ทั่วไป | — | always | medium | เต้าเสียบทางเดิน 2 จุด | false |
| `electrical.outlets.height_default` | 300 | mm | int | outlets | มยผ. 2101 | §7.2 | always | high | ความสูงเต้าเสียบ 30cm จากพื้น | false |
| `electrical.outlets.type_default` | universal | — | str | outlets | มอก. 166-2549 | §3 | always | high | เต้าเสียบแบบ Universal รับได้ทั้ง 2PIN/3PIN | false |
| `electrical.outlets.per_bedroom_extra_ac` | 1 | — | int | outlets | วสท. 2001-56 | §9.6.1 | always | medium | เต้าเสียบสำหรับแอร์ 1 จุดต่อห้องนอน | false |

### 2.6 Lighting

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.lighting.lux_living` | 200 | lux | int | lighting | วสท. มาตรฐานแสงสว่างภายใน | §4.1 | always | high | ห้องนั่งเล่น 200 lux (ตาม EH&S ม.6) | false |
| `electrical.lighting.lux_bedroom` | 150 | lux | int | lighting | วสท. มาตรฐานแสงสว่างภายใน | §4.2 | always | high | ห้องนอน 150 lux | false |
| `electrical.lighting.lux_kitchen` | 300 | lux | int | lighting | วสท. มาตรฐานแสงสว่างภายใน | §4.3 | always | high | ห้องครัว 300 lux | false |
| `electrical.lighting.lux_bathroom` | 200 | lux | int | lighting | วสท. มาตรฐานแสงสว่างภายใน | §4.4 | always | high | ห้องน้ำ 200 lux (รวมแสงเฉพาะจุดที่กระจก) | false |
| `electrical.lighting.lux_hallway` | 100 | lux | int | lighting | วสท. มาตรฐานแสงสว่างภายใน | §4.5 | always | high | ทางเดิน 100 lux | false |
| `electrical.lighting.lux_stair` | 150 | lux | int | lighting | วสท. มาตรฐานแสงสว่างภายใน | §4.6 | always | medium | บันได 150 lux | false |
| `electrical.lighting.lumens_per_watt_led` | 100 | lm/W | int | lighting | — | — | always | high | LED มาตรฐาน 100 ลูเมนต่อวัตต์ | false |
| `electrical.lighting.switch_height` | 1200 | mm | int | lighting | มยผ. 2101 | §7.2 | always | high | สวิตช์ไฟสูง 1.20m จากพื้น | false |
| `electrical.lighting.lights_per_room_per_sqm` | 0.15 | — | float | lighting | ทั่วไป | — | always | medium | ประมาณ 1 ดวงโคมต่อ 7 ตร.ม. (0.15 ดวง/ตร.ม.) | false |

### 2.7 Grounding & Protection

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.grounding.system_type` | TT | — | str | grounding | วสท. 2001-56 | §3.1.1 | always | high | ระบบสายดิน TT (บ้านทั่วไปไทย) | true |
| `electrical.grounding.earth_rod_depth` | 2.5 | m | float | grounding | วสท. 2001-56 | §3.2.2 | always | high | แท่งดินลึกไม่น้อยกว่า 2.50m | true |
| `electrical.grounding.earth_resistance_max` | 25 | ohm | int | grounding | วสท. 2001-56 | §3.3.1 | always | high | ค่าความต้านทานดินไม่เกิน 25 โอห์ม | true |
| `electrical.grounding.gfci_sensitivity` | 30 | mA | int | grounding | วสท. 2001-56 | §5.5.1 | always | high | GFCI/RCD 30mA สำหรับวงจรทั่วไป | false |
| `electrical.protection.surge_arrester_type` | Type_2 | — | str | protection | IEC 61643-11 | §6 | always | medium | Surge Arrester Type 2 สำหรับบ้าน (8/20µs) | false |
| `electrical.protection.fire_alarm_type` | smoke_detector | — | str | protection | วสท. 2001-56 | §12.1 | always | medium | เครื่องตรวจจับควัน (Smoke Detector) โดยเฉพาะชั้น 2+ | false |

### 2.8 Voltage Drop

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.voltage_drop.max_pct_feeder` | 2.0 | % | float | voltage_drop | วสท. 2001-56 | §4.2.1 | always | high | แรงดันตกสูงสุดวงจรจ่าย 2% | true |
| `electrical.voltage_drop.max_pct_branch` | 3.0 | % | float | voltage_drop | วสท. 2001-56 | §4.2.2 | always | high | แรงดันตกสูงสุดวงจรย่อย 3% | true |
| `electrical.voltage_drop.max_pct_total` | 5.0 | % | float | voltage_drop | วสท. 2001-56 | §4.2.3 | always | high | แรงดันรวมไม่เกิน 5% | true |

### 2.9 Load Calculation

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.load_calc.demand_factor_general` | 0.8 | — | float | load_calc | วสท. 2001-56 | §7.2.1 | always | high | Demand factor สำหรับเต้าเสียบทั่วไป 80% | true |
| `electrical.load_calc.demand_factor_lighting` | 1.0 | — | float | load_calc | วสท. 2001-56 | §7.2.2 | always | high | Demand factor สำหรับแสงสว่าง 100% | true |
| `electrical.load_calc.power_factor` | 0.85 | — | float | load_calc | วสท. 2001-56 | §7.3 | always | high | Power factor 0.85 สำหรับบ้าน | true |
| `electrical.load_calc.max_load_per_circuit` | 80 | % | float | load_calc | วสท. 2001-56 | §5.4.1 | always | high | โหลดสูงสุดไม่เกิน 80% ของพิกัดเบรกเกอร์ | true |

### 2.10 RCBO

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `electrical.rcbo.per_bathroom` | true | — | bool | rcbo | วสท. 2001-56 | §5.5.2 | always | high | ทุกห้องน้ำต้องมี RCBO (RCD 30mA) | false |
| `electrical.rcbo.per_outdoor_circuit` | true | — | bool | rcbo | วสท. 2001-56 | §5.5.3 | always | high | วงจรภายนอกอาคารต้องมี RCD | false |
| `electrical.rcbo.per_kitchen_circuit` | true | — | bool | rcbo | วสท. 2001-56 | §5.5.3 | always | medium | วงจรครัวควรมี RCD | false |

---

## 3. Sanitary/Plumbing

### 3.1 Water Supply

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.water_supply.demand_per_person` | 200 | L/day | int | water_supply | วสท. มาตรฐานการประปา / วิศวกรรมสถาน | §3.1 | always | high | ความต้องการน้ำ 200 L/คน/วัน | false |
| `sanitary.water_supply.pressure_min` | 1.5 | bar | float | water_supply | มยผ. 3101-51 | §4.2 | always | high | ความดันน้ำประปาขั้นต่ำ 1.5 bar | false |
| `sanitary.water_supply.pipe_material` | PVC_class_13.5 | — | str | water_supply | มอก. 17-2532 / มยผ. 3101-51 | §5.11 | always | high | ท่อน้ำเย็น PVC Class 13.5 (แรงดันใช้งาน) | false |
| `sanitary.water_supply.pipe_size_main` | 25 | mm | int | water_supply | มยผ. 3101-51 | §5.11.2 | always | high | ท่อเมนจ่ายน้ำ 1" (25mm) | true |
| `sanitary.water_supply.pipe_size_branch` | 20 | mm | int | water_supply | มยผ. 3101-51 | §5.11.3 | always | high | ท่อแยกจ่ายน้ำ 3/4" (20mm) | true |
| `sanitary.water_supply.pipe_size_riser` | 32 | mm | int | water_supply | มยผ. 3101-51 | §5.11.2 | always | high | ท่อน้ำตั้ง (riser) 1-1/4" (32mm) | true |
| `sanitary.water_supply.pressure_optimal` | 3.0 | bar | float | water_supply | มยผ. 3101-51 | §4.3 | always | medium | ความดันน้ำเหมาะสม 3.0 bar (สำหรับปั๊มน้ำบ้าน) | false |

### 3.2 Hot Water

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.hot_water.heater_type` | tankless | — | str | hot_water | ทั่วไป | — | always | high | เครื่องทำน้ำอุ่นแบบไม่มีถัง (tankless) นิยมในไทย | false |
| `sanitary.hot_water.heater_power` | 3.5 | kW | float | hot_water | วสท. 2001-56 | §9.6.2 | always | high | กำลังไฟเครื่องทำน้ำอุ่น 3.5kW (15.9A @ 220V) | false |
| `sanitary.hot_water.pipe_insulation` | true | — | bool | hot_water | มยผ. 3101-51 | §5.11.5 | always | medium | ท่อน้ำร้อนต้องหุ้มฉนวน | false |
| `sanitary.hot_water.heater_power_large` | 6.0 | kW | float | hot_water | วสท. 2001-56 | §9.6.2 | pool_project | medium | เครื่องทำน้ำอุ่นขนาดใหญ่ (อาบน้ำฝักบัวแรงสูง) | false |

### 3.3 Drainage

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.drainage.pipe_size_waste` | 50 | mm | int | drainage | มยผ. 3101-51 | §6.2.1 | always | high | ท่อระบายน้ำเสีย 2" (50mm) | true |
| `sanitary.drainage.pipe_size_vent` | 50 | mm | int | drainage | มยผ. 3101-51 | §6.4.1 | always | high | ท่อระบายอากาศ 2" (50mm) | true |
| `sanitary.drainage.pipe_size_soil` | 100 | mm | int | drainage | มยผ. 3101-51 | §6.2.2 | always | high | ท่อระบายอุจจาระ 4" (100mm) | true |
| `sanitary.drainage.slope_min` | 1:50 | — | str | drainage | มยผ. 3101-51 | §6.3.1 | always | high | ความลาดท่อระบายน้ำต่ำสุด 1:50 (2%) | true |
| `sanitary.drainage.slope_max` | 1:20 | — | str | drainage | มยผ. 3101-51 | §6.3.2 | always | high | ความลาดสูงสุด 1:20 (5%) กันน้ำไหลเร็วเกิน | true |
| `sanitary.drainage.trap_type` | P_trap | — | str | drainage | มยผ. 3101-51 | §6.5.1 | always | high | กับดักกลิ่นแบบ P-trap | false |
| `sanitary.drainage.cleanout_spacing` | 3.0 | m | float | drainage | มยผ. 3101-51 | §6.6.1 | always | high | ระยะท่อทำความสะอาดทุก 3m | false |

### 3.4 Septic

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.septic.retention_days` | 1.5 | day | float | septic | วสท. มาตรฐานบ่อเกรอะ | §4.1 | always | high | ระยะกักเก็บ 1.5 วัน มาตรฐาน วสท. | true |
| `sanitary.septic.tank_volume_per_person` | 300 | L | int | septic | วสท. มาตรฐานบ่อเกรอะ | §4.2 | always | high | ปริมาตรบ่อเกรอะ 300 L/คน | true |
| `sanitary.septic.soakaway_area_per_person` | 0.5 | m² | float | septic | วสท. มาตรฐานบ่อซึม | §5.1 | always | medium | พื้นที่บ่อซึม 0.5 ตร.ม./คน | true |
| `sanitary.septic.tank_material` | precast_concrete | — | str | septic | ทั่วไป | — | always | high | บ่อเกรอะคอนกรีตเสริมเหล็กสำเร็จรูป | false |
| `sanitary.septic.reserve_days` | 1 | day | int | septic | วสท. มาตรฐานบ่อเกรอะ | §4.3 | always | medium | วันสำรอง 1 วัน | false |

### 3.5 Storage & Pump

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.storage.tank_capacity_default` | 1000 | L | int | storage | ทั่วไป | — | always | high | ถังน้ำบนดิน 1000L สำหรับบ้านทั่วไป | false |
| `sanitary.storage.tank_type` | overhead | — | str | storage | ทั่วไป | — | always | high | ถังน้ำแบบถังบน (overhead tank) | false |
| `sanitary.storage.pump_type` | booster | — | str | storage | ทั่วไป | — | always | high | ปั๊มน้ำอัตโนมัติ (booster pump) พร้อมถังความดัน | false |
| `sanitary.storage.pump_pressure_min` | 2.0 | bar | float | storage | มยผ. 3101-51 | §4.2 | always | medium | แรงดันปั๊มเริ่ม 2.0 bar | false |
| `sanitary.storage.pump_pressure_max` | 4.0 | bar | float | storage | มยผ. 3101-51 | §4.2 | always | medium | แรงดันปั๊มหยุด 4.0 bar | false |

### 3.6 Fixtures

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.fixtures.toilet_type` | squat | — | str(enum) | fixtures | ทั่วไป | — | always | medium | โถส้วมแบบนั่งยอง (squat) + ที่นั่งแบบนั่ง (flush-down) | false |
| `sanitary.fixtures.toilet_flush_volume` | 6 | L | int | fixtures | มอก. 1631-2550 | §3 | always | high | โถส้วมชักโครก 6L/flush ตาม มอก. | false |
| `sanitary.fixtures.sink_type_default` | wall_hung | — | str | fixtures | ทั่วไป | — | always | medium | อ่างล้างหน้าแบบแขวนผนัง | false |
| `sanitary.fixtures.shower_head_flow` | 8 | L/min | int | fixtures | มยผ. 3101-51 | §4.5 | always | medium | ฝักบัวอัตราการไหล 8 L/min | false |
| `sanitary.fixtures.bathtub_volume` | 150 | L | int | fixtures | ทั่วไป | — | luxury | medium | อ่างอาบน้ำ 150L (เฉพาะบ้านหรู) | false |

### 3.7 Rainwater

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `sanitary.rainwater.gutter_size` | 125 | mm | int | rainwater | มยผ. 3101-51 | §5.7 | always | medium | รางน้ำฝน PVC ขนาด 5" | false |
| `sanitary.rainwater.downpipe_size` | 75 | mm | int | rainwater | มยผ. 3101-51 | §5.7 | always | medium | ท่อระบายน้ำฝน PVC 3" | false |
| `sanitary.rainwater.collection_efficiency` | 0.8 | — | float | rainwater | ทั่วไป | — | always | medium | ประสิทธิภาพเก็บน้ำฝน 80%  | false |

---

## 4. Civil/Structural

### 4.1 Foundation

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `civil.foundation.type_default` | spread_footing | — | str | foundation | วสท. 1008-38 | §4.2 | always | high | ฐานรากแบบแผ่ (spread footing) สำหรับบ้าน ≤ 3 ชั้น | true |
| `civil.foundation.depth_bangkok_clay` | 1.2 | m | float | foundation | วสท. ดินกรุงเทพ | §3.1 | always | high | ฐานรากลึก 1.2m (ดินกรุงเทพชั้นเหนียวอ่อน) | true |
| `civil.foundation.width_min` | 1.0 | m | float | foundation | วสท. 1008-38 | §4.2.1 | always | high | ฐานรากกว้างไม่น้อยกว่า 1.0m | true |
| `civil.foundation.bearing_capacity_default` | 80 | kPa | int | foundation | วสท. ดินกรุงเทพ | §3.2 | always | high | กำลังรับน้ำหนักดิน 80 kPa (≈8 t/m²) ดินกรุงเทพชั้นแข็ง | true |
| `civil.foundation.pile_type_default` | precast_rc | — | str | foundation | วสท. 1008-38 | §4.3 | pool_project | medium | เสาเข็มคอนกรีตอัดแรง สำหรับดินอ่อนพิเศษ | true |
| `civil.foundation.pile_length_default` | 10.0 | m | float | foundation | วสท. ดินกรุงเทพ | §3.3 | pool_project | medium | เสาเข็มยาว 10m สำหรับดินอ่อนกรุงเทพ | true |
| `civil.foundation.thickness_min` | 200 | mm | int | foundation | วสท. 1008-38 | §4.2.2 | always | high | ความหนาฐานรากขั้นต่ำ 20cm | true |

### 4.2 Concrete

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `civil.concrete.grade_default` | fc24 | — | str | concrete | วสท. 1008-38 / มอก. 2133-2561 | §3.1 | always | high | คอนกรีต fc'=24 MPa (240 ksc) สำหรับบ้านทั่วไป | true |
| `civil.concrete.slab_thickness` | 150 | mm | int | concrete | วสท. 1008-38 | §4.1.1 | always | high | พื้นคอนกรีตหนา 15cm (ชั้นล่าง) | true |
| `civil.concrete.slab_thickness_upper` | 125 | mm | int | concrete | วสท. 1008-38 | §4.1.2 | always | high | พื้นคอนกรีตชั้นบนหนา 12.5cm | true |
| `civil.concrete.beam_width_min` | 200 | mm | int | concrete | วสท. 1008-38 | §4.4.1 | always | high | คานกว้างไม่น้อยกว่า 20cm | true |
| `civil.concrete.beam_depth_min` | 350 | mm | int | concrete | วสท. 1008-38 | §4.4.2 | always | high | คานลึกไม่น้อยกว่า 35cm | true |
| `civil.concrete.column_size_min` | 250x250 | mm | str | concrete | วสท. 1008-38 | §4.5.1 | always | high | เสาขนาดไม่น้อยกว่า 25x25cm | true |
| `civil.concrete.cover_exterior` | 40 | mm | int | concrete | วสท. 1008-38 | §4.6.1 | always | high | คอนกรีตหุ้มเหล็ก 4cm (ภายนอก) | true |
| `civil.concrete.cover_interior` | 25 | mm | int | concrete | วสท. 1008-38 | §4.6.2 | always | high | คอนกรีตหุ้มเหล็ก 2.5cm (ภายใน) | true |
| `civil.concrete.max_aggregate_size` | 20 | mm | int | concrete | มอก. 566-2540 | §3 | always | high | หินก่อสร้างขนาดใหญ่สุด 20mm | true |
| `civil.concrete.water_cement_ratio_max` | 0.5 | — | float | concrete | วสท. 1008-38 | §3.2 | always | high | อัตราส่วนน้ำต่อปูนไม่เกิน 0.5 | true |
| `civil.concrete.slump_range_min` | 75 | mm | int | concrete | วสท. 1008-38 | §3.3 | always | high | ค่าการยุบตัว (slump) 75-100mm | true |
| `civil.concrete.slump_range_max` | 100 | mm | int | concrete | วสท. 1008-38 | §3.3 | always | high | ค่าการยุบตัว (slump) 75-100mm | true |

### 4.3 Rebar

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `civil.rebar.grade_default` | SD40 | — | str | rebar | มอก. 24-2559 / วสท. 1008-38 | §3.4 | always | high | เหล็กเส้นข้ออ้อย SD40 (fy=400 MPa) | true |
| `civil.rebar.main_bar_dia_min` | 12 | mm | int | rebar | วสท. 1008-38 | §4.7.1 | always | high | เหล็กหลักเส้นผ่านศูนย์กลางไม่น้อยกว่า DB12mm | true |
| `civil.rebar.stirrup_dia_min` | 8 | mm | int | rebar | วสท. 1008-38 | §4.7.2 | always | high | เหล็กปลอก (stirrup) ไม่น้อยกว่า RB6mm ปกติ RB9mm | true |
| `civil.rebar.spacing_max` | 200 | mm | int | rebar | วสท. 1008-38 | §4.7.3 | always | high | ระยะห่างเหล็กเสริมไม่เกิน 20cm | true |
| `civil.rebar.splice_length_multiplier` | 40 | d | int | rebar | วสท. 1008-38 | §4.8.1 | always | high | เหลื่อมเหล็ก 40 เท่าเส้นผ่านศูนย์กลาง (40d) | true |
| `civil.rebar.development_length_multiplier` | 40 | d | int | rebar | วสท. 1008-38 | §4.8.2 | always | high | ความยาวยึดเหนี่ยว 40d | true |
| `civil.rebar.steel_ratio_min` | 0.0033 | — | float | rebar | ACI 318-19 §9.6.1.2 / วสท. 1008 | §4.7.4 | always | high | อัตราส่วนเหล็กเสริมขั้นต่ำ ρ_min = 1.4/fy (fy=400) = 0.0035 ≈ 0.0033 | true |
| `civil.rebar.steel_ratio_max` | 0.025 | — | float | rebar | วสท. 1008-38 | §4.7.5 | always | high | อัตราส่วนเหล็กเสริมสูงสุด ρ_max ≈ 2.5% | true |
| `civil.rebar.stirrup_spacing_max_beam` | 200 | mm | int | rebar | วสท. 1008-38 | §4.7.3 | always | high | ระยะห่างเหล็กปลอกคานไม่เกิน 20cm | true |
| `civil.rebar.stirrup_spacing_max_column` | 150 | mm | int | rebar | วสท. 1008-38 | §4.7.3 | always | high | ระยะห่างเหล็กปลอกเสาไม่เกิน 15cm | true |

### 4.4 Soil

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `civil.soil.bearing_default_bangkok` | 80 | kPa | int | soil | วสท. มาตรฐานดินกรุงเทพ | §3.2 | always | high | กำลังรับน้ำหนัก 80 kPa ดินกรุงเทพ | true |
| `civil.soil.unit_weight_default` | 18 | kN/m³ | int | soil | วสท. มาตรฐานดิน | §3.4 | always | high | นน.รวมดินทั่วไป 18 kN/m³ | true |
| `civil.soil.friction_angle_default` | 28 | deg | int | soil | วสท. มาตรฐานดิน | §3.5 | always | medium | มุมเสียดทานดินทั่วไป 28° | true |
| `civil.soil.cohesion_default` | 20 | kPa | int | soil | วสท. มาตรฐานดิน | §3.6 | always | medium | ค่าการยึดเกาะ (cohesion) ดินกรุงเทพ 20 kPa | true |
| `civil.soil.settlement_max` | 25 | mm | int | soil | วสท. มาตรฐานฐานราก | §4.1 | always | high | การทรุดตัวสูงสุดที่ยอมรับได้ 25mm | true |
| `civil.soil.soil_test_required` | true | — | bool | soil | วสท. มาตรฐานดิน | §3.7 | always | high | ต้องทดสอบดินก่อนก่อสร้างเสมอ | false |

### 4.5 Backfill & Retaining

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `civil.backfill.type_default` | sand | — | str | backfill | วสท. มาตรฐานงานดิน | §5.1 | always | high | ดินถมกลับใช้ทรายหรือดินถมแน่น | true |
| `civil.backfill.compaction_min` | 95 | % | int | backfill | วสท. มาตรฐานงานดิน | §5.2 | always | high | การบดอัดแน่นไม่น้อยกว่า 95% แก้ไข Standard Proctor | true |
| `civil.backfill.slope_stable_max` | 30 | deg | int | backfill | วสท. มาตรฐานงานดิน | §5.3 | always | medium | ความลาดคันดินไม่เกิน 30° | true |
| `civil.retaining_wall.height_max_before_eng` | 3.0 | m | float | retaining | วสท. 2101 | §5.1 | always | high | กำแพงกันดินเกิน 3m ต้องวิศวกร | true |
| `civil.retaining_wall.base_width_ratio` | 0.5 | — | float | retaining | วสท. 2101 | §5.2 | always | medium | ความหนาฐานรากกำแพง ~0.5 เท่าความสูง | true |

---

## 5. Building Code / Legal

### 5.1 Setback

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `legal.setback.front_min_bangkok` | 3.0 | m | float | setback | พ.ร.บ.ควบคุมอาคาร 2522 / กทม. ข้อบัญญัติ | กฎกระทรวง ฉ.55 ข้อ 41 | always | high | ระยะร่นหน้าอย่างน้อย 3m (กทม.) | false |
| `legal.setback.side_min` | 2.0 | m | float | setback | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 41 | always | high | ระยะร่นข้างไม่น้อยกว่า 2m | false |
| `legal.setback.rear_min` | 2.0 | m | float | setback | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 41 | always | high | ระยะร่นหลังไม่น้อยกว่า 2m | false |
| `legal.setback.corner_lot_front_min` | 5.0 | m | float | setback | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 41 | always | high | ระยะร่นที่ดินหัวมุม 5m | false |

### 5.2 Coverage & Height

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `legal.coverage.max_bcr_bangkok` | 70 | % | int | coverage | พ.ร.บ.ควบคุมอาคาร 2522 / กทม. ข้อบัญญัติ | กฎกระทรวง ฉ.55 ข้อ 42 | always | high | พื้นที่ปกคลุมดินสูงสุด 70% (กทม.) | false |
| `legal.coverage.max_far_bangkok` | 3.0 | — | float | coverage | กทม. ข้อบัญญัติ | §8 | always | high | FAR ไม่เกิน 3 (แล้วแต่โซนที่ดิน) | false |
| `legal.height.max_stories_residential` | 3 | — | int | height | พ.ร.บ.ควบคุมอาคาร 2522 | มาตรา 29 | always | high | บ้านพักอาศัยไม่เกิน 3 ชั้น (หรือ สูงไม่เกิน 15m) | false |
| `legal.height.max_height_residential` | 12.0 | m | float | height | พ.ร.บ.ควบคุมอาคาร 2522 | มาตรา 29 | always | high | ความสูงบ้านไม่เกิน 12m (หรือ 15m สำหรับ 3 ชั้น) | false |

### 5.3 Fire & Safety

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `legal.fire.rating_residential_min` | R30 | — | str | fire | พ.ร.บ.ควบคุมอาคาร 2522 / กฎกระทรวง ฉ.55 | ข้อ 23 | always | high | ทนไฟโครงสร้างบ้านพักอาศัย ไม่น้อยกว่า 30 นาที | true |
| `legal.fire.escape_route_width_min` | 900 | mm | int | fire | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 14 | always | high | ทางหนีไฟกว้างไม่น้อยกว่า 90cm | false |
| `legal.fire.extinguisher_type` | ABC_dry_chemical | — | str | fire | กรมป้องกันฯ / มาตรฐาน NFPA 10 | §4 | always | high | ถังดับเพลิงเคมีแห้ง ABC ขนาด 10 ปอนด์ (บ้านทั่วไป) | false |
| `legal.fire.extinguisher_mandatory` | true | — | bool | fire | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 24 | always | high | ต้องมีถังดับเพลิงประจำบ้าน | false |
| `legal.fire.smoke_detector_mandatory` | true | — | bool | fire | พ.ร.บ.ควบคุมอาคาร 2522 | กฎกระทรวง ฉ.55 ข้อ 25 | always | medium | บ้าน 2 ชั้นขึ้นไปต้องมีเครื่องตรวจจับควัน | false |

### 5.4 Accessibility

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `legal.accessibility.ramp_slope_max` | 1:12 | — | str | accessibility | มยผ. 2102-51 (การออกแบบเพื่อคนพิการ) | §4.1 | always | high | ทางลาดเอียงสูงสุด 1:12 | false |
| `legal.accessibility.door_clear_width_min` | 800 | mm | int | accessibility | พ.ร.บ.คนพิการ 2550 / มยผ. 2102-51 | §4.2 | always | high | ความกว้างประตูสุทธิไม่น้อยกว่า 80cm | false |
| `legal.accessibility.grab_bar_height` | 850 | mm | int | accessibility | มยผ. 2102-51 | §4.3 | always | high | ราวจับสูง 85cm | false |
| `legal.accessibility.corridor_min_width` | 900 | mm | int | accessibility | มยผ. 2102-51 | §4.4 | always | high | ทางเดินกว้างไม่น้อยกว่า 90cm | false |

### 5.5 Parking

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `legal.parking.min_spaces_per_unit` | 1 | — | int | parking | กทม. ข้อบัญญัติ | §10 | always | high | ที่จอดรถไม่น้อยกว่า 1 คันต่อบ้าน | false |
| `legal.parking.carport_size_width_min` | 3000 | mm | int | parking | กทม. ข้อบัญญัติ | §10 | always | high | ขนาดจอดรถกว้างไม่น้อยกว่า 3.0m | false |
| `legal.parking.carport_size_length_min` | 6000 | mm | int | parking | กทม. ข้อบัญญัติ | §10 | always | high | ขนาดจอดรถยาวไม่น้อยกว่า 6.0m | false |

---

## 6. Solar/Energy

### 6.1 PV Array

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `solar.pv.panel_type` | mono_crystalline | — | str | pv_array | ทั่วไป | — | solar_project | high | แผง Mono-crystalline มีประสิทธิภาพสูงกว่า | false |
| `solar.pv.panel_wattage_default` | 400 | W | int | pv_array | ทั่วไป | — | solar_project | high | แผงโซลาร์ 400W ขนาดมาตรฐานตลาดไทย | true |
| `solar.pv.panel_efficiency_default` | 20 | % | int | pv_array | ทั่วไป | — | solar_project | high | ประสิทธิภาพแผง 20% (Mono PERC) | false |
| `solar.pv.panel_width` | 1100 | mm | int | pv_array | ทั่วไป | — | solar_project | high | กว้าง 1.1m (มาตรฐาน 60-cell/120-half-cell) | false |
| `solar.pv.panel_height` | 1700 | mm | int | pv_array | ทั่วไป | — | solar_project | high | ยาว 1.7m (มาตรฐาน 60-cell/120-half-cell) | false |
| `solar.pv.panel_weight` | 22 | kg | int | pv_array | ทั่วไป | — | solar_project | high | น้ำหนัก ~22kg ต่อแผง | true |
| `solar.pv.array_tilt_default` | 15 | deg | int | pv_array | DEDE คู่มือออกแบบ | §3 | solar_project | high | มุมเอียง 15° ที่เหมาะสมกับละติจูดไทย | false |
| `solar.pv.array_azimuth_default` | 180 | deg | int | pv_array | DEDE คู่มือออกแบบ | §3 | solar_project | high | หันทิศใต้ 180° | false |
| `solar.pv.mounting_type` | rooftop_rail | — | str | pv_array | ทั่วไป | — | solar_project | high | ติดตั้งบนหลังคาแบบราง (rooftop rail) | false |
| `solar.pv.string_max_panels` | 15 | — | int | pv_array | EGAT grid code | §5 | solar_project | high | สูงสุด 15 แผงต่อสตริง (แรงดันไม่เกิน 600Vdc) | true |
| `solar.pv.module_type` | half_cell | — | str | pv_array | ทั่วไป | — | solar_project | medium | แบบ half-cell PERC ลด hot spot | false |

### 6.2 Inverter

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `solar.inverter.type_default` | string_grid_tie | — | str | inverter | EGAT grid code | §5 | solar_project | high | Inverter แบบ string ต่อกับกริด (grid-tie) | true |
| `solar.inverter.capacity_ratio` | 1.1 | — | float | inverter | DEDE guideline | §4 | solar_project | high | DC/AC ratio 1.1 (panel 4400W / inverter 4000W) | true |
| `solar.inverter.efficiency_default` | 97 | % | int | inverter | IEC 61683 | §6 | solar_project | high | ประสิทธิภาพ inverter ~97% | false |
| `solar.inverter.mppt_channels` | 2 | — | int | inverter | ทั่วไป | — | solar_project | high | MPPT 2 ช่องสำหรับบ้าน (ทิศทางต่างกัน) | false |
| `solar.inverter.warranty_years` | 5 | year | int | inverter | ทั่วไป | — | solar_project | medium | รับประกัน inverter 5 ปี | false |

### 6.3 Battery (Optional)

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `solar.battery.type_default` | lithium_ion_LFP | — | str | battery | ทั่วไป | — | solar_project | high | แบตเตอรี่ลิเธียม LFP ปลอดภัย อายุยาน | false |
| `solar.battery.capacity_kwh_min` | 5.0 | kWh | float | battery | ทั่วไป | — | solar_project | medium | แบต 5 kWh สำหรับบ้านทั่วไป | true |
| `solar.battery.capacity_kwh_max` | 10.0 | kWh | float | battery | ทั่วไป | — | solar_project | medium | แบต 10 kWh สำหรับบ้านต้องการสำรองสูง | true |
| `solar.battery.dod_max` | 80 | % | int | battery | ทั่วไป | — | solar_project | high | Depth of Discharge 80% | true |
| `solar.battery.cycle_life` | 6000 | — | int | battery | ทั่วไป | — | solar_project | medium | อายุการใช้งาน 6000 รอบ (LFP) | false |
| `solar.battery.charge_rate` | C/2 | — | str | battery | ทั่วไป | — | solar_project | medium | อัตราชาร์จ C/2 (ชาร์จเต็ม ~2 ชม.) | true |

### 6.4 Grid Connection

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `solar.grid.connection_type` | net_metering | — | str | grid | EGAT / PEA net metering policy | — | solar_project | high | Net metering ขายไฟคืน | false |
| `solar.grid.meter_type` | bidirectional | — | str | grid | EGAT / PEA | §6 | solar_project | high | มิเตอร์แบบ 2 ทิศทาง | false |
| `solar.grid.grid_voltage` | 220 | V | int | grid | EGAT grid code | §4.1 | solar_project | high | แรงดันกริด 220V 1 เฟส | false |
| `solar.grid.grid_frequency` | 50 | Hz | int | grid | EGAT grid code | §4.2 | solar_project | high | ความถี่กริด 50Hz | false |
| `solar.grid.power_factor_min` | 0.85 | — | float | grid | EGAT grid code | §7.1 | solar_project | high | Power factor ไม่ต่ำกว่า 0.85 | true |

### 6.5 Energy Estimates

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `solar.energy.household_consumption_kwh_month` | 1000 | kWh | int | energy | DEDE / กฟผ. สถิติการใช้ไฟบ้าน | §2 | solar_project | medium | บ้านทั่วไปใช้ไฟฟ้า ~1000 kWh/เดือน | false |
| `solar.energy.peak_sun_hours_thailand` | 5.0 | h | float | energy | DEDE คู่มือออกแบบ | §2 | solar_project | high | ชั่วโมงแดดไทยเฉลี่ย 5 ชม./วัน | false |
| `solar.energy.specific_yield_kwh_per_kwp_min` | 1300 | kWh/kWp | int | energy | EGAT / DEDE ข้อมูล | §3 | solar_project | high | Specific yield ไทย 1300-1500 kWh/kWp | false |
| `solar.energy.specific_yield_kwh_per_kwp_max` | 1500 | kWh/kWp | int | energy | EGAT / DEDE ข้อมูล | §3 | solar_project | high | Specific yield ไทย 1300-1500 kWh/kWp | false |
| `solar.energy.self_consumption_ratio_min` | 30 | % | int | energy | ทั่วไป | — | solar_project | medium | อัตราการใช้ไฟเอง 30-40% | false |
| `solar.energy.self_consumption_ratio_max` | 40 | % | int | energy | ทั่วไป | — | solar_project | medium | อัตราการใช้ไฟเอง 30-40% | false |
| `solar.energy.roi_years` | 6 | year | int | energy | DEDE / EGAT | — | solar_project | medium | คืนทุน 5-7 ปีสำหรับบ้านไทย | false |

### 6.6 Standards

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `solar.standard.tis_solar_pv` | TIS_2319 | — | str | standards | มอก. 2319-2558 | §1 | solar_project | high | มาตรฐานแผงเซลล์แสงอาทิตย์ | false |
| `solar.standard.iec_61730` | IEC_61730 | — | str | standards | IEC | §1 | solar_project | high | PV module safety qualification | false |
| `solar.standard.iec_61215` | IEC_61215 | — | str | standards | IEC | §1 | solar_project | high | PV module design qualification | false |
| `solar.standard.egat_grid_code` | EGAT_Grid_Code_2020 | — | str | standards | EGAT | — | solar_project | high | ข้อกำหนดการเชื่อมต่อกริด | false |

---

## 7. HVAC

### 7.1 AC

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `hvac.ac.type_default` | split_unit | — | str | ac | ทั่วไป | — | always | high | แอร์แบบแยกส่วน (split type) สำหรับบ้านไทย | false |
| `hvac.ac.btu_per_sqm_min` | 600 | BTU/m² | int | ac | วสท. มาตรฐาน | §5.1 | always | medium | ขนาดแอร์ 600-700 BTU/ตร.ม. (ค่า standard) | true |
| `hvac.ac.btu_per_sqm_max` | 700 | BTU/m² | int | ac | วสท. มาตรฐาน | §5.1 | always | medium | ขนาดแอร์ 600-700 BTU/ตร.ม. (ค่า standard) | true |
| `hvac.ac.min_btu_bedroom` | 9000 | BTU | int | ac | ทั่วไป | — | always | high | แอร์ห้องนอนเล็ก 9000 BTU | false |
| `hvac.ac.master_bedroom_btu` | 12000 | BTU | int | ac | ทั่วไป | — | always | high | แอร์ห้องนอนใหญ่ 12000 BTU | false |
| `hvac.ac.living_room_btu` | 18000 | BTU | int | ac | ทั่วไป | — | always | high | แอร์ห้องนั่งเล่น 18000 BTU | false |
| `hvac.ac.eer_min_default` | 11 | — | int | ac | มอก. 1505-2561 / วสท. มอก.แอร์ | §3 | always | high | EER อย่างน้อย 11 (มอก. แอร์) | false |
| `hvac.ac.refrigerant_default` | R32 | — | str | ac | มอก. 2764-2560 / ทั่วไป | §3 | always | high | สารทำความเย็น R32 (GWP ต่ำกว่า R410A) | false |
| `hvac.ac.duct_type` | none | — | str | ac | ทั่วไป | — | always | high | บ้านทั่วไปไม่ใช้ระบบท่อ (split unit) | false |
| `hvac.ac.installation_height` | 2200 | mm | int | ac | ทั่วไป | — | always | medium | ติดแอร์สูง 2.2m จากพื้น | false |

### 7.2 Ventilation

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `hvac.ventilation.bathroom_exhaust_cfm` | 50 | CFM | int | ventilation | ASHRAE 62.2 / วสท. การระบายอากาศ | §6.1 | always | high | พัดลมดูดอากาศห้องน้ำ 50 CFM | false |
| `hvac.ventilation.kitchen_exhaust_cfm` | 100 | CFM | int | ventilation | ASHRAE 62.2 | §6.2 | always | high | พัดลมดูดควันครัว 100 CFM | false |
| `hvac.ventilation.fresh_air_rate_per_person` | 5 | CFM | int | ventilation | ASHRAE 62.2 / วสท. | §6.3 | always | medium | อากาศบริสุทธิ์ 5 CFM/คน | false |
| `hvac.ventilation.louver_size_min` | 300x300 | mm | str | ventilation | ทั่วไป | — | always | medium | ช่องระบายอากาศขนาดขั้นต่ำ 30×30cm | false |

### 7.3 Insulation

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `hvac.insulation.wall_u_value_max` | 0.35 | W/m²K | float | insulation | DEDE / กฎกระทรวงพลังงาน 2552 | ข้อ 6 | always | medium | ค่า U-value ผนังสูงสุด 0.35 (บ้านประหยัดพลังงาน) | false |
| `hvac.insulation.roof_u_value_max` | 0.25 | W/m²K | float | insulation | DEDE / กฎกระทรวงพลังงาน 2552 | ข้อ 6 | always | medium | ค่า U-value หลังคาสูงสุด 0.25 | false |
| `hvac.insulation.window_shgc_max` | 0.4 | — | float | insulation | DEDE / กฎกระทรวงพลังงาน 2552 | ข้อ 6 | always | medium | SHGC ไม่เกิน 0.4 (บ้านประหยัดพลังงาน) | false |
| `hvac.insulation.window_u_value_single` | 5.8 | W/m²K | float | insulation | มยผ. 2101 | §4.3 | always | high | กระจกเดี่ยว 6mm U=5.8 W/m²K | false |
| `hvac.insulation.roof_insulation_thickness` | 100 | mm | int | insulation | DEDE / กฎกระทรวงพลังงาน 2552 | ข้อ 6 | always | medium | ฉนวนกันความร้อนหลังคาหนา 100mm | false |

---

## 8. Kitchen

### 8.1 Layout

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `kitchen.layout.counter_height` | 900 | mm | int | layout | มยผ. 2101 | §5.5.1 | always | high | เคาน์เตอร์ครัวสูง 90cm | false |
| `kitchen.layout.counter_depth` | 600 | mm | int | layout | มยผ. 2101 | §5.5.2 | always | high | เคาน์เตอร์ลึก 60cm | false |
| `kitchen.layout.upper_cabinet_height` | 700 | mm | int | layout | ทั่วไป | — | always | high | ตู้บนสูง 70cm | false |
| `kitchen.layout.backsplash_height` | 600 | mm | int | layout | ทั่วไป | — | always | high | ผนังกันเปื้อนสูง 60cm | false |

### 8.2 Appliances

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `kitchen.appliances.cooktop_type_default` | gas | — | str | appliances | ทั่วไป | — | always | high | เตาแก๊ส (gas) นิยมในไทย | false |
| `kitchen.appliances.cooktop_power_electric` | 3.0 | kW | float | appliances | วสท. 2001-56 | §9.6.3 | always | medium | เตาไฟฟ้า 3kW (ถ้าใช้ไฟฟ้า) | true |
| `kitchen.appliances.oven_power` | 2.0 | kW | float | appliances | วสท. 2001-56 | §9.6.3 | always | medium | เตาอบไฟฟ้า 2kW | true |
| `kitchen.appliances.range_hood_width` | 600 | mm | int | appliances | ทั่วไป | — | always | high | เครื่องดูดควันกว้าง 60cm | false |
| `kitchen.appliances.range_hood_cfm` | 200 | CFM | int | appliances | ทั่วไป | — | always | medium | เครื่องดูดควัน 200 CFM | false |
| `kitchen.appliances.refrigerator_space_width` | 800 | mm | int | appliances | ทั่วไป | — | always | high | ช่องวางตู้เย็นกว้าง 80cm | false |
| `kitchen.appliances.dishwasher_default` | false | — | bool | appliances | ทั่วไป | — | luxury | medium | เครื่องล้างจาน — ไม่ใช่ค่าเริ่มต้นสำหรับบ้านทั่วไป | false |

### 8.3 Plumbing

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `kitchen.plumbing.sink_bowl_size_default` | double | — | str | plumbing | ทั่วไป | — | always | high | อ่างล้างจานแบบ 2 หลุม | false |
| `kitchen.plumbing.faucet_type` | swan_neck | — | str | plumbing | ทั่วไป | — | always | medium | ก๊อกน้ำแบบคอหงส์ | false |
| `kitchen.plumbing.water_filter_point` | under_sink | — | str | plumbing | ทั่วไป | — | always | medium | เครื่องกรองน้ำใต้อ่าง | false |

---

## 9. Edge Cases / Special Equipment

### 9.1 EV Charger

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.ev_charger.type` | level_2_single_phase | — | str | ev_charger | IEC 61851 | §5 | ev_project | high | EV Charger Level 2 (7kW) 1 เฟส | true |
| `special.ev_charger.power` | 7.0 | kW | float | ev_charger | IEC 61851 | §5 | ev_project | high | 7kW (32A @ 220V) | true |
| `special.ev_charger.connector` | type_2_mennekes | — | str | ev_charger | IEC 62196 | §5 | ev_project | high | หัวชาร์จ Type 2 (Mennekes) | false |
| `special.ev_charger.cable_length` | 5.0 | m | float | ev_charger | ทั่วไป | — | ev_project | high | สายยาว 5m | false |
| `special.ev_charger.dedicated_circuit` | true | — | bool | ev_charger | วสท. 2001-56 §9.6 | §9.6 | ev_project | high | วงจรเฉพาะ | true |
| `special.ev_charger.breaker_size` | 40 | A | int | ev_charger | วสท. 2001-56 | §9.6 | ev_project | high | เบรกเกอร์ 40A | true |
| `special.ev_charger.wire_size` | 10.0 | mm² | float | ev_charger | วสท. 2001-56 | §8.3 | ev_project | high | สาย 10mm² | true |

### 9.2 Pool

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.pool.pump_power` | 1.0 | HP | int | pool | ทั่วไป | — | pool_project | high | ปั๊มสระว่ายน้ำ 1 HP | true |
| `special.pool.filter_type` | sand | — | str | pool | ทั่วไป | — | pool_project | high | ทรายกรอง (sand filter) | false |
| `special.pool.chlorine_level` | 1.0 | ppm | float | pool | มยผ. 3101-51 | §7 | pool_project | high | ระดับคลอรีน 1.0 ppm | false |
| `special.pool.heating_type_default` | heat_pump | — | str | pool | ทั่วไป | — | pool_project | medium | ปั๊มความร้อน (heat pump) เป็นทางเลือก | false |
| `special.pool.overflow_type` | skimmer | — | str | pool | ทั่วไป | — | pool_project | medium | ระบบ skimmer | false |

### 9.3 Sauna

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.sauna.heater_power_min` | 6.0 | kW | int | sauna | IEC 60335-2-53 | §5 | luxury | medium | เครื่องทำความร้อนซาวน่า 6-9kW | true |
| `special.sauna.heater_power_max` | 9.0 | kW | int | sauna | IEC 60335-2-53 | §5 | luxury | medium | เครื่องทำความร้อนซาวน่า 6-9kW | true |
| `special.sauna.temperature_max` | 90 | °C | int | sauna | IEC 60335-2-53 | §5 | luxury | high | อุณหภูมิสูงสุด 90°C | false |
| `special.sauna.bench_height` | 600 | mm | int | sauna | ทั่วไป | — | luxury | medium | ม้านั่งสูง 60cm | false |
| `special.sauna.door_type` | glass_tempered | — | str | sauna | ทั่วไป | — | luxury | medium | ประตูกระจกนิรภัย | false |

### 9.4 Elevator (Home)

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.elevator.capacity` | 450 | kg | int | elevator | EN 81-41 / มอก. 2009-255x | §4 | elevator_project | high | ลิฟท์บ้าน 450kg (~6 คน) | true |
| `special.elevator.speed` | 0.5 | m/s | float | elevator | EN 81-41 | §5 | elevator_project | high | ความเร็ว 0.5 m/s | true |
| `special.elevator.motor_power` | 4.0 | kW | float | elevator | ทั่วไป | — | elevator_project | medium | มอเตอร์ 3-5kW | true |
| `special.elevator.shaft_width` | 1500 | mm | int | elevator | EN 81-41 | §6 | elevator_project | medium | ขนาด shaft กว้าง 1.5×1.5m | true |
| `special.elevator.shaft_depth` | 1500 | mm | int | elevator | EN 81-41 | §6 | elevator_project | medium | ขนาด shaft ลึก 1.5×1.5m | true |
| `special.elevator.pit_depth` | 800 | mm | int | elevator | EN 81-41 | §7 | elevator_project | high | ช่องหลุม (pit) ลึก 80cm | true |
| `special.elevator.overhead_clearance` | 2500 | mm | int | elevator | EN 81-41 | §7 | elevator_project | high | ที่ว่างเหนือลิฟท์ 2.5m | true |
| `special.elevator.stops_max` | 4 | — | int | elevator | ทั่วไป | — | elevator_project | medium | จอดได้ไม่เกิน 4 ชั้น | true |

### 9.5 Medical Equipment

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.medical.oxygen_concentrator_power` | 400 | W | int | medical | ทั่วไป | — | medical | medium | เครื่องผลิตออกซิเจน 400W | false |
| `special.medical.cpap_power` | 50 | W | int | medical | ทั่วไป | — | medical | high | CPAP 50W | false |
| `special.medical.dialysis_power` | 1500 | W | int | medical | ทั่วไป | — | medical | medium | เครื่องฟอกไต 1.5kW | true |
| `special.medical.emergency_outlet_per_room` | 1 | — | int | medical | วสท. 2001-56 | §9.4 | medical | medium | เต้าเสียบสำรอง 1 จุด/ห้อง สำหรับอุปกรณ์การแพทย์ | false |

### 9.6 Security

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.security.cctv_power_per_camera` | 30 | W | int | security | ทั่วไป | — | always | medium | กล้องวงจรปิด 30W | false |
| `special.security.cctv_resolution_default` | 1080p | — | str | security | ทั่วไป | — | always | high | ความละเอียด Full HD | false |
| `special.security.dvr_channels_default` | 8 | — | int | security | ทั่วไป | — | always | medium | DVR 8 ช่องสำหรับบ้าน | false |
| `special.security.alarm_sensor_type` | PIR | — | str | security | ทั่วไป | — | always | high | เซ็นเซอร์ PIR เคลื่อนไหว | false |
| `special.security.smart_lock_type` | fingerprint_pin | — | str | security | ทั่วไป | — | always | medium | สมาร์ทล็อค ลายนิ้วมือ + รหัส | false |

### 9.7 Smart Home

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.smart_home.gateway_protocol` | zigbee_wifi | — | str | smart_home | ทั่วไป | — | always | medium | Zigbee + WiFi สำหรับบ้านอัจฉริยะ | false |
| `special.smart_home.sensor_per_room` | 1 | — | int | smart_home | ทั่วไป | — | always | medium | ติดตั้ง 1 sensor ต่อห้อง | false |
| `special.smart_home.smart_switch_type` | touch_wifi | — | str | smart_home | ทั่วไป | — | always | medium | สวิตช์สัมผัส WiFi | false |
| `special.smart_home.curtain_motor_power` | 30 | W | int | smart_home | ทั่วไป | — | luxury | medium | มอเตอร์ม่านอัจฉริยะ 30W | false |

### 9.8 Home Office

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.home_office.dedicated_circuit` | true | — | bool | home_office | วสท. 2001-56 | §9.6 | home_office | high | วงจรเฉพาะสำหรับออฟฟิศที่บ้าน | true |
| `special.home_office.outlet_count` | 6 | — | int | home_office | ทั่วไป | — | home_office | medium | เต้าเสียบ 6 จุด | false |
| `special.home_office.ups_capacity` | 500 | VA | int | home_office | ทั่วไป | — | home_office | medium | UPS 500VA สำหรับเซิร์ฟเวอร์/คอมหลัก | false |
| `special.home_office.network_cable_type` | cat6 | — | str | home_office | TIA/EIA-568 | §5 | home_office | high | สาย LAN Cat6 | false |
| `special.home_office.network_outlet_count` | 2 | — | int | home_office | ทั่วไป | — | home_office | medium | เต้าเสียบ LAN 2 จุด | false |

### 9.9 Workshop

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.workshop.sub_panel_required` | true | — | bool | workshop | วสท. 2001-56 | §5.1 | luxury | medium | ต้องมีตู้ย่อยประจำเวิร์คช็อป | true |
| `special.workshop.welder_circuit_breaker` | 32 | A | int | workshop | วสท. 2001-56 | §9.6 | luxury | high | เบรกเกอร์ 32A สำหรับช่างเชื่อม | true |
| `special.workshop.compressor_circuit_breaker` | 16 | A | int | workshop | วสท. 2001-56 | §9.6 | luxury | high | เบรกเกอร์ 16A สำหรับปั๊มลม | true |
| `special.workshop.lighting_lux` | 500 | lux | int | workshop | วสท. มาตรฐานแสงสว่าง | §4.7 | luxury | high | แสงสว่างเวิร์คช็อป 500 lux | false |

### 9.10 Landscape

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.landscape.sprinkler_type` | pop_up | — | str | landscape | ทั่วไป | — | always | medium | หัวสปริงเกอร์แบบ pop-up | false |
| `special.landscape.lighting_wattage_per_fixture` | 10 | W | int | landscape | ทั่วไป | — | always | medium | ไฟสวน LED 10W | false |
| `special.landscape.pump_power_garden` | 0.5 | HP | float | landscape | ทั่วไป | — | always | medium | ปั๊มน้ำสวน 0.5 HP | false |

### 9.11 Religious / Cultural

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.religious.shrine_lighting` | true | — | bool | religious | วัฒนธรรมไทย | — | always | high | จุดไฟสำหรับพระ/ศาลพระภูมิ | false |
| `special.religious.shrine_lighting_wattage` | 20 | W | int | religious | ทั่วไป | — | always | medium | ไฟศาลพระภูมิ 20W | false |
| `special.religious.water_feature_pump` | 20 | W | int | religious | ทั่วไป | — | luxury | medium | ปั๊มน้ำพุ/บ่อปลา 20W | false |

### 9.12 Pet

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.pet.door_size` | 200x300 | mm | str | pet | ทั่วไป | — | always | medium | ประตูสัตว์เลี้ยง 20×30cm | false |
| `special.pet.outdoor_run_area` | 10.0 | m² | float | pet | ทั่วไป | — | always | medium | พื้นที่วิ่งออกกำลังกายนอกบ้าน 10 ตร.ม. | false |

### 9.13 Age-Friendly

| Key | Default | Unit | Type | Subcat | Standard | Article | Applicability | Confidence | Notes (TH) | Eng Only |
|-----|---------|------|------|--------|----------|---------|---------------|------------|------------|----------|
| `special.age_friendly.grab_bar_locations` | bathroom_toilet_shower | — | str | age_friendly | มยผ. 2102-51 | §4.3 | always | high | ราวจับในห้องน้ำ ที่โถส้วมและที่อาบน้ำ | false |
| `special.age_friendly.anti_slip_floor_rating` | R10 | — | str | age_friendly | DIN 51130 / มยผ. 2102-51 | §4.5 | always | high | พื้นกันลื่นระดับ R10 ในห้องน้ำ | false |
| `special.age_friendly.walk_in_shower` | true | — | bool | age_friendly | มยผ. 2102-51 | §4.6 | always | medium | ฝักบัวแบบ walk-in ไม่มีขอบกั้น | false |
| `special.age_friendly.lever_handle_type` | lever | — | str | age_friendly | มยผ. 2102-51 | §4.7 | always | high | ที่เปิดประตูแบบก้านโยก (lever handle) | false |
| `special.age_friendly.wheelchair_ramp_slope` | 1:12 | — | str | age_friendly | มยผ. 2102-51 | §4.1 | always | high | ทางลาดรถเข็น 1:12 | false |
| `special.age_friendly.door_opener_type` | lever | — | str | age_friendly | มยผ. 2102-51 | §4.7 | always | high | ที่เปิดประตูแบบ lever | false |

---
*Document version: 1.0 — Last updated: 2026-05-11*
*Total entries: ~255 defaults across 9 categories*
