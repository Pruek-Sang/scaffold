# 07 Severity Policy

> Severity ต้องมาจาก rule engine หรือ policy engine ไม่ใช่ LLM เดาเอง

## Severity Levels

| Level | ความหมาย | ออก Draft ได้ | Review Ready ได้ | Final ได้ | ใครต้องจัดการ |
|---|---|---:|---:|---:|---|
| `info` | ข้อมูลประกอบ / คำแนะนำ | yes | yes | yes | user/system |
| `warning` | เสี่ยง/ข้อมูลไม่ครบ/ใกล้เงื่อนไขที่ต้องระวัง | yes | conditional | no unless reviewed | user/engineer |
| `error` | ข้อมูลผิดหรือคำนวณไม่ได้ | no or partial | no | no | user/system |
| `blocker` | ห้ามไปต่อหรือห้ามออกเอกสาร final | no | no | no | responsible reviewer |
| `engineer_review` | ต้องให้ผู้เชี่ยวชาญตรวจ | yes | yes if package complete | no until approved | engineer |

## Policy

```yaml
severity_policy:
  info:
    user_message_style: "informational"
    can_generate_draft: True
    can_generate_review_ready: True
    can_generate_final: True
  warning:
    user_message_style: "explain_risk_and_next_action"
    can_generate_draft: True
    can_generate_review_ready: "only_if_warning_is_documented"
    can_generate_final: "only_after_reviewer_resolution"
  error:
    user_message_style: "explain_missing_or_invalid_data"
    can_generate_draft: "partial_only"
    can_generate_review_ready: False
    can_generate_final: False
  blocker:
    user_message_style: "stop_and_explain_required_fix"
    can_generate_draft: False
    can_generate_review_ready: False
    can_generate_final: False
  engineer_review:
    user_message_style: "state_review_required"
    can_generate_draft: True
    can_generate_review_ready: True
    can_generate_final: "after_approved_status_only"
```

## LLM Response Requirements

LLM ต้องตอบโดยแยก:

1. rule id
2. severity
3. เหตุผลแบบอ่านง่าย
4. missing inputs ถ้ามี
5. next action
6. ขอบเขตว่า final ได้หรือยัง

## Forbidden Response Patterns

- “ไม่เป็นไร ใช้ได้เลย” เมื่อ severity เป็น warning/error/blocker
- “ผ่านมาตรฐานแล้ว” ถ้ายังไม่มี verified rule + reviewer approval
- “AI คิดว่าโอเค” แทนผลจาก rule engine

## Recommended User Message Template

```text
ระบบพบ [severity] จาก rule [rule_id]
สาเหตุ: [human explanation]
ผลกระทบ: [impact]
ต้องทำต่อ: [next action]
สถานะเอกสาร: [draft/provisional/review_ready/final_blocked]
```
