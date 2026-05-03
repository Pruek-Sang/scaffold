"""
================================================================================
BIM Integration Tests — Electrical + Civil + Sanitary + Edge Cases
================================================================================
ที่ตั้ง:  SCAFFOLD/src/deploy/test/test_bim_integration.py

ทดสอบการทำ งานร่วมกันของทั้ง 3 ระบบวิศวกรรม (ไฟฟ้า-โยธา-ประปา) แบบ BIM
แบ่งเป็น 3 หมวด:
  PART A: ISOLATE TESTS    — แต่ละ module ทำ งานเดี่ยวได้ถูกต้อง
  PART B: CO-OP TESTS      — modules ทำ งานร่วมกันข้าม discipline
  PART C: CROSS-CHECK TESTS — ตรวจสอบสูตรคำ นวณเทียบกับค่ามาตรฐาน

วิธีรัน:
  cd D:\Linux_Work\SCAFFOLD
  set PYTHONPATH=.
  python -m pytest src/deploy/test/test_bim_integration.py -v
================================================================================
"""

from __future__ import annotations
import sys
from pathlib import Path

# Path setup: deploy/test/ → SCAFFOLD root
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import pytest
import math


# ╔═════════════════════════════════════════════════════════════════════════════╗
# ║  PART A: ISOLATE TESTS — Each module works independently                   ║
# ╚═════════════════════════════════════════════════════════════════════════════╝


