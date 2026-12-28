"""Count PostgreSQL response bytes in an isolated GitHub runner, never SQL or payloads."""

import json
import os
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
    if path.endswith("/exports/available"):
        return "export_catalog"
    if path.endswith("/exports"):
        return "export_list"
    if "/exports" in path:
        return "export_status"
    if path.endswith("/bim/scene.json"):
        return "scene_3d"
    if path.endswith("/layout-promotion"):
        return "layout-promotion"
    if method == "GET" and re.search(r"/design-runs/[^/]+$", path):
        return "run_detail"
    for key in ("canvas-data", "calc-results", "boq", "layout-preview", "layout-commit", "design-runs"):
        if key in path:
            return key
    return "other"


class RequestWindows:
    """Assign each byte once, even when two clients commit the same swap."""

    def __init__(self, start: int):
        self.previous = start
        self.active = Counter()
        self.sizes = Counter()

    def sample(self, current: int):
        if not self.active:
            key = "outside_http"
        elif len(self.active) == 1:
            key = next(iter(self.active))
        else:
            key = "concurrent_routes"
        self.sizes[key] += current - self.previous
        self.previous = current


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

    def pytest_runtest_call(self, item):
        if not item.name.startswith("test_room_swap_recalculates_the_house_and_swaps_back["):
            return
        import httpx

        case = item.callspec.params["case"]
        if case not in ("hip-left", "hip-right", "muji-left", "muji-right"):
            raise ValueError("Unknown pilot")
        original = httpx.ASGITransport.handle_async_request
        calls = Counter()
        start = self.read()
        windows = RequestWindows(start)

        async def measured(transport, request):
            key = category(request.method, request.url.path)
            windows.sample(self.read())
            windows.active[key] += 1
            try:
                return await original(transport, request)
            finally:
                windows.sample(self.read())
                windows.active[key] -= 1
                if windows.active[key] == 0:
                    del windows.active[key]
                calls[key] += 1

        self.active = patch.object(httpx.ASGITransport, "handle_async_request", measured)
        self.active.start()

        def finish():
            self.active.stop()
            end = self.read()
            windows.sample(end)
            self.rows[case] = {"bytes": end - start, "by_route": dict(windows.sizes), "calls": dict(calls)}
            self.report.write_text(json.dumps(self.rows, sort_keys=True, indent=2) + "\n")

        item.addfinalizer(finish)


if __name__ == "__main__":
    index = int(os.environ["SCAFFOLD_NODE_INDEX"])
    folder = Path("_cb_live_report/matrix/fast") / str(index)
    report = json.loads((folder / "postgres-transfer.json").read_text())
    (case, metrics), = report.items()
    calls = metrics["calls"]
    files = len(list(folder.glob("document-*")))
    batches = os.environ.get("SCAFFOLD_TEST_BATCH") == "1"
    if (not files or calls.get("download") != files or metrics["bytes"] <= 0
            or calls.get("generate_one", 0) != (0 if batches else files)
            or calls.get("generate_all", 0) != int(batches)):
        raise RuntimeError("Missing transfer evidence or unexpected document regeneration")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as out:
        print(f"### PostgreSQL response traffic for {case}", file=out)
        print(f"{metrics['bytes']:,} bytes for three revisions and {files} downloads.", file=out)
        print("Disposable runner traffic including protocol overhead. Concurrent routes and reads outside HTTP "
              "are reported separately. This counter does not measure Neon billing.", file=out)
        print("\n| Operation | Calls | Response bytes |\n|---|---:|---:|", file=out)
        for key, size in sorted(metrics["by_route"].items(), key=lambda row: -row[1]):
            print(f"| {key} | {calls.get(key, '—')} | {size:,} |", file=out)
