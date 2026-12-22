"""Count PostgreSQL response bytes in an isolated GitHub runner, never SQL or payloads."""

import json
import re
from collections import Counter
from pathlib import Path
from unittest.mock import patch


def category(method: str, path: str) -> str:
    if method == "POST" and "/exports/" in path:
        return "generate_one"
    if method == "POST" and path.endswith("/exports"):
        return "generate_all"
    if path.endswith("/download"):
        return "download"
    if "/exports" in path:
        return "export_status"
    for key in ("canvas-data", "calc-results", "boq", "layout-preview", "layout-commit", "design-runs"):
        if key in path:
            return key
    return "other"


class TransferMeter:
    """Measure the dedicated DB container's host veth RX. Counts include protocol overhead."""

    def __init__(self, interface: str, report: Path):
        if not re.fullmatch(r"veth[a-zA-Z0-9]+", interface):
            raise ValueError("Expected the isolated PostgreSQL container's network interface")
        self.counter = Path("/sys/class/net") / interface / "statistics/rx_bytes"
        self.report = report.with_name("postgres-transfer.json")
        self.rows = {}
        self.active = None

    def read(self):
        return int(self.counter.read_text().strip())

    def pytest_runtest_setup(self, item):
        if not item.name.startswith("test_room_swap_recalculates_the_house_and_swaps_back["):
            return
        import httpx

        case = item.callspec.params["case"]
        if case not in ("hip-left", "hip-right", "muji-left", "muji-right"):
            raise ValueError("Unknown pilot")
        original = httpx.ASGITransport.handle_async_request
        sizes, calls = Counter(), Counter()
        start = self.read()

        async def measured(transport, request):
            key = category(request.method, request.url.path)
            before = self.read()
            try:
                return await original(transport, request)
            finally:
                sizes[key] += self.read() - before
                calls[key] += 1

        self.active = patch.object(httpx.ASGITransport, "handle_async_request", measured)
        self.active.start()

        def finish():
            self.active.stop()
            self.rows[case] = {"bytes": self.read() - start, "by_route": dict(sizes), "calls": dict(calls)}
            self.report.write_text(json.dumps(self.rows, sort_keys=True, indent=2) + "\n")

        item.addfinalizer(finish)