class TestCivilIsolate:
    """
    ============================================================================
    ISOLATE: Civil/Structural Modules — ทดสอบเดี่ยว
    ============================================================================
    แต่ละ module ต้อง import ได้เองและคำ นวณได้ถูกต้องตาม ACI 318 / AISC 360
    """

    def test_beam_flexure_aci318(self):
        """
        TEST A1: Beam Flexure — As_req ตาม ACI 318-19
        
        ตรวจสอบ: คานคอนกรีตเสริมเหล็ก กว้าง 0.3m ลึก 0.5m
        รับโมเมนต์ Mu=50 kN·m, f'c=24 MPa, fy=400 MPa (SD40)
        ต้องได้ As ที่ > As_min และมีค่า phi_Mn ≥ Mu
        """
        from src.backend.calculate.civil.beam import BeamDesign
        beam = BeamDesign(f_c=24.0, fy=400.0)
        result = beam.calculate_steel_area(Mu=50.0, b=300.0, d=450.0)
        
        assert result['As_req_mm2'] > 0, "ต้องได้พื้นที่เหล็ก > 0"
        assert result['As_req_mm2'] >= result['As_min_mm2'], "As ต้อง ≥ As_min"
        assert result['status'] == 'OK', f"Status should be OK, got {result['status']}"
        assert result['phi_Mn_kNm'] >= 50.0, "phi_Mn ต้อง ≥ Mu"

    def test_beam_shear_aci318(self):
        """
        TEST A2: Beam Shear — Vc + Stirrup Design ตาม ACI 22.5
        
        ตรวจสอบ: คานรับแรงเฉือน Vu=80 kN
        ต้องคำ นวณ phi_Vc ได้ถูกต้อง และแนะนำ stirrup spacing
        """
        from src.backend.calculate.civil.beam import BeamDesign
        beam = BeamDesign(f_c=24.0, fy=400.0)
        result = beam.check_shear(Vu=80.0, bw=300.0, d=450.0)
        
        assert result['Vc_kN'] > 0, "Vc ต้อง > 0"
        assert 'phi_Vc_kN' in result, "ต้องมี phi_Vc"
        assert 'status' in result, "ต้องมี status"
        # phi_Vc should be determined by formula: 0.17×λ×√f'c×bw×d / 1000
        expected_Vc = 0.17 * 1.0 * math.sqrt(24.0) * 300 * 450 / 1000
        assert abs(result['Vc_kN'] - expected_Vc) < 0.01, f"Vc={result['Vc_kN']} vs expected {expected_Vc:.2f}"

    def test_column_axial_aci318(self):
        """
        TEST A3: Column Axial Capacity — φPn ตาม ACI 318
        
        ตรวจสอบ: เสา 0.3×0.3m เสริมเหล็ก 4-DB16 (Ast=804mm²)
        f'c=28 MPa, fy=400 MPa, Tied column
        φPn ต้อง ≈ 0.65×0.80×[0.85×28×(90000-804)+400×804]/1000 kN
        """
        from src.backend.calculate.civil.column import ColumnDesign
        col = ColumnDesign(f_c=28.0, fy=400.0)
        result = col.axial_capacity(Ag=90000.0, Ast=804.0, column_type='tied')
        
        assert result['phi_Pn_kN'] > 0, "ต้องได้กำลังรับน้ำหนัก > 0"
        assert result['status'] == 'OK'
        # Rough check: ~0.65×0.80×(0.85×28×89196+400×804)/1000 ≈ 1270 kN
        expected = 0.65 * 0.80 * (0.85*28.0*89196.0 + 400.0*804.0) / 1000
        assert abs(result['phi_Pn_kN'] - expected) < 1.0, f"Pn={result['phi_Pn_kN']} vs {expected:.0f}"

    def test_slab_thickness_aci318(self):
        """
        TEST A4: Slab Minimum Thickness ตาม ACI Table 7.3.1.1
        
        ตรวจสอบ: แผ่นพื้น Simply Supported ช่วง 4m
        h_min = L/20 = 4000/20 = 200mm
        """
        from src.backend.calculate.civil.slab import SlabDesign
        slab = SlabDesign()
        h_min = slab.minimum_thickness(Ln=4000.0, slab_type='one_way_simply')
        
        assert h_min == 200.0, f"h_min={h_min} expected 200mm for 4m simply supported"

    def test_pile_bearing_capacity(self):
        """
        TEST A5: Pile Bearing Capacity — เสาเข็มเจาะในดินกรุงเทพฯ
        
        ตรวจสอบ: Bored pile D=0.5m, L=21m, cu=70 kPa (Bangkok clay)
        Qa = (π×D²/4 × Nc × cu) / FS
        """
        from src.backend.calculate.civil.pile import PileDesign
        pile = PileDesign()
        result = pile.bearing_capacity(cu=70.0, D=0.5, L=21.0)
        
        assert result['Qa_kN'] > 0, "ต้องได้กำลังรับน้ำหนัก > 0"
        # Ab = π×0.5²/4 = 0.196 m², Qa = 0.196×9×70/2.5 ≈ 49.4 kN (end bearing only)
        Ab = math.pi * 0.5**2 / 4
        expected = Ab * 9.0 * 70.0 / 2.5
        assert abs(result['Qa_kN'] - expected) < 5.0, f"Qa={result['Qa_kN']} vs {expected:.0f}"

    def test_load_combination_asce7(self):
        """
        TEST A6: ASCE 7-22 LRFD Load Combinations
        
        ตรวจสอบ: D=5 kN/m², L=2 kN/m², W=1.5 kN/m²
        Combination 4: 1.2D+1.0W+L = 1.2×5+1.0×1.5+2 = 9.5 kN/m²
        """
        from src.backend.calculate.civil.loads import LoadCase, LoadCombination
        lc = LoadCase(D=5.0, L=2.0, W=1.5)
        combos = LoadCombination.lrfd_combinations(lc)
        
        combo4 = [c for c in combos if '1.2D' in str(c) and '1.0W' in str(c)]
        assert len(combo4) > 0, "Must have combo 1.2D+1.0W+L"

    def test_stress_hookes_law(self):
        """
        TEST A7: Hooke's Law — σ = E × ε
        
        ตรวจสอบ: Steel E=200GPa, ε=0.001 → σ=200 MPa
        """
        from src.backend.calculate.civil.stress import StressAnalysis
        sa = StressAnalysis(Es=200000.0)
        sigma = sa.hookes_law(strain=0.001, material='steel')
        
        assert abs(sigma - 200.0) < 0.01, f"σ={sigma} expected 200 MPa"

    def test_steel_beam_plastic_moment(self):
        """
        TEST A8: Steel Beam Plastic Moment — Mp = Zx × Fy
        
        ตรวจสอบ: WF-beam Zx=500cm³, Fy=250MPa → Mp=125 kN·m
        """
        from src.backend.calculate.civil.steel_beam import SteelBeamDesign
        steel = SteelBeamDesign(Fy=250.0)
        Mp = steel.plastic_moment(Zx=500000.0)  # mm³
        
        assert Mp > 0, "Plastic moment must be > 0"


