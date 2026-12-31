"""Reconcile the Run 138 survey, source records, controls and packets offline."""

import csv
from collections import Counter
import snowrecon_crb_station as s
from snowrecon_stale import changes


def check():
    data = s.r.read("crb_station")
    assert not changes(s.r.inputs.CRB_STATION)
    assert len(data["manifest"]) <= 3000
    rows = data["controls"]
    assert tuple(rows) == s.CONTROLS
    prior = s.r.read("crb")["cards"]
    belt = s.r.read("crb_belt")["table"]
    for i, x in rows.items():
        assert x["surface"] == prior[i]["digest"]
        assert x["recorded"]["estimates"] == prior[i]["estimates"]
        assert x["recorded"]["point"] == prior[i]["base"]
        assert x["travel"] == belt[i]["travel"] and len(x["travel"]) == 7
        assert x["ski_m"] > 0
        assert x["prior_max"] == belt[i]["max_votes"]
        for a in x["trials"]:
            assert a["votes"] == s.crb_station_votes(a)
            stats = s.lidar.summary(a["estimates"])
            assert all(stats[k] == a[k] for k in ("median", "p25"))
        best = x["best"]
        eligible = [a for a in x["trials"] if a["gate"] == "eligible"]
        winner = max(
            eligible, key=lambda a: (a["median"], a["p25"], a["votes"], -a["road_m"])
        )
        assert all(best[k] == v for k, v in winner.items() if k != "old_votes")
        assert x["old_votes"] == winner["old_votes"]
        assert best["votes"] >= 12 and best["road_m"] <= 1000 and best["base_ha"] >= 3
        ref = best["reference"]
        assert ref["path"][-1] == ref["runout"][0]
        assert all(a[2] >= b[2] for a, b in zip(ref["runout"], ref["runout"][1:]))
        assert all(abs(a - b) < 1e-9 for a, b in zip(ref["runout"][-1], best["point"]))
    assert s.diagnostics(rows) == data["failed"]
    assert not data["failed"]
    assert all(v == "404" or len(v) == 64 for v in data["manifest"].values())
    source = s.r.read("crb_belt")
    expected = {
        k: q
        for k, q in source["sweep"]["measurements"].items()
        if q["status"] == "station review"
    }
    additions = {
        j: q
        for j, q in enumerate(source["extensions"])
        if q["reason"] == "no #142 station on addition"
    }
    ledger = data["rows"]
    assert len(expected) == 1249 and len(additions) == 405
    assert len(ledger) >= 1654
    originals = ledger[:1249]
    assert [a["fingerprint"] for a in originals] == [
        x["key"]
        for x in sorted(
            ({**q, "lots": q["lot_count"], "key": q["fingerprint"]} for q in originals),
            key=s.priority,
        )
    ]
    assert {x["fingerprint"] for x in originals} == expected.keys()
    assert sum(145 <= a["upper_m"] < 150 for a in originals) == 656
    assert {
        (q["source"], path) for q in originals for path in [q["path"]] + q["also"]
    } == {
        (a["source"], a["path"])
        for a in source["sweep"]["rows"]
        if a["status"] == "station review"
    }
    for a in originals:
        v = expected[a["fingerprint"]]
        assert a["upper_m"] == v["upper_m"] and a["upper_p25"] == v["upper_p25"]
        assert a["surface"] == v["surface"] and a["old_votes"] == 0
        if a["source"] == 354:
            assert a["status"] == "pending_moj"
    assert {a["extension"] for a in ledger[1249:1654]} == additions.keys()
    for a in ledger[1249:1654]:
        old = additions[a["extension"]]
        assert (
            a["indices"] == old["indices"]
            and a["parent"] == old["id"]
            and a["lot_count"] == old["lot_count"]
        )
    parents = {a["fingerprint"]: a for a in originals}
    for a in ledger[1654:]:
        parent = parents[a["child_of"]]
        assert parent["binding"] in ("road", "base area")
        assert (
            1 <= len(a["additions"]) <= 2
            and set(a["additions"]) <= parent["ring"].keys()
        )
        assert a["lots"] == parent["lots"] + a["additions"]
        assert a["old_votes"] is None
        if a.get("road_screen"):
            assert a["road_screen"]["nearest_m"] > 1000
            if a["status"] == "fail" and not a["station"]:
                assert a["road_m"] == a["road_screen"]["nearest_m"]
    lots = data["parcels"]
    assert Counter(x["status"] for x in ledger) == data["counts"]
    lookup = []
    for a in ledger:
        assert (
            a["status"]
            in ("pass", "fail", "conditional", "pending", "pending_moj", "discretion")
            and a["binding"]
        )
        assert 1 <= a["lot_count"] == len(set(a["lots"])) <= 5
        assert len(a["travel"]) == 7 and min(a["travel"].values()) >= 0
        if a["status"] == "pending":
            assert a["keys"] and all(
                "/".join(map(str, k)) in data["coverage_pins"] for k in a["keys"]
            )
        t = a["station"]
        if not t:
            assert a["status"] in ("fail", "pending", "pending_moj")
            continue
        assert t["votes"] == s.crb_station_votes(t)
        stats = s.lidar.summary(t["estimates"])
        assert all(t[k] == stats[k] for k in ("median", "p25"))
        assert t["return_status"] == s.crb.verdict(
            "lidar_search", t["median"], t["p25"]
        )
        assert a["shortfalls"] == [max(0, 150 - t["median"]), max(0, 135 - t["p25"])]
        if a["status"] not in ("pass", "conditional", "discretion"):
            continue
        assert (
            t["votes"] >= 12
            and t["road_m"] <= 1000
            and t["base_ha"] >= 3
            and t["gate"] == "eligible"
        )
        assert a["audit"] == "ok" and not a["stops"] and a["relief"] >= 150
        assert a["ski_m"] > 0 and all(s.belt.clear(lots[k]) for k in a["lots"])
        assert all(
            k in lots and k not in a["lots"] and q["gap_m"] <= 30
            for k, q in a["ring"].items()
        )
        assert set(a["roles"]) == set(a["lots"]) and len(a["cat"]) == 2
        assert all(
            data["tracks"][k]["feasible"] and data["tracks"][k]["max_grade"] <= 25
            for k in a["cat"]
        )
        assert not any(x["touches"] for x in a["terrain"].get("contacts", {}).values())
        assert a["terrain"]["above_m2"] is not None
        assert ("verify-doyu" in a["needs"]) == (a["town"] in s.listed_towns())
        assert ("tbar_flag" in a["needs"]) == (not a["terrain"]["lift"])
        assert (
            a["snow"]["G02-22" if "mesh_src=G02-22" in a["needs"] else "G02-12"][
                "v2" if "Kamikawa v2" in a["needs"] else "v1"
            ]["verdict"]
            == "pass"
        )
        assert t["return_status"] != "fail"
        if a["status"] == "conditional":
            assert a["needs"]
        else:
            assert not a["needs"] and a["status"] == t["return_status"]
        if (
            a["status"] == "pass"
            and not a.get("alternative_to")
            and not a.get("duplicate")
            and not a.get("warning")
        ):
            lookup.extend(
                (
                    a["shape"],
                    lots[k]["ref"]["所在"],
                    lots[k]["ref"]["地番"],
                    lots[k]["pin"],
                )
                for k in a["lots"]
            )

    def packet(suffix):
        with (
            s.r.ROOT / "data" / ("snowrecon_crb_station" + suffix + ".csv")
        ).open() as f:
            return list(csv.DictReader(f))

    assert Counter(
        (a["shape"], a["所在"], a["地番"], a["archive_sha256"]) for a in packet("")
    ) == Counter(lookup)
    assert Counter(
        (a["shape"], a["status"], a["binding"]) for a in packet("_ledger")
    ) == Counter((a["shape"], a["status"], a["binding"]) for a in ledger)
    assert Counter(a["shape"] for a in packet("_review")) == Counter(
        a["shape"]
        for a in ledger
        if a["status"] == "pending_moj"
        or a.get("warning")
        or (a.get("station") or {}).get("return_status") == "discretion"
    )
    assert set(data["cards"]) == {
        a["shape"]
        for a in ledger
        if a["status"] in ("pass", "discretion", "conditional")
    }
    print(
        "3 controls, 1249 footprints, 405 earlier additions,",
        len(ledger) - 1654,
        "new additions,",
        len(lookup),
        "lookup rows",
        data["counts"],
    )


if __name__ == "__main__":
    check()
