"""Pinned, licensed CAD font identity; no host fallback counts as this profile."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import version
import io
import math
from pathlib import Path
from threading import RLock

from ezdxf.document import Drawing
from ezdxf.fonts import fonts
from ezdxf.fonts.ttfonts import TTFontRenderer
from fontTools.ttLib import TTFont


FONT_FILENAME = 'Sarabun-Regular.ttf'
FONT_FAMILY = 'Sarabun'
FONT_SHA256 = '226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1'
LICENSE_FILENAME = 'OFL-Sarabun.txt'
LICENSE_SHA256 = 'b26cae1321380296ba8311b632a397d5eac11b47197f9d0aa0b9310f1531ad60'
FONT_VERSION = 'Version 1.000; ttfautohint (v1.6)'
MEASUREMENT_VERSIONS = (('ezdxf', '1.4.5'), ('fonttools', '4.67.0'))
UPSTREAM_COMMIT = '7d82a06388d70ec34312df7e7cede76ba8bbf7b5'
ASSET_DIRECTORY = Path(__file__).resolve().parents[2] / 'assets/fonts'
_FONT_LOCK = RLock()
_registered = False


class CadFontProfileError(ValueError):
    """A required font resource or actual glyph binding failed closed."""

    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(f'{code}: {detail}')


def _verified_bytes(path: Path, digest: str, kind: str) -> bytes:
    try:
        body = path.read_bytes()
    except OSError as error:
        raise CadFontProfileError(f'CAD_FONT_{kind}_MISSING', path.name) from error
    if sha256(body).hexdigest() != digest:
        raise CadFontProfileError(f'CAD_FONT_{kind}_HASH_MISMATCH', path.name)
    return body


@lru_cache(maxsize=2)
def _verified_coverage(body: bytes) -> frozenset[int]:
    # Cache only immutable verified bytes, never a path whose content can change.
    with TTFont(io.BytesIO(body)) as font:
        names = font['name']
        required = {1: FONT_FAMILY, 2: 'Regular', 6: 'Sarabun-Regular', 5: FONT_VERSION}
        for identity, expected in required.items():
            actual = {row.toUnicode() for row in names.names if row.nameID == identity}
            if actual != {expected}:
                raise CadFontProfileError('CAD_FONT_FACE_MISMATCH', f'nameID={identity}: {sorted(actual)}')
        licenses = {row.toUnicode() for row in names.names if row.nameID == 13}
        if not licenses or any('SIL Open Font License, Version 1.1' not in text for text in licenses):
            raise CadFontProfileError('CAD_FONT_LICENSE_METADATA_MISMATCH', FONT_FILENAME)
        cmap = font.getBestCmap()
        if cmap is None:
            raise CadFontProfileError('CAD_FONT_CMAP_MISSING', FONT_FILENAME)
        return frozenset(cmap)


@dataclass(frozen=True)
class CadFontProfile:
    resource_path: Path
    license_path: Path

    def to_payload(self) -> dict[str, str]:
        return {
            'schema': 'scaffold.cad_font_profile/1', 'profile_id': 'sarabun-regular-1.000',
            'filename': FONT_FILENAME, 'family': FONT_FAMILY, 'style': 'Regular',
            'postscript_name': 'Sarabun-Regular', 'version': FONT_VERSION,
            'font_sha256': FONT_SHA256, 'license_sha256': LICENSE_SHA256, 'license': 'OFL-1.1',
            'font_member': f'fonts/{FONT_FILENAME}', 'license_member': f'fonts/{LICENSE_FILENAME}',
            'upstream_commit': UPSTREAM_COMMIT,
            'required_ezdxf_version': MEASUREMENT_VERSIONS[0][1],
            'required_fonttools_version': MEASUREMENT_VERSIONS[1][1],
        }

    def asset_bytes(self) -> bytes:
        return _verified_bytes(self.resource_path, FONT_SHA256, 'ASSET')

    def package_assets(self) -> dict[str, bytes]:
        return {f'fonts/{FONT_FILENAME}': self.asset_bytes(),
                f'fonts/{LICENSE_FILENAME}': _verified_bytes(self.license_path, LICENSE_SHA256, 'LICENSE')}

    def assert_supported(self, text: str) -> None:
        codepoints = _verified_coverage(self.asset_bytes())
        missing = sorted({ord(character) for character in text
                          if character not in '\n\r\t' and ord(character) not in codepoints})
        if missing:
            raise CadFontProfileError('CAD_FONT_GLYPH_MISSING', ','.join(f'U+{value:04X}' for value in missing))


def load_cad_font_profile(asset_directory: Path | None = None) -> CadFontProfile:
    root = (ASSET_DIRECTORY if asset_directory is None else asset_directory).resolve()
    resource, license_path = root / FONT_FILENAME, root / LICENSE_FILENAME
    body = _verified_bytes(resource, FONT_SHA256, 'ASSET')
    _verified_bytes(license_path, LICENSE_SHA256, 'LICENSE')
    _verified_coverage(body)
    return CadFontProfile(resource, license_path)


def _assert_runtime_binding(font: fonts.TrueTypeFont) -> None:
    renderer = font.glyph_cache
    if not isinstance(renderer, TTFontRenderer):
        raise CadFontProfileError('CAD_FONT_RUNTIME_BINDING_UNVERIFIABLE', type(renderer).__name__)
    stream = renderer.font.reader.file
    if not isinstance(stream, io.BytesIO) or stream.closed:
        raise CadFontProfileError('CAD_FONT_RUNTIME_BINDING_UNVERIFIABLE', type(stream).__name__)
    actual = sha256(stream.getvalue()).hexdigest()
    if actual != FONT_SHA256:
        raise CadFontProfileError('CAD_FONT_RUNTIME_BINDING_MISMATCH', f'{FONT_FILENAME}: {actual}')


@lru_cache(maxsize=2)
def _measurement_dependency_version(dependency: str) -> str:
    # The deployed measurement libraries stay loaded for the process lifetime.
    return version(dependency)


def canonical_cad_font(cap_height_mm: float) -> fonts.TrueTypeFont:
    """Measure exact shipped font bytes, including when a host cache is stale."""
    if type(cap_height_mm) not in (float, int):
        raise CadFontProfileError('CAD_FONT_CAP_HEIGHT_INVALID', repr(cap_height_mm))
    try:
        height = float(cap_height_mm)
    except OverflowError as error:
        raise CadFontProfileError('CAD_FONT_CAP_HEIGHT_INVALID', repr(cap_height_mm)) from error
    if not math.isfinite(height) or height <= 0:
        raise CadFontProfileError('CAD_FONT_CAP_HEIGHT_INVALID', repr(cap_height_mm))
    for dependency, required in MEASUREMENT_VERSIONS:
        actual = _measurement_dependency_version(dependency)
        if actual != required:
            raise CadFontProfileError('CAD_FONT_DEPENDENCY_VERSION_MISMATCH',
                                      f'{dependency}={actual}, required={required}')
    profile = load_cad_font_profile()
    global _registered
    with _FONT_LOCK:
        if not _registered or not fonts.font_manager.has_font(FONT_FILENAME):
            fonts.font_manager.scan_folder(profile.resource_path.parent)
            _registered = True
        font = fonts.make_font(FONT_FILENAME, height, width_factor=1.)
        if not isinstance(font, fonts.TrueTypeFont):
            raise CadFontProfileError('CAD_FONT_RUNTIME_BINDING_MISMATCH', type(font).__name__)
        _assert_runtime_binding(font)
        return font


def cad_callout_vertical_metrics(primary_height_mm: float, *, compact: bool) -> tuple[tuple[float, float], float]:
    """Share the plotted one/two-line envelope between admission and drawing."""
    primary = canonical_cad_font(primary_height_mm).measurements
    secondary = canonical_cad_font(2.5).measurements
    pitch = math.ceil((secondary.cap_height + primary.descender_height + .5)*100.)/100. + .01
    lower = -primary.descender_height
    if not compact:
        lower = min(lower, -pitch-secondary.descender_height)
    return (lower-.1, primary.cap_height+.1), pitch


def apply_cad_font_style(document: Drawing, style_name: str) -> str:
    """Explicit opt-in style; this module does not alter existing documents on import."""
    canonical_cad_font(1.)
    style = (document.styles.get(style_name) if style_name in document.styles
             else document.styles.new(style_name))
    style.dxf.font = FONT_FILENAME
    style.dxf.width = 1.
    style.dxf.oblique = 0.
    style.dxf.generation_flags = 0
    style.set_extended_font_data(FONT_FAMILY, italic=False, bold=False)
    return style_name
