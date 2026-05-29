"                    for room in floor.rooms:
                        object_counter += 1
                        self._draw_room(asm.msp, room, object_counter, 0.0, 0.0, audit_tag, getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None)"