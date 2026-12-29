"""One isolated run. Only aggregate status and authenticated ciphertext leave the runner."""
import asyncio
import base64
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import time
import traceback
import uuid
import zipfile

report = {}
files = {}
port = int(os.environ['PGPORT'])
os.environ['ENVIRONMENT'] = 'test'
os.environ['DATABASE_URL'] = f'postgresql+asyncpg://postgres@127.0.0.1:{port}/replay'
os.environ['SECRET_KEY'] = os.urandom(32).hex()


def save():
    Path('status.json').write_text(json.dumps(report, indent=2))


def restore():
    import psycopg2
    from psycopg2 import sql
    buf = ''.join(os.environ.pop(f'V2_DATA_{i:02}') for i in range(7))
    raw = lzma.decompress(base64.b64decode(buf, validate=True))
    assert hashlib.sha256(raw).hexdigest() == '46d439ff6b6fdca96691fd7bfb489dbc7f63bbf70b4eb793209ea744a7def435'
    payload = json.loads(raw)
    with psycopg2.connect(host='127.0.0.1', port=port, user='postgres', dbname='replay') as db, db.cursor() as cur:
        cur.execute('create schema bim')
        for name, (columns, fields, rows) in payload['tables'].items():
            table = sql.Identifier('bim', name)
            ddl = sql.SQL(',').join(sql.SQL('{} {}').format(sql.Identifier(col), sql.SQL(typ))
                                    for col, typ in columns.items())
            cur.execute(sql.SQL('create table {} ({})').format(table, ddl))
            cols = sql.SQL(',').join(map(sql.Identifier, fields))
            cur.copy_expert(sql.SQL('copy {} ({}) from stdin with csv').format(table, cols), io.StringIO(rows))
    return uuid.UUID(payload['id'])


async def load(rid):
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from app.services.exports import ExportService, _build_generator_input
    engine = create_async_engine(os.environ['DATABASE_URL'])
    try:
        async with AsyncSession(engine) as db:
            svc = ExportService()
            data = await svc._load_generation_data(db, rid)
            await svc._refuse_lost_source_rows(db, rid, data[3], data[4], data[5])
            source = _build_generator_input(*data)
            assert source.design_run_id == rid and data[3] and data[4]
            report['source'] = dict(calculations=len(data[3]), boq_items=len(data[4]), rooms=len(data[2]))
            return source
    finally:
        await engine.dispose()


def verify(code, raw, rid):
    if code == 'BIM-MODEL':
        import ifcopenshell
        content = raw.decode('utf-8')
        model = ifcopenshell.file.from_string(content)
        assert model.schema == 'IFC4' and str(rid) in content
        assert len(model.by_type('IfcProject')) == 1
        floors = len(model.by_type('IfcBuildingStorey'))
        walls = len(model.by_type('IfcWall'))
        assert floors >= 2 and walls > 0
        return dict(schema=model.schema, floors=floors, walls=walls, spaces=len(model.by_type('IfcSpace')))
    import openpyxl
    assert zipfile.ZipFile(io.BytesIO(raw)).testzip() is None
    book = openpyxl.load_workbook(io.BytesIO(raw), data_only=False)
    meta = {r[0].value: r[1].value for r in book['metadata'].rows}
    assert str(rid) in str(meta)
    assert meta['boq_truth_status'] in ('PASS', 'PRICE_PENDING')
    assert not any(c.data_type == 'e' for s in book for row in s for c in row)
    assert any(s.sheet_state == 'visible' and s.max_row > 5 for s in book)
    return dict(sheets=len(book.sheetnames), priced_rows_check=meta['boq_truth_status'])


def failure(err):
    return dict(status='FAIL', error=type(err).__name__, frames=[
        [Path(f.filename).name, f.lineno] for f in traceback.extract_tb(err.__traceback__)[-6:]])


def main():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    cipher = AESGCM(base64.b64decode(os.environ.pop('V2_RESULT_KEY').strip(), validate=True))
    rid = restore()
    source = asyncio.run(load(rid))
    from app.services.exports import _render_export
    for code, ext in [('BIM-MODEL','ifc'), ('BOQ-ARCH','xlsx')]:
        start = time.monotonic()
        try:
            result, raw, _ = _render_export(source, code, uuid.uuid4())
            assert result.file_format == ext and len(raw) == result.file_size_bytes
            files[code + '.' + ext] = raw
            stats = verify(code, raw, rid)
            report[code] = dict(status='PASS', bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), **stats)
        except Exception as err:
            report[code] = failure(err)
        report[code]['seconds'] = round(time.monotonic() - start, 3)
        save()
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('run.txt', str(rid))
        for name, blob in files.items():
            archive.writestr(name, blob)
    nonce = os.urandom(12)
    Path('replay.enc').write_bytes(nonce + cipher.encrypt(nonce, out.getvalue(), b'v2-check'))
    return all(report[k]['status'] == 'PASS' for k in ['BIM-MODEL','BOQ-ARCH'])


try:
    success = main()
except Exception as err:
    report['setup'] = failure(err)
    success = False
save()
raise SystemExit(0 if success else 1)
