# 08 Assumption Policy

> จุดประสงค์คือกัน AI เดาเรื่องที่ส่งผลต่อแบบจริง/ความปลอดภัย/เอกสาร final

## Assumption Categories

```yaml
assumption_categories:
  inferred:
    meaning: "AI/system infer จากข้อความผู้ใช้ มี confidence และต้องให้ user confirm"
  defaulted:
    meaning: "ใช้ค่า default จาก catalog/config ที่ระบบกำหนด"
  user_confirmed:
    meaning: "ผู้ใช้ยืนยันแล้ว"
  engineer_confirmed:
    meaning: "ผู้เชี่ยวชาญยืนยันแล้ว"
  unknown:
    meaning: "ยังไม่มีข้อมูล"
```

## Allowed AI Inference

AI infer ได้ แต่ต้องมี confidence + confirmation:

- style profile จากคำ เช่น “โมเดิร์นไทย”, “โปร่ง”, “รีสอร์ต”
- lifestyle profile จากคำ เช่น “มีผู้สูงอายุ”, “ทำงานที่บ้าน”, “ปล่อยเช่า”
- output intent จากคำ เช่น “ส่งให้ช่าง”, “ให้วิศวกรตรวจ”, “ดูคอนเซ็ปต์”
- kitchen profile จากคำ เช่น “ทำอาหารหนัก”, “ครัวไทย”, “ครัวเปิด”
- accessibility profile จากคำที่ชัดเจน เช่น “ผู้สูงอายุ”, “รถเข็น”

## Forbidden AI Assumptions

AI ห้ามเดาเอง:

- ขนาดที่ดินจริง
- ทิศถนน / ทิศเหนือ
- setback / ข้อกำหนดที่ดิน
- จำนวนสุขภัณฑ์จริงเมื่อใช้ทำ plumbing schedule
- ขนาดสายไฟ / breaker final
- structural member sizing
- final load calculation
- pipe sizing final
- permit/legal compliance
- utility provider approval
- material price current market value

## Must Ask User

ระบบต้องถามเพิ่มถ้าข้อมูลเหล่านี้หาย:

```yaml
must_ask:
  site:
    - plot_width
    - plot_depth
    - road_orientation
    - north_direction_if_available
    - parking_count
  household:
    - number_of_residents
    - elderly_present
    - elderly_mobility_level_if_elderly_present
  program:
    - bedroom_count
    - bathroom_count
    - floor_count
    - kitchen_type
  electrical:
    - major_appliances
    - service_area_or_utility_provider
    - voltage_profile_if_known
  output:
    - output_intent
    - required_document_level
```

## Confidence Threshold

```yaml
confidence_thresholds:
  auto_suggest: ">= 0.80"
  suggest_with_confirmation: "0.50 - 0.79"
  ask_clarification: "< 0.50"
```

## Output Behavior

ถ้ามี assumption สำคัญ:

- document status = `draft` หรือ `provisional`
- ต้องสร้าง assumption report
- ห้าม mark `review_ready` ถ้า assumption กระทบ validation หลัก
- ห้าม mark `final` ถ้า assumption ยังไม่ได้ confirm/review
