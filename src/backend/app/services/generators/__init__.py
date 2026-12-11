"""Document generators for SCAFFOLD export pipeline."""

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.boq_generator import (
    BOQGenerator,
    generate_arch_boq,
    generate_elec_boq,
    generate_san_boq,
    generate_concrete_boq,
    generate_door_window_boq,
)
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.door_window_schedule_generator import DoorWindowScheduleGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.autolisp_generator import AutoLISPGenerator
from app.services.generators.audit_pack_generator import (
    AuditPackInput,
    AuditPackPDFGenerator,
    SimpleReviewPDFGenerator,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    load_geometry,
    load_geometry_from_fixture,
)
from app.services.generators.section_generator import SectionGenerator
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
from app.services.generators.site_plan_generator import SitePlanGenerator
from app.services.generators.validation_report_generator import ValidationReportGenerator
from app.services.generators.elevation_generator import ElevationGenerator
from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
from app.services.generators.load_combination_generator import LoadCombinationGenerator
from app.services.generators.cover_index_generator import CoverIndexGenerator
from app.services.generators.arch_3d_sheets_generator import Arch3DSheetsGenerator
from app.services.generators.opening_detail_sheet_generator import OpeningDetailSheetGenerator
from app.services.generators.standard_lintel_detail_generator import StandardLintelDetailGenerator

__all__ = [
    "BaseGenerator",
    "GeneratorInput",
    "GeneratorResult",
    "BOQGenerator",
    "generate_arch_boq",
    "generate_elec_boq",
    "generate_san_boq",
    "generate_concrete_boq",
    "generate_door_window_boq",
    "OwnerSummaryGenerator",
    "ScheduleGenerator",
    "DoorWindowScheduleGenerator",
    "StructuralCalcGenerator",
    "PumpCalcGenerator",
    "SLDGenerator",
    "FloorPlanPDFGenerator",
    "DXFGenerator",
    "PipeLayoutGenerator",
    "AutoLISPGenerator",
    "AuditPackInput",
    "AuditPackPDFGenerator",
    "SimpleReviewPDFGenerator",
    "GeometryData",
    "load_geometry",
    "load_geometry_from_fixture",
    "SectionGenerator",
    "RoofPlanGenerator",
    "FoundationPlanGenerator",
    "SitePlanGenerator",
    "ValidationReportGenerator",
    "ElevationGenerator",
    "LightingRCPGenerator",
    "ReceptaclePlanGenerator",
    "LoadCombinationGenerator",
    "CoverIndexGenerator",
    "Arch3DSheetsGenerator",
    "OpeningDetailSheetGenerator",
    "StandardLintelDetailGenerator",
]
