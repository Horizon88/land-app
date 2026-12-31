"""Offline inventory checks and optional native and classified-road replay."""

import argparse, json
from collections import Counter
from snowrecon_stale import changes
import snowrecon_inputs as inp


def read(p):
    return json.loads((inp.ROOT / p).read_bytes())


def check():
    from check_snowrecon_privacy import check_r147

    check_r147()
    assert changes(inp.R147) == []
    d, c, v = map(read, [inp.R147, inp.R145_CENSUS, inp.R146])
    assert d["isolation"]["overlap"] == 0
    assert d["isolation"]["strict"] == sum(
        x["share"][0] >= 0.5 and x["stop"] in (None, "claimed")
        for x in c["lots"].values()
    )
    assert d["controls"] == v["native"]
    assert (
        d["controls"]["date"]["length_m"] == 322.8203834952186
        and d["controls"]["date"]["gain_m"] == 136.30673982238034
    )
    assert (
        d["controls"]["hb"] == 120.2129897380309
        and d["controls"]["otaru"] == 179.4794851945877
    )
    assert d["controls"]["kyowa"] == [40.21836382551402, 1444.8541639190742]
    assert set(v["controls"]) == {
        "0dbbaa5f22b6",
        "142aa46bd546",
        "15a79502001b",
        "f7d3736202f7",
        "b611f24a9009",
    }
    assert all(
        t["relief"] >= 145 and t["gain"] >= 80 and t["length"] >= 300
        for t in v["controls"].values()
    )
    assert d["closures"] == v["closures"]
    gaps = d["coverage"]
    assert gaps["resolvedPerKey"] == {k: 0 for k in gaps["keys"]}
    assert gaps["unresolved"] == 191595 and gaps["resolved"] == 0
    assert set(gaps["keys"]) == set(gaps["pins"]) == set(gaps["counts"])
    assert all(x == y and len(y) == 64 for x, y, t in gaps["pins"].values())
    assert d["newDEM"] <= 3000 and d["newRoad"] <= 300
    assert all(len(h) == 64 for h in d["roads"].values())
    ids = sorted(i for i, x in c["lots"].items() if not x["stop"])
    strict = {i for i, x in c["lots"].items() if x["share"][0] >= 0.5}
    assert all(
        ids[int(i)] in strict and v["nativeBounds"][int(i)] is None
        for i in gaps["lots"]
    )
    assert len(d["capped"]) == 1778
    capped = Counter()
    for j, x in d["capped"].items():
        row = v["ledger"][int(j)]
        assert all(ids[i] in strict for i in row[0])
        assert row[4] == "fit" and row[5] == x["total"] == x["tested"] > 200
        assert x["remaining"] == 0 and x["tested"] <= 2000
        assert x["blocks"][0] == row[7] and x["blocks"] == sorted(x["blocks"])
        assert x["best"] == x["blocks"][-1] < 145 and x["margin"] == x["best"] - 150
        capped[row[3]] += 1
    assert capped == {"queued": 1776, "void": 2}
    assert max(x["best"] for x in d["capped"].values()) == 127.50316796225832
    g = d["graph"]
    assert (
        len(set(g["ids"]))
        == len(g["ids"])
        == len(g["edges"])
        == len(d["bounds"]["values"])
    )
    assert set(g["ids"]) <= strict
    for j, i in enumerate(g["ids"]):
        assert c["lots"][i]["stop"] == ("claimed" if j < g["new"] else None)
        assert i not in d["excluded"]
        assert all(j in g["edges"][k] for k in g["edges"][j])
    assert d["priorClaims"] == v["claims"] and sum(d["priorClaims"].values()) == 19161
    assert d["land"]["reopened"] == g["new"] == 2885
    assert d["land"] == dict(Counter(d["excluded"].values()), reopened=g["new"])
    total, under, queue = d["enumeration"]
    assert total == under + queue
    assert (
        queue - len(d["exceptions"])
        == d["claimsTotal"]
        == sum(d["claimCoverage"].values())
    )
    assert d["claimCoverage"]["measured"] == len(d["cases"])
    assert len(d["context"]["areas"]) == 48 and d["top"] == v["mesh"]["top"]
    for k, x in d["context"]["areas"].items():
        assert c["rows"][k]["strict"] and set(x["contacts"]) <= strict
        assert x["sets"] == sum(x["counts"].values())
        assert x["line"] == v["mesh"]["cells"][k]["candidate"]["line"]
        if "additional" in x:
            a = x["additional"]
            assert a["sets"] == a["low"] + a["missing"] + len(a["tests"])
            assert a["outcomes"] == Counter(
                d["cases"][str(j)]["status"] for j in a["tests"]
            )
    used = set()
    results = Counter()
    top = []
    for j, x in d["cases"].items():
        group = x["group"]
        assert (
            1 <= len(group) <= 5 and min(group) < g["new"] and j not in d["exceptions"]
        )
        assert sorted(set(group)) == group
        z = [d["bounds"]["values"][i] for i in group]
        assert max(h[1] for h in z) - min(h[0] for h in z) >= 145
        results[x["status"]] += 1
        if "best" not in x:
            assert x["margin"] is not None and x["margin"] >= 0
            continue
        if x["best"] >= 145:
            from statistics import median, quantiles

            assert len(x["reference"]) == 16
            assert median(x["reference"]) == x["median"]
            assert (
                abs(quantiles(x["reference"], method="inclusive")[0] - x["p25"]) < 1e-10
            )
            assert sum(v > 0 for v in x["reference"]) == x["votes"]
        top.append((x["best"], int(j)))
        assert x["remaining"] == x["total"] - x["tested"] >= 0
        assert x["best"] == x["blocks"][-1] and x["margin"] == x["best"] - 150
        st = d["stations"][x["station"]]
        assert st["point"] == x["line"]["line"][0] and st["z"] == x["line"]["base_m"]
        if x["grade"]:
            assert x["grade"]["warning"] == (not 15 <= x["grade"]["mean"] <= 25)
        for idx, med, q, votes, k in x["review"]:
            assert idx < x["tested"] and med >= 145 and q >= 130 and votes >= 12
            st = d["stations"][k]
            if med >= 150 and q >= 135 and st["strict"]:
                used.add(k)
                assert st["live"] == "pass" and min(st["lower"], st["lapse"]) >= 159.41
                road = st["road"]
                assert road["m"] > 1000 and road["margin"] == 1000 - road["m"]
                assert road["status"] == (
                    "road near miss" if road["m"] <= 1300 else "road over 1300"
                )
    assert used == {j for j, x in enumerate(d["stations"]) if x["road"]}
    assert list(map(tuple, d["highest"])) == sorted(top, reverse=True)[:10]
    assert all(d["counts"][k] == n for k, n in results.items())
    print(
        "Run 147", len(d["cases"]), "new lift checks", len(used), "road bases", results
    )
    return d


