"""Public-only checks on the frozen endpoint backup and completed field run."""

import sys, json, hashlib, re
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_search_gate2 as g
    import snowrecon_search_gate2_private as sp
    import snowrecon_sources97 as src
    from check_snowrecon_story import safe
D = ROOT / "docs/snowrecon_us/corners97"
S = D.parent / "sweetgrass-result"


def get(key, d=D):
    return json.loads((d / (key + ".json")).read_bytes())


def test_road_service():
    assert (
        src.classify(
            dict(inventory={"county": {"Road_Class": 4}}, jurisdiction="county")
        )
        == "unknown"
    )
    assert (
        src.classify(
            dict(inventory={"on": {"STATE_MNT": "Yes"}}, jurisdiction="state highway")
        )
        == "maintained_no_winter_evidence"
    )
    d = get("approach97", S)
    assert d["verified_m"] == 19.808054486620467 and len(d["segments"]) == 18
    assert d["total_m"] == 22875.289680353882
    assert all(src.classify(x) == x["winter"] for x in d["segments"])
    assert len(get("minutes97", S)) == 32
    assert not any(
        any(x["within250_m"].values()) for x in get("availability97", S)["sources"]
    )
    assert "Rule 10 remains with Edmund" in (S / "index.md").read_text()


def test_frozen_inputs():
    s = get("summary")
    assert s["union"] == get("union", D.parent / "site91")["sha256"]
    assert (
        s["private"]
        == hashlib.sha256(Path(sp.__file__).read_bytes()).hexdigest()
        == "318accac26f632eb42f3c1928bb7ccc1052cf07f532cc4dc10588281077d7f81"
    )
    assert (
        s["shared"]
        == hashlib.sha256(Path(g.__file__).read_bytes()).hexdigest()
        == "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"
    )
    c = get("control", ROOT / "data/s2p90")
    assert c["modes"]["S2"] == c["modes"]["S2-P"]
    claims = get("snowrecon_us_lidar_claims", ROOT / "data")
    assert len(claims) == len({frozenset(k.split("+")) for k in claims})


def test_sweet_grass_corner():
    west = "40111707101010000"
    trio = sorted([west, "40111708101010000", "40111705101010000"])
    peaks = get("peaks")
    assert peaks[west]["cell_gap_m"] <= 5 < peaks[west]["center_gap_m"]
    assert any(
        x["corner"] == west and x["selection_rank"] and set(trio) <= set(x["lots"])
        for x in get("blocks")
    )
    assert "sweetgrass/close.json" in get("layouts")["+".join(trio)]["prior"]
    assert not any(
        len(x) > 1
        for x in g.same_owner({"a": {"b"}, "b": {"a"}}, {"a": 1, "b": 2}, ["a"])
    )


def test_private_and_metered():
    for p in D.glob("*.json"):
        safe(json.loads(p.read_bytes()))
        assert not re.search(
            r'"(Owner\w*|grantee|holder_name|address|mailing|street|zip)"\s*:',
            p.read_text(),
            re.I,
        )
    for p in [S / "sources97.json", *D.glob("*requests.json")]:
        log = json.loads(p.read_bytes())
        assert log["reserved"] <= 2**31
        blocked = set()
        for x in log["requests"]:
            assert (
                x["method"] == "GET"
                and x["url"].startswith("https://")
                and x["free_bytes"] >= 6 * 2**30
            )
            assert x["url"] not in blocked
            if x["http"] in (401, 403):
                blocked.add(x["url"])


def test_scope_and_decisions():
    s = get("summary")
    assert (s["lots"], s["adjacent"], s["checked"], s["high"]) == (1094, 725, 557, 292)
    rows = get("layouts")
    assert len(rows) == 115 and 0 < s["native"] <= 15
    assert len(get("neighbours")) == 20
    assert len(get("boundary")) == len(get("land")) == 86
    for group in [rows.values(), get("blocks")]:
        flags = [x["land"] == g.EXCLUDED for x in group]
        assert any(flags) and flags == sorted(flags)
    assert all(x["land"] == g.EXCLUDED for x in s["controls"])
    for x in rows.values():
        assert len(x["travel_km"]) == 7 and len(x["lots"]) <= 3
        assert (
            not x["claim"]
            and not x["promote"]
            and x["reason"] not in ("pass", "queued")
        )
        if "measurement" not in x:
            continue
        assert (
            x["best"]["outside_m"] == 0
            and x["best"]["upper_m"] >= 50
            and x["best"]["above_m"] >= 150
        )
        assert x["fit"]["status"] == "qualified" and x["land"] != g.EXCLUDED
        assert x["identity"] and all(
            y["resolution_m"] == 1 and y["different"] == 0 for y in x["identity"]
        )
        assert not x["native"]["missing"]
        assert x["under_150_m"] == 150 - x["measurement"]["return_m"]
        assert all(
            max(z["depth_m"], z["width_m"]) <= 5
            for i in x["lots"]
            for z in get("boundary")[i]["sources"].values()
        )
