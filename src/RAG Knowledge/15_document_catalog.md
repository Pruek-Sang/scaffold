# 15 Document Catalog

> เอกสารทุกชุดต้องมี source project version, generated_at, status, assumptions, validation summary และ reviewer requirement

## DOC-PROJECT-BRIEF — Project Brief

- ผู้ใช้หลัก: owner, designer, AI agents, engineer
- จุดประสงค์: สรุปโจทย์ บ้านต้องการอะไร ทำเพื่อใคร ข้อจำกัดคืออะไร
- required inputs: user brief, site info if known, household profile, output intent
- quality gate: มี unresolved field list เสมอ

## DOC-STYLE-SUMMARY — Style Summary

- ผู้ใช้หลัก: owner, designer
- จุดประสงค์: อธิบาย style_profile ที่ AI map ได้และ design bias
- required inputs: design_profile_catalog key, user confirmation
- warning: style summary ไม่ใช่แบบก่อสร้าง

## DOC-ROOM-PROGRAM — Room Program Summary

- ผู้ใช้หลัก: owner, designer, model generator
- จุดประสงค์: สรุปจำนวนห้อง ฟังก์ชันห้อง ชั้น และความสัมพันธ์เบื้องต้น
- required inputs: room_program_template, parameter overrides, floor count
- quality gate: ถ้าห้องน้ำ/ครัวยังไม่ยืนยัน fixture ให้ mark provisional

## DOC-ROOM-SCHEDULE — Room Schedule

- ผู้ใช้หลัก: engineer, contractor, BOQ generator
- จุดประสงค์: รายการห้องทั้งหมดพร้อม area/status/linked objects
- required inputs: room list, geometry or area estimate, floor index
- quality gate: no unknown room type for review_ready

## DOC-ELECTRICAL-LOAD-SCHEDULE — Electrical Load Schedule

- ผู้ใช้หลัก: electrical engineer
- จุดประสงค์: สรุปโหลดไฟฟ้าโดยห้อง/อุปกรณ์/วงจร
- required inputs: appliance list, rated power/current, voltage profile, circuit grouping
- quality gate: ELEC_LOAD_MISSING_001 resolved or documented
- final: requires electrical engineer approval

## DOC-CIRCUIT-SCHEDULE — Circuit Schedule

- ผู้ใช้หลัก: electrical engineer, contractor
- จุดประสงค์: สรุปวงจร breaker/cable placeholder/loads/validation status
- required inputs: circuit grouping, load calculation result, rule results
- warning: final cable/breaker selection must come from engine + engineer review

## DOC-PLUMBING-FIXTURE-SCHEDULE — Plumbing Fixture Schedule

- ผู้ใช้หลัก: plumbing/sanitary reviewer, contractor
- จุดประสงค์: สรุป fixture ต่อห้องและข้อมูลที่ต้องใช้ต่อในการออกแบบท่อ
- required inputs: room list, fixture types, fixture counts
- quality gate: PLUMB_FIXTURE_COUNT_001 resolved for review_ready

## DOC-SANITARY-PIPE-SCHEDULE — Sanitary Pipe Schedule

- ผู้ใช้หลัก: sanitary reviewer, contractor
- จุดประสงค์: สรุปข้อมูลท่อสุขาภิบาลระดับ draft/review
- required inputs: fixture schedule, wet area relation, routing placeholder
- warning: pipe sizing final requires rule/standard/reviewer

## DOC-MATERIAL-TAKEOFF — Material Takeoff

- ผู้ใช้หลัก: owner, quantity reviewer, contractor
- จุดประสงค์: ถอดปริมาณจาก model/room/object catalog
- required inputs: model objects, measurement policy, material catalog
- warning: quantity is not price; price belongs to structured DB with timestamp

## DOC-BOQ-DRAFT — BOQ Draft

- ผู้ใช้หลัก: owner, contractor, quantity reviewer
- จุดประสงค์: จัดกลุ่มปริมาณและรายการงานเบื้องต้น
- required inputs: material takeoff, work item catalog, exclusion policy
- warning: ไม่ใช่สัญญาราคากลางถ้าไม่มี price/reviewer

## DOC-SOLAR-PRELIMINARY-SIZING — Solar Preliminary Sizing Report

- ผู้ใช้หลัก: owner, solar specialist, electrical engineer
- จุดประสงค์: ประเมินแนวทาง solar เบื้องต้น
- required inputs: load profile/bill, roof area, orientation, shading, backup intent
- warning: preliminary unless site survey and utility requirement confirmed

## DOC-ENGINEER-REVIEW-CHECKLIST — Engineer Review Checklist

- ผู้ใช้หลัก: engineer/reviewer
- จุดประสงค์: list จุดที่ต้องตรวจและ approval criteria
- required inputs: discipline, output intent, validation results, assumption report

## DOC-MISSING-INPUT-REPORT — Missing Input Report

- ผู้ใช้หลัก: owner, system, AI agents
- จุดประสงค์: บอกข้อมูลที่ยังขาดและผลกระทบต่อเอกสาร
- required inputs: validation results, assumption policy, output intent

## DOC-ASSUMPTION-REPORT — Assumption Report

- ผู้ใช้หลัก: owner, engineer, contractor
- จุดประสงค์: เปิดเผยสิ่งที่ระบบ infer/default/user_confirmed/engineer_confirmed
- quality gate: required for any provisional/review_ready package

## DOC-HANDOFF-PACKAGE — Handoff Package

- ผู้ใช้หลัก: next AI agent, developer, engineer, contractor
- จุดประสงค์: รวม context ที่จำเป็นต่อการทำงานต่อแบบไม่หลุด
- required inputs: project brief, current version, outputs, decisions, blockers, next actions

## DOC-REVISION-LOG — Revision / Change Log

- ผู้ใช้หลัก: all stakeholders
- จุดประสงค์: tracking การเปลี่ยนแปลง model/document/assumptions/rules
- quality gate: required before final/approved handoff
