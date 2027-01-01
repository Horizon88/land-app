"""Offline former-area coverage, outcome, privacy and non-overlap checks."""

from collections import Counter
from pathlib import Path
import json
from snowrecon_b71_r6_scope import digest, SCOPE
import snowrecon_inputs as inp
from snowrecon_stale import changes
from check_snowrecon_privacy import check_b71_r6


def read(path):
    return json.loads(Path(path).read_bytes())


def check():
    check_b71_r6()
    assert not changes(inp.B71_R6), changes(inp.B71_R6)
    d = read(inp.B71_R6)
    c = read(inp.B71_R6_CENSUS)
    assert c["scope"] == digest(SCOPE.read_bytes())
    assert len(c["sources"]) == 3 and all(len(s["sha256"]) == 64 and s["date"] for s in c["sources"])
    rows = d["cards"]
    seeds = {x["id"]: x for x in c["seeds"]}
    assert len(rows) == len(seeds) == len({x["id"] for x in rows}) == 214
    assert {x["osm"] for x in rows} == set(seeds)
    assert sum(x["pref"] == "01" for x in rows) == 27
    assert Counter(x["outcome"] for x in rows) == {
        "fail": 4,
        "no eligible cover": 14,
        "no archive (G空間 closed)": 193,
        "not a lead: resort or club land": 3,
    }
    assert all(x["classification"] == "operating or reopened" for x in rows[-3:])
    assert d["newDEM"] <= 3000 and d["roads"] == 0
    used = set()
    members = 0
    for x in rows:
        src = seeds[x["osm"]]
        assert x["status"] in ("abandoned", "disused") or {t["status"] for t in x["lifts"]} == {
            "disused"
        }
        assert x["classification"] == src["classification"] and x["note"] and x["sources"]
        assert all(x["osm"] in c["search"][k]["ids"] for k in x["sources"])
        if x["classification"] == "closed, evidenced":
            assert x["citation"]["link"] and x["citation"]["date"]
        assert len(x["travel"]) == 7 and all(n and km >= 0 for n, km in x["travel"].values())
        assert all(0 <= a["m"] <= 15000 for a in x["near"])
        if src["outcome"] != "queued":
            assert x["outcome"] == src["outcome"] and "lots" not in x
            continue
        assert any(
            c["archive"][k]["size"] and c["archive"][k]["status"] == "verified"
            for k, t in x["archives"].items()
            if t == "verified"
        )
        used.update(x["lots"])
        members += sum(t["member"] for t in x["lots"].values())
        assert x["eligible"] == sum(t["member"] and not t["stop"] for t in x["lots"].values())
        for t in x["lots"].values():
            assert t["gap"] <= 5 and (not t["prior"] or t["stop"] == "earlier footprint")
            if not t["stop"]:
                assert not {"operating", "development", "building", "protection"} & t["layers"].keys()
        assert all(l["outsideM"] > 0 and l["hold"] for l in x["lifts"])
        if x["outcome"] == "no eligible cover":
            assert not x["eligible"] and x["reason"]
        elif x["unit"] == "cm":
            assert x["actual"] == max(x["snow"].values()) and x["limit"] == 172 + 10.709340522994108
            assert x["margin"] == x["limit"] - x["actual"] > 0
        else:
            n = x["native"]
            assert (
                n["fit"]["coverage"] == 1 and n["fit"]["profiled"] == 5039 and not n["fit"]["fit_count"]
            )
            assert n["attempts"][0] == n["fit"]["attempt"] and x["margin"] == x["actual"] - 8 > 0
            assert len({str(t["line"]) for t in n["attempts"]}) == 20
            angles = [t["cross_deg"] for t in n["attempts"]]
            assert angles == sorted(angles) and angles[0] == x["actual"]
    assert len(used) == d["surveyHashes"] == 409 and members == 126
    parent = read(inp.HOK_B71_R4_CENSUS)
    blocks = read(inp.HOK_B71_R4_LEDGER)["deferred"]
    assert len(blocks) == 2024
    reserved = {parent["ids"][i] for b in blocks for i in parent["groups"][int(b)]}
    reserved.update(read("docs/snowrecon_r151_census.json")["lots"])
    assert digest("".join(sorted(reserved)).encode()) == read(SCOPE)["reserved"]
    assert len(reserved) == d["reserved"]
    reserved.update(read("scripts/snowrecon_hok_b71_r5_scope.json")["held"])
    assert not used & reserved and d["reserved"] == read(SCOPE)["count"]
    control = read(inp.HOK_B71_R5)["cards"][0]
    assert (
        control["trial"]["median"] == 152.49840906583427
        and control["road"]["m"] == 2009.5492365863531
        and control["status"] == "road review"
    )
    print("214 seeds · 409 hashes · zero B72 overlap · 20 alternative lift misses · no leads")


if __name__ == "__main__":
    check()
