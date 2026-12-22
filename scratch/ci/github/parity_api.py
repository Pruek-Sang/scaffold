"""Hosted, owner-scoped HTTP readback of the four preliminary layout journeys."""

from __future__ import annotations

import asyncio
import math
import os
import re
import time
from uuid import UUID, uuid4

import httpx

from export_batch import issued_exports

API = "https://scaffold-gateway-rc5mtgajza-as.a.run.app"
SEED_EMAIL = "e2e-live@scaffold-ci.example.com"
REPO = "Pruek-Sang/scaffold"


class ParityError(RuntimeError):
    """Only stage names and local diagnostic codes may enter the report."""

    def __init__(self, stage: str, reason: str):
        self.stage = stage
        self.reason = reason
        super().__init__(f"{stage} {reason}")


def _pilot(hip, mirror):
    # Same request as test_room_swap_recalculates_the_house_and_swaps_back.
    text = (
        "2 floor house 4 bedrooms 3 bathrooms land 88 sq.wah width 16 m "
        "depth 22 m facing south north aligns with front budget 5 million "
        "6 people parking 2 cars architecture electrical sanitary structural BOQ"
    ) if hip else (
        "1 floor house 2 bedrooms 2 bathrooms land 88 sq.wah width 16 m "
        "depth 22 m facing south north aligns with front budget 3 million "
        "4 people parking 1 car architecture electrical sanitary structural BOQ"
    )
    ref = {"archetype_id": "SC-2F-HIP" if hip else "SC-1F-MUJI", "catalog_version": "1.0.1"}
    return {
        "input": {"content": text},
        "configuration": {"fields": {"program.parking_count": 2 if hip else 1}},
        "reference": ref,
        "pilot_layout": {**ref, "area_policy": "measured_preliminary", "mirror_x": mirror,
                         "frame_study": "fixed-frame-1217-v1", "footprint_width_m": 10.5,
                         "footprint_depth_m": 11.0 if hip else 10.5},
        "preliminary": True,
    }


def _shell(geometry):
    """Compare geometry with the frozen pilot test's normalization across regenerated IDs."""
    walls = {w["id"]: w for w in geometry["walls"]}
    openings = []
    for op in geometry["openings"]:
        wall = walls[op["wall_segment_id"]]
        values = [wall[k] for k in ("start_x_m", "start_y_m", "end_x_m", "end_y_m")]
        values.extend(op[k] for k in ("position_along_wall_m", "width_m", "height_m", "sill_height_m"))
        openings.append([op["opening_type"], str(op["opening_subtype"]), str(op["swing_direction"]),
                         str(op["swing_side"]), *(None if x is None else round(float(x), 4) for x in values)])
    ancillary = geometry["ancillary_geometry"]
    columns = [(round(float(c["x_m"]), 4), round(float(c["y_m"]), 4)) for c in ancillary["columns_v2"]]
    roofs = [(p["plane_label"], *(round(float(p[k]), 4) for k in (
        "slope_deg", "ridge_elevation_m", "eave_elevation_m"))) for p in ancillary["roof_planes"]]
    if not openings or not columns or not roofs:
        raise ParityError("shell", "missing_geometry")
    return sorted(openings, key=str), sorted(columns), sorted(roofs)


