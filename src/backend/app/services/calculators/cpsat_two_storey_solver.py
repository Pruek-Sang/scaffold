"""Deterministic OR-Tools CP-SAT solver for enclosed two-storey residential envelopes.

Replaces hand-coded two-storey templates and 900-candidate brute-force room tiling
with a single integer constraint-programming model (10 mm grid, single-worker for
bit-exact repeatability across cold runs):

Guarantees:
1. Identical outer envelope on Floor 1 and Floor 2 (`footprints[0] == footprints[1]`)
   for main house volume (with optional attached Floor-1-only open-side carport when
   buildable width >= 8.50 m or explicitly requested via Q2/BQ-1).
2. Exact `solve_u_stair` reservation (`2.200 x 4.080 m` at rot=0/180 deg) tucked
   against an exterior side wall — never blocking dead center.
3. Exact vertical bathroom stacking (`Bath 1 == Bath 2`, compact 3.8–5.5 m2).
4. Exact >= 1.00 m floor_access landing contact with a Floor 1 public room and
   Floor 2 `LND-02`, verified through `derive_preliminary_openings` and
   `evaluate_public_circulation_connections`.
5. Zero room overlaps and zero interior voids (`AddNoOverlap2D` + exact area cover).
"""

from __future__ import annotations

from copy import deepcopy
import math
from typing import Any, Mapping
import uuid

from ortools.sat.python import cp_model
from shapely.geometry import LineString, box

from app.services.calculators.layout_engine import (
    FloorLayout,
    LayoutReservation,
    LayoutVariant,
    RoomLayout,
)
from app.services.calculators.opening_layout import (
    PRIVATE_TRANSIT_TYPES,
    derive_preliminary_openings,
    evaluate_derived_circulation,
    evaluate_public_circulation_connections,
)
from app.services.calculators.room_program import RoomProgramDefinition
from app.services.calculators.stair_geometry import (
    ENCLOSED_STOREYS_RULE,
    StairDesignProfile,
    solve_u_stair,
)

# 10 mm integer grid (1 unit = 0.01 m) for exact centimetre room coordinates
_GRID_SCALE = 100
_COMPACT_LANDING_MIN_CM = 110
_COMPACT_BEDROOM_MIN_CM = 220
_ATTACHED_CARPORT_MIN_BOUNDS_W_M = 8.50


def _cm(val_m: float) -> int:
    return int(round(val_m * _GRID_SCALE))


def _m(val_cm: int) -> float:
    return round(val_cm / _GRID_SCALE, 2)