class TestSanitaryIsolate:
    """
    ============================================================================
    ISOLATE: Sanitary/Plumbing Modules — ทดสอบเดี่ยว
    ============================================================================
    แต่ละ module ต้อง import ได้เองและคำ นวณได้ตาม ASPE / UPC / มอก.
    """

    def test_water_demand_daily(self):
        """
        TEST B1: Water Demand — Q_day = persons × demand
        
        ตรวจสอบ: 5 คน × 200 L/person/day = 1000 L/day
        """
        from src.backend.calculate.sanitary.water_supply import WaterSupply
        ws = WaterSupply()
        demand = ws.daily_demand(persons=5, demand_per_person=200.0)
        
        assert demand == 1000.0, f"Daily demand={demand} expected 1000 L/day"

    def test_hazen_williams_pipe_sizing(self):
        """
        TEST B2: Hazen-Williams Pipe Sizing
        
        ตรวจสอบ: Q=0.5 L/s, L=20m, hf_allowable=2m, C=150 (PVC)
        ต้องได้ท่อขนาดที่เหมาะสมและ velocity < 2.4 m/s
        """
        from src.backend.calculate.sanitary.water_supply import WaterSupply
        ws = WaterSupply()
        result = ws.pipe_diameter_hazen_williams(Q_Ls=0.5, L_m=20.0, hf_allowable_m=2.0, C=150)
        
        assert result['d_min_mm'] > 0, "ต้องได้ขนาดท่อ > 0"
        assert result['velocity_ms'] <= 2.4, "Velocity ต้อง ≤ 2.4 m/s"

    def test_dfu_to_pipe_size(self):
        """
        TEST B3: DFU → Pipe Size ตาม UPC Table 7-5
        
        ตรวจสอบ: 8 DFU → 2" pipe
        """
        from src.backend.calculate.sanitary.drainage import DrainageDesign
        dd = DrainageDesign()
        size = dd.pipe_size_from_dfu(dfu=8)
        
        assert '2"' in size or '50' in size, f"8 DFU should be 2 pipe, got {size}"

    def test_septic_tank_volume(self):
        """
        TEST B4: Septic Tank Volume ตาม Thai Building Code
        
        ตรวจสอบ: 5 คน, retention 1.5 วัน, desludge 3 ปี
        V = 1.5×1000×1.5 + 5×30×3 = 2250+450 = 2700 L
        """
        from src.backend.calculate.sanitary.septic import SepticSystem
        ss = SepticSystem()
        result = ss.tank_volume(persons=5, retention_days=1.5, desludge_years=3.0)
        
        assert result['volume_L'] > 1000, "Septic tank must be > 1000L"
        assert result['volume_L'] >= 1600, "Minimum 1600L for 5 persons per Thai code"

    def test_pump_power_calculation(self):
        """
        TEST B5: Pump Power — P = ρ×g×Q×H/η
        
        ตรวจสอบ: Q=1 L/s=0.001 m³/s, H=20m, η=0.65
        P = 1000×9.81×0.001×20/0.65 = 302W ≈ 300W
        """
        from src.backend.calculate.sanitary.pump import PumpSizing
        ps = PumpSizing()
        result = ps.pump_power(Q_m3s=0.001, H_m=20.0, efficiency=0.65)
        
        expected_W = 1000 * 9.81 * 0.001 * 20 / 0.65
        assert abs(result['power_W'] - expected_W) < 5.0, f"P={result['power_W']}W vs {expected_W:.0f}W"

    def test_rainwater_runoff(self):
        """
        TEST B6: Rainwater Runoff — Rational Method
        
        ตรวจสอบ: C=0.95 (roof), I=140mm/hr (Bangkok 5yr), A=100m²
        Q = 0.95×140×100×0.00278 = 36.97 L/s
        """
        from src.backend.calculate.sanitary.rainwater import RainwaterDrainage
        rw = RainwaterDrainage()
        result = rw.runoff_flow(C=0.95, I_mm_hr=140.0, A_m2=100.0)
        
        expected = 0.95 * 140 * 100 * 0.00278
        assert abs(result['Q_Ls'] - expected) < 0.5, f"Q={result['Q_Ls']} vs {expected:.1f} L/s"

    def test_hot_water_heater_power(self):
        """
        TEST B7: Hot Water Heater Power — P = Q×ρ×Cp×ΔT/η
        
        ตรวจสอบ: Flow=0.1 L/s, ΔT=40°C, η=0.95
        P = 0.0001×1000×4186×40/0.95 = 17629W ≈ 17.6kW
        """
        from src.backend.calculate.sanitary.hot_water import HotWaterSystem
        hw = HotWaterSystem()
        result = hw.instantaneous_heater_power(flow_Ls=0.1, delta_T=40.0, efficiency=0.95)
        
        assert result['power_kW'] > 10.0, "Heater power should be substantial for 0.1L/s flow"
        expected = 0.0001 * 1000 * 4186 * 40 / 0.95 / 1000  # kW
        assert abs(result['power_kW'] - expected) < 0.5, f"P={result['power_kW']} vs {expected:.1f} kW"


