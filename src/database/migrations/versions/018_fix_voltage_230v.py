"""Fix supply voltage from 220V to 230V per IEC/PEA nominal.

Adds engineer-only foundation and soil bearing warning defaults
for Bangkok soft clay regions.

Revision ID: 018_fix_voltage_230v
Revises: 017_export_content_bytea
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "018_fix_voltage_230v"
down_revision: Union[str, None] = "017_export_content_bytea"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Fix voltage — use correct column names: default_value, source_standard
    op.execute("""
        UPDATE bim.default_values 
        SET default_value = '230',
            source_standard = 'PEA/MEA nominal 230V/400V per IEC 60038'
        WHERE key = 'electrical.supply.voltage' AND default_value = '220';
    """)
    op.execute("""
        UPDATE bim.default_values
        SET source_standard = 'PEA/MEA nominal 230V/400V per IEC 60038 / วสท. 2001-56 §4.1'
        WHERE key = 'electrical.supply.voltage';
    """)

    # 2. Add foundation warning — correct columns: default_value, data_type, subcategory,
    #    source_standard, notes_th, confidence; no explicit id (server_default handles it)
    op.execute("""
        INSERT INTO bim.default_values
            (key, default_value, unit, data_type, discipline, subcategory,
             source_standard, source_article, applicability, confidence,
             notes_th, is_engineer_only)
        VALUES
            ('civil.foundation.type_note',
             'requires_geotechnical_design', 'text', 'string', 'civil', 'foundation',
             'วสท. 1008-38 §4.2 — Bangkok soft clay commonly requires pile foundation',
             NULL, 'always', 'high',
             'คำเตือน: ดินกรุงเทพเป็น soft clay ต้องมี soil report ก่อนออกแบบฐานราก',
             true)
        ON CONFLICT (key) DO NOTHING;
    """)

    # 3. Add soil bearing warning
    op.execute("""
        INSERT INTO bim.default_values
            (key, default_value, unit, data_type, discipline, subcategory,
             source_standard, source_article, applicability, confidence,
             notes_th, is_engineer_only)
        VALUES
            ('civil.soil.bearing_note',
             'requires_site_investigation', 'text', 'string', 'civil', 'soil',
             'วสท. มาตรฐานดิน — 80 kPa is Bangkok assumption only, NOT for design without soil test',
             NULL, 'always', 'high',
             'คำเตือน: ค่า bearing capacity 80 kPa เป็น assumption เท่านั้น ต้องมี soil test ก่อน',
             true)
        ON CONFLICT (key) DO NOTHING;
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE bim.default_values SET default_value = '220' WHERE key = 'electrical.supply.voltage';
        DELETE FROM bim.default_values WHERE key IN ('civil.foundation.type_note', 'civil.soil.bearing_note');
    """)