def replay(d):
    import snowrecon_r147 as s
    import snowrecon_r147_roads as rd
    from unittest.mock import patch
    import check_snowrecon_r146 as prev

    with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
        prev.replay(read(inp.R146))
        if not (s.T / "strict").exists():
            s.prepare()
        s.setup()
        s.dump(s.T / "fresh", d["fresh"])
        s.dump(s.T / "graph", d["graph"])
        s.link()
        if not (s.T / "ways").exists():
            rd.osm()
        assert all(s.digest(rd.file(k)) == v for k, v in d["roads"].items())
        for pins in (
            d["coverage"]["pins"],
            d["fresh"],
            d["additionalGaps"]["keys"],
            d["context"]["extra"],
        ):
            for k, (_, pin, _) in pins.items():
                if pin:
                    assert (
                        s.digest(
                            s.STORE
                            / s.belt.tilefile(tuple(map(int, k.split("/")))).name
                        )
                        == pin
                    )
        for k, pin in d["bounds"]["tiles"].items():
            assert s.digest(s.native(tuple(map(int, k.split("/"))))) == pin
        prior = set(read(inp.R145_CENSUS)["prior"])
        for expected, j in d["highest"]:
            row = d["cases"][str(j)]
            group = [d["graph"]["ids"][i] for i in row["group"]]
            g = s.sh.union_all([s.pp[i] for i in group])
            assert s.r.gid(g) not in prior
            src = s.lidar.surface(g)
            assert src[2] == 1
            fit = s.fit(g, src)
            pts = list(dict.fromkeys(tuple(x["line"][0]) for x in fit["lines"]))
            vals, i, grade = s.batch.batched(g, src, pts)
            assert s.np.median(vals, axis=1).max() == expected
            assert grade == row["grade"] and list(pts[i]) == row["line"]["line"][0]
            ref = s.belt.station_measurer(g, src)(pts[i])
            assert s.np.array_equal(vals[i], ref["estimates"])
            print("Native", j, expected, flush=True)
        for x in d["stations"]:
            if x["road"]:
                assert rd.compare(x["point"]) == x["road"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true")
    d = check()
    if parser.parse_args().native:
        replay(d)
