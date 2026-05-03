"""Edge Case Scenario Modules — BIM Multi-Discipline Integration.

โมดูลกรณีขอบเขตสำหรับ BIM — การทำงานร่วมกันระหว่างวิศวกรรมไฟฟ้า-โยธา-สุขาภิบาล

These modules combine ALL THREE engineering disciplines to solve real
BIM integration problems found on construction sites. Each module is
ISOLATABLE (can run alone) and COOPERATIVE (can work together).

Modules
-------
clash_detection       — BIM Clash Detection (beam vs pipe, conduit vs rebar, etc.)
combined_loads         — Combined Load Analysis (MEP dead loads, water tank, etc.)
service_integration   — Service Integration (electrical room, pump room, septic)
coordination          — Multi-Discipline Coordination (shaft, floor height, trench)

References
----------
ACI 318-19           — Building Code Requirements for Structural Concrete
ASCE 7-22            — Minimum Design Loads and Associated Criteria
NEC NFPA 70          — National Electrical Code
วสท. 2564             — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
UPC 2021             — Uniform Plumbing Code
วสท. 2001             — มาตรฐานการติดตั้งประปาสำหรับประเทศไทย
วิศวกรรมสถานแห่งประเทศไทย — ข้อกำหนดอาคารต่างๆ
"""

from __future__ import annotations

from .clash_detection import ClashDetector
from .combined_loads import CombinedLoadAnalyzer
from .service_integration import ServiceIntegrator
from .coordination import CoordinationChecker

__all__ = [
    "ClashDetector",
    "CombinedLoadAnalyzer",
    "ServiceIntegrator",
    "CoordinationChecker",
]
