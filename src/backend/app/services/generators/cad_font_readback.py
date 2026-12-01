"""Independent byte/style proof for the delivered canonical CAD font package."""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
import io
import json
from pathlib import PurePosixPath
import re
import zipfile

import ezdxf
from ezdxf.entities import MText
from ezdxf.lldxf.const import DXFError
from ezdxf.fonts.ttfonts import TTFontRenderer
from fontTools.ttLib import TTFont

from app.services.generators.cad_font_profile import (
    FONT_FAMILY, FONT_FILENAME, FONT_SHA256, FONT_VERSION,
    LICENSE_FILENAME, LICENSE_SHA256, MEASUREMENT_VERSIONS, UPSTREAM_COMMIT,
    canonical_cad_font,
    CadFontProfileError,
)


PROFILE_MEMBER = 'fonts/cad-font-profile.json'
_TEXT_TYPES = frozenset({'TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF'})
_INLINE_FACE = re.compile(r'\\[fF]')


def cad_font_profile_required(package_metadata: object, bundle: Mapping[str, bytes]) -> bool:
    """Legacy archives stay explicit; canonical styles cannot downgrade evidence."""
    return ((isinstance(package_metadata, Mapping) and (
        package_metadata.get('schema') == 'scaffold.cad_package_contract/2'
        or 'font_profile' in package_metadata)) or PROFILE_MEMBER in bundle
        or any(name.lower().endswith('.dxf') and FONT_FILENAME.encode() in body
               for name, body in bundle.items()))


class CadFontReadbackError(ValueError):
    """Actual delivered bytes cannot establish the requested font identity."""

    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(f'{code}: {detail}')


