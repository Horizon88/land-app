"""MT extension acceptance, including the original Wyoming radius fixture."""

import json, sys
from collections import Counter
from unittest.mock import patch
from pathlib import Path

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_mt119 as m
    from check_snowrecon_story import safe
    from snowrecon_dossiers import records


def load(name):
    return m.read(m.D / (name + ".json"))


def test_all_originals_offline():
    rows = load("population")
    assert len(rows) == 1075
    refs = Counter(s["pr"] for r in rows.values() for s in r["sources"])
    assert refs[738] == 23 and refs[746] == 83
    with patch.object(m.gate.sl, "fetch", m.cached):
        for _, v in m.originals():
            if (v.get("fit") or {}).get("n") == 5:
                m.replay(v["fit"])
                assert "+".join(sorted(v["lots"])) in rows
        for k, r in rows.items():
            assert k == "+".join(sorted(r["lots"]))
            assert (
                r["fit"]["n"] == 5
                and r["fit"]["floor_m"] is None
                and not r["candidate"]
            )
            assert (
                r["stations"][4]["km"]
                <= 60
                < r["stations"][5]["km"]
                <= r["stations"][6]["km"]
            )
            assert (
                r["kept"]
                == (not r["reasons"])
                == (
                    r["stations"][5]["km"] <= 65
                    and ((r["p90_m"] or 0) >= 130 or (r["native_m"] or 0) >= 140)
                )
            )
        wy = m.read(Path("data/snowrecon_us_wy107/register.json"))["rows"][0]
        assert m.gate.floor(*wy["centroid"], 60)["n"] == 5
        assert 61.8 <= m.station_rows(*wy["centroid"])[5]["km"] <= 62.03
    missing = load("missing")
    assert len(missing) == 20 and not missing.keys() & rows.keys()
    assert all(
        v["missing"] and not v["candidate"] and (v["native"] or 0) < 140
        for v in missing.values()
    )


def test_positive_edges_and_roles():
    def edge(reason, length):
        return dict(reason=reason, connected=True, shared_m=length)

    g = m.graph(
        {
            "a": {
                "b": edge("same group", 1.2),
                "c": edge("other", 10),
                "d": edge("same group", 0),
            },
            "b": {},
            "c": {},
            "d": {},
        }
    )
    assert list(m.grow(["a"], g)) == [("a", "b")]
    original = dict(screen=dict(maximum_m=170), road_m=990)
    assert (
        m.role(dict(screen=dict(maximum_m=169), road_m=990), original)["role"]
        == "centroid_only"
    )
    assert m.role(original, dict(road_m=1001))["role"] == "road_lot"
    assert m.role(dict(screen=dict(maximum_m=201)), original)["role"] == "return_lot"


def test_extensions():
    originals, changes, extended, terrain = map(
        load, ["population", "extensions", "extended", "terrain"]
    )
    assert len(changes) == 118 and changes.keys() == {
        k for k, v in originals.items() if v["kept"]
    }
    assert len(extended) == 120
    recovered = set()
    for root, c in changes.items():
        if not c["extensions"]:
            assert c["reason"]
        for key, x in c["extensions"].items():
            assert (
                set(root.split("+")) < set(key.split("+")) and len(key.split("+")) <= 5
            )
            assert all(min(e.values()) > 0 for e in x["edges_m"].values() if e)
            if x["status"] == "missing_cache":
                assert x["reason"]
                continue
            v = extended[key]
            assert not v["candidate"]
            assert x["shift_m"] >= 0 and len(x["station_km"]) >= 7
            if x["status"] == "floor_via_extension":
                recovered.add(key)
                assert (
                    v["fit"]["n"] >= 6
                    and v["fit"]["r2"] >= 0.4
                    and v["fit"]["floor_m"] is not None
                )
                assert x["roles"].keys() == x["edges_m"].keys()
                assert all(
                    t["role"] != "centroid_only" and len(t) >= 3
                    for t in x["roles"].values()
                )
    assert len(recovered) == 2
    trio = "40111705101010000+40111707101010000+40111708101010000"
    assert trio in recovered and extended[trio]["fit"]["floor_m"] == 2236.420707153126
    assert terrain[trio]["measurement"]["return_m"] == 482.558837890625
    assert terrain[trio]["measurement"]["vertical_m"] == 804.4054647218741
    assert not any(
        t["candidate"] or t["lead"] or t["discretion"] for t in terrain.values()
    )
    sensitive = {k for k, v in extended.items() if v.get("status") == "floor_sensitive"}
    assert len(sensitive) == 2
    for k in sensitive:
        assert extended[k]["fit"]["floor_m"] is None
        assert terrain[k]["reason"] == "no route floor"
        assert "measurement" not in terrain[k]
        assert any(
            c["extensions"].get(k, {}).get("status") == "floor_sensitive"
            for c in changes.values()
        )


def test_disk_privacy_archive():
    log = [json.loads(line) for line in (m.D / "disk.jsonl").read_text().splitlines()]
    assert all(x["requests"] == x["bytes"] == 0 for x in log if "kind" in x)
    assert all(
        x[d]["free"] >= 5 * 2**30
        for x in log
        if "before" in x
        for d in ["before", "after"]
    )
    for path in m.D.glob("*.json"):
        safe(m.read(path))
    archive = m.read(m.US.parent / "dossiers/us-mt119.json")
    travel = load("travel")
    assert len(archive) == len(travel) == 1117
    for (k, v), a in zip(records("mt119", "+map"), archive):
        assert a["geometry"]["coordinates"] == [v["fit"]["lon"], v["fit"]["lat"]]
        assert len(travel[k]) == 7
