"""Check the road-first survey against the earlier census without network or local tiles."""

from collections import Counter, defaultdict
from pathlib import Path
import snowrecon_hok_b71_r2_report as h
from snowrecon_stale import changes
from check_snowrecon_privacy import check_hok_b71, check_hok_b71_r2


def check():
    check_hok_b71()
    check_hok_b71_r2()
    for key in (h.OUT2, h.LEDGER):
        assert changes(key) == []
    c, d, ledger, previous = map(h.read, (h.CENSUS, h.OUT2, h.LEDGER, h.OUT))
    ids = h.eligible(c)
    frozen = h.read(h.scope.FILE)
    assert frozen["head"] == h.scope.PIN
    source = Path("docs/snowrecon_r147.json")
    if source.exists():
        assert not set(ids).difference(h.isolation(c)).intersection(h.scope.scope(source)["lots"])
    retained = set(ids) - set(h.isolation(c))
    assert len(retained) == 92760 and not retained.intersection(frozen["lots"])
    assert len(h.read(h.ex.PATH)["lots"]) == 48249
    assert d["controls"] == ledger["zone"]["control"]
    assert d["controls"]["nearest"][0] == 1987.3910462802137
    assert sorted(a["osm"]["m"] for a in d["controls"]["buffer"].values()) == [
        39.997336229185876,
        256.86534506392366,
    ]
    assert len(ledger["replay"]) == 165
    assert {k for k, v in ledger["replay"].items() if v is None} == {
        x["id"] for x in previous["ledger"] if x["stage"] == "lift"
    }
    assert set(ledger["replay"]) == {x["id"] for x in previous["ledger"] if x["stage"] != "void"}
    assert all(v is None or v <= 1300 for v in ledger["replay"].values())
    assert sum(d["bands"].values()) == len(ids)
    assert d["bands"] == ledger["lots"]["counts"]
    assert [d["queue"][k]["total"] for k in ["queue", "unresolved", "incomplete"]] == [
        2044036235,
        19703786,
        11729,
    ]
    for v in d["queue"].values():
        assert v["total"] == v["contact"] + v["outside"] + v["buffer"]
    zone = ledger["zone"]["cells"]
    assert set(zone) == set(previous["zone"])
    assert Counter(x["reason"] for x in zone.values()) == d["cells"]
    items = ledger["triples"]
    assert len(items) == len(ledger["profiles"]) == len(ledger["covers"]) == 14503
    assert ledger["rank"] == sorted(range(len(items)), key=lambda i: h.rank(items[i]))
    by = Counter(x["mesh"] for x in items)
    assert d["cells"]["unresolved_near_miss"] == 166
    assert d["cells"]["return below 145 m"] == 1607
    for k, v in zone.items():
        if v["reason"] == "return below 145 m":
            assert v["halo"] < 140, k
        if v["reason"] == "unresolved_near_miss":
            assert 140 <= v["halo"] < 145, k
        assert (v["m"] > 1300) == (v["reason"] == "no mapped road within 1,300 m")
        assert by[k] == v.get("triple", 0)
    assert d["newDEM"] <= 3000 and d["newRoad"] <= 400
    assert (
        Counter(
            "uncached" if "reason" in p else "void" if p["missing"] else "complete"
            for p in ledger["profiles"]
        )
        == d["profiles"]
    )
    links = defaultdict(set)
    for i, (x, v) in enumerate(zip(items, ledger["covers"])):
        assert x["bound"] >= 145 and 300 <= x["length"] <= 1200 and x["cross"] <= 8 and x["gain"] >= 80
        assert (v["reason"] == "covered") == bool(v.get("choices")) and len(v.get("choices", [])) <= 4
        assert min(v["uncovered_m2"], v["uncovered_m"], *v["unmapped"]) >= 0
        for row in v.get("choices", []):
            assert 1 <= len(row) <= 5 and all(ids[j] in retained for j in row)
            seen = {row[0]}
            for _ in row:
                seen.update(j for a in list(seen) for j in c["edges"][a] if j in row)
            assert seen == set(row)
            links[tuple(row)].add(i)
    measured = ledger["measured"]
    assert len(links) == len(measured) == 34
    for x in measured.values():
        assert set(x["triples"]) == links[tuple(x["row"])]
    assert Counter(x["stage"] for x in measured.values()) == d["stages"] == dict(void=29, lift=1, snow=4)
    assert {x["id"] for x in d["cards"]} == {k for k, v in measured.items() if v["stage"] == "snow"}
    for x in d["cards"]:
        assert all(x[k] == v for k, v in measured[x["id"]].items())
        assert (
            x["base"]["mesh"]["G02-12"] == 107 < x["base"]["required"] and x["label"] == "live gate fail"
        )
        assert x["station"]["median"] == 193.99702364375156 and x["station"]["p25"] == 193.1868018220406
        assert x["trials"][x["selected"]]["votes"] == 16 and len(x["travel"]) == 7
        assert x["contacts"] and x["resorts"][0][0] > 0
    assert [int(x["id"]) for x in d["frontier"]] == h.frontier(items)
    for x in d["frontier"]:
        i = int(x["id"])
        assert (
            x["triple"] == items[i]
            and x["profile"] == ledger["profiles"][i]
            and x["cover"] == ledger["covers"][i]
        )
        assert x["cover"]["reason"] == "no clearable cover" and len(x["travel"]) == 7
        r = x["road"]
        assert (
            r["m"] > 1000 and r["excess"] == r["m"] - 1000 and set(r["tested"]) <= ledger["pins"].keys()
        )
        assert r["publicSeparationLowerBound"] == r["m"] - r["osm"]["m"] > 0
    assert len(d["discrepancies"]) == 19
    assert d["discrepancies"] == [x["id"] for x in d["frontier"] if x["road"]["osm"]["m"] <= 1000]
    print("No overlap. 14,503 triples, 34 layouts, 20 public-road checks, no pass.")


if __name__ == "__main__":
    check()
