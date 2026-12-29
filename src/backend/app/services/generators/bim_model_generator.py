"""Package the frozen design Run as the same IFC4 model used by the 3D bridge."""

from app.services.bim_lapin.ifc4_writer import render_ifc4_step
from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult


class BIMModelGenerator(BaseGenerator):
    def document_code(self) -> str:
        return "BIM-MODEL"

    def document_name(self) -> str:
        return "3D BIM Model (IFC4)"

    def file_format(self) -> str:
        return "ifc"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        civil = input_data.calc_results.get("civil")
        electrical = input_data.calc_results.get("electrical")
        sanitary = input_data.calc_results.get("sanitary")
        ledger = input_data.house_ledger.get("sanitary") or {}
        from app.services.electrical_route_review import conduit_axes

        scene = compile_bim_3d_scene(
            electrical_routes=conduit_axes(electrical),
            sanitary_calc=sanitary if isinstance(sanitary, dict) else None,
            sanitary_routes=ledger.get("pipe_routes"),
            service_panel=electrical.get("service_panel_placement") if isinstance(electrical, dict) else None,
            design_run_id=str(input_data.design_run_id),
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            spec_id=str(input_data.spec_id or ""),
            input_snapshot=input_data.spec_json,
            civil_calc=civil if isinstance(civil, dict) else None,
            electrical_devices=electrical.get("coordination_devices") if isinstance(electrical, dict) else None,
            cooling=(input_data.calc_results.get("hvac") or {}).get("split_layout"),
            communication=electrical.get("communication_layout") if isinstance(electrical, dict) else None,
            surge=electrical.get("surge_protection") if isinstance(electrical, dict) else None,
        )
        content = render_ifc4_step(scene, source_time=input_data.design_source_time).encode("utf-8")
        return GeneratorResult(
            document_code=self.document_code(), document_name=self.document_name(),
            file_format=self.file_format(), content=content, file_size_bytes=len(content),
            metadata={"source_status": "preliminary", "ifc_schema": "IFC4",
                      **({"sanitary_missing_z": scene["sanitary"]["missing_z"],
                          "sanitary_schematic_ids": scene["sanitary"]["schematic_ids"],
                          "pipe_axis_review": scene["pipe_axis_review"],
                          "sanitary_clash_ready": False} if scene.get("sanitary") else {})},
        )