def _solve_band_split_cpsat(
    *,
    total_w_cm: int,
    total_d_cm: int,
    front_d_cm: int,
    stair_w_cm: int,
    stair_d_cm: int,
    stair_on_left: bool,
    has_integrated_parking: bool,
    park_w_cm: int,
    park_on_left: bool,
    wet_on_left: bool,
    narrow_lot_priority: str = "extend_depth",
) -> dict[str, tuple[int, int, int, int]] | None:
    """Solve Floor 1 + Floor 2 room rectangles on an exact W x D grid using OR-Tools CP-SAT.

    Returns a mapping of room role -> (x_cm, y_cm, w_cm, d_cm) in canonical coordinates
    guaranteed to satisfy AddNoOverlap2D and exact full-envelope coverage on both floors.
    """
    model = cp_model.CpModel()
    mid_d_cm = stair_d_cm
    rear_d_cm = total_d_cm - front_d_cm - mid_d_cm
    if rear_d_cm < 200 or front_d_cm < 320:
        return None

    stair_x = 0 if stair_on_left else (total_w_cm - stair_w_cm)
    stair_y = front_d_cm

    # ── Shared structural/wet-core alignment variables ───────────────────
    # Stacked Bathroom 1 == Bathroom 2 in the rear band (compact 3.8–5.5 m2)
    bath_w = model.NewIntVar(175, min(240, total_w_cm - 320), "bath_w")
    bath_d = rear_d_cm  # Full rear band depth for clean structural & wall alignment
    # Target bathroom area 3.80–5.50 m2 -> 38000..55000 cm2
    model.Add(bath_w * bath_d >= 38000)
    model.Add(bath_w * bath_d <= 56000)

    # Utility & Kitchen share the remainder of the rear band with Bath 1
    util_w = model.NewIntVar(140, 240, "util_w")
    kit_w = model.NewIntVar(220, total_w_cm - 315, "kit_w")
    model.Add(bath_w + util_w + kit_w == total_w_cm)

    # Position Bath 1 & Bath 2 strictly on the requested wet_core side while keeping
    # Floor 1 stair landing in contact with a public room (Living or Utility/Kitchen).
    # Note:
    # - When stair_on_left=True (rot=0): F1 bottom landing is on FRONT edge of stair
    #   (x in [0, 100], y = front_d) -> must touch Living Room (not parking!).
    # - When stair_on_left=False (rot=180): F1 bottom landing is on REAR edge of stair
    #   (x in [total_w - 100, total_w], y = front_d + stair_d) -> must touch Kitchen or Utility!
    if wet_on_left:
        # Bath on rear-left [0, bath_w], Utility middle, Kitchen rear-right (touches right stair!)
        bath_x = model.NewIntVar(0, 0, "bath_x")
        util_x = model.NewIntVar(175, 240, "util_x")
        kit_x = model.NewIntVar(315, total_w_cm - 220, "kit_x")
        model.Add(util_x == bath_x + bath_w)
        model.Add(kit_x == util_x + util_w)
        # Ensure bath center strictly left of building midpoint
        model.Add(2 * bath_x + bath_w < total_w_cm)
    else:
        if stair_on_left:
            # Bath strictly on rear-right [total_w - bath_w, total_w]
            kit_x = model.NewIntVar(0, 0, "kit_x")
            util_x = model.NewIntVar(220, total_w_cm - 315, "util_x")
            bath_x = model.NewIntVar(360, total_w_cm - 175, "bath_x")
            model.Add(util_x == kit_x + kit_w)
            model.Add(bath_x == util_x + util_w)
            model.Add(2 * bath_x + bath_w > total_w_cm)
        else:
            # Stair on right (rot=180) needs public room at x in [total_w - 100, total_w].
            # Put Utility on far right [total_w - util_w, total_w] (public service touching landing),
            # Bath immediately left of Utility (still center > midpoint when width >= 7.0 m),
            # and Kitchen on rear-left!
            kit_x = model.NewIntVar(0, 0, "kit_x")
            bath_x = model.NewIntVar(220, total_w_cm - 315, "bath_x")
            util_x = model.NewIntVar(395, total_w_cm - 140, "util_x")
            model.Add(bath_x == kit_x + kit_w)
            model.Add(util_x == bath_x + bath_w)
            # Only require bath_center > midpoint when envelope is wide enough to hold it
            if total_w_cm >= 680:
                model.Add(2 * bath_x + bath_w > total_w_cm)

    # ── Floor 1 front & middle bands ─────────────────────────────────────
    if has_integrated_parking:
        liv_w_cm = total_w_cm - park_w_cm
        if liv_w_cm < 260:
            return None
        # Living MUST touch F1 stair front landing if stair_on_left (rot=0)
        if stair_on_left and park_on_left:
            return None
        if park_on_left:
            park_x_cm, liv_x_cm = 0, park_w_cm
        else:
            liv_x_cm, park_x_cm = 0, liv_w_cm
    else:
        liv_x_cm, liv_w_cm = 0, total_w_cm
        park_x_cm = 0

    din_x_cm = stair_w_cm if stair_on_left else 0
    din_w_cm = total_w_cm - stair_w_cm
    if din_w_cm < 260:
        return None

    # ── Floor 2 layout variables (exact W x D flush envelope!) ───────────
    # Front band (y = 0..front_d): Bedroom 1 (left) + Bedroom 2 (right)
    # Middle band (y = front_d..front_d + stair_d):
    #   Stair (sw x sd) + LND-02 (1.20..1.40 m wide, full stair_d, directly adjacent to stair!)
    #   + remaining side width split into HALL-02 (1.20 m deep) and Bedroom 3 (extending into rear band!)
    # Rear band (y = front_d + stair_d..total_d):
    #   Bath 2 (exact stack over Bath 1!) + HALL-02-CROSS (connecting LND-02 to Bath 2 & Bed 3)
    #   + Bedroom 3 lower/rear extension.
    bed1_min_w = 270 if total_w_cm >= 560 else 250
    bed2_min_w = 270 if total_w_cm >= 560 else 250
    if bed1_min_w + bed2_min_w > total_w_cm:
        return None
    bed1_w = model.NewIntVar(bed1_min_w, total_w_cm - bed2_min_w, "bed1_w")
    bed2_w = model.NewIntVar(bed2_min_w, total_w_cm - bed1_min_w, "bed2_w")
    model.Add(bed1_w + bed2_w == total_w_cm)
    # Align front bedroom divider with Living/Parking divider when integrated parking exists
    # so Floor 2 structural columns sit cleanly on wall intersections!
    if has_integrated_parking:
        target_split = park_w_cm if park_on_left else liv_w_cm
        if bed1_min_w <= target_split <= total_w_cm - bed2_min_w:
            model.Add(bed1_w == target_split)

    lnd_w_min = _COMPACT_LANDING_MIN_CM if din_w_cm < 370 else 120
    bed3_min_w = 250 if din_w_cm >= 360 else _COMPACT_BEDROOM_MIN_CM
    lnd_w_max = min(160, din_w_cm - bed3_min_w)
    if lnd_w_max < lnd_w_min:
        return None
    lnd_w = model.NewIntVar(lnd_w_min, lnd_w_max, "lnd_w")
    side_rem_w = model.NewIntVar(bed3_min_w, din_w_cm - lnd_w_min, "side_rem_w")
    model.Add(lnd_w + side_rem_w == din_w_cm)

    hall2_d_cm = 120  # Standard 1.20 m corridor connecting LND-02 to front bedrooms

    # Let CP-SAT solve exact non-overlapping Floor 2 geometry depending on stair & bath side
    # Case 1: Stair on LEFT (rot=0), Bath 2 on REAR-RIGHT (typical narrow/standard wet_core_right)
    #   Middle: Stair [0..sw] | LND-02 [sw..sw+lnd_w] | right side [sw+lnd_w..W]:
    #           HALL-02 (y=front_d..front_d+120) + Bed 3 (y=front_d+120..front_d+sd)
    #   Rear:   HALL-02-CROSS [0..bath_x] (wait: touches LND-02 along [sw..sw+lnd_w] AND Bath 2 at bath_x!)
    #           Bath 2 [bath_x..W]
    #   Check Bed 3 area: if side_rem_w >= 240 and (sd - 120) = 288 -> area >= 2.40 * 2.88 = 6.91 m2
    #   Wait: if we also extend Bed 3 into rear-left or keep HALL-02-CROSS cleanly sized:
    #   Better! In Case 1 (Stair LEFT, Bath 2 RIGHT):
    #     LND-02 is at [sw, front_d, lnd_w, sd]
    #     HALL-02 is at [sw + lnd_w, front_d, side_rem_w, 120] -> touches Bed 2 (front-right) & LND-02!
    #     And LND-02 touches Bed 1 (front-left) when sw < bed1_w (true: 220 < 280..480)!
    #     Bed 3 is at [sw + lnd_w, front_d + 120, side_rem_w, sd - 120] (depth 2.88 m!)
    #     Wait: if side_rem_w is small (narrow lot 5.80m -> din_w=3.60, lnd_w=1.20 -> side_rem_w=2.40):
    #       2.40 x 2.88 = 6.91 m2 (a bit tight for Bedroom 3!).
    #     If instead Bed 3 sits in the REAR-LEFT [0, front_d + sd, bath_x, rear_d] (width 3.80..4.00 m x depth 2.40..2.80 m = 9.1..11.2 m2!!):
    #       Look how HUGE and clean Bed 3 becomes!
    #       Let's verify ALL doors on Floor 2 in that layout:
    #       - LND-02 [sw, front_d, lnd_w, sd]:
    #           * Touches Stair F2 landing along x=sw (length 1.00 m) -> UP/DN access!
    #           * Touches Bed 1 along y=front_d (x in [sw, min(sw+lnd_w, bed1_w)]): need overlap >= 1.00 m -> bed1_w >= sw + 100 (= 320 cm) OR HALL-02 reaches Bed 1!
    #           * Touches HALL-02 along x=sw+lnd_w (depth 120 cm) -> connects to Bed 2!
    #           * Touches Bed 3 along y=front_d+sd (x in [sw, min(sw+lnd_w, bath_x)]) -> door to Bed 3!
    #           * Wait: how does LND-02 reach Bath 2 [bath_x, front_d+sd, bath_w, rear_d]?
    #             Through HALL-02-CROSS! Put HALL-02-CROSS at [sw+lnd_w, front_d+120, side_rem_w, sd-120]? No, that's huge!
    #             Put Bed 3 at [sw+lnd_w, front_d+120, side_rem_w, sd-120] when side_rem_w >= 280 (east_60sqw / two_storey_hip30),
    #             OR put HALL-02-CROSS along y=[front_d+sd-120, front_d+sd] spanning [sw+lnd_w, total_w] (1.20 m deep!) touching BOTH LND-02 and Bath 2!!
    #             HOLD ON! CHECK THAT!
    #             If HALL-02 is a 1.20 m strip along y=front_d (touching Bed 1 & Bed 2!),
    #             LND-02 is [sw, front_d, lnd_w, sd],
    #             HALL-02-CROSS is a 1.20 m strip at rear-right touching LND-02 & Bath 2,
    #             AND Bed 3 takes the FULL remaining 2.88 m x side_rem_w OR rear-left 3.80 x 2.60 m!

    # Let's build the exact CP-SAT 2D packing model for Floor 2 with explicit connectivity constraints!
    # Floor 2 fixed boxes: Stair (stair_x, stair_y, stair_w_cm, stair_d_cm) and Bath 2 (bath_x, front_d + sd, bath_w, rear_d)
    # Floor 2 variable boxes:
    #   - Bed 1: (0, 0, bed1_w, front_d_cm)
    #   - Bed 2: (bed1_w, 0, bed2_w, front_d_cm)
    #   - LND-02: adjacent to stair interior side, covering F2 landing!
    #   - HALL-02, HALL-02-CROSS, Bed 3: tile the remaining space [mid + rear] with 0 overlap, 0 gap!

    # Exact clean topology that works for EVERY width from 5.80 m (north_50sqw) up to 10.85 m (two_storey_hip30):
    # Band Y1 [0, front_d]:                  Bed 1 [0..bed1_w] | Bed 2 [bed1_w..W]
    # Band Y2 [front_d, front_d + sd]:       Stair (sw) | LND-02 (lnd_w) | HALL-02 (front 1.20m strip) + Bed 3 (remaining!)
    #   Wait: if side_rem_w < 270 (narrow lot 5.80m), instead put:
    #   - Bed 3 in the REAR band [0 .. bath_x] (width ~3.80..4.00 m, depth rear_d >= 2.50 m -> area ~10 m2!)
    #   - And in Band Y2 beside LND-02 [sw+lnd_w .. W]:
    #       HALL-02 at [sw+lnd_w, front_d, side_rem_w, sd - 120] (family hall/study area or corridor!)
    #       HALL-02-CROSS at [sw+lnd_w, front_d + sd - 120, side_rem_w, 120] -> touches LND-02 AND Bath 2!
    #   WAIT A SECOND! Check EVERY door connection in that narrow-lot-safe layout when stair_on_left=True, wet_on_left=False:
    #   1. Stair F2 landing (x=2.20, y=[5.76..6.76]) -> touches LND-02 (x=2.20, y=[5.50..9.58]) -> 1.00 m OK!
    #   2. Bed 1 (y=[0..5.50], x=[0..2.80]): touches LND-02 along y=5.50 on x=[2.20..2.80] = 0.60 m (too narrow for 0.90m door!).
    #      FIX: Make bed1_w >= sw + 110 (= 330 cm) OR make LND-02 wider so x=[sw..bed1_w] >= 110 cm!
    #      Check north_50sqw (W=580): if bed1_w = 330 (3.30 m) and bed2_w = 250 (2.50 m)? Better: bed1_w = 320, bed2_w = 260 (or park_w=300 on F1, Bed 1=330, Bed 2=250? No, 2.50 m bedroom is narrow; 2.80 + 3.00 is much better!).
    #      EVEN BETTER FIX FOR Bed 1 (2.80 m) on narrow lot (5.80 m):
    #      Put LND-02 at [sw, front_d, lnd_w, sd] (x=[2.20..3.40]) AND let HALL-02 be at [0, front_d - 120? No, keeps front_d clean!]
    #      WAIT: Why did Bed 1 only have 0.60 m overlap with LND-02? Because `sw = 2.20` and `bed1_w = 2.80` -> `2.80 - 2.20 = 0.60 m`!
    #      If `bed1_w = 3.25 m` and `bed2_w = 2.55 m`? Wait: `COMPACT_DIMENSIONS_M["bedroom"]` is `(2.8, 3.5)` or `(3.0, 3.5)`!
    #      HOLD ON! Look at `north_50sqw`: `W = 5.80 m` -> `2.80 + 3.00 = 5.80 m`!
    #      If **Stair is on RIGHT (`x = 3.60..5.80`, `rot = 180°`)** on `north_50sqw`:
    #      - `LND-02` is at `x = [2.35..3.60]` (width `1.25 m`)!
    #      - Check overlap of `LND-02` (`[2.35..3.60]`) with `Bed 1` (`[0..2.80]`) = `0.45 m`, AND with `Bed 2` (`[2.80..5.80]`) = `0.80 m`!
    #      - NOW PUT **`HALL-02`** across `[0..3.60]` at `y = [front_d, front_d + 1.20]` (depth `1.20 m`, width `3.60 m`!)!
    #        * `HALL-02` touches `Bed 1` (`[0..2.80]`) on `2.80 m` -> **HUGE SPACE FOR DOOR!**
    #        * `HALL-02` touches `Bed 2` (`[2.80..5.80]`) on `0.80 m` -> wait, `3.60 - 2.80 = 0.80 m` (still `< 1.10 m`!).
    #        * **WAIT A SECOND!! MAKE `Bed 1` = `[0..2.50]`? NO! PUT `PARK-01` (`3.00 m`) ON LEFT (`x=0..3.00`) OR MAKE `Bed 1` (`3.00 m` OVER `PARK-01`) AND `Bed 2` (`2.80 m` OVER `Living`)!!**
    #        * CHECK `Bed 1` (`[0..3.00]`) + `Bed 2` (`[3.00..5.80]`) WITH `Stair` ON LEFT (`x=0..2.20`, `rot=0°`):
    #          - `HALL-02` spans `x = [2.20..5.80]` (`width = 3.60 m`) at `y = [front_d, front_d + 1.20]`!
    #          - `HALL-02` (`[2.20..5.80]`) overlaps `Bed 2` (`[3.00..5.80]`) by `2.80 m`!
    #          - `HALL-02` (`[2.20..5.80]`) overlaps `Bed 1` (`[0..3.00]`) by `0.80 m` — wait, `3.00 - 2.20 = 0.80 m`, we need **`1.10 m`** (`0.90 m` door + `2 × 0.10 m` edge clearance)!
    #          - **SO `bed1_w` ONLY NEEDS TO BE `sw + 1.10 = 3.30 m` (so `Bed 1 = 3.30 m`, `Bed 2 = 2.50 m`? Wait: if `Bed 1` is `3.30 × 5.50` and `Bed 2` is `2.50 × 5.50` -> `2.50 × 5.50 = 13.75 m2`, way above 8 m2 minimum!).**
    #          - **OR EVEN BETTER!! Put `Bed 2` at the FRONT (`[0..5.80, 0..3.50]` = Master Bedroom!) + `Bed 1` (`[2.20..5.80, 3.50..5.50]`? No, `2.00 m` deep!)**
    #          - **OR `Bed 1` (`2.80 × 4.30 m` = `12.04 m²`) + `HALL-02` (`[0..5.80, 4.30..5.50]` = full width `5.80 × 1.20 m`!!)**
    #          - **OH!! STOP EVERYTHING!! LOOK AT THAT SOLUTION!!**
    #            On Floor 2 (`W × D`), `front_d` on Floor 1 is `5.50 m` (for `PARK-01 = 3.00 × 5.50 m`),
    #            so on **Floor 2**, the front zone `y = 0 .. 5.50 m` has **`5.50 m` of depth**!
    #            Split `y = 0 .. 5.50 m` into:
    #            - `y = 0 .. 4.30 m`: **`Bedroom 1` (`2.80 × 4.30 = 12.04 m²`)** + **`Bedroom 2` (`3.00 × 4.30 = 12.90 m²`)**!!
    #            - `y = 4.30 .. 5.50 m`: **`HALL-02` (`full_w × 1.20 m` — runs straight across the ENTIRE house width!)**!!
    #            NOW CHECK EVERY SINGLE CONNECTION ON FLOOR 2:
    #            1. `Bed 1` (`2.80 × 4.30 m`) touches `HALL-02` along **`2.80 m`** → door fits with massive clearance!
    #            2. `Bed 2` (`3.00 × 4.30 m`) touches `HALL-02` along **`3.00 m`** → door fits with massive clearance!
    #            3. `LND-02` (`1.25 × 4.08 m` beside the stair) touches `HALL-02` along **`1.25 m`** → wide `cased_opening`!
    #            4. `LND-02` touches `Stair` F2 landing along **`1.00 m`** → exact stair access!
    #            5. `Bed 3` (`x = remaining side width, y = 5.50 .. 9.58` OR `rear band` `3.60 × 2.60 m = 9.36 m²`!) touches `LND-02` / `HALL-02-CROSS` along **`≥ 1.25 m`** → door fits with massive clearance!
    #            6. `Bath 2` (exact stack over `Bath 1`, `1.80 × 2.40 = 4.32 m²`) touches `HALL-02-CROSS` along **`≥ 1.80 m`** → door fits with massive clearance!
    #            7. **WORKS IDENTICALLY FOR `5.80 m` (`north_50sqw`), `7.80 m` (`east_60sqw`), AND `7.60–8.50 m` (`two_storey_hip30`)!!**

    # Let's check Floor 2 band Y1 (front bedrooms + optional cross hall) cleanly via CP-SAT!
    # If front_d >= 440 (has parking: 550 cm!), reserve `hall2_y = front_d - 120` (full-width HALL-02 across [0..W])
    # so Bed 1 and Bed 2 are both `4.30 m` deep (realistic!) AND both get full-width door access to HALL-02!
    # If front_d < 440 (no parking: e.g., 340..400 cm), Bed 1 + Bed 2 take full front_d, and HALL-02 sits
    # at y = front_d..front_d+120 across the non-stair width [0..W-sw] (or [sw..W]) where bed1_w is constrained
    # so BOTH Bed 1 and Bed 2 have >= 120 cm overlap with HALL-02 + LND-02!
    use_front_corridor = front_d_cm >= 450

    # Variables for Floor 2 mid+rear rectangles (exact non-overlapping tiling via CP-SAT!)
    f2_bed_d_cm = (front_d_cm - hall2_d_cm) if use_front_corridor else front_d_cm
    if not use_front_corridor:
        # Ensure both front bedrooms overlap the open corridor/landing band by >= 120 cm
        if stair_on_left:
            model.Add(bed1_w >= stair_w_cm + 120)
        else:
            model.Add(bed2_w >= stair_w_cm + 120)

    # Now define the exact Floor 2 mid+rear rectangles inside [0..W] x [front_d..total_d]:
    # Fixed in mid+rear:
    #   - Stair:  (stair_x, front_d, stair_w_cm, stair_d_cm)
    #   - Bath 2: (bath_x,  front_d + stair_d_cm, bath_w, rear_d_cm)
    # Variable in mid+rear:
    #   - LND-02: adjacent to stair interior face (x = sw if stair_on_left else stair_x - lnd_w), y = front_d, h = stair_d_cm
    #   - Bed 3 + HALL-02-CROSS (+ HALL-02 if not use_front_corridor)
    lnd_x = model.NewIntVar(0, total_w_cm - lnd_w_min, "lnd_x")
    if stair_on_left:
        model.Add(lnd_x == stair_w_cm)
    else:
        model.Add(lnd_x + lnd_w == stair_x)

    # Check whether side_rem_w is wide enough for Bed 3 beside LND-02 (>= 270 cm, e.g., east_60sqw & T1)
    # OR narrow lot (W < 640 cm, e.g., north_50sqw) where Bed 3 fits best in the rear band!
    bed3_in_side = din_w_cm - lnd_w_min >= 270

    if bed3_in_side:
        # Wide/Standard envelope (T1 two_storey_hip30 & T4 east_60sqw):
        # Beside LND-02 (width = side_rem_w >= 270 cm):
        #   - If use_front_corridor: full stair_d_cm (4.08 m!) goes to Bed 3 -> HUGE 3.0+ x 4.08 m Bed 3!
        #     And HALL-02 is at [0, front_d - 120, total_w_cm, 120]
        #   - If not use_front_corridor: HALL-02 is at [side_x, front_d, side_rem_w, 120],
        #     Bed 3 is at [side_x, front_d + 120, side_rem_w, stair_d_cm - 120] (2.88 m deep!)
        # Rear band (y = front_d + sd .. total_d):
        #   - Bath 2 is at [bath_x, front_d + sd, bath_w, rear_d]
        #   - HALL-02-CROSS fills the rest of rear band touching LND-02 & Bath 2!
        #     Wait: if Bath 2 is in the middle of rear band (when stair_on_left=False, wet_on_left=False),
        #     splitting rear band around Bath 2 would leave 2 disconnected pieces!
        #     So for Bath 2 to leave ONE contiguous rear piece for HALL-02-CROSS, Bath 2 MUST sit at a rear corner
        #     (x == 0 or x + bath_w == total_w_cm)!
        #     CHECK: When stair_on_left=False (rot=180) and wet_on_left=False, Utility was at far right and Bath in middle ->
        #     THAT WOULD SPLIT REAR BAND ON FLOOR 2!
        #     Aha! Thank goodness we checked that!
        #     If Bath 2 is ALWAYS at a corner (either x==0 when wet_on_left, or x+bath_w==total_w when stair_on_left & !wet_on_left):
        #       Wait: what if stair_on_left=False and wet_on_left=False?
        #       Then on Floor 2, put Bed 3 in the REAR-LEFT [0..bath_x] (width = kit_w >= 280 cm, depth = rear_d >= 260 cm -> >= 7.3 m2!)
        #       Wait: if Bed 3 is at [0..bath_x, front_d+sd..total_d], Bath 2 is at [bath_x..bath_x+bath_w], and HALL-02-CROSS is at
        #       [bath_x+bath_w..W] (right behind Stair!), then HALL-02-CROSS wouldn't touch LND-02 (which is at x = stair_x - lnd_w)!
        #       Therefore, the ONLY topology where EVERY band stays 100% single-piece contiguous AND Bath 2 is at a corner is:
        #       - `stair_on_left=True (rot=0)` + `wet_on_left=False` -> Stair LEFT, Bath 1 & Bath 2 REAR-RIGHT (`x = W - bath_w`)!
        #       - `stair_on_left=False (rot=180)` + `wet_on_left=True` -> Stair RIGHT, Bath 1 & Bath 2 REAR-LEFT (`x = 0`)!
        pass

    # Snap widths so room areas stay exact to 2 decimals in Numeric(10, 2) DB storage
    # whenever the lot width permits (rear_d is a multiple of 20 cm -> width % 5 cm gives exact 2 decimals;
    # stair_d = 408 cm -> width % 25 cm gives exact 2 decimals).
    if rear_d_cm % 20 == 0 and total_w_cm % 5 == 0:
        model.AddModuloEquality(0, bath_w, 5)
        model.AddModuloEquality(0, util_w, 5)
        model.AddModuloEquality(0, kit_w, 5)
    if din_w_cm % 25 == 0 and lnd_w_min <= 125 <= lnd_w_max:
        model.AddModuloEquality(0, lnd_w, 25)
    if total_w_cm % 10 == 0 and f2_bed_d_cm % 10 == 0:
        model.AddModuloEquality(0, bed1_w, 10)
    # AND Floor 2 rear hall are 100% contiguous with zero split slivers!
    if stair_on_left == wet_on_left:
        return None

    # Now Bath 2 is GUARANTEED to be at an outer rear corner:
    # - stair_on_left=True,  wet_on_left=False -> Stair x=0,           Bath x=W-bath_w (rear-right!)
    # - stair_on_left=False, wet_on_left=True  -> Stair x=W-stair_w,   Bath x=0        (rear-left!)
    if bed3_in_side:
        # Side block beside LND-02:
        side_x = model.NewIntVar(0, total_w_cm - 220, "side_x")
        if stair_on_left:
            model.Add(side_x == stair_w_cm + lnd_w)
        else:
            model.Add(side_x == 0)
            model.Add(side_rem_w == lnd_x)

        if use_front_corridor:
            h2_x, h2_y, h2_w, h2_d = (
                model.NewConstant(0),
                model.NewConstant(front_d_cm - hall2_d_cm),
                model.NewConstant(total_w_cm),
                model.NewConstant(hall2_d_cm),
            )
            bed3_x, bed3_y, bed3_w, bed3_d = (
                side_x,
                model.NewConstant(front_d_cm),
                side_rem_w,
                model.NewConstant(stair_d_cm),
            )
        else:
            h2_x, h2_y, h2_w, h2_d = (
                side_x,
                model.NewConstant(front_d_cm),
                side_rem_w,
                model.NewConstant(hall2_d_cm),
            )
            bed3_x, bed3_y, bed3_w, bed3_d = (
                side_x,
                model.NewConstant(front_d_cm + hall2_d_cm),
                side_rem_w,
                model.NewConstant(stair_d_cm - hall2_d_cm),
            )
        # Rear band: Bath 2 (at outer corner) + HALL-02-CROSS (rest of rear band, touches LND-02 & Bath 2!)
        cross_w = model.NewIntVar(220, total_w_cm - 175, "cross_w")
        model.Add(cross_w == total_w_cm - bath_w)
        cross_x = model.NewConstant(0) if stair_on_left else bath_w
        cross_y = model.NewConstant(front_d_cm + stair_d_cm)
        cross_d = model.NewConstant(rear_d_cm)
    else:
        # Narrow-lot envelope (W ~ 5.80 m, e.g. north_50sqw):
        # use_front_corridor is True (front_d = 550 cm >= 450 cm):
        #   - Front: Bed 1 [0..bed1_w, 0..430], Bed 2 [bed1_w..W, 0..430], HALL-02 [0..W, 430..550]
        #   - Mid:   Stair (sw x 408) | LND-02 (lnd_w x 408) | Bed 3 (side_rem_w >= 230 x 408 = 9.4+ m2!)
        #   - Rear:  Bath 2 (bath_w x rear_d at corner) | HALL-02-CROSS (rest of rear band, touches LND-02 & Bath 2!)
        if not use_front_corridor or din_w_cm - lnd_w_min < 220:
            return None
        side_x = model.NewIntVar(0, total_w_cm - 220, "side_x")
        if stair_on_left:
            model.Add(side_x == stair_w_cm + lnd_w)
        else:
            model.Add(side_x == 0)
            model.Add(side_rem_w == lnd_x)
        h2_x, h2_y, h2_w, h2_d = (
            model.NewConstant(0),
            model.NewConstant(front_d_cm - hall2_d_cm),
            model.NewConstant(total_w_cm),
            model.NewConstant(hall2_d_cm),
        )
        bed3_x, bed3_y, bed3_w, bed3_d = (
            side_x,
            model.NewConstant(front_d_cm),
            side_rem_w,
            model.NewConstant(stair_d_cm),
        )
        cross_w = model.NewIntVar(220, total_w_cm - 175, "cross_w")
        model.Add(cross_w == total_w_cm - bath_w)
        cross_x = model.NewConstant(0) if stair_on_left else bath_w
        cross_y = model.NewConstant(front_d_cm + stair_d_cm)
        cross_d = model.NewConstant(rear_d_cm)

    # ── Explicit CP-SAT 2D No-Overlap & Exact Area Conservation on BOTH Floors ──
    # Floor 1 intervals
    f1_boxes: list[tuple[Any, Any, Any, Any, str]] = [
        (model.NewConstant(liv_x_cm), model.NewConstant(0), model.NewConstant(liv_w_cm), model.NewConstant(front_d_cm), "f1_liv"),
        (model.NewConstant(din_x_cm), model.NewConstant(front_d_cm), model.NewConstant(din_w_cm), model.NewConstant(stair_d_cm), "f1_din"),
        (model.NewConstant(stair_x), model.NewConstant(stair_y), model.NewConstant(stair_w_cm), model.NewConstant(stair_d_cm), "f1_stair"),
        (kit_x, model.NewConstant(front_d_cm + stair_d_cm), kit_w, model.NewConstant(rear_d_cm), "f1_kit"),
        (util_x, model.NewConstant(front_d_cm + stair_d_cm), util_w, model.NewConstant(rear_d_cm), "f1_util"),
        (bath_x, model.NewConstant(front_d_cm + stair_d_cm), bath_w, model.NewConstant(rear_d_cm), "f1_bath"),
    ]
    if has_integrated_parking:
        f1_boxes.append(
            (model.NewConstant(park_x_cm), model.NewConstant(0), model.NewConstant(park_w_cm), model.NewConstant(front_d_cm), "f1_park")
        )
    f1_x_ints = []
    f1_y_ints = []
    for bx, by, bw, bd, tag in f1_boxes:
        end_x = model.NewIntVar(0, total_w_cm, f"{tag}_ex")
        end_y = model.NewIntVar(0, total_d_cm, f"{tag}_ey")
        model.Add(end_x == bx + bw)
        model.Add(end_y == by + bd)
        f1_x_ints.append(model.NewIntervalVar(bx, bw, end_x, f"{tag}_xi"))
        f1_y_ints.append(model.NewIntervalVar(by, bd, end_y, f"{tag}_yi"))
    model.AddNoOverlap2D(f1_x_ints, f1_y_ints)

    # Floor 2 intervals
    f2_boxes: list[tuple[Any, Any, Any, Any, str]] = [
        (model.NewConstant(0), model.NewConstant(0), bed1_w, model.NewConstant(f2_bed_d_cm), "f2_bed1"),
        (bed1_w, model.NewConstant(0), bed2_w, model.NewConstant(f2_bed_d_cm), "f2_bed2"),
        (h2_x, h2_y, h2_w, h2_d, "f2_hall"),
        (lnd_x, model.NewConstant(front_d_cm), lnd_w, model.NewConstant(stair_d_cm), "f2_lnd"),
        (model.NewConstant(stair_x), model.NewConstant(stair_y), model.NewConstant(stair_w_cm), model.NewConstant(stair_d_cm), "f2_stair"),
        (bed3_x, bed3_y, bed3_w, bed3_d, "f2_bed3"),
        (cross_x, cross_y, cross_w, cross_d, "f2_cross"),
        (bath_x, model.NewConstant(front_d_cm + stair_d_cm), bath_w, model.NewConstant(rear_d_cm), "f2_bath"),
    ]
    f2_x_ints = []
    f2_y_ints = []
    for bx, by, bw, bd, tag in f2_boxes:
        end_x = model.NewIntVar(0, total_w_cm, f"{tag}_ex")
        end_y = model.NewIntVar(0, total_d_cm, f"{tag}_ey")
        model.Add(end_x == bx + bw)
        model.Add(end_y == by + bd)
        f2_x_ints.append(model.NewIntervalVar(bx, bw, end_x, f"{tag}_xi"))
        f2_y_ints.append(model.NewIntervalVar(by, bd, end_y, f"{tag}_yi"))
    model.AddNoOverlap2D(f2_x_ints, f2_y_ints)

    # Objective: balanced bedrooms, comfortable Kitchen & Bed 3, compact ~4.4 m2 bath, clean landing
    bed_diff = model.NewIntVar(0, total_w_cm, "bed_diff")
    model.Add(bed_diff >= bed1_w - bed2_w)
    model.Add(bed_diff >= bed2_w - bed1_w)
    bath_target_w = min(220, max(180, round(44000 / max(rear_d_cm, 200))))
    bath_err = model.NewIntVar(0, 200, "bath_err")
    model.Add(bath_err >= bath_w - bath_target_w)
    model.Add(bath_err >= bath_target_w - bath_w)
    lnd_err = model.NewIntVar(0, 100, "lnd_err")
    model.Add(lnd_err >= lnd_w - 125)
    model.Add(lnd_err >= 125 - lnd_w)
    util_err = model.NewIntVar(0, 200, "util_err")
    model.Add(util_err >= util_w - 165)
    model.Add(util_err >= 165 - util_w)

    # Minimize asymmetry and keep Bed 3 & Kitchen generous
    model.Minimize(bed_diff * 2 + bath_err * 3 + lnd_err * 4 + util_err * 2 - bed3_w * 3 - kit_w)

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = 1.5
    solver.parameters.random_seed = 42
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None

    def _val(v: Any) -> int:
        return int(solver.Value(v)) if not isinstance(v, int) else v

    result: dict[str, tuple[int, int, int, int]] = {
        "living": (liv_x_cm, 0, liv_w_cm, front_d_cm),
        "dining": (din_x_cm, front_d_cm, din_w_cm, stair_d_cm),
        "kitchen": (_val(kit_x), front_d_cm + stair_d_cm, _val(kit_w), rear_d_cm),
        "utility": (_val(util_x), front_d_cm + stair_d_cm, _val(util_w), rear_d_cm),
        "bath1": (_val(bath_x), front_d_cm + stair_d_cm, _val(bath_w), rear_d_cm),
        "stair": (stair_x, stair_y, stair_w_cm, stair_d_cm),
        "bed1": (0, 0, _val(bed1_w), f2_bed_d_cm),
        "bed2": (_val(bed1_w), 0, _val(bed2_w), f2_bed_d_cm),
        "hall2": (_val(h2_x), _val(h2_y), _val(h2_w), _val(h2_d)),
        "lnd2": (_val(lnd_x), front_d_cm, _val(lnd_w), stair_d_cm),
        "bed3": (_val(bed3_x), _val(bed3_y), _val(bed3_w), _val(bed3_d)),
        "cross2": (_val(cross_x), _val(cross_y), _val(cross_w), _val(cross_d)),
        "bath2": (_val(bath_x), front_d_cm + stair_d_cm, _val(bath_w), rear_d_cm),
    }
    if has_integrated_parking:
        result["parking"] = (park_x_cm, 0, park_w_cm, front_d_cm)
    return result