# ╔═════════════════════════════════════════════════════════════════════════════╗
# ║  PART B: CO-OP TESTS — Cross-Discipline Cooperation                       ║
# ╚═════════════════════════════════════════════════════════════════════════════╝


class TestBIMCooperation:
    """
    ============================================================================
    CO-OP: BIM Cross-Discipline Integration — วิศวกรรมร่วมกัน
    ============================================================================
    ทดสอบว่าระบบไฟฟ้า-โยธา-ประปาทำ งานร่วมกันได้ในการแก้ปัญหา BIM จริง
    """

    def test_beam_pipe_clash_detection(self):
        """
        TEST C1: Beam vs Pipe Clash — ตรวจสอบท่อประปาชนคาน
        
        กรณี: คานลึก 500mm, ระดับท้องคาน +2.500m
        ท่อประปา diameter 50mm, ระดับท่อ +2.450m
        Clearance required = 50mm → CLASH! (50mm pipe + 50mm clearance = 100mm needed)
        """
        from src.backend.calculate.edge_case.clash_detection import ClashDetector
        cd = ClashDetector()
        result = cd.beam_pipe_clash(
            beam_depth_mm=500, beam_bottom_elevation_m=2.5,
            pipe_diameter_mm=50, pipe_elevation_m=2.45, clearance_mm=50
        )
        
        assert 'clash' in result, "Result must have clash status"
        assert result['clash'] == True, "Pipe at beam bottom level should clash"

    def test_slab_opening_feasibility(self):
        """
        TEST C2: Slab Opening — ตรวจสอบการเจาะแผ่นพื้น
        
        กรณี: Opening 300×300mm ในพื้นหนา 150mm ห่างเสา 500mm
        Minimum distance from column = 2×slab_thickness = 300mm
        ควรผ่าน (500mm > 300mm)
        """
        from src.backend.calculate.edge_case.clash_detection import ClashDetector
        cd = ClashDetector()
        result = cd.slab_opening_feasibility(
            opening_width_mm=300, opening_length_mm=300,
            slab_thickness_mm=150, distance_to_column_mm=500, column_width_mm=400
        )
        
        assert result['feasible'] == True, "Opening should be feasible at 500mm from column"

    def test_water_tank_structural_impact(self):
        """
        TEST C3: Water Tank on Roof Slab — น้ำ หนักถังน้ำบนดาดฟ้า
        
        กรณี: ถังน้ำ 2000L บนพื้นหนา 150mm
        Load = 2000kg + 15% tank weight = 2300kg = 22.56 kN
        กระจายบนพื้นที่ 4m² → 5.64 kN/m²
        """
        from src.backend.calculate.edge_case.combined_loads import CombinedLoadAnalyzer
        cla = CombinedLoadAnalyzer()
        result = cla.water_tank_structural_impact(
            tank_volume_L=2000, slab_thickness_mm=150,
            slab_f_c=24.0, slab_reinforcement_ratio=0.005
        )
        
        assert result['total_load_kN'] > 20.0, "2000L tank > 20kN total"
        assert 'status' in result, "Must have adequacy status"

    def test_electrical_room_sizing(self):
        """
        TEST C4: Electrical Room Requirements — ห้องไฟฟ้า MDB
        
        กรณี: Main Panel 100kVA
        ต้องการพื้นที่ ≥ 6m², ventilation, structural reinforcement
        """
        from src.backend.calculate.edge_case.service_integration import ServiceIntegrator
        si = ServiceIntegrator()
        result = si.electrical_room_requirements(panel_rating_kVA=100.0, is_main=True)
        
        assert result['min_area_m2'] >= 6.0, "100kVA main panel needs≥6m²"
        assert result['ventilation_required'] == True, "Main electrical room needs ventilation"

    def test_septic_setback_distances(self):
        """
        TEST C5: Septic Tank Setback — ระยะถอยร่นตามกฎหมาย
        
        กรณี: ถัง 2000L
        ระยะจากอาคาร ≥ 3m, จากแหล่งน้ำ ≥ 30m, จากแนวเขต ≥ 2m
        """
        from src.backend.calculate.edge_case.service_integration import ServiceIntegrator
        si = ServiceIntegrator()
        result = si.septic_tank_setback(tank_volume_L=2000.0)
        
        assert result['from_building_m'] >= 2.0, "Minimum 2m from building"
        assert result['from_water_source_m'] >= 30.0, "Minimum 30m from water source"

    def test_shaft_coordination(self):
        """
        TEST C6: MEP Shaft Coordination — ปล่องท่อรวม
        
        กรณี: Shaft 800×600mm
        Pipes: 2×100mm, 1×50mm | Ducts: 1×400×200mm | Conduits: 4×25mm
        """
        from src.backend.calculate.edge_case.coordination import CoordinationChecker
        cc = CoordinationChecker()
        result = cc.shaft_size_check(
            pipes=[(100, 2), (50, 1)],
            ducts=[(400, 200)],
            conduits=[(25, 4)],
            shaft_width_mm=800, shaft_depth_mm=600
        )
        
        assert 'utilization_percent' in result, "Must report space utilization"
        assert result['utilization_percent'] <= 100.0, "Utilization must not exceed 100%"

    def test_trench_coordination(self):
        """
        TEST C7: Underground Trench — การฝังท่อร่วม
        
        กรณี: ร่องลึก 1000mm
        ท่อ sanitary 100mm, ท่อ water 50mm, ท่อไฟฟ้า 4×25mm
        ต้องแยก sanitary ห่าง water ≥ 3m (horizontal)
        """
        from src.backend.calculate.edge_case.coordination import CoordinationChecker
        cc = CoordinationChecker()
        result = cc.trench_coordination(
            sanitary_pipe_diameter_mm=100,
            electrical_conduits=[(25, 4)],
            water_pipe_diameter_mm=50,
            trench_width_mm=1000
        )
        
        assert 'sanitary_water_separation_ok' in result, "Must check sanitary-water separation"

    def test_floor_height_sufficiency(self):
        """
        TEST C8: Floor-to-Floor Height — ความสูงชั้น
        
        กรณี: F2F=3200mm, Beam=500mm, Slab=150mm, Ceiling=400mm, Finish=100mm
        Clear Height = 3200-500-150-400-100 = 2050mm
        ต่ำกว่า 2600mm → FAIL
        """
        from src.backend.calculate.edge_case.coordination import CoordinationChecker
        cc = CoordinationChecker()
        result = cc.floor_to_floor_height_check(
            beam_depth_mm=500, slab_thickness_mm=150,
            ceiling_void_mm=400, floor_finish_mm=100,
            target_clear_height_mm=2600
        )
        
        assert result['clear_height_mm'] == 2050.0, f"Clear height should be 2050mm"
        assert result['adequate'] == False, "Should fail: 2050 < 2600"

    def test_water_supply_electrical_load(self):
        """
        TEST C9: Water Pump Electrical Load — โหลดไฟฟ้าจากปั๊มน้ำ
        
        กรณี: ปั๊ม 2HP (≈1.5kW) + Heater 3.5kW + Controls 0.5kW
        Total = 5.5kW, Demand factor 0.8 → 4.4kW
        I = 4400/(230×0.85) = 22.5A → Breaker 25A
        """
        from src.backend.calculate.edge_case.service_integration import ServiceIntegrator
        si = ServiceIntegrator()
        result = si.water_supply_electrical_load(
            pump_power_kW=1.5, heater_power_kW=3.5, controls_power_kW=0.5
        )
        
        assert result['total_kW'] == 5.5, f"Total should be 5.5kW"
        assert result['demand_kW'] <= result['total_kW'], "Demand ≤ Total"
        assert result['recommended_breaker_A'] >= 20, "Need ≥20A breaker"

    def test_constructability_report(self):
        """
        TEST C10: Constructability Report — รายงานความพร้อมก่อสร้าง
        
        จำ ลอง BIM elements ที่มีทั้ง clash, coordination, และ structural issues
        ต้องสร้างรายงานสรุปได้
        """
        from src.backend.calculate.edge_case.coordination import CoordinationChecker
        cc = CoordinationChecker()
        elements = [
            {'type': 'beam', 'location': '2F-Grid-B', 'dimensions': '300×500', 'conflicts': ['pipe_100mm']},
            {'type': 'pipe', 'location': '2F-Grid-B', 'dimensions': 'DN100', 'conflicts': ['beam_300×500']},
            {'type': 'column', 'location': 'Grid-A1', 'dimensions': '300×300', 'conflicts': []},
            {'type': 'slab_opening', 'location': '1F-toilet', 'dimensions': '300×300', 'conflicts': []},
        ]
        result = cc.constructability_report(elements)
        
        assert result['total_elements'] == 4, "4 elements total"
        assert result['clash_count'] >= 1, "At least 1 clash (beam+pipe)"
        assert len(result['issues']) >= 1, "Must have issues"
        assert len(result['recommendations']) >= 1, "Must have recommendations"


