"""
Engineering Data Tables for Electrical Calculators
===================================================
All values follow Thai engineering practice per:
  - มอก. 11 (Thai Industrial Standard for wires and cables)
  - วสท. 2001-56 (Engineering Institute of Thailand wiring regulations)

Every table is annotated with its source standard.
"""

from __future__ import annotations

# ── Ampacity Table ─────────────────────────────────────────────────────────
# มอก. 11 Table 2 — Copper THW in conduit at 30°C ambient
# Key: wire cross-section (mm²), Value: maximum current (A)
AMPACITY_TABLE: dict[float, float] = {
    1.5: 15.0,
    2.5: 20.0,
    4.0: 27.0,
    6.0: 35.0,
    10.0: 48.0,
    16.0: 65.0,
    25.0: 86.0,
    35.0: 110.0,
    50.0: 130.0,
    70.0: 170.0,
    95.0: 210.0,
    120.0: 245.0,
}

# ── Wire Resistance Table ──────────────────────────────────────────────────
# Ω/km at 20°C — copper conductor
# อ้างอิง: วสท. 2001-56 Table 4 (copper)
RESISTANCE_TABLE: dict[float, float] = {
    1.5: 12.1,
    2.5: 7.41,
    4.0: 4.61,
    6.0: 3.08,
    10.0: 1.83,
    16.0: 1.15,
    25.0: 0.727,
    35.0: 0.524,
    50.0: 0.387,
    70.0: 0.268,
    95.0: 0.196,
    120.0: 0.153,
}

# ── Wire Cross-Section Area with Insulation (mm²) ─────────────────────────
# มอก. 11 — THW insulated wire total cross-sectional area
WIRE_INSULATED_AREA: dict[float, float] = {
    1.5: 8.0,
    2.5: 11.5,
    4.0: 15.0,
    6.0: 21.0,
    10.0: 34.0,
    16.0: 48.0,
    25.0: 75.0,
    35.0: 95.0,
}

# ── PVC Conduit Internal Areas (mm²) ──────────────────────────────────────
# มอก. 11 — PVC conduit internal cross-sectional area by nominal diameter
CONDUIT_INTERNAL_AREA: dict[float, float] = {
    16.0: 113.0,
    20.0: 176.0,
    25.0: 314.0,
    32.0: 490.0,
    40.0: 785.0,
}

# ── Standard MCB Ratings (A) ──────────────────────────────────────────────
# วสท. 2001-56 — Standard molded-case circuit breaker ratings
MCB_RATINGS: list[float] = [6.0, 10.0, 16.0, 20.0, 25.0, 32.0, 40.0, 50.0, 63.0]

# Main/service breakers use the wider residential MCCB range. Keep this
# separate so an oversized branch circuit still fails closed at 63 A.
SERVICE_BREAKER_RATINGS: list[float] = [
    16.0,
    20.0,
    25.0,
    32.0,
    40.0,
    50.0,
    63.0,
    80.0,
    100.0,
    125.0,
    160.0,
]
SERVICE_BREAKER_PROFILE_ID = "elec_panel_main_breaker@SCAFFOLD_CALCULATION_ENGINE_SPEC-3.4"

# ── Voltage Drop Limits (%) ───────────────────────────────────────────────
# วสท. 2001-56 §3.2.2
VD_BRANCH_LIMIT_PCT: float = 3.0   # Branch circuit
VD_FEEDER_LIMIT_PCT: float = 2.0   # Feeder
VD_TOTAL_LIMIT_PCT: float = 5.0    # Total (hard limit)

# ── Demand Factors ────────────────────────────────────────────────────────
# วสท. 2001-56 — Demand factor by load type
DEMAND_FACTORS: dict[str, float] = {
    "lighting": 1.0,
    "power_outlets_le10": 0.8,
    "power_outlets_gt10": 0.7,
    "air_conditioner": 1.0,
    "water_heater": 1.0,
    "cooking": 0.8,
    "pump": 1.0,
}

# ── Default Calculation Parameters ────────────────────────────────────────
# Thai standard defaults
DEFAULT_VOLTAGE: float = 220.0
DEFAULT_PF: float = 0.85
DEFAULT_PHASES: int = 1
CONDUIT_FILL_LIMIT: float = 0.40  # 40% max fill per มอก. 11

# ── HVAC BTU per m² by room type ──────────────────────────────────────────
# อ้างอิง: ASHRAE + Thai practice
HVAC_BTU_PER_M2: dict[str, float] = {
    "bedroom": 600.0,
    "living_room": 700.0,
    "kitchen": 800.0,
    "bathroom": 0.0,  # Usually no AC
    "office": 600.0,
    "dining_room": 650.0,
    "hallway": 0.0,
    "utility_room": 0.0,
    "parking": 0.0,
    "storage": 0.0,
    "default": 650.0,
}

# Standard AC unit sizes (BTU)
AC_STANDARD_SIZES: list[int] = [9000, 12000, 18000, 24000, 30000, 36000, 48000, 60000]

# Default EER (Energy Efficiency Ratio) — EGAT label 5 minimum
DEFAULT_EER: float = 10.0

# RCD standard sensitivities (mA)
RCD_SENSITIVITIES: list[int] = [10, 30, 100, 300]

# ── Earthing constants ─────────────────────────────────────────────────────
# อ้างอิง: วสท. 2001-56 §7
EARTH_MAX_RESISTANCE_OHM: float = 25.0  # TT system with RCD
EARTH_CONDUCTOR_K: float = 143.0  # Copper k factor at 30°C

# ── Soil resistivity typical values (Ω·m) ─────────────────────────────────
SOIL_RESISTIVITY: dict[str, float] = {
    "garden_soil": 100.0,
    "clay": 40.0,
    "sand": 500.0,
    "rock": 2000.0,
    "fill": 300.0,
}

# ── Continuous load factor ──────────────────────────────────────────────────
# อ้างอิง: วสท. 2001-56 §4.6
CONTINUOUS_LOAD_FACTOR: float = 1.25

# ── Manning roughness coefficients ──────────────────────────────────────────
# อ้างอิง: วสท. §5.10
MANNING_N: dict[str, float] = {
    "pvc": 0.009,
    "concrete": 0.013,
    "cast_iron": 0.013,
    "hdpe": 0.010,
    "brick": 0.015,
}
