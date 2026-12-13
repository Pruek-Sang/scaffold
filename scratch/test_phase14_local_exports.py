"""Read back exports from one disposable, loopback-only API case."""
import os
from urllib.parse import urlsplit
assert urlsplit(os.environ['DATABASE_URL']).hostname == "127.0.0.1"
import io
import openpyxl
import pytest
import pymupdf
from tests.conftest import test_engine  # noqa: F401
from tests.semantic.conftest import (  # noqa: F401
    test_user, test_project, test_spec, standard_profile, catalog_entries, design_run, async_client,
)
from tests.semantic.test_xlsx_boq import _auth_headers, _download_boq_export


@pytest.mark.asyncio
async def test_local_export_readback(test_engine, test_user, design_run, async_client):
    headers = await _auth_headers(test_engine, test_user)
    issues = []
    for code in ("BOQ-ARCH","BOQ-ELEC","BOQ-SAN","BOQ-CONC","BOQ-DW","A3","A4",
                 "OWNER-SUMMARY","STR-CALC","E3","A-11"):
        try:
            blob = await _download_boq_export(async_client, str(design_run["design_run_id"]),code,headers)
            if blob.startswith(b"%PDF"):
                with pymupdf.open(stream=blob,filetype="pdf") as doc:
                    pages = [p.get_text() for p in doc]
                    assert pages and all(p.strip() for p in pages)
                    assert all("\ufffd" not in p for p in pages)
                    if code == "E3" and "CEILING MATERIAL REGISTER" in pages[-1]:
                        assert "REF" in pages[-1] and "CLG-KNAUF-" not in pages[-1]
                    print(code,len(pages),"pages")
            else:
                wb = openpyxl.load_workbook(io.BytesIO(blob),data_only=True)
                assert not any(c.data_type=="e" for sh in wb for r in sh for c in r)
                if code=="BOQ-ELEC":
                    detail = list(wb["แบบ ปร.4"].values)
                    held = [r for r in detail if "RCBO" in str(r[1])]
                    assert held and all("รอ" in str(r[9]) and not r[8] for r in held)
                    print("RCBO pending",len(held))
                if code=="BOQ-SAN":
                    sheet=wb["แนวท่อรอตรวจ"]
                    assert sheet.max_row>4
                    assert all((r[5] is None) != (r[6] is None) for r in list(sheet.values)[4:])
                    print("pipe segments",sheet.max_row-4)
                if code in ("A3","A4"):
                    assert wb.worksheets[0]["L5"].value=="ชนิดตามแปลน"
                print(code,len(wb.sheetnames),"sheets")
                wb.close()
        except (Exception,pytest.fail.Exception) as error:
            issues.append((code,str(error)[:220]))
    assert not issues,issues