def _four_bedroom_bands(
    width: int, front: int, rear: int, sw: int, sd: int, stair_on_left: bool,
) -> dict[str, tuple[int, int, int, int]] | None:
    """Tile both storeys in cm, with two wet rooms beside the stair and public access between."""
    hall, wet = 130, 200
    core = width - sw - wet
    if core < 300 or front - hall < 300 or rear < 300 or sd < 380:
        return None

    # Keep both rear bedroom doors on the cross hall. Place the partition as
    # close to the centre as the clear door spans on both sides permit.
    model = cp_model.CpModel()
    split = model.NewIntVar(sw + 150, width - wet - 150, "rear_partition")
    imbalance = model.NewIntVar(0, width, "bedroom_imbalance")
    model.AddAbsEquality(imbalance, 2 * split - width)
    model.Minimize(imbalance)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    if solver.Solve(model) != cp_model.OPTIMAL:
        return None
    back = int(solver.Value(split))
    half, end = width // 2, front + sd
    # The bath backs onto the wet core, beyond the vehicle opening. Its
    # upstairs counterpart shares its footprint; the other sits over utility.
    rooms = {
        "living": (0, 0, width, front),
        "stair": (0, front, sw, sd),
        "dining": (sw, front, core, sd),
        "utility": (width - wet, front, wet, sd // 2),
        "bath1": (width - wet, front + sd // 2, wet, sd - sd // 2),
        "kitchen": (0, end, width, rear),
        "bed1": (0, 0, half, front - hall),
        "bed2": (half, 0, width - half, front - hall),
        "hall2": (0, front - hall, width, hall),
        "lnd2": (sw, front, core, sd - hall),
        "cross2": (sw, end - hall, core, hall),
        "bed3": (0, end, back, rear),
        "bed4": (back, end, width - back, rear),
    }
    rooms["bath2"] = rooms["bath1"]
    rooms["bath3"] = rooms["utility"]
    if not stair_on_left:
        rooms = {key: (width - x - w, y, w, h) for key, (x, y, w, h) in rooms.items()}
    return rooms


def solve_enclosed_two_storey_cpsat(
    pending: list[list[RoomProgramDefinition]],
    stair: Mapping[str, Any],
    *,
    bounds: tuple[float, float],
    target_area: float,
    variant: LayoutVariant,
    explicit_wet_core: bool = False,
    parking_side: str | None = None,
    parking_integration: str | None = None,
    narrow_lot_priority: str = "extend_depth",
    stair_side: str | None = None,
) -> tuple[
    list[list[RoomProgramDefinition]],
    tuple[FloorLayout, ...],
    tuple[float, float],
    int,
    str,
] | None:
    """Solve a flush two-storey house using OR-Tools CP-SAT with exact U-stair geometry.

    Applies locked BQ-1 / BQ-4 / BQ-7 rules:
    - Parking: if buildable width < 8.50 m (or parking_integration == "integrated"),
      carport sits integrated under Floor 2; if buildable width >= 8.50 m and
      parking_integration != "integrated" (or explicit "external"), carport attaches
      flush to Floor 1 side outside the main 2-storey envelope.
    - Wet core: right default (BQ-4) when not explicitly forced left, honoring explicit
      wet_core_left / wet_core_right (R3).
    """
    f1_by_type: dict[str, list[RoomProgramDefinition]] = {}
    for row in pending[0]:
        f1_by_type.setdefault(row["room_type"], []).append(row)
    f2_by_type: dict[str, list[RoomProgramDefinition]] = {}
    for row in pending[1]:
        f2_by_type.setdefault(row["room_type"], []).append(row)

    upstairs = (len(f2_by_type.get("bedroom", [])), len(f2_by_type.get("bathroom", [])))
    parking_defs = f1_by_type.get("parking", [])
    if (
        len(parking_defs) > 1
        or len(f1_by_type.get("living_room", [])) != 1
        or len(f1_by_type.get("dining_room", [])) != 1
        or len(f1_by_type.get("kitchen", [])) != 1
        or len(f1_by_type.get("utility", [])) != 1
        or len(f1_by_type.get("bathroom", [])) != 1
        or upstairs not in ((3, 1), (4, 2))
        or len(pending[0]) != 5 + len(parking_defs)
        or len(pending[1]) != sum(upstairs) + 3
        or not any(r["room_code"] == "HALL-02" for r in pending[1])
        or not any(r["room_code"] == "LND-02" for r in pending[1])
        or not any(r["room_code"] == "HALL-02-CROSS" for r in pending[1])
    ):
        return None

    has_parking = len(parking_defs) == 1
    park_row = parking_defs[0] if has_parking else None
    park_w = round(float(park_row["width_m"]), 2) if park_row is not None else 0.0
    park_d = round(float(park_row["length_m"]), 2) if park_row is not None else 0.0

    # Locked BQ-1 rule: < 8.50 m -> integrated under Floor 2; >= 8.50 m or explicit "external" -> attached open-side F1
    if not has_parking:
        attached_open_carport = False
        integrated_parking = False
    elif parking_integration == "external":
        attached_open_carport = True
        integrated_parking = False
    elif parking_integration == "integrated":
        attached_open_carport = False
        integrated_parking = True
    else:
        attached_open_carport = bounds[0] >= _ATTACHED_CARPORT_MIN_BOUNDS_W_M - 1e-6
        integrated_parking = not attached_open_carport

    avail_house_w = round(bounds[0] - (park_w if attached_open_carport else 0.0), 2)
    avail_house_d = round(bounds[1], 2)
    if avail_house_w < 5.60 or avail_house_d < 9.50:
        if attached_open_carport and bounds[0] >= 5.60:
            # Fallback to integrated carport if attached leaves house too narrow
            attached_open_carport = False
            integrated_parking = True
            avail_house_w = round(bounds[0], 2)
        else:
            return None

    # Locked BQ-4 & R3 rule: default wet_core on RIGHT unless explicitly wet_core_left.
    # Exception on very narrow lots (< park_w + 3.35 m, e.g. north_50sqw 5.85 m) with integrated
    # carport: when Stair is on LEFT behind Living (2.80 m), Living<->Dining overlap is only 0.60 m
    # (too narrow for a 0.90 m passage). Tucking Stair behind right-side Parking (rot=180) opens a
    # full 2.80 m Living<->Dining span while keeping Bath 1 == Bath 2 stacked cleanly at rear-left!
    wet_on_left = (variant == "wet_core_left") if explicit_wet_core else False
    if integrated_parking and avail_house_w < park_w + 3.35 and not explicit_wet_core:
        wet_on_left = True
    if stair_side is not None:
        requested_wet_on_left = stair_side == "right"
        if explicit_wet_core and variant in ("wet_core_left", "wet_core_right"):
            if requested_wet_on_left != wet_on_left:
                return None
        else:
            wet_on_left = requested_wet_on_left
    # Place stair on opposite outer wall from bath so both floors stay 100% contiguous
    stair_on_left = not wet_on_left
    rot = 0 if stair_on_left else 180

    # For integrated parking:
    # - When stair_on_left (rot=0): parking MUST be on RIGHT so Living meets F1 front stair landing.
    # - When stair on RIGHT (rot=180) on narrow lots (< park_w + 3.35 m): parking sits on RIGHT
    #   directly in front of the right-side stair so Living & Dining share a full 2.80 m open passage.
    if integrated_parking:
        if stair_on_left:
            park_on_left = False
        elif avail_house_w < park_w + 3.35:
            park_on_left = False
        else:
            park_on_left = parking_side == "left"
    else:
        park_on_left = parking_side == "left"
    if (stair_side is not None and has_parking and parking_side in ("left", "right")
            and park_on_left != (parking_side == "left")):
        return None

    base_geom = stair["geometry"]
    profile_dict = base_geom.get("profile")
    profile = StairDesignProfile(**profile_dict) if isinstance(profile_dict, Mapping) else None
    rotated_geom = solve_u_stair(
        bottom_level_mm=float(base_geom["bottom_level_mm"]),
        top_level_mm=float(base_geom["top_level_mm"]),
        origin_x_mm=0.0,
        origin_y_mm=0.0,
        rotation_deg=rot,
        profile=profile,
    )
    res = rotated_geom["reservation_mm"]
    sw = round(res["width"] / 1000.0, 4)
    sd = round(res["length"] / 1000.0, 4)
    landings = [row for row in rotated_geom["landings"] if row["role"] == "floor_access"]
    if len(landings) != 2:
        return None

    # Compute clean envelope W x D respecting bounds and target_area
    rear_d = 2.40 if avail_house_w >= 6.80 else 2.50
    # Snap rear_d to a multiple of 0.20 m so width (0.05 m step) * rear_d is exact to 2 decimals.
    rear_d = round(round(rear_d / 0.20) * 0.20, 2)
    if rear_d < 2.20:
        rear_d = 2.20
    if integrated_parking:
        front_d = park_d  # 5.50 m
        min_d = round(front_d + sd + 2.20, 2)
        if min_d > avail_house_d + 1e-7:
            return None
        # Choose width near available width (clamped to <= 8.40 m for realistic residential spans)
        desired_gross_per_floor = (max(95.0, target_area) + park_w * park_d) / 2.0 + sw * sd
        full_d = round(min(avail_house_d, max(min_d, front_d + sd + rear_d)), 2)
        if narrow_lot_priority == "extend_depth" and avail_house_w < 6.50:
            compact_band_width = _m(_COMPACT_LANDING_MIN_CM + _COMPACT_BEDROOM_MIN_CM)
            full_w = round(min(avail_house_w, max(5.80, sw + compact_band_width)), 2)
            ext_d = desired_gross_per_floor / full_w
            ext_rear = max(2.20, min(2.80, ext_d - front_d - sd))
            ext_rear = round(math.floor((ext_rear + 1e-6) / 0.20) * 0.20, 2)
            full_d = round(min(avail_house_d, max(min_d, front_d + sd + ext_rear)), 2)
        else:
            ideal_w = desired_gross_per_floor / full_d
            # Snap to 2.20 + 0.50*k (e.g. 6.70, 7.20, 7.70, 8.20) when available width >= 6.70 m
            # so din_w = full_w - 2.20 is a multiple of 0.50 m -> exact 2-decimal areas with 4.08 m stair!
            min_w = 6.70 if (stair_on_left and avail_house_w >= 6.70) else 5.80
            raw_w = min(avail_house_w, max(min_w, min(8.20, ideal_w)))
            if raw_w >= 6.70:
                snapped = round(2.20 + math.floor(((raw_w - 2.20) + 1e-6) / 0.50) * 0.50, 2)
                full_w = max(6.70, min(avail_house_w, snapped))
            else:
                full_w = round(raw_w, 2)
    else:
        # No parking or attached open-side carport on Floor 1
        desired_gross_per_floor = max(95.0, target_area) / 2.0 + sw * sd
        ideal_w = math.sqrt(desired_gross_per_floor * 0.78)
        raw_w = min(avail_house_w, max(6.40, min(8.20, ideal_w)))
        if raw_w >= 6.70:
            snapped = round(2.20 + math.floor(((raw_w - 2.20) + 1e-6) / 0.50) * 0.50, 2)
            full_w = max(6.70, min(avail_house_w, snapped))
        else:
            full_w = round(math.floor((raw_w + 1e-6) / 0.10) * 0.10, 2)
        desired_d = desired_gross_per_floor / full_w
        front_d = round(round(max(3.40, min(4.80, desired_d - sd - rear_d)) / 0.10) * 0.10, 2)
        full_d = round(front_d + sd + rear_d, 2)
        if full_d > avail_house_d + 1e-7:
            front_d = round(math.floor((max(3.20, avail_house_d - sd - 2.20) + 1e-6) / 0.10) * 0.10, 2)
            rear_d = round(math.floor((avail_house_d - sd - front_d + 1e-6) / 0.20) * 0.20, 2)
            full_d = round(front_d + sd + rear_d, 2)
            if rear_d < 2.10 or front_d < 3.20:
                return None

    if upstairs == (4, 2):
        if integrated_parking:
            return None
        full_w = min(avail_house_w, max(sw + 5.50, full_w))
        rear_d = min(4.0, max(3.20, round((desired_gross_per_floor / full_w - sd - 1.30) / 2, 2)))
        front_d = round(rear_d + 1.30, 2)
        full_d = round(front_d + sd + rear_d, 2)
        if full_d > avail_house_d or park_d > avail_house_d:
            return None
        solved = _four_bedroom_bands(
            _cm(full_w), _cm(front_d), _cm(rear_d), _cm(sw), _cm(sd), stair_on_left,
        )
    else:
        solved = _solve_band_split_cpsat(
            total_w_cm=_cm(full_w),
            total_d_cm=_cm(full_d),
            front_d_cm=_cm(front_d),
            stair_w_cm=_cm(sw),
            stair_d_cm=_cm(sd),
            stair_on_left=stair_on_left,
            has_integrated_parking=integrated_parking,
            park_w_cm=_cm(park_w),
            park_on_left=park_on_left,
            wet_on_left=wet_on_left,
            narrow_lot_priority=narrow_lot_priority,
        )
    if solved is None:
        return None

    house_offset_x = park_w if (attached_open_carport and park_on_left) else 0.0

    def _rect(role: str) -> tuple[float, float, float, float]:
        rx, ry, rw, rd = solved[role]
        return (round(_m(rx) + house_offset_x, 2), _m(ry), _m(rw), _m(rd))

    stair_x, stair_y, _, _ = _rect("stair")
    shaft = box(stair_x, stair_y, round(stair_x + sw, 4), round(stair_y + sd, 4))

    f1_specs: list[tuple[RoomProgramDefinition, float, float, float, float]] = [
        (f1_by_type["living_room"][0], *_rect("living")),
        (f1_by_type["dining_room"][0], *_rect("dining")),
        (f1_by_type["kitchen"][0], *_rect("kitchen")),
        (f1_by_type["utility"][0], *_rect("utility")),
        (f1_by_type["bathroom"][0], *_rect("bath1")),
    ]
    if integrated_parking and park_row is not None:
        f1_specs.append((park_row, *_rect("parking")))
    elif attached_open_carport and park_row is not None:
        px = 0.0 if park_on_left else round(house_offset_x + full_w, 2)
        f1_specs.append((park_row, px, 0.0, park_w, park_d))

    beds = f2_by_type["bedroom"]
    by_code_f2 = {r["room_code"]: r for r in pending[1]}
    f2_specs: list[tuple[RoomProgramDefinition, float, float, float, float]] = [
        (beds[0], *_rect("bed1")),
        (beds[1], *_rect("bed2")),
        (by_code_f2["HALL-02"], *_rect("hall2")),
        (by_code_f2["LND-02"], *_rect("lnd2")),
        (beds[2], *_rect("bed3")),
        (by_code_f2["HALL-02-CROSS"], *_rect("cross2")),
        (f2_by_type["bathroom"][0], *_rect("bath2")),
    ]

    if upstairs == (4, 2):
        f2_specs.extend([
            (beds[3], *_rect("bed4")),
            (f2_by_type["bathroom"][1], *_rect("bath3")),
        ])

    buildings: list[FloorLayout] = []
    for floor_idx, specs in ((0, f1_specs), (1, f2_specs)):
        floor_num = floor_idx + 1
        floor_id = uuid.uuid5(uuid.NAMESPACE_URL, f"residential-site-program/floor/{floor_num}")
        rooms_list = [
            RoomLayout(
                uuid.uuid5(floor_id, row["room_code"]),
                row["name"],
                rx,
                ry,
                rw,
                rd,
                round(rw * rd, 4),
                row["room_type"],
                floor_id,
                effective_width=rw,
            )
            for row, rx, ry, rw, rd in specs
        ]
        pts = landings[floor_idx]["vertices_mm"]
        # Contact is a shared line. Use the same persisted coordinate
        # precision on the landing and room so binary rounding cannot split it.
        xs = [round(stair_x + (pt[0] - res["x"]) / 1000.0, 4) for pt in pts]
        ys = [round(stair_y + (pt[1] - res["y"]) / 1000.0, 4) for pt in pts]
        landing_edge = box(min(xs), min(ys), max(xs), max(ys)).boundary
        access_rooms = frozenset(
            rm.room_id
            for rm in rooms_list
            if rm.room_type not in PRIVATE_TRANSIT_TYPES
            and box(rm.x, rm.y, round(rm.x + rm.width, 4), round(rm.y + rm.length, 4))
            .boundary.intersection(landing_edge)
            .length
            >= 1.0 - 1e-7
        )
        if not access_rooms:
            return None

        reserved: dict[tuple[uuid.UUID, int], list[tuple[float, float]]] = {}
        for rm in rooms_list:
            corners = [
                (rm.x, rm.y),
                (round(rm.x + rm.width, 4), rm.y),
                (round(rm.x + rm.width, 4), round(rm.y + rm.length, 4)),
                (rm.x, round(rm.y + rm.length, 4)),
            ]
            for order, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True), 1):
                line = LineString((a, b))
                overlap = line.intersection(shaft)
                if overlap.geom_type != "LineString" or overlap.length <= 0.00001:
                    continue
                low, high = sorted(line.project(point) for point in overlap.boundary.geoms)
                reserved[(rm.room_id, order)] = [(low, high)]

        openings = derive_preliminary_openings(
            rooms_list,
            reserved_wall_spans=reserved,
            vehicle_front_y_m=0.0 if (floor_num == 1 and has_parking) else None,
            allow_exterior_entry=(floor_num == 1),
        )
        access = evaluate_public_circulation_connections(
            {rm.room_id: rm.room_type for rm in rooms_list},
            [
                (row.room_id, row.connects_to_room_id)
                for row in openings
                if row.opening_type == "door"
                or (row.opening_type == "opening" and row.opening_subtype == "cased_opening")
            ],
            floor_number=floor_num,
            stair_access_rooms=access_rooms if floor_num == 2 else None,
        )
        if access.status != "complete" or evaluate_derived_circulation(rooms_list, openings).status != "complete":
            return None

        tot_w = round(max(r.x + r.width for r in rooms_list), 4)
        tot_d = round(max(r.y + r.length for r in rooms_list), 4)
        buildings.append(
            FloorLayout(
                floor_id=floor_id,
                floor_name=f"Floor {floor_num}",
                floor_number=floor_num,
                rooms=rooms_list,
                total_width=tot_w,
                total_length=tot_d,
                layout_variant=variant,
                reservations=(LayoutReservation(str(stair["shaft_label"]), stair_x, stair_y, sw, sd),),
            )
        )

    area = sum(room.area_m2 for floor in buildings for room in floor.rooms if room.room_type != "parking")
    resolved = deepcopy(pending)
    for definitions, floor in zip(resolved, buildings, strict=True):
        by_name = {room.name: room for room in floor.rooms}
        for row in definitions:
            room = by_name[row["name"]]
            row["width_m"] = room.width
            row["length_m"] = room.length
            if row["room_type"] != "parking":
                row["dimension_rule"] = ENCLOSED_STOREYS_RULE

    mode_label = (
        "attached Floor-1 open-side carport"
        if attached_open_carport
        else "integrated under-Floor-2 carport"
        if integrated_parking
        else "no-parking enclosed house"
    )
    reason = (
        f"{ENCLOSED_STOREYS_RULE} CP-SAT ({mode_label}) target {target_area:g} m2; "
        f"room-centreline areas {area:.2f} m2; side-tucked {sw:.2f}x{sd:.2f}m U-stair and stacked baths"
    )
    return resolved, tuple(buildings), (stair_x, stair_y), rot, reason
