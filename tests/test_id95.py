import os
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_id95 as b
    from check_snowrecon_story import safe


def data(name):
    return b.read(b.D / (name + ".json"))


def test_control_and_privacy():
    s = data("summary")
    assert (
        s["module"]
        == sha256(Path(b.scan.private.__file__).read_bytes()).hexdigest()
        == b.scan.PIN
    )
    assert s["calibration"] == b.read(b.g.ROOT / "data/s2p90/control.json")
    assert s["calibration"]["modes"]["S2"] == s["calibration"]["modes"]["S2-P"]
    assert s["controls"][-1]["label"] == "Yellowstone Club"
    assert all(c["land"] == b.g.gate.EXCLUDED for c in s["controls"][1:])
    assert 0 < s["bytes"] <= 2**31 and min(s["free_bytes"]) >= 6 * 2**30
    for p in b.D.rglob("*.json"):
        safe(b.read(p))


def test_ownership():
    c = data("sources")["counties"]
    assert c["Custer"]["count"] == 6628 and c["Custer"]["recorded_field"] == "Owner"
    assert c["Custer"]["parcel_key"] == "Parcel_ID"
    assert c["Lemhi"]["recorded_field"] is None
    sites = data("sites")
    source = data("Salmon/corridors")
    assert len(source) == 40
    manual = data("manual")["traces"]
    for row in source:
        key = "Salmon" + str(row["rank"])
        site = sites[key]
        assert row["basis"] == "private_by_exclusion" and row["triage_only"]
        assert not site["native"] and not {"candidate", "tier", "block"} & site.keys()
        if site["county"] == ["Lemhi"]:
            assert (
                manual[key]
                == site["status"]
                == (
                    "ownership_unverified"
                    if row["subset"]["polygons"]
                    else "no_open_parcel_geometry"
                )
            )
    assert Counter(sites["Salmon" + str(i)]["status"] for i in range(1, 41)) == {
        "ownership_unverified": 14,
        "no_open_parcel_geometry": 4,
        "recorded match": 19,
        "multi_owner_assemblage": 3,
    }
    assert not b.verified(
        ["a", "b"], {"groups": {"a": ["a"], "b": ["b"]}, "contacts": {"a": [], "b": []}}
    )
    assert not b.verified(["a"], {"groups": {"a": []}, "contacts": {"a": []}})


def test_conservative_d8():
    import numpy as np

    z = np.full((8, 80), np.nan)
    z[4, 1:-1] = np.arange(78) * 3.0
    assert b.possible(z)[4, 1:-1].all()
    z[:, 25:55] = np.nan
    assert not b.possible(z).any()


def test_private():
    assert len(data("sites")) == 91
    for region, n in [("Big Hole", 7), ("Caribou", 40), ("Albion", 4)]:
        folder = region.replace(" ", "-") + "/"
        manifest = data(folder + "unions")["groups"][region]["counties"]
        assert set(manifest) == set(b.GROUPS[region]) - {"Cassia"}
        assert all(
            x["features"] == x["requested"] and len(x["sha256"]) == 64
            for x in manifest.values()
        )
        coverage = data(folder + "coverage")
        rows = data(folder + "corridors")
        assert len(rows) == n
        assert (
            n + len(coverage["rejected_upper"]) + coverage["below_cut"]
            == coverage["distinct_bottoms"]
        )
        for x in rows:
            assert x["keep"] and x["triage_only"] and x["upper"]["keep"]
            assert x["source_sha256"] == coverage["windows"][x["window"]]["sha256"]
            assert b.sh.LineString(x["line"]).length == x["inside_m"]


def test_blocks_and_native():
    reserved = b.read(b.D.parent / "id79/review.json")["rows"]
    measured = {}
    areas = data("operating")
    assert set(areas) == set(b.TARGETS) and all(
        x["status"] == "operating" for x in areas.values()
    )
    for p in b.D.glob("*/layouts.json"):
        records = b.read(p.with_name("contacts.json"))
        excluded = False
        for k, v in b.read(p).items():
            ids = v["ids"]
            assert len(v["travel"]) == 7 and 1 <= len(ids) <= 5
            assert "+".join(ids) not in reserved and v["county"] not in (
                "Benewah",
                "Shoshone",
            )
            assert v["status"] != "pass" and "tier" not in v and "candidate" not in v
            evidence = records[v["county"]]
            if len(ids) > 1 or "grid" in v:
                assert b.verified(ids, evidence)
            assert not excluded or v["land"] == b.g.gate.EXCLUDED
            excluded = v["land"] == b.g.gate.EXCLUDED
            if "grid" not in v:
                continue
            assert not excluded and v["ownership"] == "same record"
            for i in ids:
                check = v["lot_checks"][i]
                assert not any(
                    check[x] for x in ["inside_or_5m", "operating_name", "irs_club"]
                )
                assert set(check["gap_m"]) == set(areas)
                assert all(
                    max(x["width_m"], x["depth_m"]) <= 5
                    for x in evidence["flags"][i]["layers"].values()
                )
            t = v["terrain"]
            assert min(v["outside_m"].values()) == 0 and not t["missing"]
            assert t["fit"]["floor_m"] == v["fit"]["floor_m"]
            checks = data("grids")[v["grid"]]["identity"]
            assert checks and all(
                x["resolution_m"] == 1 and not x["different"] for x in checks
            )
            assert v["status"] == "fail" and t["days"] == t["vertical_m"] == 0
            measured[k] = t["return_m"]
    assert sorted(measured.values()) == [20.47021484375, 188.3280029296875]


def test_operating_boundary_excludes_before_native():
    # Use a published trace for the geometry and isolate the operating index.
    from shapely.ops import transform

    trace = data("Caribou/corridors")[0]
    geom = transform(b.scan.edge.ll, b.sh.LineString(trace["line"])).buffer(0.00001)
    with (
        patch.object(b, "resorts", return_value={}),
        patch.object(
            b,
            "operating_shapes",
            return_value=(b.sh.STRtree([geom]), [{"kind": "ski_areas"}]),
        ),
    ):
        hit = b.check(geom, None, set())
        assert hit["inside_or_5m"] and hit["land"] == b.g.gate.EXCLUDED
