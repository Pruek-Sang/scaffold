"""Circuit grouping engine — group individual loads into logical branch circuits.

เครื่องมือจัดกลุ่มโหลดไฟฟ้าแต่ละจุดเข้าด้วยกันเป็นวงจรย่อย
อ้างอิงตามมาตรฐาน วสท. 2564 และ NEC Article 210

References:
    NEC Article 210 — Branch circuits
    NEC Article 210.11(C)(1) — Small-appliance branch circuits
    NEC Article 210.52 — Dwelling unit receptacle outlets
    วสท. 2564 หมวด 3.2 — วงจรย่อย
"""

from __future__ import annotations

import logging
from typing import Dict, List, Set, Tuple

from ..models.contracts import CircuitGroup, LoadSpec, LoadType, VoltageType

logger = logging.getLogger(__name__)

# ── Current per general-purpose receptacle (estimated) ─────────────────────────
_DEFAULT_RECEPTACLE_CURRENT_A: float = 0.5  # 160 W / 230 V ≈ 0.7 A; use 0.5 A conservative


class CircuitGrouper:
    """Group individual loads into logical residential circuits per วสท.

    จัดกลุ่มโหลดไฟฟ้าแต่ละจุดเข้าด้วยกันเป็นวงจรย่อยตามมาตรฐาน วสท. 2564

    Rules implemented:
    - Lighting: grouped by floor (all lights on the same floor → 1 circuit)
    - Receptacles: grouped by floor (excludes bathroom receptacles)
    - Bathroom receptacles: dedicated 20 A circuit + GFCI
    - HVAC: dedicated circuit per unit
    - Water Heater: dedicated RCBO circuit
    - Kitchen high-power: dedicated circuits
    - EV Charger: dedicated circuit
    - Motor/Pump: dedicated circuit

    Typical usage::

        grouper = CircuitGrouper(num_floors=2)
        circuits = grouper.group(loads)
        summary = grouper.get_summary()
    """

    def __init__(self, num_floors: int = 1) -> None:
        """Initialise the circuit grouper.

        เตรียมอุปกรณ์จัดกลุ่มวงจร

        Args:
            num_floors: Number of floors in the building.
                        จำนวนชั้นของอาคาร (ค่าเริ่มต้น 1)
        """
        self.num_floors = num_floors
        self.circuits: List[CircuitGroup] = []
        logger.debug("CircuitGrouper initialised with %d floor(s)", num_floors)

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def group(self, loads: List[LoadSpec]) -> List[CircuitGroup]:
        """Group loads into logical branch circuits.

        จัดกลุ่มโหลดเป็นวงจรย่อยตามประเภทและชั้น

        Args:
            loads: List of all LoadSpec objects to be grouped.
                   รายการโหลดทั้งหมดที่ต้องการจัดกลุ่ม

        Returns:
            List of CircuitGroup objects with assigned loads.
            รายการวงจรย่อยที่จัดกลุ่มแล้ว
        """
        self.circuits.clear()
        circuit_counter: int = 0

        # ── Separate loads by type ─────────────────────────────────────────
        lighting: List[LoadSpec] = []
        receptacles: List[LoadSpec] = []
        hvac: List[LoadSpec] = []
        water_heaters: List[LoadSpec] = []
        kitchen_high_power: List[LoadSpec] = []
        ev_chargers: List[LoadSpec] = []
        motors: List[LoadSpec] = []
        pumps: List[LoadSpec] = []
        other: List[LoadSpec] = []
        bathroom_receptacles: List[LoadSpec] = []

        for load in loads:
            if load.load_type == LoadType.LIGHTING:
                lighting.append(load)
            elif load.load_type == LoadType.RECEPTACLE:
                # Check if this receptacle is in a bathroom
                # We determine this by the load_id prefix or room_type
                # (room type info not directly in LoadSpec, so we check
                # the load_id convention: "L-outlet-<RID>")
                if "bathroom" in load.load_id.lower() or self._is_bathroom_load(load):
                    bathroom_receptacles.append(load)
                else:
                    receptacles.append(load)
            elif load.load_type == LoadType.HVAC:
                hvac.append(load)
            elif load.load_type == LoadType.WATER_HEATER:
                water_heaters.append(load)
            elif load.load_type == LoadType.APPLIANCE:
                # Kitchen high-power (≥1500 W) → dedicated circuit
                if load.power_watts * load.qty >= 1500.0:
                    kitchen_high_power.append(load)
                else:
                    other.append(load)
            elif load.load_type == LoadType.EV_CHARGER:
                ev_chargers.append(load)
            elif load.load_type == LoadType.MOTOR:
                motors.append(load)
            elif load.load_type == LoadType.PUMP:
                pumps.append(load)
            else:
                other.append(load)

        # ── Group by type ──────────────────────────────────────────────────

        # 1. Lighting: grouped by floor
        circuit_counter = self._group_lighting_by_floor(lighting, circuit_counter)

        # 2. Receptacles (general): grouped by floor
        circuit_counter = self._group_receptacles_by_floor(receptacles, circuit_counter)

        # 3. Bathroom receptacles: dedicated circuit
        circuit_counter = self._group_dedicated_type(
            bathroom_receptacles, circuit_counter,
            circuit_type="receptacle",
            base_name="วงจรเต้ารับห้องน้ำ",
        )

        # 4. HVAC: dedicated per unit
        circuit_counter = self._group_dedicated_each(
            hvac, circuit_counter, "hvac", "วงจรเครื่องปรับอากาศ"
        )

        # 5. Water Heater: dedicated RCBO
        circuit_counter = self._group_dedicated_each(
            water_heaters, circuit_counter, "water_heater", "วงจรเครื่องทำน้ำอุ่น"
        )

        # 6. Kitchen high-power appliances: dedicated circuits
        circuit_counter = self._group_dedicated_each(
            kitchen_high_power, circuit_counter, "appliance", "วงจรเครื่องใช้ไฟฟ้าครัว"
        )

        # 7. EV Charger: dedicated circuit
        circuit_counter = self._group_dedicated_each(
            ev_chargers, circuit_counter, "ev_charger", "วงจรที่ชาร์จ EV"
        )

        # 8. Motor: dedicated circuit
        circuit_counter = self._group_dedicated_each(
            motors, circuit_counter, "motor", "วงจรมอเตอร์"
        )

        # 9. Pump: dedicated circuit
        circuit_counter = self._group_dedicated_each(
            pumps, circuit_counter, "pump", "วงจรปั๊มน้ำ"
        )

        # 10. Other: group by floor
        circuit_counter = self._group_other_by_floor(other, circuit_counter)

        logger.info(
            "CircuitGrouper: grouped %d loads into %d circuits",
            len(loads),
            len(self.circuits),
        )
        return self.circuits

    def get_summary(self) -> Dict[str, object]:
        """Return a summary of the grouped circuits.

        สรุปผลการจัดกลุ่มวงจร

        Returns:
            Dictionary with keys:
                - circuits: List of circuit summary dicts
                - total_circuits: Total number of circuits (int)
                - floors: Number of floors (int)
        """
        circuits_summary: List[Dict[str, object]] = []
        for ckt in self.circuits:
            circuits_summary.append({
                "circuit_id": ckt.circuit_id,
                "circuit_name": ckt.circuit_name,
                "circuit_type": ckt.circuit_type,
                "load_count": len(ckt.loads),
                "total_current": ckt.total_current,
                "total_power": ckt.total_power,
            })

        return {
            "circuits": circuits_summary,
            "total_circuits": len(self.circuits),
            "floors": self.num_floors,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal grouping helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _group_lighting_by_floor(
        self,
        lighting_loads: List[LoadSpec],
        start_counter: int,
    ) -> int:
        """Group lighting loads by floor into one circuit per floor.

        จัดกลุ่มโหลดแสงสว่างตามชั้น ชั้นละ 1 วงจร

        Args:
            lighting_loads: List of lighting LoadSpec objects.
            start_counter: Starting circuit sequence number.

        Returns:
            Next available circuit sequence number.
        """
        counter = start_counter
        floors = self._get_floors(lighting_loads)

        for floor in sorted(floors):
            floor_loads = [l for l in lighting_loads if l.floor == floor]
            if not floor_loads:
                continue

            counter += 1
            circuit_id = f"C{counter}"
            total_power = sum(l.power_watts * l.qty for l in floor_loads)
            total_current = self._compute_total_current(floor_loads)
            load_ids = [l.load_id for l in floor_loads]

            circuit = CircuitGroup(
                circuit_id=circuit_id,
                circuit_name=f"วงจรแสงสว่างชั้น {floor}",
                circuit_type="lighting",
                loads=load_ids,
                total_current=round(total_current, 2),
                total_power=round(total_power, 2),
                voltage=VoltageType.SINGLE_PHASE_230V,
                panel_id=None,
            )
            self.circuits.append(circuit)
            logger.debug(
                "Lighting circuit %s: floor=%d, %d loads, total=%.1f W, I=%.2f A",
                circuit_id,
                floor,
                len(floor_loads),
                total_power,
                total_current,
            )

        return counter

    def _group_receptacles_by_floor(
        self,
        receptacle_loads: List[LoadSpec],
        start_counter: int,
    ) -> int:
        """Group general receptacle loads by floor into one circuit per floor.

        จัดกลุ่มโหลดเต้ารับทั่วไปตามชั้น ชั้นละ 1 วงจร

        Args:
            receptacle_loads: List of receptacle LoadSpec objects (excl. bathroom).
            start_counter: Starting circuit sequence number.

        Returns:
            Next available circuit sequence number.
        """
        counter = start_counter
        floors = self._get_floors(receptacle_loads)

        for floor in sorted(floors):
            floor_loads = [l for l in receptacle_loads if l.floor == floor]
            if not floor_loads:
                continue

            counter += 1
            circuit_id = f"C{counter}"
            total_power = sum(l.power_watts * l.qty for l in floor_loads)
            total_current = self._compute_total_current(floor_loads)
            load_ids = [l.load_id for l in floor_loads]

            circuit = CircuitGroup(
                circuit_id=circuit_id,
                circuit_name=f"วงจรเต้ารับชั้น {floor}",
                circuit_type="receptacle",
                loads=load_ids,
                total_current=round(total_current, 2),
                total_power=round(total_power, 2),
                voltage=VoltageType.SINGLE_PHASE_230V,
                panel_id=None,
            )
            self.circuits.append(circuit)
            logger.debug(
                "Receptacle circuit %s: floor=%d, %d loads, total=%.1f W, I=%.2f A",
                circuit_id,
                floor,
                len(floor_loads),
                total_power,
                total_current,
            )

        return counter

    def _group_dedicated_type(
        self,
        loads: List[LoadSpec],
        start_counter: int,
        circuit_type: str,
        base_name: str,
    ) -> int:
        """Group loads into a single dedicated circuit.

        จัดกลุ่มโหลดเป็นวงจรเฉพาะหนึ่งวงจร

        Args:
            loads: Loads to group.
            start_counter: Starting circuit sequence number.
            circuit_type: Type string for the circuit.
            base_name: Base name for the circuit.

        Returns:
            Next available circuit sequence number.
        """
        if not loads:
            return start_counter

        counter = start_counter + 1
        total_power = sum(l.power_watts * l.qty for l in loads)
        total_current = self._compute_total_current(loads)
        load_ids = [l.load_id for l in loads]

        circuit = CircuitGroup(
            circuit_id=f"C{counter}",
            circuit_name=base_name,
            circuit_type=circuit_type,
            loads=load_ids,
            total_current=round(total_current, 2),
            total_power=round(total_power, 2),
            voltage=VoltageType.SINGLE_PHASE_230V,
            panel_id=None,
        )
        self.circuits.append(circuit)
        logger.debug(
            "Dedicated circuit %s (%s): %d loads, total=%.1f W, I=%.2f A",
            circuit.circuit_id,
            circuit_type,
            len(loads),
            total_power,
            total_current,
        )
        return counter

    def _group_dedicated_each(
        self,
        loads: List[LoadSpec],
        start_counter: int,
        circuit_type: str,
        base_name: str,
    ) -> int:
        """Group each load into its own dedicated circuit.

        จัดกลุ่มโหลดแต่ละตัวเป็นวงจรเฉพาะของตน

        Args:
            loads: Loads to group (one circuit per load).
            start_counter: Starting circuit sequence number.
            circuit_type: Type string for the circuit.
            base_name: Base name for the circuit.

        Returns:
            Next available circuit sequence number.
        """
        if not loads:
            return start_counter

        counter = start_counter
        for load in loads:
            counter += 1
            total_power = load.power_watts * load.qty
            total_current = self._compute_total_current([load])
            suffix = getattr(load, "load_id", f"unit-{counter}")

            circuit = CircuitGroup(
                circuit_id=f"C{counter}",
                circuit_name=f"{base_name} ({suffix})",
                circuit_type=circuit_type,
                loads=[load.load_id],
                total_current=round(total_current, 2),
                total_power=round(total_power, 2),
                voltage=VoltageType.SINGLE_PHASE_230V,
                panel_id=None,
            )
            self.circuits.append(circuit)
            logger.debug(
                "Dedicated circuit %s (%s): load=%s, P=%.0f W, I=%.2f A",
                circuit.circuit_id,
                circuit_type,
                load.load_id,
                total_power,
                total_current,
            )

        return counter

    def _group_other_by_floor(
        self,
        other_loads: List[LoadSpec],
        start_counter: int,
    ) -> int:
        """Group remaining miscellaneous loads by floor.

        จัดกลุ่มโหลดอื่นๆ ตามชั้น

        Args:
            other_loads: Miscellaneous loads.
            start_counter: Starting circuit sequence number.

        Returns:
            Next available circuit sequence number.
        """
        if not other_loads:
            return start_counter

        counter = start_counter
        floors = self._get_floors(other_loads)

        for floor in sorted(floors):
            floor_loads = [l for l in other_loads if l.floor == floor]
            if not floor_loads:
                continue

            counter += 1
            total_power = sum(l.power_watts * l.qty for l in floor_loads)
            total_current = self._compute_total_current(floor_loads)
            load_ids = [l.load_id for l in floor_loads]

            circuit = CircuitGroup(
                circuit_id=f"C{counter}",
                circuit_name=f"วงจรอื่นๆ ชั้น {floor}",
                circuit_type="general",
                loads=load_ids,
                total_current=round(total_current, 2),
                total_power=round(total_power, 2),
                voltage=VoltageType.SINGLE_PHASE_230V,
                panel_id=None,
            )
            self.circuits.append(circuit)
            logger.debug(
                "Other circuit %s: floor=%d, %d loads, total=%.0f W, I=%.2f A",
                circuit.circuit_id,
                floor,
                len(floor_loads),
                total_power,
                total_current,
            )

        return counter

    # ──────────────────────────────────────────────────────────────────────────
    #  Utility methods
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _get_floors(loads: List[LoadSpec]) -> Set[int]:
        """Get the set of unique floor numbers from a list of loads.

        หาชั้นทั้งหมดที่มีโหลดอยู่

        Args:
            loads: List of LoadSpec objects.

        Returns:
            Set of floor numbers.
        """
        return {l.floor for l in loads}

    @staticmethod
    def _compute_total_current(loads: List[LoadSpec]) -> float:
        """Compute the total current for a group of loads.

        คำนวณกระแสรวมสำหรับกลุ่มโหลด

        Uses simple sum of I = P / V for each load at 230 V.
        For more accurate per-load current, use LoadCalculator.

        Args:
            loads: List of LoadSpec objects.

        Returns:
            Total current in amperes.
        """
        total_power = sum(l.power_watts * l.qty for l in loads)
        voltage = 230.0
        return total_power / voltage

    @staticmethod
    def _is_bathroom_load(load: LoadSpec) -> bool:
        """Heuristic check if a receptacle load is in a bathroom.

        ตรวจสอบว่าโหลดเต้ารับอยู่ในห้องน้ำหรือไม่

        Bathroom loads typically have "bath" or "wc" in their
        load_id or room_id. This is a best-effort heuristic.

        Args:
            load: LoadSpec to check.

        Returns:
            True if the load appears to be in a bathroom.
        """
        bathroom_keywords = ("bath", "wc", "shower", "toilet")
        combined = f"{load.load_id} {load.room_id}".lower()
        return any(kw in combined for kw in bathroom_keywords)
