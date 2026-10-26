"""Every real registered export must bind its identity, including optional PDFs."""
from copy import deepcopy
from hashlib import sha256

import pytest

from app.services.document_quality_contracts import contract_payload_for_document
from app.services.house_source_ledger import bind_export_to_house_manifest


@pytest.mark.parametrize("code", ["X3", "A7"])
def test_registered_optional_export_is_bound_without_mutating_required_inventory(code):
    manifest = {"documents": [], "current_house_document_codes": ["FLR-PLAN-PDF"],
        "project_id": "owner-project", "design_run_id": "owner-run"}
    before = deepcopy(manifest)
    digest = sha256(b"actual bytes identity contract").hexdigest()
    bound = bind_export_to_house_manifest(manifest, doc_code=code, export_id="owned-export",
        file_format="pdf", file_hash_sha256=digest)
    contract = contract_payload_for_document(code)
    assert bound["documents"] == [{"doc_code": code, "title": contract["title"],
        "format": "pdf", "discipline": contract["discipline"], "status": "generated",
        "export_id": "owned-export", "file_hash_sha256": digest,
        "source_ledgers": contract["source_ledgers"]}], "OPTIONAL_EXPORT_MANIFEST_OMISSION"
    assert bound["current_house_document_codes"] == before["current_house_document_codes"]
    assert manifest == before
    rebound = bind_export_to_house_manifest(bound, doc_code=code, export_id="replacement-export")
    assert len(rebound["documents"]) == 1
    assert rebound["documents"][0]["export_id"] == "replacement-export"


def test_unknown_export_is_not_silently_inserted():
    with pytest.raises(KeyError, match="Unknown document quality contract"):
        bind_export_to_house_manifest({"documents": []}, doc_code="NOT-REGISTERED", export_id="bad")