def _unique_json(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise CadFontReadbackError('CAD_FONT_PROFILE_INVALID', f'duplicate JSON key {key}')
        result[key] = value
    return result


def _read_profile(body: bytes) -> None:
    try:
        profile = json.loads(body, object_pairs_hook=_unique_json)
    except (ValueError, UnicodeError) as error:
        raise CadFontReadbackError('CAD_FONT_PROFILE_INVALID', str(error)) from error
    # This reader owns its expectations; a producer payload/PASS is not an oracle.
    expected = {
        'schema': 'scaffold.cad_font_profile/1', 'profile_id': 'sarabun-regular-1.000',
        'filename': FONT_FILENAME, 'family': FONT_FAMILY, 'style': 'Regular',
        'postscript_name': 'Sarabun-Regular', 'version': FONT_VERSION,
        'font_sha256': FONT_SHA256, 'license_sha256': LICENSE_SHA256, 'license': 'OFL-1.1',
        'font_member': f'fonts/{FONT_FILENAME}', 'license_member': f'fonts/{LICENSE_FILENAME}',
        'upstream_commit': UPSTREAM_COMMIT, 'required_ezdxf_version': MEASUREMENT_VERSIONS[0][1],
        'required_fonttools_version': MEASUREMENT_VERSIONS[1][1],
    }
    if not isinstance(profile, dict) or profile != expected:
        raise CadFontReadbackError('CAD_FONT_PROFILE_MISMATCH', PROFILE_MEMBER)


def _font_coverage(body: bytes) -> frozenset[int]:
    with TTFont(io.BytesIO(body)) as font:
        expected = {1: FONT_FAMILY, 2: 'Regular', 5: FONT_VERSION, 6: 'Sarabun-Regular'}
        for identity, value in expected.items():
            actual = {row.toUnicode() for row in font['name'].names if row.nameID == identity}
            if actual != {value}:
                raise CadFontReadbackError('CAD_FONT_FACE_MISMATCH', f'nameID={identity}')
        cmap = font.getBestCmap()
        if cmap is None:
            raise CadFontReadbackError('CAD_FONT_CMAP_MISSING', FONT_FILENAME)
        return frozenset(cmap)


def verify_cad_font_members(bundle: Mapping[str, bytes]) -> dict[str, object]:
    """Validate delivered resources and saved editable styles, never producer boxes."""
    profile = bundle.get(PROFILE_MEMBER)
    if profile is None:
        raise CadFontReadbackError('CAD_FONT_PROFILE_MISSING', PROFILE_MEMBER)
    _read_profile(profile)
    for member, expected, role in ((f'fonts/{FONT_FILENAME}', FONT_SHA256, 'ASSET'),
                                    (f'fonts/{LICENSE_FILENAME}', LICENSE_SHA256, 'LICENSE')):
        body = bundle.get(member)
        if body is None:
            raise CadFontReadbackError(f'CAD_FONT_{role}_MISSING', member)
        if sha256(body).hexdigest() != expected:
            raise CadFontReadbackError(f'CAD_FONT_{role}_HASH_MISMATCH', member)
    extras = sorted(name for name in bundle if PurePosixPath(name).suffix.lower() in {'.ttf', '.otf', '.shx'}
                    and name != f'fonts/{FONT_FILENAME}')
    if extras:
        raise CadFontReadbackError('CAD_FONT_UNDECLARED_ASSET', ', '.join(extras))
    coverage = _font_coverage(bundle[f'fonts/{FONT_FILENAME}'])
    # Independent geometry readers run in fresh processes, not the producer's
    # font cache. Bind the exact same verified resource before any bbox call.
    try:
        font = canonical_cad_font(1.)
    except CadFontProfileError as error:
        raise CadFontReadbackError(error.code, str(error)) from error
    renderer = font.glyph_cache
    if not isinstance(renderer, TTFontRenderer):
        raise CadFontReadbackError('CAD_FONT_RUNTIME_BINDING_UNVERIFIABLE', FONT_FILENAME)
    stream = renderer.font.reader.file
    if not isinstance(stream, io.BytesIO) or stream.closed or sha256(stream.getvalue()).hexdigest() != FONT_SHA256:
        raise CadFontReadbackError('CAD_FONT_RUNTIME_BINDING_MISMATCH', FONT_FILENAME)
    names = sorted(name for name in bundle if name.lower().endswith('.dxf'))
    if not names:
        raise CadFontReadbackError('CAD_FONT_DRAWING_MISSING', 'no DXF members')
    records: list[dict[str, object]] = []
    for name in names:
        try:
            document = ezdxf.read(io.StringIO(bundle[name].decode('utf-8')))
        except (DXFError, UnicodeError, ValueError, OSError) as error:
            raise CadFontReadbackError('CAD_FONT_DRAWING_INVALID', f'{name}: {error}') from error
        texts = [entity for entity in document.entitydb.values() if entity.is_alive
                 and entity.dxftype() in _TEXT_TYPES]
        used: set[str] = set()
        for entity in texts:
            style_name = entity.dxf.get('style', 'Standard')
            try:
                style = document.styles.get(style_name)
            except DXFError as error:
                raise CadFontReadbackError('CAD_FONT_STYLE_MISMATCH', f'{name}/{style_name}: absent') from error
            if (style.dxf.font != FONT_FILENAME or style.get_extended_font_data() != (FONT_FAMILY, False, False)
                    or style.dxf.width != 1. or style.dxf.oblique != 0. or style.dxf.generation_flags != 0
                    or style.dxf.get('bigfont', '')):
                raise CadFontReadbackError('CAD_FONT_STYLE_MISMATCH', f'{name}/{style_name}/{entity.dxf.handle}')
            text = str(entity.text if isinstance(entity, MText) else entity.dxf.text)
            if isinstance(entity, MText) and _INLINE_FACE.search(text):
                raise CadFontReadbackError('CAD_FONT_INLINE_OVERRIDE', f'{name}/{entity.dxf.handle}')
            visible = entity.plain_text() if isinstance(entity, MText) else entity.dxf.text
            missing = sorted({ord(character) for character in visible
                              if character not in '\n\r\t' and ord(character) not in coverage})
            if missing:
                raise CadFontReadbackError('CAD_FONT_GLYPH_MISSING',
                                          f'{name}/{entity.dxf.handle}: ' + ','.join(f'U+{v:04X}' for v in missing))
            used.add(style_name)
        if not texts:
            raise CadFontReadbackError('CAD_FONT_DRAWING_INVALID', f'{name}: no editable text')
        records.append({'file_name': name, 'text_count': len(texts), 'styles': sorted(used)})
    return {'schema': 'scaffold.cad_font_readback/1', 'profile_id': 'sarabun-regular-1.000',
            'font_sha256': FONT_SHA256, 'license_sha256': LICENSE_SHA256, 'files': records}


def verify_cad_font_package(package_bytes: bytes) -> dict[str, object]:
    """Inspect original ZIP names before any mapping can hide duplicate entries."""
    try:
        with zipfile.ZipFile(io.BytesIO(package_bytes)) as archive:
            seen: set[str] = set()
            for info in archive.infolist():
                # ZipInfo.filename normalizes backslashes on Windows; inspect raw identity.
                name = info.orig_filename
                parts = name.rstrip('/').split('/')
                if (not name or name.startswith('/') or '\\' in name or ':' in name
                        or any(part in {'', '.', '..'} for part in parts)):
                    raise CadFontReadbackError('CAD_FONT_PACKAGE_UNSAFE_MEMBER', name)
                folded = name.casefold()
                if folded in seen:
                    raise CadFontReadbackError('CAD_FONT_PACKAGE_DUPLICATE_MEMBER', name)
                seen.add(folded)
            bundle = {info.filename: archive.read(info) for info in archive.infolist() if not info.is_dir()}
    except zipfile.BadZipFile as error:
        raise CadFontReadbackError('CAD_FONT_PACKAGE_INVALID', str(error)) from error
    return verify_cad_font_members(bundle)
