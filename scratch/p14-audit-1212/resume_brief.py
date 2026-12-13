"""Phase 2 + Phase 3 + Phase 4 Full 6-Case Local Acceptance, veraPDF PDF/A-2b, and PNG Visual Export Runner.

100% Local Only (Zero Cloud Quota, disposable PG16 on 127.0.0.1:56527).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "backend"))
sys.path.insert(0, str(ROOT))

batch = os.environ["P14_ISSUE"]
assert batch.isalnum() and batch.startswith("issue")
full_matrix = os.environ.get("P14_ALL_PRESETS") == "1"
if full_matrix:
    assert os.environ["DATABASE_URL"] == "postgresql+asyncpg://postgres@127.0.0.1:56631/p37review"
else:
    assert os.environ["DATABASE_URL"] == "postgresql+asyncpg://p14local@127.0.0.1:56527/p14"+batch
os.environ["DATABASE_SSL"] = "false"

import pymupdf  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.core import database as db_module  # noqa: E402
from app.services.bim_lapin.ifc4_writer import render_ifc4_step  # noqa: E402
from app.services.bim_lapin.preview_renderer import render_scene_preview_png  # noqa: E402
from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene  # noqa: E402
from main import create_application  # noqa: E402
from src.database.seeds.seed_geometry_type_catalog import seed_geometry_type_catalog  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / batch
OUT_DIR.mkdir(exist_ok=False)
VERAPDF_BAT = ROOT / "scratch" / "tooling" / "verapdf" / "ci-installed" / "installed" / "verapdf.bat"

SCENARIOS: list[tuple[str, str]] = [
    (
        "T1_two_storey_hip30",
        "two floor house 3 bedrooms 2 bathrooms land 100 sq.wah width 16 m depth 25 m "
        "facing south budget 3.8 million THB 4 people parking 1 car attached carport "
        "architecture electrical sanitary structural BOQ hip roof 30 degrees solar-ready",
    ),
    (
        "T2_single_storey_gable",
        "single floor house 2 bedrooms 1 bathroom land 60 sq.wah width 12 m depth 20 m "
        "facing south budget 1.8 million THB 3 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof 25 degrees",
    ),
    (
        "T3_north_50sqw",
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north budget 2.5 million THB 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof 25 degrees solar-ready",
    ),
    (
        "T4_east_60sqw",
        "two floor house 3 bedrooms 2 bathrooms land 60 sq.wah width 12 m depth 20 m "
        "facing east budget 2.8 million THB 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ hip roof 25 degrees solar-ready",
    ),
    (
        "T5_attached_carport",
        "two floor house 3 bedrooms 2 bathrooms land 80 sq.wah width 16 m depth 20 m "
        "facing east budget 3.4 million THB 4 people parking 1 car attached carport "
        "architecture electrical sanitary structural BOQ hip roof 25 degrees solar-ready",
    ),
    (
        "T6_modern_parapet",
        "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 60 ตร.ว. กว้าง 12 เมตร ลึก 20 เมตร "
        "หันหน้าทิศเหนือ งบ 2.9 ล้านบาท อยู่ 4 คน จอดรถ 1 คัน "
        "หลังคาโมเดิร์นซ่อนหลังคา เมทัลชีท architecture electrical sanitary structural BOQ",
    ),
]

EXPORT_CODES: tuple[str, ...] = (
    "A-11",
    "A-12",
    "A-24",
    "FLR-PLAN-PDF",
    "A2",
    "A6",
    "A7",
    "E3",
    "E4",
    "SLD",
    "PIPE-LAYOUT",
    "OWNER-SUMMARY",
    "C4",
    "X3",
    "X2",
    "BOQ-ARCH",
    "BOQ-ELEC",
    "BOQ-SAN",
    "BOQ-CONC",
    "BOQ-DW",
    "LOAD-SCHEDULE",
    "FIXTURE-SCHEDULE",
    "REBAR-SCHEDULE",
    "STR-CALC",
    "PUMP-CALC", "AUTOLISP", "FLR-PLAN-DXF", "BIM-MODEL", "A-00",
)


def _check_verapdf(pdf_path: Path) -> tuple[bool, str]:
    from src.backend.tests.helpers.pdfa_validator import validate_pdfa_file

    try:
        receipt = validate_pdfa_file(pdf_path)
    except (AssertionError, TimeoutError, subprocess.TimeoutExpired, ValueError) as error:
        return False, str(error)[:650]
    return True, str(receipt["report"])


def _render_pdf_pages_to_png(pdf_path: Path, png_dir: Path, prefix: str, max_pages: int = 999) -> list[str]:
    png_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for i in range(min(len(doc), max_pages)):
            pix = doc[i].get_pixmap(dpi=150, alpha=False)
            out_png = png_dir / f"{prefix}_p{i + 1}.png"
            pix.save(str(out_png))
            saved.append(str(out_png))
    return saved


async def main() -> None:
    full_catalog = os.environ.get("SCAFFOLD_PHASE_FULL_CATALOG") == "1"
    export_codes = (*EXPORT_CODES[:-1], "A3", "A4", "C3", EXPORT_CODES[-1]) if full_catalog else EXPORT_CODES
    expected_pdfs = 19 if full_catalog else 18
    if full_catalog:
        from app.services.exports import DOCUMENT_GENERATORS

        assert len(export_codes) == len(DOCUMENT_GENERATORS) and set(export_codes) == set(DOCUMENT_GENERATORS)
    engine = create_async_engine(os.environ["DATABASE_URL"])
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    db_module._engine = engine

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    db_module.get_db = override_get_db  # type: ignore[assignment]
    app = create_application()

    async with session_factory() as db:
        await seed_geometry_type_catalog(db)
        await db.commit()

    # Auth token via real JWT helper
    from app.auth.jwt import create_access_token  # noqa: E402
    from app.models.admin import Role, User, UserRole  # noqa: E402
    from sqlalchemy import select  # noqa: E402
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles  # noqa: E402

    async with session_factory() as db:
        await seed_standard_profiles(db)
        await db.commit()

        user = (await db.scalars(select(User).where(User.email == "p234-accept@scaffold.local"))).first()
        if user is None:
            user = User(
                id=uuid.uuid4(),
                email="p234-accept@scaffold.local",
                display_name="Phase 234 Acceptance Engineer",
                password_hash="not-used-local-test",
                is_active=True,
                is_superuser=False,
            )
            db.add(user)
            await db.flush()
            for rname in ("Engineer", "Project Owner", "Admin"):
                role = (await db.scalars(select(Role).where(Role.name == rname))).first()
                if role is None:
                    role = Role(id=uuid.uuid4(), name=rname, description=rname)
                    db.add(role)
                    await db.flush()
                db.add(UserRole(user_id=user.id, role_id=role.id))
            await db.commit()
        token = create_access_token(user_id=str(user.id), role_names=["Engineer", "Project Owner", "Admin"])
    headers = {"Authorization": f"Bearer {token}"}

    summary_path = OUT_DIR / "acceptance_summary.json"
    only_case = os.environ.get("ONLY_CASE", "").strip()
    if summary_path.exists():
        summary: dict[str, Any] = json.loads(summary_path.read_text(encoding="utf-8"))
    else:
        summary = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "cases": {}}
    requested_cases = set(only_case.split(",")) if only_case else {n for n, _ in SCENARIOS}
    scenarios_to_run = [(n, p) for n, p in SCENARIOS if n in requested_cases]
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        import re
        labels=re.findall(r'{ label: "[^"]+", text: "([^"]+)" }', (ROOT/"src/frontend/src/components/BriefMode/BriefChat.tsx").read_text(encoding="utf8"))
        assert len(labels)==21
        seed="two floor house 3 bedrooms 2 bathrooms land 100 sq.wah width 16 m depth 25 m facing south budget 3.8 million THB 4 people parking 1 car architecture electrical sanitary structural BOQ solar-ready"
        pairs=[(3,2),(2,3),(4,5),(5,4),(6,7),(7,6),(8,9),(9,8),(10,11),(11,10),(12,13),(13,12),(16,14),(14,15),(20,19),(19,20)]
        if full_matrix:
            from itertools import permutations
            # Read the current button groups in order. Keep the original 16-case mode for old receipts.
            source=(ROOT/"src/frontend/src/components/BriefMode/BriefChat.tsx").read_text(encoding="utf8")
            groups=[re.findall(r'text: "([^"]+)"', block)
                    for block in re.findall(r'options: \[(.*?)\]',source,re.S)]
            assert [len(g) for g in groups]==[4,2,2,2,2,2,3,2,2]
            assert [label for g in groups for label in g]==labels and len(set(labels))==len(labels)
            pairs=[(labels.index(a),labels.index(b)) for group in groups for a,b in permutations(group,2)]
            assert len(set(pairs))==len(pairs)==32
            (OUT_DIR/"pairs.json").write_text(json.dumps([[labels[a],labels[b]] for a,b in pairs],
                ensure_ascii=False,indent=2),encoding="utf8")
        async def go(i,first,second):
            case_dir=OUT_DIR/str(i)
            case_dir.mkdir()
            info={'start':labels[first],'end':labels[second],'turns':[],'runs':[]}
            def save():
                (case_dir/'state.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
            resp=await client.post('/api/v1/projects',headers=headers,json={'name':f'Local Brief revision {i}', 'code':'REV-'+uuid.uuid4().hex[:8].upper(),'owner_id':str(user.id)})
            assert resp.status_code in (200,201)
            pid=resp.json()['id']
            conversation=None
            async def turn(text):
                nonlocal conversation
                data={'input':{'type':'text','content':text}}
                if conversation:data['conversation_id']=conversation
                resp=await client.post(f'/api/v1/brief/projects/{pid}/turns',json=data,headers=headers)
                if resp.status_code not in (200,201):
                    info['turns'].append([text,resp.status_code,resp.text[:400]])
                    save()
                    raise ValueError(resp.status_code)
                part=resp.json()
                conversation=part['conversation_id']
                if full_matrix:
                    info.setdefault("questions", []).append(part.get("unresolved") or [])
                info['turns'].append([text,part.get('spec_id'),part.get('state'),part.get('response_text','')[:270]])
                save()
                return part.get('spec_id')
            async def fetch(url):
                resp=await client.get(url,headers=headers)
                assert resp.status_code==200,(url,resp.status_code,resp.text[:180])
                return resp
            async def version(label,prompt):
                spec_id=await turn(prompt)
                # Exercise an explicit test answer only for the solar follow-up.
                # Never interpret a generic yes as an instruction to drop solar.
                if not spec_id and full_matrix and labels[14] in prompt:
                    assert "solar_target_load" in info["questions"][-1], info["questions"][-1]
                    spec_id=await turn(labels[17])
                if not spec_id and not full_matrix and i in {13,14} and labels[14] in prompt:
                    spec_id=await turn(labels[17])
                if not spec_id:spec_id=await turn("yes")
                assert spec_id,label
                spec=(await fetch(f'/api/v1/projects/{pid}/specs/{spec_id}')).json()['spec_json']
                (case_dir/(label+'-spec.json')).write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding='utf8')
                if i not in detailed:return spec_id,spec,None,None
                canvas=(await fetch(f'/api/v1/projects/{pid}/canvas-data')).json()
                (case_dir/(label+'-canvas.json')).write_text(json.dumps(canvas,ensure_ascii=False),encoding='utf8')
                resp=await client.post(f'/api/v1/projects/{pid}/design-runs',headers=headers,json={'spec_id':spec_id})
                if resp.status_code not in (200,201):
                    info['runs'].append([label,resp.status_code,resp.text[:600]])
                    save()
                    return spec_id,spec,None,None
                rid=resp.json()['id']
                run=(await fetch(f'/api/v1/design-runs/{rid}')).json()['input_snapshot']
                assert run['architecture_geometry']['spec_id']==spec_id
                (case_dir/(label+'-snapshot.json')).write_text(json.dumps(run,ensure_ascii=False),encoding='utf8')
                bound=(await fetch(f'/api/v1/projects/{pid}/canvas-data?run_id={rid}')).json()
                (case_dir/(label+'-canvas-bound.json')).write_text(json.dumps(bound,ensure_ascii=False),encoding='utf8')
                code='LOAD-SCHEDULE' if i in (13,14,15,16) else 'FLR-PLAN-PDF'
                if full_matrix:
                    code=('A7' if first<4 else 'PIPE-LAYOUT' if first in (8,9) else
                          'LOAD-SCHEDULE' if first>=14 else 'FLR-PLAN-PDF')
                    info["document"]=code
                resp=await client.post(f'/api/v1/design-runs/{rid}/exports/{code}',headers=headers)
                assert resp.status_code==200,(code,resp.status_code,resp.text[:320])
                eid=resp.json()['id']
                blob=(await fetch(f'/api/v1/exports/{eid}/download')).content
                digest=hashlib.sha256(blob).hexdigest()
                (case_dir/(label+('.xlsx' if code=='LOAD-SCHEDULE' else '.pdf'))).write_bytes(blob)
                info['runs'].append([label,rid,eid,digest])
                save()
                return spec_id,spec,(rid,run),(eid,digest)
            try:
                original=await version('original',seed+' '+labels[first])
                revised=await version('revised',labels[second])
                sid,old,r,e=original
                assert revised[0]!=sid
                info['old_spec_equal']=(await fetch(f'/api/v1/projects/{pid}/specs/{sid}')).json()['spec_json']==old
                if r and e:
                    info['old_run_equal']=(await fetch(f'/api/v1/design-runs/{r[0]}')).json()['input_snapshot']==r[1]
                    info['old_file_equal']=hashlib.sha256((await fetch(f'/api/v1/exports/{e[0]}/download')).content).hexdigest()==e[1]
                info['roundtrip']=True
            except Exception as exc:info['error']=str(exc)[:400]
            save()
            print("CASE",i,info.get("error"),info.get("old_spec_equal"),len(info['runs']),flush=True)
        all_cases=','.join(map(str,range(1,len(pairs)+1)))
        detailed=set(map(int,os.environ.get('P14_DETAILED',all_cases if full_matrix else '1,5,9,13,15').split(',')))
        selected=set(map(int,os.environ.get('P14_TURNS',all_cases).split(',')))
        for i,(first,second) in enumerate(pairs,1):
            if i in selected:await go(i,first,second)
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
