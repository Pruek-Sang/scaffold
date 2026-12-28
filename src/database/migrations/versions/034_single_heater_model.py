"""Price the water heater model that the drawings name.

The catalogue priced TURBORA P3500 while the drawings and the pressure check used Panasonic DH-3WL2TW. Both are
3,500 W. The drawn model is in the shop, so the catalogue now holds that model and its price. Saved runs keep the
price that they froze.
"""

import json

from alembic import op
import sqlalchemy as sa

revision = "034_single_heater_model"
down_revision = "033_layout_drafts"
branch_labels = None
depends_on = None

_BOOK = {"book": "SCAFFOLD Phase 28H Engineer Baseline", "version": "2026-08-provisional-v1"}
_CODE = "ELEC-WATER-HEATER"
_DRAWN = {
    "name": "Water heater 3,500 W Panasonic DH-3WL2TW", "manufacturer": "Panasonic", "model": "DH-3WL2TW",
    "price": 2390, "source": {"source_url": "https://www.homepro.co.th/p/1329359", "captured_date": "2026-12-28"},
}
_EARLIER = {
    "name": "Water heater 3,500 W baseline", "manufacturer": None, "model": None,
    "price": 3290, "source": {"source_url": "https://www.homepro.co.th/p/291915?lang=th", "captured_date": "2026-08-14"},
}


def _replace(old: dict, new: dict) -> None:
    """Change only the row that still holds the expected price, so a price that an engineer set stays."""
    changed = op.get_bind().execute(sa.text("""
        UPDATE bim.price_book_items AS item
           SET unit_price = :price, source_meta = item.source_meta || CAST(:source AS jsonb)
          FROM bim.price_books AS book, bim.catalog_entries AS entry
         WHERE item.price_book_id = book.id AND item.catalog_entry_id = entry.id
           AND book.name = :book AND book.version = :version AND entry.code = :code
           AND item.unit_price = :old_price AND item.source_meta ->> 'source_url' = :old_url
    """), {**_BOOK, "code": _CODE, "price": new["price"], "source": json.dumps(new["source"]),
           "old_price": old["price"], "old_url": old["source"]["source_url"]})
    if changed.rowcount:
        op.get_bind().execute(sa.text("""
            UPDATE bim.catalog_entries
               SET name = :name, manufacturer = :manufacturer, model = :model, updated_at = now()
             WHERE code = :code
        """), {"code": _CODE, **{key: new[key] for key in ("name", "manufacturer", "model")}})


def upgrade() -> None:
    _replace(_EARLIER, _DRAWN)


def downgrade() -> None:
    _replace(_DRAWN, _EARLIER)
