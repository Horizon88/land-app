import json, gzip, re, subprocess
from pathlib import Path
from collections import Counter
import shapely as sh
from check_snowrecon_story import safe

D = Path(__file__).parent


def get(k):
    return json.loads((D / (k + ".json")).read_text())


cards = get("review")["cards"]
sites = [s for b in cards for s in b["sites"]]
EX = "not a lead: resort or club land"


def test_ugrc():
    d = get("deer")
    assert len(d["observations"]) == 4 and d["operating"]
    for r in d["observations"]:
        assert not r["linked"] and not r["errors"] and r["status"] == "unresolved"
        for x in r["intersections"]:
            assert (
                x["m2"] / r["area_m2"] == x["source_share"]
                and x["m2"] / x["parcel_m2"] == x["target_share"]
            )
            assert min(x["source_share"], x["target_share"]) < 0.99


def test_scope():
    a = get("strips")
    assert {"Ada", "Boise", "Gem", "Owyhee", "Valley", "Kootenai"} <= set(a["excluded"])
    assert not {r["county"] for r in a["strips"]} & set(a["excluded"])
    assert len(a["strips"]) == 15 and sum(r["pieces"] for r in a["strips"]) == 46988
    assert all(len(r["sha256"]) == 64 for r in a["strips"])
    assert a["previous"]["RP38N14E270010A"] == EX
    assert all(
        r["parcel"] not in a["previous"] for b in cards for r in b["lots"].values()
    )


def test_method():
    from mechanics102 import split, combos, same
    from snowrecon_ut_blocks_finish import contact

    a, b = sh.box(0, 0, 1, 1), sh.box(1, 0, 2, 1)
    assert len(split({1: a, 2: b}, sh.box(0.5, 0, 1.5, 1))) == 2
    assert not contact(a, sh.box(1, 1, 2, 2))["connected"]
    assert not same("", "") and not same("a", "b")
    assert list(combos([1, 2], {1: {2}, 2: {1}}, {1})) == [(1,), (1, 2)]


def test_control():
    b = get("benchmark")
    assert set(b) == {"40111707101010000", "40111708101010000", "40111705101010000"}
    west = b["40111707101010000"]
    assert (
        west["cell_gap_m"] == 0.9009776540697114
        and west["floor_triage"]
        and west["fit"]["n"] == 5
    )
    assert get("review")["controls"]["hashes"] == 70
    for commit, suffix in [("0105f964", ""), ("a8a61903", "_private")]:
        f = "scripts/snowrecon_search_gate2" + suffix + ".py"
        assert subprocess.check_output(
            ["git", "rev-parse", commit + ":" + f]
        ) == subprocess.check_output(["git", "hash-object", f])


def test_rank():
    a = json.loads(gzip.decompress((D / "inventory.json.gz").read_bytes()))
    safe(a)
    rows = [r for t in a["tables"].values() for r in t.values()]
    assert (
        len(rows) == 12396 and sum(r.get("floor_triage", False) for r in rows) == 2470
    )
    assert Counter(r["status"] for r in rows) == {
        "outside 5 m": 8015,
        "corner": 4053,
        "COG pending": 317,
        "no cell center": 11,
    }
    assert all(r["floor_triage"] == (r["fit"]["n"] >= 5) for r in rows if "fit" in r)
    assert len(cards) == 20 and len(sites) == 198
    for b in cards:
        assert (
            b["priority"]
            == b["area_m2"] * (b["high_m"] - b["fit"]["floor_m"])
            == a["blocks"][b["rank"] - 1]["priority"]
        )
        assert b["kind"] != "ownership_unverified" and not b["candidate"]
        for s in b["sites"]:
            assert (
                1 <= len(s["parts"]) <= 3
                and not s["candidate"]
                and len(s["travel"]) == 7
            )
            assert (s["status"] == "boundary review") == any(
                not v["ok"]
                for i in s["parts"]
                for v in b["lots"][str(i)]["cuts"].values()
            )


def test_excluded_last():
    assert [b["rule10"] == EX for b in cards] == [False] * 15 + [True] * 5
    assert sum(s["rule10"] == EX for s in sites) == 48
    for b in cards:
        assert all(
            r["neighbours"] and len(r["travel"]) == 7 for r in b["lots"].values()
        )
        for s in b["sites"]:
            assert (s["rule10"] == EX) == any(
                b["lots"][str(i)]["operating"]["tuple_hit"] for i in s["parts"]
            )
    for runs in get("review")["run_crossings"]:
        assert runs and all(r["length_m"] > 0 and "downhill" in r["uses"] for r in runs)


def test_native():
    rows = [s["native"] for s in sites if "native" in s]
    assert Counter(r["shortfall_m"] for r in rows) == {
        72.060302734375: 3,
        43.787353515625: 1,
    }
    assert all(
        r["status"] == "fail"
        and not r["grid"]["missing"]
        and all(v["identical"] for v in r["grid"]["windows"])
        for r in rows
    )


def test_privacy_disk():
    for f in D.glob("*.json"):
        safe(json.loads(f.read_text()))
        assert not re.search(
            r'"(?:owner|address|serial|postal|full_name|agent|email|registry|zip)"\s*:',
            f.read_text(),
            re.I,
        )
    d = get("disk")
    assert d["requests"] == len(d["root"]) == len(d["before"]) <= len(d["df"])
    assert d["minimum_free_bytes"] >= 6 * 2**30 and d["acquired_bytes"] < 2**30

    def unique(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)

    json.loads(
        Path("data/snowrecon_us_lidar_claims.json").read_bytes(),
        object_pairs_hook=unique,
    )
    assert get("review")["claims"] == []
