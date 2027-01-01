import hashlib, sys, math
from pathlib import Path

sys.path[:0] = ["scripts", "data/nv78", str(Path(__file__).parent)]
from review83 import RANGES, OUT, read, select, gate, sh, safe
from leaders import eligible
from snowrecon_ut_blocks_finish import contact

r = read(OUT / "review.json")


def test_ranges():
    archive = read("data/nv78/NV.json.gz")["leaders"]
    groups = select(archive)
    assert list(r["ranges"]) == RANGES
    seen = set()
    for area, row in r["ranges"].items():
        assert row["corridors"] == len(row["traces"]) == 40
        assert (
            row["off_public"] == row["parcels"] == row["blocks"] == row["measured"] == 0
        )
        assert [v["ref"] for v in row["traces"]] == [v["ref"] for v in groups[area]]
        for trace in row["traces"]:
            ref = trace["ref"]
            assert ref not in seen
            seen.add(ref)
            old = archive[ref]
            assert not old["cited"] and "lots" not in old and not old["off"]
            assert math.isclose(trace["rank"], trace["return_m"] * 0.7617123451188657)
            assert trace["bottom_off_public"] == old["pad"][0]
            assert math.isclose(trace["off_fraction"], old["pad"][1], abs_tol=1e-8)
            assert not eligible((trace["bottom_off_public"], trace["off_fraction"]))
            assert (
                trace["reason"]
                and trace["off_m"] / trace["length_m"] == trace["off_fraction"]
            )
    assert len(seen) == 200 and not r["near_misses"] and not r["candidates"]
    assert eligible((True, 0)) and eligible((False, 0.5))


def test_east():
    east = r["east"]
    assert east["date"] == "2026-12-31"
    assert east["data"] == read("data/ut81/east.json")["data"]
    assert east["data"]["missing"] == 113341
    assert [v["covered"] for v in east["laz"].values()] == [527, 663]
    assert len(east["layouts"]) == 2
    for key, v in east["layouts"].items():
        assert v["status"] == "pending_lidar_final"
        assert v["basis"] == "ownership_unverified" and v["land"] == "unresolved"
        assert len(v["travel"]) == 7 and len(v["lots"]) == len(key.split("+"))
        assert all(max(a.values()) <= 5 for l in v["lots"] for a in l.values())
        f = v["fit"]
        assert (
            gate.site_fit(sh.Point(f["lon"], f["lat"]))
            == f
            == read("data/gate76d/nevada.json")[key]["fit"]
        )
    assert not contact(sh.box(0, 0, 1, 1), sh.box(1, 1, 2, 2))["connected"]


def test_release():
    safe(r)
    assert r["pin"] == "0105f9648868dce15ed3caf315d675a05dd22e5d"
    assert (
        r["discretion_with_steep_review"]
        and r["sha256"] == hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest()
    )
    assert (
        r["meter"]["acquired_bytes"] == 0 and min(r["meter"]["df_bytes"]) >= 5 * 2**30
    )
