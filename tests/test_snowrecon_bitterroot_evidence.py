import json
import math
import re

import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import box

from scripts import snowrecon_bitterroot_evidence as ev


def test_wilderness_and_closed_cells_cannot_supply_terrain_or_paths():
    z = np.tile(1000 + np.arange(50) * 3.0, (12, 1))
    parcel = np.zeros_like(z, dtype=bool)
    parcel[:, 1] = True
    grid = from_origin(0, 120, 10, 10)
    fee = [box(20, 0, 500, 120)]
    upper = [box(200, 0, 500, 120)]
    for wilderness, closed in [(upper, []), ([], upper)]:
        mask = ev.eligible(fee, wilderness, closed, z.shape, grid)
        assert not mask[:, 20:].any()
        stats = ev.measure(z, mask, parcel, 1060)
        assert stats["public_vert_above_floor_m"] == stats["public_ski_ac_above_floor"] == 0
        assert stats["public_return_m"] == 48
        assert stats["public_return_from_above_floor_m"] == 0
        assert stats["cat_m"] is stats["tracked_m"] is None
        z[:, 20:] += np.arange(30) * 20
        assert stats == ev.measure(z, mask, parcel, 1060)
        z[:, 20:] -= np.arange(30) * 20
    split = ev.eligible(fee, [box(200, 0, 220, 120)], [], z.shape, grid)
    blocked = ev.measure(z, split, parcel, 1100)
    assert blocked["public_ski_ac_above_floor"] > 0 and blocked["cat_m"] is None
    assert blocked["public_return_from_above_floor_m"] == 0
    complete = ev.measure(z, ev.eligible(fee, [], [], z.shape, grid), parcel, 1100)
    assert complete["cat_m"] == 320 and math.isclose(complete["tracked_m"], 320 * math.sqrt(2))
    assert complete["public_return_from_above_floor_m"] == 138


def test_evidence_allowlist_and_tiers():
    data = json.loads((ev.ROOT / "evidence/index.json").read_bytes())
    rows = json.loads((ev.ROOT / "index.json").read_bytes())["rows"]
    assert set(data) == {"cards", "sha256", "references", "counts"}
    assert set(data["sha256"]) == {"46.tif", "47.tif", "46east.tif", "selway", "PADUS4_0_State_MT_GDB.zip"}
    assert all(re.fullmatch("[0-9a-f]{64}", h) for h in data["sha256"].values())
    cards = data["cards"]
    assert list(cards) == ["BR-" + "-".join(r["ids"]) for r in rows]
    assert len(cards) == 117 and not any(r["passed"] for r in rows)
    assert data["counts"] == ev.counts(cards)
    assert data["counts"]["adjoining"] == 77
    assert data["counts"]["vertical"] > 0

    def number(x):
        return type(x) in (float, int) and math.isfinite(x)

    def fit(f):
        assert set(f) == {"diagnostic", "n", "r2", "floor_m", "se_m"}
        assert f["diagnostic"] is True and type(f["n"]) is int
        assert all(x is None or number(x) for x in (f["r2"], f["floor_m"], f["se_m"]))

    for r, c in zip(rows, cards.values()):
        assert set(c) == {"floor_evidence", "east_100"} | ({"base_usfs"} if r["usfs"] <= 1 else set())
        assert list(c["floor_evidence"]) == ["R0", "R1", "R2"]
        for f in [*c["floor_evidence"].values(), c["east_100"]]:
            fit(f)
        if "base_usfs" in c:
            b = c["base_usfs"]
            metrics = {
                "public_vert_above_floor_m",
                "public_ski_ac_above_floor",
                "public_return_m",
                "public_return_from_above_floor_m",
                "public_steep_max_run_m",
                "wilderness_m",
            }
            assert set(b) == metrics | {"tier", "passed", "osv_status", "cat_m", "tracked_m"}
            assert b["tier"] == "base-usfs" and b["passed"] is False and b["osv_status"] == "unknown"
            assert all(number(b[k]) and b[k] >= 0 for k in metrics)
            assert all(b[k] is None or number(b[k]) for k in ("cat_m", "tracked_m"))
            assert b["public_return_from_above_floor_m"] <= b["public_return_m"]
    ref = data["references"]
    assert set(ref) == {"ward", "unverified_centroid"}
    ward = ref["ward"]
    assert list(ward) == ["60", "80", "100"]
    assert all(f["floor_m"] is None for f in ward.values())
    assert [round(f["r2"], 2) for f in ward.values()] == [0.21, 0.16, 0.29]
    east = ref["unverified_centroid"]
    assert list(east) == ["80", "100"]
    for f in [*ward.values(), *east.values()]:
        fit(f)
    assert [(f["n"], round(f["r2"], 2), round(f["floor_m"]), round(f["se_m"])) for f in east.values()] == [
        (6, 0.8, 2061, 65),
        (13, 0.74, 1988, 56),
    ]
