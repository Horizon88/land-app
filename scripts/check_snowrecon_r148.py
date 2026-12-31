"""Verify the road evidence, source joins, native bounds and disjoint scope offline."""

from collections import Counter, defaultdict
from statistics import median, quantiles
import math
from check_snowrecon_r147 import read, inp, changes


def bound(e):
    lo = [x[0] for x in e if x[0] is not None]
    hi = [x[1] for x in e if x[1] is not None]
    span = max(hi) - min(lo) if lo else None
    length = math.hypot(
        *(max(0, max(x[k + 2] for x in e) - min(x[k] for x in e) - 20) for k in (4, 5))
    )
    return 2 if length < 300 else 3 if span is None or span < 80 else 4


def check():
    from check_snowrecon_privacy import check_r148

    check_r148()
    assert changes(inp.R148) == []
    d = read(inp.R148)
    prior = read(inp.R147)
    st = d["stations"]
    assert len(st) == 3097 and not d["band"]
    ix = {
        k: i
        for i, k in enumerate(k for k, x in enumerate(prior["stations"]) if x["road"])
    }
    assert all(
        {k: v for k, v in st[i].items() if k != "nearest"} == prior["stations"][j]
        for j, i in ix.items()
    )
    assert all(x["road"]["m"] > 1300 and x["road"]["kind"] == "都道府県道" for x in st)
    assert min((x["road"]["m"], x["road"]["osm"]) for x in st) == (
        1940.3272448240143,
        225.231593633236,
    )
    assert d["osm"] == read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    assert len(d["ways"]) == 40
    assert sum(len(x["gsi"]) for x in d["ways"].values()) == 214
    nearest = defaultdict(list)
    for k, a in d["ways"].items():
        assert (
            a["nearest"] == min(a["within"].values()) and len(a["within"]) == a["count"]
        )
        assert a["status"] == a["winter"] == "unknown"
        for i, m in a["within"].items():
            assert 0 <= m <= 1000
            nearest[int(i)].append([m, k])
        assert all(
            g["key"] in d["pins"]
            and 0 <= g["metres"] <= 10
            and g["reason"] == "mixed"
            and g["rdCtg"] == "市区町村道等"
            for g in a["gsi"]
        )
    assert all(x["nearest"] == min(nearest[i]) for i, x in enumerate(st))
    assert all(
        x["checked"] and len(x["sha256"]) == 64 and x["url"].startswith("https://")
        for x in d["sources"].values()
    )
    assert {
        "village",
        "council",
        "ledger",
        "legal",
        "forestinfo",
        "farminfo",
        "winter0",
        "winter1",
        "plowlist0",
    } <= d["sources"].keys()
    assert len(d["rows"]) == 216 and d["rows"][0]["pairs"][0][1] == 158.31492343749014
    assert set(x["id"] for x in d["rows"]) == {
        k for k, v in prior["cases"].items() if v["status"] == "road over 1300"
    }
    seen = set()
    for row in d["rows"]:
        assert (
            row["gate"] == "fail"
            and row["evidence"] is None
            and len(row["travel"]) == 7
        )
        pairs = [
            [ix[k], m, q, n, l]
            for l, m, q, n, k in prior["cases"][row["id"]]["review"]
            if m >= 150 and q >= 135 and n >= 12 and prior["stations"][k]["strict"]
        ]
        assert row["pairs"] == sorted(
            pairs, key=lambda x: (-x[1], st[x[0]]["road"]["m"])
        )
        assert row["closest"] == min(pairs, key=lambda x: st[x[0]]["road"]["m"])[0]
        seen.update(p[0] for p in pairs)
    assert seen == set(range(3097))
    t = d["terrain"]
    assert d["new"] <= 150 and t["new"] <= 250
    assert all(len(v) == 64 for v in {**d["pins"], **t["pins"]}.values())
    assert t["isolation"]["activeOverlap"] == 0
    lots = read(inp.R145_CENSUS)["lots"]
    ids = sorted(k for k, x in lots.items() if not x["stop"])
    used = {ids[i] for row in t["groups"] for i in row}
    used.update(
        prior["graph"]["ids"][i]
        for x in d["rows"]
        for i in prior["cases"][x["id"]]["group"]
    )
    assert len(used) == t["isolation"]["used"] == 1886
    assert used <= read("scripts/snowrecon_hok_b71_exclusions.json")["lots"].keys()
    other = read(inp.HOK_B71_CENSUS)["lots"]
    assert all(
        lots[k]["share"][0] >= 0.5 and (k not in other or other[k]["stop"])
        for k in used
    )
    assert len(t["groups"]) == len(t["bands"]) == len(t["codes"]) == 191595
    assert len(set(map(tuple, t["groups"]))) == 191595
    assert Counter(t["codes"]) == {1: 3182, 2: 1963, 3: 183482, 4: 2968}
    stats = defaultdict(Counter)
    for j, (group, band, code) in enumerate(zip(t["groups"], t["bands"], t["codes"])):
        keys = list(map(str, group))
        assert 1 <= len(keys) <= 5 and min(t["osm"][i] for i in keys) <= 1300
        assert code == (
            1
            if min(t["public"][i] for i in keys) > 1000
            else bound([t["extrema"][i] for i in keys])
        )
        reason = {
            1: "no gate road within 1,000 m",
            2: "length bound",
            3: "gain bound",
        }.get(code)
        if code == 4:
            x = t["jobs"][str(j)]
            reason = x.get("reason", x.get("pending"))
        stats[t["town"][keys[0]] + "/" + str(10 * band)][reason] += 1
    assert stats == t["stats"] and len(t["jobs"]) == 2968
    measured = [x for x in t["jobs"].values() if "drops" in x]
    assert (
        len(measured) == 166 and max(x["best"] for x in measured) == 81.54480421912334
    )
    for x in measured:
        assert x["tested"] == x["fit_count"] and x["votes"] == len(x["drops"]) == 16
        assert (
            x["median"] == median(x["drops"])
            and abs(x["p25"] - quantiles(x["drops"], method="inclusive")[0]) < 1e-10
        )
        assert (
            x["reason"] == "return shortfall"
            and x["baseUnavailable"] == 0
            and all(n == 0 for n in x["void"].values())
        )
    print(
        "216 configurations, 3097 bases, 40 ways, 191595 sets, 166 measured, zero passes"
    )
    return d


if __name__ == "__main__":
    check()
