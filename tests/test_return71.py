from pathlib import Path
from unittest.mock import patch
import sys
import pytest
import numpy as np
import shapely as sh
from affine import Affine

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_return71 as r
    from check_snowrecon_story import safe
cards = r.read(r.DOC / "returns.json")
rows = cards["layouts"]
records = r.read(r.OUT / "records.json")


def test_coverage_and_stop():
    for st in ("MT", "WY"):
        tri = r.prior(st, "triage")
        rings = r.prior(st, "rings")
        assert set(records[st]) == set(tri) | {
            i for v in rings.values() for i in v["contacts"]
        }
        assert all(st + "-" + i in rows for i in tri)
        assert all(
            v.get("reason") or st + "-" + i in rows for i, v in records[st].items()
        )
    assert sum(s["contacts"] for s in cards["summary"].values()) == 86
    assert len(rows) == 832 and list(rows) == sorted(
        rows, key=lambda k: r.order((k, rows[k]))
    )
    assert all(
        v["triage_only"] and "pass" not in v and "tier" not in v for v in rows.values()
    )
    assert cards["ranked"] == [k for k, v in rows.items() if r.eligible(v)]
    assert rows[cards["ranked"][0]]["proxy_m"] == 121.91338469589891
    assert len([v for v in rows.values() if (v["proxy_m"] or 0) >= 140]) == 2
    for v in rows.values():
        if (v["proxy_m"] or 0) >= 140:
            assert set(v["holds"]) == {"35854134", "35858182"} and not r.eligible(v)
    assert not r.read(r.OUT / "run.json")["lidar_queue"]


def test_floor_inside_graph():
    z = np.tile(130.0 - np.arange(10) * 3.5, (8, 1))
    transform = Affine(10, 0, 0, 0, -10, 80)
    mask = np.zeros_like(z, dtype=bool)
    mask[2:6, 1:9] = True
    p = sh.box(10, 20, 90, 60)
    line = r.path(z, transform, p, mask, 111)
    assert z.flat[line[0]] == 126.5 and z.flat[line[-1]] == 112.5
    assert not r.path(z, transform, p, mask, 127)
    mask[:, 4] = False
    short = r.path(z, transform, p, mask, 111)
    assert z.flat[short[0]] - z.flat[short[-1]] == 7


@pytest.mark.parametrize("st", ["MT", "WY"])
def test_exact_fits_and_mask(st):
    mask = sh.geometry.shape(r.read(r.a.DOC / (st + ".geojson")))
    sh.prepare(mask)
    stations = r.read(r.a.OUT / (st + ".json"))["stations"]
    for k, geo in r.read(r.OUT / "footprints.json").items():
        if not k.startswith(st):
            continue
        v = rows[k]
        p = sh.geometry.shape(geo)
        assert mask.covers(p)
        f = v["fit"]
        assert (f["lon"], f["lat"]) == pytest.approx(
            (p.centroid.x, p.centroid.y), rel=0, abs=1e-10
        )
        near = [
            i
            for i, t in stations.items()
            if r.a.us.sl.distance((f["lat"], f["lon"]), (t["lat"], t["lon"])) <= 60
        ]
        assert near == [s["id"] for s in f["stations"]]
        assert f["floor_m"] == r.a.us.fitted([stations[i] for i in near])["floor_m"]
        if v["proxy_m"]:
            assert v["end_m"] >= f["floor_m"]
            assert v["start_m"] - v["end_m"] == v["proxy_m"]
        assert len(v["getting_there_km"]) == 7
        assert len(v["lots"]) <= 5
        for i in v["objects"]:
            rec = records[st][i]
            assert rec["outside_m2"] == 0 and rec["block"] == v["block"]
            if not r.m.permitted(rec["sources"]) or "unresolved" in rec:
                assert i in v["holds"]


def test_controls_and_extension():
    assert set(r.benchmark()) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    pair = cards["pair"]
    assert (
        pair["crossing"]["crossing_edges"] == pair["crossing"]["reachable_cells"] == 0
    )
    assert rows[pair["extended"]]["proxy_m"] == 91.72036483576767
    assert rows[pair["pair"]]["proxy_m"] == 80.7214931129547
    assert all("MT-" + i in rows for i in r.PAIR)
    assert not r.a.lidar_gate("10 m") and not r.a.lidar_gate("WY state")
    audit = r.read(r.a.OUT / "rule10.json")
    assert all(
        audit["cadastral"]["lots"][i]["inside"]
        for i in ["25033610101010000", "25033611101010000", "25033614101010000"]
    )
    blocked = {
        i for i, x in audit["lots"].items() if x["status"] != "affiliation unresolved"
    }
    assert len(blocked) == 4
    for v in rows.values():
        if blocked.intersection(v["lots"]):
            assert v["operating"] and not r.eligible(v)


def test_privacy_claims_meter():
    for p in [*r.OUT.glob("*.json"), r.DOC / "returns.json"]:
        safe(r.read(p))
    run = r.read(r.OUT / "run.json")
    assert min(run["free_bytes"]) >= 5 * 2**30 and 0 < run["bytes"] <= 2**31
    claims = r.read(r.edge.ROOT / "data/snowrecon_us_lidar_claims.json")
    lots = [i for k in claims for i in k.split("+")]
    assert len(lots) == len(set(lots))