class LiveProject:
    """Create one synthetic project. Always archive it after the caller finishes evidence collection."""

    def __init__(self, family: str, hand: str):
        self.stage = "environment"
        self._check(family in ("muji", "hip") and hand in ("left", "right"), "invalid_case")
        self.family, self.hand = family, hand
        self.pair = ["BED-02", "BED-03"] if family == "hip" else ["LIV-01", "DIN-01"]
        self.project = None
        self.archived = False
        self._token = ""
        self._expires = 0.0
        self._runs = set()
        self._code = f"TEST-164-{uuid4().hex}"
        self._name = f"TEST parity {family} {hand} {self._code}"

    def _check(self, ok, reason):
        if not ok:
            raise ParityError(self.stage, reason)

    def __enter__(self):
        expected = {
            "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
            "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/main",
            "GITHUB_JOB": "production", "GITHUB_REPOSITORY": REPO,
            "GITHUB_WORKFLOW_REF": f"{REPO}/.github/workflows/parity.yml@refs/heads/main",
            "RELEASE_MODE": "live", "LIVE_API_URL": API,
            "PARITY_CASE": f"{self.family}-{self.hand}",
        }
        self._check(all(os.getenv(k) == v for k, v in expected.items()), "invalid_context")
        self._check(len(os.getenv("SMOKE_SEED_PASSWORD", "")) >= 32, "missing_seed")
        self._check(not self.project and not self.archived, "cannot_reenter")
        self._client = httpx.Client(base_url=API, trust_env=False, follow_redirects=False)
        try:
            self.stage = "seed_account"
            user = self.get("/me")
            self._check(user["email"] == SEED_EMAIL and user["is_active"], "wrong_seed")
            self._owner = str(UUID(user["id"]))
            self.stage = "create_project"
            created = self._post("/projects", {"owner_id": self._owner, "code": self._code,
                                               "name": self._name}, status=201, timeout=60)
            self._check(self._owned(created), "unexpected_project")
            self.project = str(UUID(created["id"]))
            self._base = f"/projects/{self.project}"
            return self
        except BaseException:
            try:
                # A lost response can follow a successful create. Do not POST twice.
                if self.stage == "create_project":
                    rows = self.get(f"/projects?code={self._code}")["items"]
                    matches = [row for row in rows if self._owned(row)]
                    if len(matches) == 1:
                        self.project = str(UUID(matches[0]["id"]))
                        self._base = f"/projects/{self.project}"
                        self._archive()
            finally:
                self._close()
            raise

    def _owned(self, row):
        return (row["code"], row["name"], row["owner_id"]) == (self._code, self._name, self._owner)

    def _archive(self):
        previous, self.stage = self.stage, "archive_project"
        current = self.get(self._base)
        self._check(self._owned(current) and current["id"] == self.project, "identity_changed")
        # The owner API archives, retaining the records for audit. Read back the same ID.
        self._request("DELETE", self._base, status=204, timeout=45)
        self.stage = "verify_archive"
        self._request("GET", self._base, status=404, timeout=45)
        self.archived = True
        self.stage = previous

    def _close(self):
        self._client.close()
        self._token = ""
        self._expires = 0.0

    def __exit__(self, exc_type, exc, tb):
        try:
            self._archive()
        finally:
            self._close()

    def _request(self, method, path, *, body=None, status=200, timeout=90, login=False):
        self._check(path.startswith("/") and not path.startswith("//") and ".." not in path
                    and "\\" not in path and "#" not in path, "invalid_route")
        path = path if path.startswith("/api/v1/") else "/api/v1" + path
        for attempt in range(4):
            headers = {} if login else {"Authorization": f"Bearer {self.authorize()}"}
            try:
                response = self._client.request(method, path, headers=headers, json=body,
                                                timeout=httpx.Timeout(timeout, connect=15))
            except httpx.HTTPError as exc:
                if method == "GET" and attempt < 2 and isinstance(exc, httpx.TransportError):
                    time.sleep(2 ** attempt)
                    continue
                raise ParityError(self.stage, type(exc).__name__) from None
            code = response.status_code
            if code == status:
                return response
            if code == 401 and not login and attempt == 0:
                self._expires = 0
                continue
            if code == 429 and attempt < 3:
                hint = response.headers.get("Retry-After", "")
                time.sleep(min(90, max(5, int(hint))) if hint.isdigit() and len(hint) <= 4 else 65)
                continue
            if method == "GET" and code in (502, 503, 504) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise ParityError(self.stage, f"HTTP_{code}")

    def _json(self, response):
        try:
            return response.json()
        except ValueError:
            raise ParityError(self.stage, "invalid_json") from None

    def authorize(self):
        if time.monotonic() >= self._expires:
            previous, self.stage = self.stage, "login"
            auth = self._json(self._request("POST", "/auth/login", timeout=150, login=True,
                              body={"email": SEED_EMAIL, "password": os.environ["SMOKE_SEED_PASSWORD"]}))
            self._check(isinstance(auth.get("expires_in"), int) and bool(auth.get("access_token")), "token")
            self._token = auth["access_token"]
            self._expires = time.monotonic() + max(1, auth["expires_in"] - 90)
            self.stage = previous
        return self._token

    def get(self, path):
        return self._json(self._request("GET", path))

    def _post(self, path, payload=None, *, status=200, timeout=300):
        return self._json(self._request("POST", path, body=payload, status=status, timeout=timeout))

    def prepare_documents(self, run, codes):
        self.stage = "export_batch"
        self._check(run in self._runs and all(re.fullmatch(r"[A-Z0-9-]{1,48}", c) for c in codes),
                    "invalid_request")

        async def listed(path):
            return self.get(path)

        async def issue(path):
            return self._post(path, status=202)

        return asyncio.run(issued_exports(run, codes, get=listed, start=issue))

    def download(self, code, row, extension):
        self._check(row["document_code"] == code and row["file_format"] == extension, "invalid_export")
        export_id = str(UUID(row["id"]))
        self.stage = f"download_{code}"
        data = self._request("GET", f"/exports/{export_id}/download", timeout=180).content
        self._check(data and len(data) == row["file_size_bytes"], "invalid_size")
        return data

    def _swap(self, source, source_run):
        path = f"{self._base}/specs/{source}"
        self.stage = "layout_preview"
        payload = {"swap": self.pair, "source_run_id": source_run}
        preview = self._post(path + "/layout-preview", payload)
        self._check(preview["status"] == "FEASIBLE", "infeasible")
        self.stage = "layout_commit"
        draft = {k: preview[k] for k in ("draft_id", "source_fingerprint")}
        result = self._post(path + "/layout-commit", {**payload, **draft}, status=201, timeout=600)
        self._check(result["source_spec_id"] == source, "wrong_source")
        if result.get("run_error") == "Reference price rows changed since the source run":
            raise ParityError(self.stage, "price_reference_changed")
        self._check(result["run_status"] == "completed" and result.get("design_run_id"), "incomplete_run")
        spec, run = str(UUID(result["spec_id"])), str(UUID(result["design_run_id"]))
        self.stage = "layout_promotion"
        # The HTTP response can precede the background export and promotion transaction.
        deadline = time.monotonic() + 720
        while True:
            promotion = self.get(f"{self._base}/specs/{spec}/layout-promotion")
            self._check(promotion and promotion["source_spec_id"] == source and promotion["spec_id"] == spec
                        and promotion["design_run_id"] == run, "promotion_lineage")
            if promotion["status"] in ("held", "promoted"):
                return spec, run, promotion, draft
            self._check(promotion["status"] in ("checking", "calculating"), "unexpected_promotion")
            self._check(time.monotonic() < deadline, "promotion_timeout")
            time.sleep(5)

    def _read(self, spec, run, number):
        self.stage = "read_spec"
        saved = self.get(f"{self._base}/specs/{spec}")
        self._check(saved["id"] == spec and saved["project_id"] == self.project and saved["version"] == number,
                    "revision_lineage")
        self.stage = "read_design"
        design = self.get(f"/design-runs/{run}")
        self._check(design["id"] == run and design["project_id"] == self.project
                    and design["status"] == "completed", "run_lineage")
        frozen = design["input_snapshot"]["brief_configuration"]
        geometry = design["input_snapshot"]["architecture_geometry"]
        self._check(frozen["pilot_area_ledger"]["source_spec_id"] == spec and geometry["spec_id"] == spec
                    and geometry["design_run_id"] == run, "wrong_ledger")
        self.stage = "read_canvas"
        canvas = self.get(f"{self._base}/canvas-data?run_id={run}")
        self._check(canvas["project_id"] == self.project and canvas["run_id"] == run
                    and canvas["spec_version"] == number, "canvas_lineage")
        self.stage = "read_scene"
        scene = self.get(f"{self._base}/design-runs/{run}/bim/scene.json")
        self._check(scene["project_id"] == self.project and scene["lineage"]["design_run_id"] == run
                    and scene["lineage"]["spec_id"] == spec, "scene_lineage")
        self.stage = "read_calculations"
        rows = self.get(f"/design-runs/{run}/calc-results")
        calculations = {row["discipline"]: row["output_data"] for row in rows}
        self._check({"architecture", "electrical", "civil", "sanitary", "boq"} <= calculations.keys(),
                    "missing_disciplines")
        self.stage = "read_boq"
        boq = self.get(f"/design-runs/{run}/boq?include_review=true")
        return saved, design, canvas, scene, calculations, boq

    def versions(self):
        """Yield real runs one at a time. A held draft is readable but cannot be a swap source."""
        try:
            yield from self._versions()
        except ParityError:
            raise
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            raise ParityError(self.stage, "unexpected_response") from None

    def _versions(self):
        self.stage = "brief"
        self._check(self.project and not self._runs and not self.archived, "invalid_project_state")
        payload = _pilot(self.family == "hip", self.hand == "right")
        brief = self._post(f"/brief/projects/{self.project}/turns", payload, status=201)
        spec = str(UUID(brief["spec_id"]))
        self.stage = "design_run"
        created = self._post(f"{self._base}/design-runs", {"spec_id": spec, "price_book_id": None},
                             status=201, timeout=600)
        run = str(UUID(created["id"]))
        self._check(created["status"] == "completed", "incomplete_run")
        promotion = self.get(f"{self._base}/specs/{spec}/layout-promotion")
        self._check(promotion is None, "unexpected_source_promotion")
        history = {}
        active = spec
        for number, prefix in enumerate(("", "swap", "back"), 1):
            case = f"{self.family}{prefix}-{self.hand}"
            if number > 1:
                source, source_run = spec, run
                spec, run, promotion, draft = self._swap(source, source_run)
                if promotion["status"] == "promoted":
                    active = spec
            self.stage = "version_identity"
            self._check(run not in self._runs and spec not in history, "reused_version")
            saved, design, canvas, scene, calculations, boq = self._read(spec, run, number)
            self.stage = "frozen_basis"
            self._check(saved["is_latest"] == (spec == active), "wrong_active_spec")
            snapshot = design["input_snapshot"]
            config = saved["spec_json"]["brief_configuration"]
            pilot = config["pilot_layout"]
            self._check(snapshot["brief_configuration"]["pilot_layout"] == pilot
                        and all(pilot.get(key) == value for key, value in payload["pilot_layout"].items()),
                        "pilot_drift")
            floors = config["pilot_area_ledger"]["floors"]
            self._check({floor["circulation"] for floor in floors} == {"complete"}, "circulation")
            axes = {r["code"]: r["axis_polygon_m"] for floor in floors for r in floor["rooms"]}
            shell = _shell(snapshot["architecture_geometry"])
            basis = (design["price_book_id"], *(snapshot.get(key) for key in (
                "preliminary_basis", "preliminary_price_origin", "auto_panel")))
            if number == 1:
                original_axes, original_shell, original_basis = axes, shell, basis
                original_count, original_total = boq["item_count"], float(boq["grand_total_thb"])
                a, b = self.pair
                swapped = {**axes, a: axes[b], b: axes[a]}
                self._check(swapped != axes, "indistinguishable_rooms")
            else:
                approved = config["approved_layout"]
                self._check(approved["source_run_id"] == source_run and approved["source_spec_id"] == source
                            and all(approved[key] == value for key, value in draft.items())
                            and snapshot["brief_configuration"]["approved_layout"] == approved, "draft_drift")
                self._check(basis == original_basis, "price_or_panel_drift")
                self._check(shell == original_shell, "shell_drift")
                self._check(axes == (swapped if number == 2 else original_axes), "room_swap_drift")
                if number == 3:
                    self._check(boq["item_count"] == original_count and math.isclose(
                        float(boq["grand_total_thb"]), original_total, rel_tol=0, abs_tol=0.01), "boq_drift")
            self._runs.add(run)
            history[spec] = (saved["spec_json"], design)
            self.stage = "evidence"
            yield dict(case=case, project=self.project, run=run, spec=spec, canvas=canvas, scene=scene,
                       calculations=calculations, boq=boq, design=design, promotion=promotion)
            if promotion and promotion["status"] == "held":
                break

        self.stage = "frozen_history"
        for spec_id, (original, design) in history.items():
            saved = self.get(f"{self._base}/specs/{spec_id}")
            self._check(saved["spec_json"] == original and saved["is_latest"] == (spec_id == active),
                        "spec_changed")
            self._check(self.get(f"/design-runs/{design['id']}") == design, "run_changed")
        self.stage = "complete"