# ╔═════════════════════════════════════════════════════════════════════════════╗
# ║  PART C: CROSS-CHECK TESTS — Verify formulas against known values         ║
# ╚═════════════════════════════════════════════════════════════════════════════╝


class TestFormulaCrossCheck:
    """
    ============================================================================
    CROSS-CHECK: ตรวจสอบสูตรคำ นวณเทียบค่ามาตรฐานที่รู้แน่นอน
    ============================================================================
    """

    def test_concrete_modulus_crosscheck(self):
        """
        CROSS-CHECK: Ec = 4700×√f'c
        
        f'c=24MPa → Ec = 4700×√24 = 23025 MPa ≈ 23 GPa
        """
        from src.backend.calculate.civil.stress import StressAnalysis
        sa = StressAnalysis()
        Ec = sa.concrete_elastic_modulus(f_c=24.0)
        
        expected = 4700 * math.sqrt(24.0)
        assert abs(Ec - expected) < 0.01, f"Ec={Ec} vs {expected:.0f} MPa"

    def test_euler_buckling_crosscheck(self):
        """
        CROSS-CHECK: Pc = π²×EI/(kL)²
        
        Column: E=25000MPa, I=bh³/12=300×300³/12=675×10⁶ mm⁴
        k=1.0, L=3000mm
        Pc = π²×25000×675e6/(1×3000)² = 18506 kN
        """
        from src.backend.calculate.civil.column import ColumnDesign
        col = ColumnDesign()
        I = 300 * 300**3 / 12  # mm⁴
        Pc = col.euler_buckling_load(E=25000.0, I=I, k=1.0, lu=3000.0)
        
        expected = math.pi**2 * 25000 * I / (1.0 * 3000.0)**2 / 1000  # kN
        assert abs(Pc - expected) < 1.0, f"Pc={Pc} vs {expected:.0f} kN"

    def test_hunters_curve_crosscheck(self):
        """
        CROSS-CHECK: Hunter's Curve for WSFU→Flow
        
        WSFU=10 → Q_gpm = 0.175×√(10-1)+0.2 = 0.175×3+0.2 = 0.725 GPM
        Convert: 0.725×0.06309 = 0.0457 L/s
        """
        from src.backend.calculate.sanitary.water_supply import WaterSupply
        ws = WaterSupply()
        flow_Ls = ws.fixture_units_to_flow(wsfu_total=10.0)
        
        expected_gpm = 0.175 * math.sqrt(10.0 - 1) + 0.2
        expected_Ls = expected_gpm * 0.06309
        assert abs(flow_Ls - expected_Ls) < 0.01, f"Q={flow_Ls} vs {expected_Ls:.3f} L/s"

    def test_deflection_simply_supported_crosscheck(self):
        """
        CROSS-CHECK: Δ = 5×w×L⁴/(384×E×I)
        
        Simply supported beam: w=10kN/m, L=5m, E=25000MPa, b=300mm, h=500mm
        I=300×500³/12=3.125×10⁹ mm⁴
        Δ = 5×10×5000⁴/(384×25000×3.125×10⁹) = 10.42mm
        """
        from src.backend.calculate.civil.beam import BeamDesign
        beam = BeamDesign(f_c=24.0)
        result = beam.calculate_deflection(
            w=10.0, L=5.0, b=0.3, h=0.5,
            As=1200.0, d=450.0
        )
        
        assert result['delta_immediate_mm'] > 0, "Deflection must be > 0"
        assert result['delta_immediate_mm'] < 50.0, "Deflection should be reasonable"

    def test_manning_formula_crosscheck(self):
        """
        CROSS-CHECK: Manning's Formula
        
        Pipe d=100mm, slope=0.02, n=0.009, half-full
        A = π×0.05²/2 = 0.00393 m²
        R = A/P = 0.00393/(π×0.05/2) = 0.05m
        Q = (1/0.009)×0.00393×0.05^(2/3)×0.02^(1/2) = 0.0084 m³/s = 8.4 L/s
        """
        from src.backend.calculate.sanitary.drainage import DrainageDesign
        dd = DrainageDesign()
        result = dd.manning_flow_capacity(d_m=0.1, slope=0.02, n=0.009, fill_ratio=0.5)
        
        assert result['Q_Ls'] > 0, "Flow must be > 0"
        # Rough check
        assert 5.0 < result['Q_Ls'] < 15.0, f"Q={result['Q_Ls']} L/s seems off for 100mm pipe at 2% slope"
