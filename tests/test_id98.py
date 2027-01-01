import os
import sys
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_id98 as b
    from check_snowrecon_story import safe


def data(name):
    return b.read(b.D / (name + ".json"))


def test_replay():
    s = data("summary")
    assert (
        s["gate_sha256"]
        == sha256(Path(b.g.gate.__file__).read_bytes()).hexdigest()
        == b.r.c.SHA
    )
    assert (
        s["module"]
        == sha256(Path(b.scan.private.__file__).read_bytes()).hexdigest()
        == b.scan.PIN
    )
    assert s["calibration"] == b.read(b.g.ROOT / "data/s2p90/control.json")
    assert s["calibration"]["modes"]["S2"] == s["calibration"]["modes"]["S2-P"]
    assert s["controls"][-1]["label"] == "Yellowstone Club"
    assert all(x["land"] == b.g.gate.EXCLUDED for x in s["controls"][1:])
    assert 0 < s["bytes"] <= 2**31 and min(s["disk"]) >= 6 * 2**30
    assert s["native"] == 0 and "AWDB location-blocked" in s["alaska"]
    for p in b.D.rglob("*.json"):
        safe(b.read(p))


def test_station_filter():
    before = b.read(b.D.parent / "id95/Big-Hole/coverage.json")["windows"]
    windows = data("windows")
    assert len(windows) == 52 and set(windows) == {
        k for k, v in before.items() if not v["valid"]
    }
    after = data("Big-Hole/coverage")
    assert len(after["windows"]) == 4 and not after["distinct_bottoms"]
    assert not data("Big-Hole/corridors")
    terrain = data("terrain")
    for k, v in windows.items():
        assert not before[k]["tiles"] and terrain["products"][v["tile"]] and v["cause"]
        fit = b.r.f.fit(b.box(k))
        assert fit["n"] == v["fit"]["n"]
        if fit["n"] < 5:
            assert v["status"] == "floor_triage_skip" and k not in after["windows"]
            assert v["floor_triage"] == f"n={fit['n']}"
        else:
            assert v["status"] == "screened" and v["counties"] == ["Clark"]
            c = v["coverage"]
            assert c == after["windows"][k] and c["valid"] == c["core_cells"] > 0
            assert len(c["sha256"]) == 64 and c["tiles"] == [terrain["downloaded"]]
    union = data("Big-Hole/unions")["groups"]["Big Hole"]["counties"]["Clark"]
    assert (
        union["features"] == union["requested"] == 3728 and len(union["sha256"]) == 64
    )


def test_query_get_only():
    with patch.object(b.g, "get", return_value={"features": []}) as get:
        b.query("https://example.invalid", objectIds=",".join(map(str, range(100))))
        assert get.call_count == 2
        assert all(
            x.args[0] == "https://example.invalid/query" for x in get.call_args_list
        )
        with pytest.raises(ValueError):
            b.query("https://utility.arcgis.com/usrsvcs/servers/")
        assert get.call_count == 2


def test_manual_holds():
    s = data("sources")
    for name in ["Lemhi", "Cassia"]:
        assert s[name]["state_count"] == 0 and not s[name]["alternate_layers"]
    assert s["subset"]["count"] == 192 and "Owner" not in s["subset"]["fields"]
    cassia = data("cassia")
    assert cassia["restricted_requests"] == 0 and cassia["prior_http"] == 403
    assert len(cassia["windows"]) == 97
    assert all(
        v["status"] == "floor_triage_skip" and v["fit"]["n"] < 5
        for v in cassia["windows"].values()
    )
    rows = data("manual")
    assert len(rows) == 14 and {i for i, x in rows.items() if not x["polygons"]} == {
        "6",
        "9",
        "15",
        "22",
    }
    for v in rows.values():
        assert v["basis"] == "private_by_exclusion" and len(v["travel"]) == 7
        assert v["status"] == (
            "ownership_unverified" if v["polygons"] else "no_open_parcel_geometry"
        )
        assert (
            not {"block", "candidate", "same_record", "tier", "grid", "ids"} & v.keys()
        )


def test_deferred():
    old = b.read(b.r.D / "deferred.json")
    rows = data("wa")
    assert list(rows) == sorted(old)[:60] and list(data("deferred")) == sorted(old)[60:]
    assert len(data("deferred")) == 293
    unique = {}
    for k, v in rows.items():
        assert v["county"] == "King" and v["travel"] == old[k]["travel"]
        assert v["status"] == "ownership_unverified"
        assert not {"block", "groups", "candidate", "tier", "grid"} & v.keys()
        assert set(v["contacts"]) == set(v["lots"]) == set(k.split("+"))
        for i, edges in v["contacts"].items():
            assert unique.setdefault(i, edges) == edges
            assert edges and all(
                e["same_record"] is None
                and e["gap_m"] <= 5
                and e["lot"] in data("neighbours")
                for e in edges
            )
    assert len(unique) == 18 and sum(map(len, unique.values())) == 136
    checks = data("neighbours")
    assert sum(bool(checks[i]["high_value"]) for i in unique) == 15
    assert all(
        v["public"] is None and v["operating_name"] is None for v in checks.values()
    )
    assert all(
        not v["new"] and v["status"] == "pending_lidar" for v in data("tnm").values()
    )


def test_operating():
    m = data("maps")
    assert all(m["direct_name_checks"].values())
    assert m["prior"]["sampled"] == m["intersecting"] == 10
    assert m["prior"]["possible_operator"] == m["targhee_reference_hits"] == 8
    for k in ["Grand Targhee", "Kelly Canyon", "Pomerelle", "Magic Mountain"]:
        assert data("operating")[k] == {"status": "operating", "geometry": "Polygon"}
