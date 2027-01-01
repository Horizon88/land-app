"""Frozen Ravalli geometry, exclusions, exposure, access and privacy checks."""

import json, sys, math
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/snowrecon_us/report-ready/ravalli"
prior = D.parents[1] / "mtqueue111"
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    from check_snowrecon_story import safe
    from snowrecon_mtaccess111 import same


def get(name):
    return json.loads((D / (str(name) + ".json")).read_bytes())


def test_direct_and_indirect():
    control = get("control")
    assert control["indirect"] == "unresolved" and len(control["lots"]) == 5
    assert all(not any(row.values()) for row in control["lots"].values())
    assert [get("ski")[k]["within25"] for k in ["ski_areas", "lifts", "runs"]] == [
        1,
        0,
        0,
    ]
    assert get("como")["controls"] == [
        dict(kind="Exempt Property", entity=False, mail=False)
    ]
    assert not get("darby")["parcel_match"]


def test_connected():
    edges = get("edges")
    positive = [x for x in edges if x["connected"]]
    assert len(positive) == 27 and all(
        x["connected"] == (x["shared_m"] > 0) for x in edges
    )
    assert {x["subject"] for x in edges} == set(get("stop-105")["lots"])
    assert all(same([x], "Q6") for x in positive if x["parcel"] in get("flags"))
    assert not same(positive, "Q6")
    assert len(get("flags")) == 15
    for v in get("basin/fits").values():
        assert len(v["lots"]) <= 5 and v["block"] == "Q6"
        assert all(get("flags")[k]["block"] == "Q6" for k in v["lots"])
    assert (
        get("basin/upper-boundary")["13127429101010000"]["sources"]["pad"]["width_m"]
        > 5
    )


def test_measures():
    pair = get("stop-100")
    full = get("stop-105")
    assert len(pair["lots"]) == 2 and len(full["lots"]) == 5
    assert pair["fit"]["floor_m"] == full["fit"]["floor_m"] == 1608.4416198093156
    assert pair["terrain"]["days"] == 8.511692958363282
    assert full["terrain"]["days"] == 10.344999506435594
    assert full["best"] == pair["best"] and full["best"]["drop_m"] == 163.6060791015625
    assert pair["above_within"] == full["above_within"] == 45
    for i in [51, 105]:
        assert (
            get("stop-" + str(i))["sha256"]
            == json.loads((prior / f"stop-{i}.json").read_bytes())["sha256"]
        )
    for k in get("basin/fits"):
        row = get("stop-" + k)
        assert len(row["travel"]) == 7
        ref = pair if int(k) >= 201 else get("stop-51")
        assert row["longest"]["drop_m"] >= ref["longest"]["drop_m"]
        assert row["longest"]["drop_m"] <= get("bound")["unrestricted"]["max_m"]
    assert get("bound")["unrestricted"]["closest_m"] == full["best"]["road_m"]
    for area in ["chain", "basin"]:
        assert all(
            x["different"] == 0 and x["resolution_m"] == 1
            for x in get(area + "/native")[0]["tests"]
        )
    assert (
        get("chain/native")[0]["info"]["sha256"]
        == json.loads((prior / "chain/native.json").read_bytes())[0]["info"]["sha256"]
    )
    assert sorted(map(int, get("chain/fits"))) == [83, 84, 85, 87, 88, 89, 90]
    for k in get("chain/fits"):
        row = get("stop-" + k)
        assert (
            row["longest"]["drop_m"] == 145.2567138671875
            and row["longest"]["start_m"] < row["fit"]["floor_m"]
        )


def test_easement_does_not_erase_stops():
    audit = get("alternatives")
    assert len(audit["all_stops"]) == 45 and not audit["avoiding"]
    assert all(x["overlap_m"] > 142 for x in audit["all_stops"])
    assert audit["best_avoiding_within_km"]["drop_m"] == 144.5655517578125
    assert get("bound")["avoiding"]["max_m"] == 147.9609375
    assert all(v["holder_class"] == "nonprofit" for v in get("extended"))
    assert get("attachment")["terms"] == "unknown"
    assert get("county")["area_m2"] > 2528010
    assert get("rights")["maintained"]["segments"][0] == {}
    assert not get("rights")["MVUM"]["available"]
    assert get("pair-overlay")["pct"] > 63
    assert (
        get("route-100")["paths"]
        == json.loads((prior / "route-105.json").read_bytes())["paths"]
    )
    assert get("route-100")["exposure"]["area_m2"] == 14537
    hazard = get("avalanche")
    assert (
        sum(hazard["compass"].values())
        == sum(v["cells"] for v in hazard["segments"])
        == 16941
    )
    assert hazard["canopy_pct"] == 5.895342659819373
    assert all(v["beginyear"] == v["endyear"] == 2024 for v in get("years"))


def test_public_files():
    for path in D.rglob("*.json"):
        safe(json.loads(path.read_bytes()))
    for suffix in ["md", "html"]:
        text = (D.parent / ("ravalli-163." + suffix)).read_text()
        safe(text)
        assert "lead" not in text.lower() and "avalanche review: unresolved" in text
        assert "142.48215089948712" in text and "no_record_found" in text
    disk = get("disk")
    assert disk["removed"] and disk["after"] > 6 * 2**30 and disk["metered"] < 2**30
    assert all(
        x["free_bytes"] >= 6 * 2**30 and "?" not in x["url"]
        for a in get("requests").values()
        for x in a["requests"]
    )
