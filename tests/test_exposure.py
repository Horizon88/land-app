import json, re, sys, subprocess
from pathlib import Path
from unittest.mock import patch
import numpy as np

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_exposure as e


def test_d8():
    # Every row drains due east. A source immediately beyond the reach buffer
    # must enter it downslope. A sink before that buffer stops the path.
    z = np.tile(np.arange(125, 0, -1, dtype=float), (8, 1))
    t = e.a.Affine(1, 0, 0, 0, -1, 8)
    line = e.sh.LineString([(101.5, 0), (101.5, 8)])
    inside = np.ones_like(z, dtype=bool)
    a = e.exposure(z, t, inside, line)
    assert a == e.exposure(z, t, inside, line)
    assert a["area_m2"] == 101 * 8 and a["steepest_deg"] == 45 and a["drop_m"] == 101
    assert a["reach_m"] == 50 and a["min_deg"] == 30 and a["max_deg"] == 50
    assert e.band(np.array([29.999, 30, 50, 50.001])).tolist() == [
        False,
        True,
        True,
        False,
    ]
    z[:, 49] = 0
    assert e.exposure(z, t, inside, line)["area_m2"] < a["area_m2"]
    assert e.flow(z, np.zeros_like(inside))[3, 0] % 125 == 49
    # A diagonal drop is divided by sqrt(2) before comparing gradients.
    dem = np.array([[10.0, 7.0], [11.0, 6.0]])
    assert e.flow(dem, np.array([[False, True], [False, True]]))[0, 0] == 1


def test_sustained_replay():
    z = np.tile(np.arange(80, 0, -1, dtype=float) * 3, (8, 1))
    mask = np.ones_like(z, dtype=bool)
    mask[:, 28] = False
    x = e.sustained(z, mask, 3)
    run, steep = e.a.route.terrain.steep_runs(z, mask, 3)
    assert x["replay_run_m"] == run == 150
    assert x["sustained_cells"] == int(steep.sum()) == 51 * 8
    assert x["steep_share_pct"] == 100 * 51 / 79
    row = e.read(e.OUT / "measurements.json")["sites"][e.BENCH]
    assert row["longest_sustained_steep_m"] == row["replay_run_m"] == 212.82337649086293
    assert row["sustained_cells"] == 8553 and row["analysis_cells"] == 860901


def test_picks():
    picks = e.read(e.D / "snowrecon_us_picks.json")
    assert [p["verdict"] for p in picks] == ["liked", "rejected"]
    assert all(p["reason"] for p in picks)
    rows = e.read(e.DOC / "owner-blocks/layouts.json")["rows"]
    for pick in picks:
        lots = set(pick["lots"])
        row = next(x for x in rows if set(x["parcel"].split(" + ")) == lots)
        assert row["same_owner"]
        parts = [e.sh.geometry.shape(q) for q in row["parcel_shapes"]]
        graph = {
            i: {j for j, p in enumerate(parts) if i != j and p.intersects(parts[i])}
            for i in range(len(parts))
        }
        assert tuple(range(3)) in list(e.n.ob.groups(graph))
    subprocess.run(
        ["node", str(Path(__file__).with_name("exposure_picks.cjs"))], check=True
    )


def test_inventory():
    report = e.read(e.OUT / "measurements.json")
    grids = e.read(e.OUT / "sources.json")
    cards = e.read(e.CARDS)
    assert len(report["sites"]) == 132 and len(report["priority"]) == 27
    assert all(report["sites"][k]["status"] == "computed" for k in report["priority"])
    assert 0 < grids["bytes_reserved"] <= grids["limit"] == 2**31
    assert (
        min(
            grids["start_free"],
            grids["end_free"],
            *(w["free"] for w in grids["grids"].values())
        )
        >= 5 * 2**30
    )
    nv = e.read(e.NV / "results.json")
    for k, keys in nv["parents"].items():
        assert set(keys) <= report["alternatives"][k].keys()
    for k, key in e.comparators():
        assert key in report["alternatives"][k]
    for pid, x in report["sites"].items():
        assert cards[pid]["summary"] == e.display(x)
    for x in [
        *report["sites"].values(),
        *(x for row in report["alternatives"].values() for x in row.values()),
    ]:
        assert not {"tier", "claim", "gates", "passed"} & x.keys()
        assert {
            "steep_share_pct",
            "longest_sustained_steep_m",
            "avalanche_exposure",
        } <= x.keys()
        if x["status"] == "computed":
            assert x["grid"] in grids["grids"]
            assert (
                x["steep_share_pct"] == 100 * x["sustained_cells"] / x["analysis_cells"]
            )
            a = x["avalanche_exposure"]
            assert a["reach_m"] == 50 and 0 <= a["share_pct"] <= 100
            if a["area_m2"]:
                assert 30 <= a["steepest_deg"] <= 50 and a["drop_m"] > 0
            assert e.LABEL in e.display(x)
        else:
            assert x["reason"] and x["avalanche_exposure"] is None
    for path in [e.CARDS, e.D / "snowrecon_us_picks.json", *e.OUT.glob("*.json")]:
        assert not re.search(
            r"ownername|owner[12]|mailing|grantee|holder_name|parcel_add|@",
            path.read_text(),
            re.I,
        )
