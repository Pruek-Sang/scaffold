"""Independent fixed-source RCP font, glyph and curved-dash native PDF proof."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import io
import json
import math
from typing import Any, cast

import ezdxf
from ezdxf.entities import DXFGraphic, LWPolyline, MText
from ezdxf.math import Bezier4P
import networkx as nx
import pymupdf

from app.services.generators.cad_native_line_pattern import (
    _aligned_source_intervals,
    match_native_dash_projection,
    resolve_simple_paper_dash_pattern,
)


TOLERANCE_MM = 0.05
POINTS_PER_MM = 72.0 / 25.4
_EXPECTED_DASH_NODE = 0
_NATIVE_STROKE_NODE = 1
Stroke = tuple[int, str, list[tuple[float, float]]]


@dataclass(frozen=True)
class _CircularPaperArc:
    """Analytic source circle; dash phase must not use cubic approximation length."""

    center: tuple[float, float]
    radius: float
    start: float
    sweep: float

    def __post_init__(self) -> None:
        if (not all(math.isfinite(value) for value in (*self.center, self.radius, self.start, self.sweep))
                or self.radius <= 0 or not 0 < self.sweep <= math.tau):
            raise ValueError('NATIVE_RCP_INVALID_SOURCE_CIRCULAR_ARC')

    @property
    def length(self) -> float:
        return self.radius * self.sweep

    def _endpoint(self, delta: float) -> tuple[float, float]:
        angle = self.start + delta
        return (self.center[0] + self.radius * math.cos(angle),
                self.center[1] + self.radius * math.sin(angle))

    def _angle(self, point: tuple[float, float]) -> float:
        return (math.atan2(point[1] - self.center[1], point[0] - self.center[0]) - self.start) % math.tau

    def distance(self, point: tuple[float, float]) -> float:
        if self._angle(point) <= self.sweep:
            return abs(math.dist(point, self.center) - self.radius)
        return min(math.dist(point, self._endpoint(0.)), math.dist(point, self._endpoint(self.sweep)))

    def project(self, point: tuple[float, float]) -> float:
        delta = self._angle(point)
        if delta <= self.sweep:
            return delta * self.radius
        return (0. if math.dist(point, self._endpoint(0.)) <= math.dist(point, self._endpoint(self.sweep))
                else self.length)


ArcLeg = tuple[DXFGraphic, int, _CircularPaperArc, tuple[float, float]]


def _data(entity: DXFGraphic) -> dict[str, str]:
    return {str(tag.value).split('=', 1)[0]: str(tag.value).split('=', 1)[1]
            for tag in entity.get_xdata('SCAFFOLD') if tag.code == 1000 and '=' in str(tag.value)}


def _marked(entity: DXFGraphic, *markers: str) -> bool:
    return entity.has_xdata('SCAFFOLD') and any(
        tag.value in markers for tag in entity.get_xdata('SCAFFOLD'))


def assign_native_arc_strokes(
    legs: list[ArcLeg], strokes: list[Stroke],
) -> tuple[dict[int, list[tuple[tuple[float, float], tuple[float, float]]]], list[str]]:
    """Match every source dash to one entire native subpath; never fit ink."""
    # Integer structural keys keep matching ties independent of salted string hashes.
    fragments: dict[tuple[int, int, int], tuple[float, float]] = {}
    graph = nx.Graph()
    for leg, (_control, _index, expected, pattern) in enumerate(legs):
        intervals = _aligned_source_intervals(
            expected.length, 0., expected.length, pattern, TOLERANCE_MM, len(strokes))
        if intervals is None:
            return {key: [] for key in range(len(legs))}, ['NATIVE_ARC_SOURCE_PATTERN_INVENTORY']
        for index, interval in enumerate(intervals):
            fragments[_EXPECTED_DASH_NODE, leg, index] = interval
    graph.add_nodes_from(fragments, bipartite=0)
    observed_nodes = [(_NATIVE_STROKE_NODE, index) for index in range(len(strokes))]
    graph.add_nodes_from(observed_nodes, bipartite=1)
    projections: dict[tuple[int, int], tuple[float, float]] = {}
    for stroke_id, (_draw_index, layer, stroke) in enumerate(strokes):
        for leg, (control, _leg_index, expected, _pattern) in enumerate(legs):
            if control.dxf.layer != layer or any(expected.distance(point) > TOLERANCE_MM for point in stroke):
                continue
            a, b = sorted((expected.project(stroke[0]), expected.project(stroke[-1])))
            projections[stroke_id, leg] = a, b
            for key, (lo, hi) in fragments.items():
                if key[1] == leg and max(abs(a-lo), abs(b-hi), abs((b-a)-(hi-lo))) <= TOLERANCE_MM:
                    graph.add_edge(key, (_NATIVE_STROKE_NODE, stroke_id))
    matching = nx.algorithms.bipartite.maximum_matching(graph, top_nodes=set(fragments))
    errors = []
    if any(node not in matching for node in fragments):
        errors.append('NATIVE_ARC_SOURCE_DASH_UNMATCHED')
    if any(node not in matching for node in observed_nodes):
        errors.append('NATIVE_ARC_OBSERVED_STROKE_UNMATCHED')
    assigned: dict[int, list[tuple[tuple[float, float], tuple[float, float]]]] = {
        leg: [] for leg in range(len(legs))}
    for key in fragments:
        if key in matching:
            a, b = projections[matching[key][1], key[1]]
            assigned[key[1]].append(((a, 0.), (b, 0.)))
    return assigned, errors


def _text(entity: DXFGraphic) -> str:
    return cast(str, entity.plain_text()) if isinstance(entity, MText) else str(entity.dxf.text)


def _font_and_glyphs(
    document: Any, layout: Any, page: Any, sheet: dict[str, Any], denominator: float,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    identity = sheet['sheet_id']
    spans = [span for block in page.get_text('dict')['blocks'] if 'lines' in block
             for line in block['lines'] for span in line['spans']]
    errors: list[dict[str, Any]] = []
    canonical = any(style.dxf.font == 'Sarabun-Regular.ttf' for style in document.styles)
    style_name = 'SCAFFOLD-RCP-REGULAR' if canonical else 'SCAFFOLD-RCP-ARIAL'
    expected_file = 'Sarabun-Regular.ttf' if canonical else 'Arial.ttf'
    expected_family = 'Sarabun' if canonical else 'Arial'
    expected_faces = {'Sarabun-Regular'} if canonical else {'Arial', 'ArialMT'}
    style = document.styles.get(style_name) if style_name in document.styles else None
    if (style is None or style.dxf.font.lower() != expected_file.lower()
            or style.get_extended_font_data() != (expected_family, False, False)
            or style.dxf.width != 1. or style.dxf.oblique != 0.):
        errors.append({'sheet_id': identity, 'code': 'NATIVE_RCP_SOURCE_REGULAR_FACE_UNSPECIFIED'})
    fonts = sorted({span['font'].split('+')[-1] for span in spans})
    if not fonts or any(name not in expected_faces for name in fonts):
        errors.append({'sheet_id': identity, 'code': 'NATIVE_RCP_FACE_DISAGREES_WITH_LAYOUT', 'fonts': fonts})
    model_labels = [entity for entity in document.modelspace() if entity.dxftype() == 'MTEXT'
                    and _marked(entity, 'RCP_LIGHT', 'RCP_SWITCH')
                    and _data(entity).get('cad_sheet_id') == identity]
    label_rows = [(label.dxf.handle, label.plain_text().splitlines(), float(label.dxf.char_height)/denominator)
                  for label in model_labels]
    paper_devices: dict[str, dict[str, DXFGraphic]] = {}
    for label in layout.query('TEXT MTEXT'):
        if not _marked(label, 'RCP_DEVICE_CALLOUT'):
            continue
        meta = _data(label)
        field, device_id = meta.get('device_label_field'), meta.get('device_id')
        if not device_id or field not in {'name', 'reference'}:
            raise ValueError(f'NATIVE_RCP_INVALID_PAPER_FIELD: {identity}/{label.dxf.handle}')
        fields = paper_devices.setdefault(device_id, {})
        if field in fields:
            raise ValueError(f'NATIVE_RCP_DUPLICATE_PAPER_FIELD: {identity}/{device_id}/{field}')
        fields[field] = label
    for device_id, fields in paper_devices.items():
        if 'reference' not in fields:
            raise ValueError(f'NATIVE_RCP_MISSING_PAPER_REFERENCE: {identity}/{device_id}')
        reference_label = fields['reference']
        primary = fields.get('name', reference_label)
        lines = ([_text(primary), _text(reference_label)] if 'name' in fields else [_text(reference_label)])
        height = primary.dxf.char_height if primary.dxftype() == 'MTEXT' else primary.dxf.height
        label_rows.append((primary.dxf.handle, lines, float(height)))
    if not label_rows:
        errors.append({'sheet_id': identity, 'code': 'NATIVE_RCP_ANNOTATION_INVENTORY_EMPTY'})
    glyphs: list[tuple[str, list[pymupdf.Rect]]] = []
    used_names: set[int] = set()
    reference_only = 0
    for handle, lines, height_paper in label_rows:
        compact = sheet.get('rcp_annotation_mode') == 'linked_overview' and len(lines) == 1
        if not (compact or len(lines) == 2):
            errors.append({'sheet_id': identity, 'handle': handle, 'code': 'NATIVE_RCP_UNSUPPORTED_MODEL_PARAGRAPHS'})
            continue
        references = [span for span in spans if span['text'] == lines[-1]]
        if len(references) != 1:
            errors.append({'sheet_id': identity, 'handle': handle, 'code': 'NATIVE_RCP_REFERENCE_INVENTORY'})
            continue
        reference = pymupdf.Rect(references[0]['bbox'])
        if compact:
            glyphs.append((handle, [reference]))
            reference_only += 1
            continue
        max_gap = height_paper * 2.5 * POINTS_PER_MM
        candidates = [(index, span) for index, span in enumerate(spans) if span['text'] == lines[0]
                      and 0 < reference.y0-span['bbox'][1] <= max_gap
                      and min(abs(reference.x0-span['bbox'][0]), abs(reference.x1-span['bbox'][2])) <= .2*POINTS_PER_MM]
        if len(candidates) != 1 or candidates[0][0] in used_names:
            errors.append({'sheet_id': identity, 'handle': handle, 'reference': lines[-1],
                           'code': 'NATIVE_RCP_NAME_WRAPPED_MISSING_OR_AMBIGUOUS'})
            continue
        used_names.add(candidates[0][0])
        glyphs.append((handle, [pymupdf.Rect(candidates[0][1]['bbox']), reference]))
    overlaps = []
    for i, (handle, boxes) in enumerate(glyphs):
        for other_handle, other_boxes in glyphs[i+1:]:
            if any((left & right).get_area() > (TOLERANCE_MM*POINTS_PER_MM)**2
                   for left in boxes for right in other_boxes):
                overlaps.append([handle, other_handle])
    if overlaps:
        errors.append({'sheet_id': identity, 'code': 'NATIVE_RCP_GLYPH_OVERLAP', 'handles': overlaps})
    return ({'sheet_id': identity, 'native_fonts': fonts, 'internal_model_labels': len(model_labels),
             'paper_device_annotations': len(paper_devices), 'measured_name_reference_pairs': len(glyphs)-reference_only,
             'measured_compact_references': reference_only, 'glyph_overlap_pairs': overlaps}, errors)


def build_native_rcp_report(
    dxf_bytes: bytes, pdf_bytes: bytes, sheets: list[dict[str, Any]],
) -> dict[str, Any]:
    """Read the complete source/PDF page inventory; inspect every contracted RCP."""
    document = ezdxf.read(io.StringIO(dxf_bytes.decode('utf-8-sig')))
    identities = [sheet['sheet_id'] for sheet in sheets]
    if (not identities or len(identities) != len(set(identities))
            or document.layouts.names_in_taborder()[1:] != identities):
        raise ValueError('NATIVE_RCP_SOURCE_SHEET_INVENTORY')
    records: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    sensitivity: list[dict[str, Any]] = []
    font_records: list[dict[str, Any]] = []
    ppm = POINTS_PER_MM
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
        if len(pdf) != len(sheets):
            raise ValueError('NATIVE_RCP_PDF_SHEET_INVENTORY')
        for index, sheet in enumerate(sheets):
            if sheet['model_kind'] != 'lighting_rcp':
                continue
            identity = sheet['sheet_id']
            page, layout = pdf[index], document.layout(identity)
            views = [row for row in layout.query('VIEWPORT') if row.dxf.id > 1 and row.dxf.status > 0]
            if len(views) != 1:
                raise ValueError(f'NATIVE_RCP_VIEWPORT_INVENTORY: {identity}')
            view = views[0]
            denominator = float(view.dxf.view_height)/float(view.dxf.height)
            if (sheet['viewport_scale'] != f'1:{denominator:g}'
                    or tuple(view.dxf.view_direction_vector) != (0, 0, 1)
                    or int(view.dxf.flags) & (1 | 65536)):
                raise ValueError(f'NATIVE_RCP_VIEWPORT_SCALE_OR_DIRECTION: {identity}')
            font_record, font_errors = _font_and_glyphs(document, layout, page, sheet, denominator)
            font_records.append(font_record)
            errors.extend(font_errors)
            draws = page.get_drawings()
            bars = [draw['rect'] for draw in draws if draw.get('layer') == 'X-SCBAR'
                    and draw['type'] in {'s', 'fs'} and len(draw['items']) == 1
                    and draw['items'][0][0] in {'re', 'qu'} and draw['rect'].width > ppm and draw['rect'].height > ppm]
            source_bars = list(layout.query('LWPOLYLINE[layer=="X-SCBAR"]'))
            if len(bars) != 5 or len(source_bars) != 5:
                raise ValueError(f'NATIVE_RCP_PAPER_FRAME_INVENTORY: {identity}')
            origin = min(bars, key=lambda value: value.x0)
            first = min(source_bars, key=lambda row: min(x for x, _ in row.get_points('xy')))
            vertices = list(first.get_points('xy'))
            dx = origin.x0/ppm-min(x for x, _ in vertices)
            dy = page.rect.height/ppm-origin.y1/ppm-min(y for _, y in vertices)
            theta = math.radians(float(view.dxf.view_twist_angle))
            target, center, view_center = view.dxf.view_target_point, view.dxf.center, view.dxf.view_center_point

            def paper(point: Any) -> tuple[float, float]:
                x, y = point[0]-target.x, point[1]-target.y
                return (center.x+(x*math.cos(theta)-y*math.sin(theta)-view_center.x)/denominator,
                        center.y+(x*math.sin(theta)+y*math.cos(theta)-view_center.y)/denominator)

            def native_point(point: Any) -> tuple[float, float]:
                return point[0]/ppm-dx, page.rect.height/ppm-point[1]/ppm-dy

            controls = [entity for entity in document.modelspace() if _marked(entity, 'RCP_CONTROL')
                        and _data(entity).get('cad_sheet_id') == identity]
            if not controls:
                raise ValueError(f'NATIVE_RCP_SOURCE_CONTROLS_EMPTY: {identity}')
            legs: list[ArcLeg] = []
            for control in controls:
                if not isinstance(control, LWPolyline) or not control.has_arc or control.closed:
                    raise ValueError(f'NATIVE_RCP_SOURCE_CONTROL_NOT_OPEN_CURVE: {identity}/{control.dxf.handle}')
                pattern = resolve_simple_paper_dash_pattern(document, control, denominator)
                if pattern is None:
                    raise ValueError(f'NATIVE_RCP_SOURCE_CONTROL_NOT_DASHED: {identity}/{control.dxf.handle}')
                for leg_index, arc in enumerate(control.virtual_entities()):
                    if arc.dxftype() != 'ARC':
                        raise ValueError(f'NATIVE_RCP_SOURCE_CONTROL_STRAIGHT_LEG: {identity}/{control.dxf.handle}')
                    expected = _CircularPaperArc(
                        paper(arc.dxf.center), float(arc.dxf.radius) / denominator,
                        math.radians(float(arc.dxf.start_angle)) + theta,
                        math.radians((float(arc.dxf.end_angle) - float(arc.dxf.start_angle)) % 360),
                    )
                    legs.append((control, leg_index, expected, pattern))
            strokes: list[Stroke] = []
            layers = {control.dxf.layer for control in controls}
            for draw_index, draw in enumerate(draws):
                if (draw.get('layer') not in layers or 's' not in draw['type']
                        or draw.get('stroke_opacity', 1) < .9 or draw.get('color') in {None, (1., 1., 1.)}):
                    continue
                chain: list[tuple[float, float]] = []
                for item in draw['items']:
                    if item[0] == 'c':
                        points = [native_point(point) for point in Bezier4P(item[1:]).flattening(.005)]
                    elif item[0] == 'l':
                        points = [native_point(item[1]), native_point(item[2])]
                    else:
                        if chain:
                            strokes.append((draw_index, draw['layer'], chain))
                            chain = []
                        continue
                    # Only join exact consecutive commands from one native subpath.
                    if chain and math.dist(chain[-1], points[0]) < 1e-9:
                        chain.extend(points[1:])
                    else:
                        if chain:
                            strokes.append((draw_index, draw['layer'], chain))
                        chain = points
                if chain:
                    strokes.append((draw_index, draw['layer'], chain))
            assigned, ownership_errors = assign_native_arc_strokes(legs, strokes)
            errors.extend({'sheet_id': identity, 'code': code} for code in ownership_errors)
            for leg, (control, leg_index, expected, pattern) in enumerate(legs):
                match = match_native_dash_projection(
                    (0., 0.), (expected.length, 0.), assigned[leg], pattern, TOLERANCE_MM)
                row = {'sheet_id': identity, 'handle': control.dxf.handle, 'leg': leg_index,
                       'source_pair': [_data(control)['switch_id'], _data(control)['controlled_device_id']],
                       'source_arc_length_paper_mm': expected.length, 'pattern_paper_mm': pattern,
                       'match': asdict(match)}
                records.append(row)
                if not match.passed:
                    errors.append({'sheet_id': identity, 'handle': control.dxf.handle,
                                   'leg': leg_index, 'codes': match.error_codes})
            if not ownership_errors and strokes and not sensitivity:
                first_stroke = strokes[0]
                displaced = (first_stroke[0], first_stroke[1], [(x+1., y+1.) for x, y in first_stroke[2]])
                for name, changed in (('missing_dash', strokes[1:]), ('duplicate_dash', [*strokes, first_stroke]),
                                      ('displaced_dash', [displaced, *strokes[1:]])):
                    _assigned, rejected = assign_native_arc_strokes(legs, changed)
                    sensitivity.append({'corruption': name, 'rejected': rejected})
                    if not rejected:
                        errors.append({'sheet_id': identity, 'code': 'NATIVE_ARC_READER_SENSITIVITY', 'corruption': name})
    # Receipts must compare exactly after transport through JSON (including tuples).
    return cast(dict[str, Any], json.loads(json.dumps({
        'schema': 'scaffold.native_rcp_proof/1', 'tolerance_paper_mm': TOLERANCE_MM,
        'sheet_count': len(sheets), 'applicable_sheet_count': len(font_records),
        'records': records, 'sensitivity_controls': sensitivity, 'font_records': font_records,
        'errors': errors, 'verdict': 'FAIL' if errors else 'PASS',
    }, allow_nan=False)))
