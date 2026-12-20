"""Table joins shared by BOQ selection and read-only catalog rate lookup."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
from app.schemas.catalog import CatalogPriceRead
from app.services.calculators.public_price_reference import BOOK_ID as PUBLIC_BOOK_ID


def catalog_price_query():
    return (
        select(CatalogEntry, PriceBookItem, PriceBook)
        .select_from(PriceBookItem)
        .join(CatalogEntry, CatalogEntry.id == PriceBookItem.catalog_entry_id)
        .join(PriceBook, PriceBook.id == PriceBookItem.price_book_id)
        .where(PriceBookItem.currency == "THB")
    )


async def prices_for_code(
    db: AsyncSession, code: str, price_book_id: UUID | None,
) -> list[CatalogPriceRead]:
    """Keep every edition distinct, including inactive and unverified reference rows."""
    stmt = catalog_price_query().where(CatalogEntry.code == code)
    if price_book_id is not None:
        stmt = stmt.where(PriceBook.id == price_book_id)
    rows = await db.execute(stmt.order_by(PriceBook.effective_from.desc(), PriceBook.id))
    results = []
    for entry, item, book in rows.all():
        meta = item.source_meta or {}
        rate = meta.get("rate") or {}
        results.append(CatalogPriceRead(
            code=entry.code, name=entry.name, unit=entry.unit, unit_price_thb=float(item.unit_price),
            catalog_entry_id=entry.id, price_book_id=book.id, price_book_item_id=item.id,
            version=book.version, book_name=book.name, book_active=book.is_active, entry_active=entry.is_active,
            effective_from=book.effective_from, effective_to=book.effective_to,
            status="REFERENCE_ONLY" if book.id == PUBLIC_BOOK_ID else str(meta.get("status") or "UNVERIFIED").upper(),
            source=meta.get("supplier") or meta.get("source_name") or meta.get("source_name_th") or rate.get("source"),
            vat_basis=meta.get("vat_basis") or rate.get("vat_basis"), region=meta.get("region"),
            captured_date=meta.get("captured_date"),
        ))
    return results
