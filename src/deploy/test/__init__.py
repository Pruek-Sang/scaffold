"""
SCAFFOLD  Deploy Test Suite
===========================
ที่ตั้ง:  SCAFFOLD/src/deploy/test/
หน้าที่:  Integration Tests สำ หรับ Electrical Calculation Pipeline
         ทดสอบการทำ งานร่วมกันของทั้ง 20 Core Modules + 9 Context Injectors

Tests ครอบคลุม:
  - บ้านพักอาศัยพื้นฐาน (1 ชั้น / 2 ชั้น)
  - ระบบ Solar PV (โซลาร์เซลล์)
  - ระบบ EV Charger (ที่ชาร์จรถยนต์ไฟฟ้า)
  - การตรวจสอบ Input ที่ผิดพลาด
  - การคำ นวณ Voltage Drop ระยะไกล
  - การบังคับใช้ RCBO สำ หรับพื้นที่เปียก

วิธีรัน:
  cd SCAFFOLD
  PYTHONPATH=. python -m pytest src/deploy/test/test_pipeline.py -v
  หรือ
  cd src/deploy/test && PYTHONPATH=../../.. python -m pytest test_pipeline.py -v
"""
