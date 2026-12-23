"""Check delivered 2D sheets against frozen geometry without an interchange file."""

from dataclasses import asdict

from app.services.generators.dim_label_map_emit import _room_bounds_mm, verify_pdf_overall_dimensions


def floor_sources(source):
    floors = {str(f.floor_number): asdict(f) for f in source.dxf_composition.floors}
    assert floors and len(floors) == len(source.dxf_composition.floors)
    maps = {}
    for number, floor in floors.items():
        rooms = [_room_bounds_mm(room) for room in floor["rooms"]]
        assert rooms
        edges = rooms + [
            (wall["start_x_mm"], wall["start_y_mm"], wall["end_x_mm"], wall["end_y_mm"])
            for wall in floor["wall_segments"]
        ]
        entries = []
        for i, axis in enumerate(("width", "length")):
            points = [float(pt) for edge in edges for pt in edge[i::2]]
            entries.append({"dim_id": f"floor-{number}-overall-{axis}", "expected_mm": max(points) - min(points)})
        maps[number] = {"entries": entries}
    return maps, floors


def check_floor_pdf(content, source):
    maps, floors = floor_sources(source)
    errors = verify_pdf_overall_dimensions(
        content, maps, sorted(floors, key=int), floors, expected_design_run_id=str(source.design_run_id)
    )
    assert errors == [], errors


def check_sections(content, source):
    """Register saved A6 vectors against the common in-memory section projection."""
    from app.services.calculators.roof_fitted_joints import assessed_roofs
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.dxf_section_elevation_views import (
        draw_section_views, section_framing_sources, section_grid_sources,
    )
    from app.services.generators.roof_material_presentation import frozen_parapet_solids
    from app.services.generators.section_dimensions import section_dimension_grids
    from app.services.generators.section_foundations import section_foundation_sources
    from app.services.generators.stair_presentation import section_stair_body_sources
    from tests.helpers.report_roof_views import verify_section_pdf_cut_ink

    composition = source.dxf_composition
    view = CompositeAssembler()
    draw_section_views(
        view.msp, composition.floors, composition.roof, composition.footings,
        composition.section_lines, offset_x=0., offset_y=0., audit_tag="SECTION-READBACK",
        stair_shafts=composition.stair_sources, frame_reports=assessed_roofs(composition),
        beam_sources=section_framing_sources(source.spec_json),
        stair_body_sources=section_stair_body_sources(source),
        grid_sources=section_grid_sources(source.spec_json),
        parapet_solids=frozen_parapet_solids(source),
        foundation_sources=section_foundation_sources(source.spec_json),
        dimension_grids=section_dimension_grids(source.spec_json),
    )
    return verify_section_pdf_cut_ink(content, view.msp.doc, composition.section_lines)
