"class CompositeAssembler:
    """Manages the creation and configuration of a single composite DXF drawing."""

    def __init__(self) -> None:
        self.doc = ezdxf.new(dxfversion="AC1024")
        self.doc.header["$INSUNITS"] = 4  # millimeters
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$LIMMIN"] = (0.0, 0.0)
        self.doc.header["$LIMMAX"] = A3_LANDSCAPE_MM
        self.msp = self.doc.modelspace()
        
        self._ensure_appid()
        self._ensure_linetypes()
        self._ensure_layers()
        self._ensure_blocks()

    def _ensure_appid(self) -> None:
        try:
            self.doc.appids.get(APPID_SCAFFOLD)
        except DXFTableEntryError:
            self.doc.appids.new(APPID_SCAFFOLD)

    def _ensure_linetypes(self) -> None:
        try:
            self.doc.linetypes.get("CENTER")
        except DXFTableEntryError:
            self.doc.linetypes.new(
                "CENTER",
                dxfattribs={
                    "description": "Center ____ _ ____",
                    "pattern": [2.0, 1.25, -0.25, 0.25, -0.25],
                },
            )

    def _ensure_layers(self) -> None:
        for spec in CANONICAL_LAYER_SPECS:
            try:
                layer = self.doc.layers.get(spec.name)
                layer.dxf.color = spec.color
                layer.dxf.linetype = spec.linetype
            except DXFTableEntryError:
                layer = self.doc.layers.new(
                    name=spec.name,
                    dxfattribs={"color": spec.color, "linetype": spec.linetype},
                )
            layer.description = spec.description
        try:
            self.doc.layers.remove("Defpoints")
        except Exception:
            pass

    def _ensure_blocks(self) -> None:
        if self.doc.blocks.get("DOOR") is None:
            door_block = self.doc.blocks.new("DOOR")
            door_block.add_line((0, 0), (0, 500), dxfattribs={"lay
<truncated 35333 bytes>