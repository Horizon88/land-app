"""Offline replay of the complete retained population."""

import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import snowrecon_mt121 as m
    from check_snowrecon_story import safe


def ledger(name):
    return m.read(m.D / (name + ".json"))


def test_shapes_and_stations():
    parts = ledger("polygons")
    assert [len(parts[k]) for k in ["fse", "ext"]] == [9, 159]
    rows = ledger("layouts")
    assert len(rows) == 437
    assert rows[0]["archived_m"] == 175.6771240234375
    assert rows[0]["fit"]["sixth_km"] == 60.0582553011133
    assert all(r["fit"]["n"] == 5 for r in rows[:21])
    for r in rows[:433]:
        g = m.union(parts[r["group"]], r["key"])
        ll = m.transform(m.edge.ll, g)
        f = r["fit"]
        assert (ll.centroid.x, ll.centroid.y) == (f["lon"], f["lat"])
        assert ll.equals_exact(m.sh.geometry.shape(r["outline"]), 0)
        assert (f["sixth_km"] <= 60) == (f["n"] >= 6)
        assert set(r["travel"]) == {
            "strip",
            "public",
            "airline",
            "major",
            "town",
            "city50k",
            "city100k",
        }
    assert m.union({}, rows[0]["key"]) is None
    assert sum(x["raw_m2"] - x["kept_m2"] > 0.01 for x in parts["ext"].values()) == 2


def test_scope_roles():
    rows = ledger("layouts")
    ext = rows[21:433]
    assert Counter(x["status"] for x in ext) == {
        "still_n5": 250,
        "r2_fail": 94,
        "centroid_only": 64,
        "recovered_floor": 4,
    }
    assert sum(len(x["comparisons"]) for x in ext) == 1027
    assert all(not x["candidate"] and not x["discretion"] for x in rows)
    assert all(
        "rank" not in x and 44 < x["fit"]["lat"] < 50 and -117 < x["fit"]["lon"] < -104
        for x in rows
    )
    for r in ext:
        assert m.connected(r["key"], r["edges"])
        ok = False
        for c in r["comparisons"]:
            assert set(c["added"]) == set(r["key"].split("+")) - set(
                c["original"].split("+")
            )
            if r["fit"]["floor_m"] is None:
                assert not c.get("floor_via_extension")
                continue
            assert set(c["roles"]) == set(c["added"])
            if all(v["role"] != "centroid_only" for v in c["roles"].values()):
                assert c["floor_via_extension"]
                assert all(
                    v["with_proxy_m"] - v["without_proxy_m"] > 10
                    for v in c["roles"].values()
                )
                ok = True
        assert ok == (r["status"] == "recovered_floor")
        if ok:
            assert r["fit"]["n"] >= 6 and r["fit"]["r2"] >= 0.4
            assert r["screen"]["kind"] == "10 m estimate" and not r["screen"].get(
                "best"
            )
            assert r["short_m"] > 29 and "measurement" not in r
    assert m.role({"maximum_m": 140}, {"maximum_m": 150})["role"] == "centroid_only"


def test_controls():
    assert ledger("control") == m.read("data/s2p90/control.json")
    a, b, t, p = ledger("layouts")[-4:]
    assert [a["short_m"], b["short_m"]] == [29.15924105347449, 29.16851839722449]
    assert t["key"] == "40111705101010000+40111707101010000+40111708101010000"
    for r in [t, p]:
        assert r["fit"]["floor_m"] == 2236.420707153126
        assert r["measurement"]["return_m"] == 482.558837890625
        assert r["measurement"]["vertical_m"] == 804.4054647218741
        assert r["status"] == "steep_review" and "unresolved" in r["reason"]


def test_retry_and_budget():
    table = ledger("photos")
    assert set(table) == {
        k for k, r in m.read(m.PEAKS)["plots"].items() if r["status"] == "unknown"
    }
    assert len(table) == 39 and len({v["gnis"] for v in table.values()}) == 26
    assert {r["gnis"] for r in table.values() if r["photos"]} == {"781801", "862399"}
    for r in table.values():
        if not r["photos"]:
            assert r["status"] == "unknown"
        for p in r["photos"]:
            assert (
                p["credit"]
                and p["rights"] == "Public domain"
                and p["url"].startswith("https://commons.wikimedia.org/wiki/File:")
            )
    hosts = {}
    for x in ledger("requests"):
        assert x["free"] >= 6 * 2**30
        h = hosts.setdefault(x["host"], [])
        assert sum(a["code"] == 429 for a in h) < 2
        if h:
            assert x["epoch"] >= max(h[-1]["next"], h[-1]["epoch"] + 5)
        h.append(x)
    assert (
        sum(x["bytes"] for x in ledger("requests")) == ledger("disk")["meter"] < 2**30
    )
    for file in m.D.iterdir():
        assert file.suffix in {".html", ".json", ".md"}
        if file.suffix == ".json":
            safe(m.read(file))
