"""Offline control, overlap, census, reach and backup checks for B71."""

import collections
import tempfile
import os
from pathlib import Path

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/b71hok")
import snowrecon_hok_b71 as h
from snowrecon_stale import changes


def check():
    from check_snowrecon_privacy import check_hok_b71

    check_hok_b71()
    for p in (h.CENSUS, h.OUT):
        assert not changes(p), changes(p)
    c, d = h.read(h.CENSUS), h.read(h.OUT)
    frozen = h.read(h.ex.PATH)
    assert frozen["lots"] == h.ex.exclusions()
    assert frozen["run146"] == h.ex.verify146("docs/snowrecon_r146.json")
    ids = h.eligible(c)
    assert len(ids) == len(c["edges"]) == 92763 and not set(ids).intersection(frozen["lots"])
    assert all(i in c["edges"][j] and j != i for i, e in enumerate(c["edges"]) for j in e)
    assert all(
        c["lots"][i]["share"] >= 0.3 and len(c["lots"][i]["dem"]) == len(c["lots"][i]["rd"]) == 4
        for i in ids
    )
    assert len(c["lots"]) + len(c["removed"]) == sum(
        t.get("whole", 0) - t.get("outside", 0) for t in c["towns"].values()
    )
    assert all(v[2] < 0.3 for v in c["removed"].values())
    assert {k for k, v in c["cells"].items() if v["share"] >= 0.3 and v["drop"] >= 150} == set(d["zone"])
    assert c["controls"] == d["controls"]
    ctrl = d["controls"]
    assert len(ctrl["bounds"]) == 4
    for k, v in ctrl["bounds"].items():
        print(k[:12], v)
        assert v["length"] >= 300 and v["gain"] >= 80 and v["relief"] >= 145
    native = ctrl["native"]
    assert (
        native["date"]["length_m"] == 322.8203834952186
        and native["date"]["gain_m"] == 136.30673982238034
    )
    assert native["hb"] == 120.2129897380309 and native["otaru"] == 179.4794851945877
    assert (
        ctrl["snow"]["difference"] == 129.4840529407733 and ctrl["snow"]["lapse"] == 124.05165108821724
    )
    # Cross-check the streaming counter independently on the smallest municipality.
    subset = {j for j, i in enumerate(ids) if c["lots"][i]["code"] == "01205"}
    small = {j: set(c["edges"][j]) for j in subset}
    assert len(list(h.m.groups(small))) == sum(
        n for k, n in c["counts"].items() if k.startswith("01205/")
    )
    with tempfile.TemporaryDirectory() as wd:
        raw = h.compile_sets(c, wd, 10000)
        test = dict(c, counts=raw)
        h.reconcile(test, c["aliases"])
        assert test["counts"] == c["counts"]
    assert sum(c["counts"].values()) == 4290637727
    assert d["new_dem"] <= 3000 and d["new_road"] <= 300
    stats = collections.Counter()
    seen = set()
    results = {}
    nearest = []
    for x in d["ledger"]:
        row = tuple(x["group"])
        assert len(row) <= 5 and row not in seen
        seen.add(row)
        assert ",".join(map(str, row)) not in c["aliases"]
        assert any(
            set(s) == set(row) for s in h.m.groups({j: set(c["edges"][j]) & set(row) for j in row})
        )
        stats[x["stage"]] += 1
        gaps = [j for j in row if d["coverage"][str(j)] < 1]
        if gaps:
            assert x["stage"] == "void" and gaps == x["missing"]
            continue
        assert x["id"] not in results
        results[x["id"]] = x
        if x["stage"] == "lift":
            assert x["margin"] >= 0
            continue
        for t in x["trials"]:
            gaps = [150 - t["median"], 135 - t["p25"]]
            if max(gaps) > 5 or min(gaps) > 0 or t["votes"] < 12:
                assert t["stage"] == "return"
            else:
                assert t["stage"] == "road" and t["live"] == "pass"
                r = t["road"]
                assert r["margin"] == 1000 - r["m"] < -300 and not r["thin"]
                nearest.append(r["m"])
        assert x["trials"][x["selected"]]["stage"] == x["stage"]
    assert stats == {"void": 11729, "return": 121, "road": 39, "lift": 5}
    assert len(seen) + d["counts"]["deferred"] == sum(
        n for k, n in c["counts"].items() if k.endswith("/queue")
    )
    assert len(d["cards"]) == 20
    for x, y in zip(d["cards"], sorted(results.values(), key=lambda r: min(r["km"].values()))):
        assert x["id"] == y["id"] and len(x["travel"]) == 7
        assert x["label"] == "methods disagree (live gate pass)"
        assert x["base"]["live"] == "pass" and x["base"]["lower"] < 159.41
        assert x["road"] == y["trials"][y["selected"]]["road"]
        assert x["lots"] == [ids[j] for j in y["group"]]
        assert all(v["gap"] <= 5 for v in x["contacts"].values())
    print(stats, "closest public road", min(nearest), "shared lots", 0)


if __name__ == "__main__":
    check()
