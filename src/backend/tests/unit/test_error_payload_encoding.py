"""Structured domain errors retain exact SQL diagnostic values over JSON."""
from copy import deepcopy
from decimal import Decimal
import json
from uuid import UUID

from fastapi import Request
import pytest
from starlette.exceptions import HTTPException

from app.errors.handlers import http_exception_handler


@pytest.mark.asyncio
@pytest.mark.parametrize("coordinate", ["2.3750", "0.12345678901234567890123456789"])
async def test_structured_error_encodes_nested_decimal_source_without_mutation(coordinate):
    identity = UUID("21c4c121-7ebe-49cf-ad0f-8ee7b5c15137")
    detail = {"code": "NEEDS_CLARIFICATION", "message": "Protected source does not fit site",
              "field_path": "site.layout", "values": {"lot_width_m": 10.,
                  "source_stairs": [{"id": identity, "x_m": Decimal(coordinate),
                                     "width_m": Decimal("2.2"), "count": 1, "locked": True}]}}
    original = deepcopy(detail)
    response = await http_exception_handler(Request({"type": "http", "method": "POST", "path": "/", "headers": []}),
                                            HTTPException(status_code=422, detail=detail))
    assert response.status_code == 422 and response.media_type == "application/json"
    assert json.loads(response.body) == {"detail": {"code": detail["code"], "message": detail["message"],
        "field_path": "site.layout", "values": {"lot_width_m": 10., "source_stairs": [{
            "id": str(identity), "x_m": coordinate, "width_m": "2.2", "count": 1, "locked": True}]}}}
    assert detail == original and isinstance(detail["values"]["source_stairs"][0]["x_m"], Decimal)
