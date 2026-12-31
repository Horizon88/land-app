"""Offline census, privacy and single-gate reconciliation with optional lane audit."""

import argparse
from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r151


def verify(c, d):
    assert (
        len(c["towns"]) == 95
        and sum(bool(x["sha256"]) for x in c["towns"].values()) == 34
    )
    assert all(x["sha256"] in (None, x["pin"]) for x in c["towns"].values())
    assert Counter(x[0] for x in c["snow"].values()) == {
        "strict": 828,
        "wide": 34,
        "live-only": 2534,
        "missing": 123,
        "fail": 18261,
    }
    for tier, live, z, difference, lower, lapse in c["snow"].values():
        if tier in ("strict", "wide"):
            assert (
                difference >= lower >= 159.41
                and lapse >= 149.41
                and (lapse >= 159.41) == (tier == "strict")
            )
    a = c["controls"]
    assert a["native"] == read(inp.R147)["controls"]
    assert all(
        x["length"] >= 300 and x["gain"] >= 80 and x["relief"] >= 145
        for x in a["bounds"].values()
    )
    assert a["snow"]["7"]["strict"] and a["snow"]["8"]["strict"]
    for i in range(7):
        v = a["snow"][str(i)]
        assert v["live"] == "fail" and v["mesh"]["G02-12"] == 91
    assert not next(x for k, x in a["snow"].items() if k.startswith("15a79502001b"))[
        "strict"
    ]
    eligible = {k for k, x in c["lots"].items() if not x.get("stop")}
    assert len(eligible) == 11698 and eligible.isdisjoint(c["review"])
    assert all(
        40000 < x["m"] <= 80000 and sum(x["shares"]) >= 0.5 for x in c["lots"].values()
    )
    assert sorted(i for x in c["rows"] for i in x["members"]) == sorted(eligible)
    assert len(c["rows"]) == 1142
    assert sorted(c["queue"]) == [
        i for i, x in enumerate(c["rows"]) if not x.get("reason")
    ]
    assert set(map(str, c["queue"])) == d["results"].keys() and len(c["queue"]) == 126
    assert set(d["pins"]) == {k for i in c["queue"] for k in c["rows"][i]["keys"]}
    assert (
        len(d["newKeys"]) == 1794
        and set(d["newKeys"]) <= d["pins"].keys()
        and d["coverage"]["roadKeys"] == 0
    )
    for row in d["results"].values():
        f = row["fit"]
        assert not f.get("capped")
        if f.get("pending") or f["coverage"] < 1:
            assert row["status"] == "pending"
        else:
            assert (
                row["status"] == "fail"
                and row["margin"] > 0
                and row["limit"] is not None
            )
        for x in row["trials"]:
            assert x["median"] < 145 and len(x["drops"]) == 16
            for j in x["indices"]:
                v = row["traces"][j]
                assert (
                    abs(v["median"] - x["median"]) < 1e-6
                    and v["base"]["live"] == "pass"
                )
    assert (
        Counter(x["status"] for x in d["results"].values())
        == d["summary"]
        == dict(fail=60, pending=66)
    )
    assert (
        len(d["cards"]) == 6
        and max(x["median"] for x in d["cards"]) == 105.34310570531139
    )
    misses = d["backup"]["rows"]
    assert len(set(x["ref"] for x in misses)) == len(misses) == 282
    assert all(len(x["travel"]) == 7 for x in [*misses, *d["cards"]])
    assert [x["normalized"] for x in misses] == sorted(x["normalized"] for x in misses)
    for x in misses:
        assert x["median"] >= 150 and x["p25"] >= 135 and x["votes"] >= 12
        gap = x["road"] - 1000
        short = x["required"] - x["live"]
        assert (gap > 0) != (short > 0)
        assert x["gap"] == max(gap, short)
        assert x["normalized"] == x["gap"] / (1000 if gap > 0 else x["required"])
    assert all(
        x["matched"] + x["remaining"] == x["total"] for x in d["backup"]["audit"]
    )


def check():
    check_r151()
    assert changes(inp.R151) == changes(inp.R151_CENSUS) == []
    c = read("docs/snowrecon_r151_census.json")
    d = read(inp.R151)
    verify(c, d)
    return c, d


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane4", help="Git commit or fetched remote branch")
    args = parser.parse_args()
    c, d = check()
    if args.lane4:
        from snowrecon_r151 import exclusions, SCOPE, digest

        assert c["scope"] == digest(SCOPE)
        excluded, ids, pins = exclusions(args.lane4)
        assert not excluded.intersection(c["lots"])
        print(len(ids), "lane 4 hashes, no overlap")
    print(
        "Run 151 · 126 native checks · 60 fail, 66 pending · 282 historical single-gate misses"
    )
