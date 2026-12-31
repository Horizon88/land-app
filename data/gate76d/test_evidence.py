from test_module import D, OLD, read, gate, gzip, json, Path
from check_snowrecon_story import safe
import subprocess


def test_neighbours():
    a = read(D / "anchors.json")
    assert len(a["neighbours"]["Davis"]) == 10 and len(a["neighbours"]["Cache"]) == 19
    assert len(read(D / "davis.json")["lots"]) == 12
    assert a["cache_groups"][-1] == ["16-021-0001", "16-021-0002"]
    assert len(a["cache669"]) == 8 and {v["block"] for v in a["cache669"].values()} == {
        1
    }
    assert len(a["layouts"]) == 4
    for k, v in a["layouts"].items():
        assert v["land"] == "unresolved" and len(v["travel"]) == 7
        if "040590001" in k:
            assert v["native_missing"] == 553913 and v["new"] == "pending_lidar"
        elif k.startswith("Cache"):
            assert v["shortfall_m"] == 5.7373046875 and v["old"] == v["new"] == "fail"
        else:
            assert (
                v["shortfall_m"] == 1.780029296875
                and v["old"] == "fail"
                and v["new"] == "discretion_with_steep_review"
            )
            assert v["basis"] == "ownership_unverified"
    assert (
        read(D / "dggs.json")["dtm"] == []
        and read(D / "catalog.json")["Kenai"]["products"] == []
    )
    nv = read(D / "nevada.json")
    assert len(nv) == 6
    for k, v in nv.items():
        if "8340014" in k:
            assert v["result"] == "pending_lidar" and v["grid"]["missing"] == 113341
            assert set(read(D / "catalog.json")[k]["products"]) == {
                url for urls in read(D / "seams.json").values() for url in urls
            }
        if "6500006" in k:
            assert (
                v["grid"]["missing"] == 0
                and v["lidar"]["inputs"]["return_15_25_m"] == 37.56396484375
            )


def test_report():
    c = read(D / "comparison.json")
    assert len(c["records"]) == 577
    changes = [r for r in c["records"] if r["old"] != r["new"]]
    assert len(changes) == 517
    excluded = [r for r in c["records"] if r.get("land")]
    assert excluded == c["records"][-6:]
    assert all(
        r["land"] == r["hold"] == "not a lead: resort or club land"
        and r["terrain_hold"] and r["new"] == "fail"
        for r in excluded
    )
    assert sum("25033614101010000" in r["reason"] for r in excluded) == 1
    assert sum("25033601101010000 + 25033602101010000" in r["reason"] for r in excluded) == 5
    assert all(
        0 < r["shortfall_m"] <= 5
        and not r["hold"]
        and r["old"] == "fail"
        and r["new"] == "discretion_with_steep_review"
        for r in changes
    )
    assert all(r["hold"] or r["new"] != "pass" for r in c["records"])


def test_privacy_claims():
    for p in [*D.glob("*.json"), *D.glob("*.json.gz")]:
        safe(read(p))

    def unique(items):
        assert len(dict(items)) == len(items)
        return dict(items)

    claims = "data/snowrecon_us_lidar_claims.json"
    json.loads(Path(claims).read_bytes(), object_pairs_hook=unique)
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            read(D / "comparison.json")["base"],
            "--",
            claims,
            "scripts/snowrecon_us_gates.py",
        ],
        check=True,
    )


def test_coverage():
    d = read(D / "summary.json")
    assert not d["claims"] and not d["promotions"]
    assert len(d["meters"]) >= 13
    assert d["free_after"] >= 5 * 2**30
    for r in d["meters"].values():
        assert 0 < r["acquired_bytes"] <= 2**31 and r["minimum_free_bytes"] >= 5 * 2**30
    all_rows = {}
    for s in ("UT", "NV", "AK"):
        all_rows.update(read(OLD / (s + "-windows.json.gz")))
    cal = read(OLD / "calibration.json")["corridor"]["calibration"]
    for i in range(len(d["meters"]) - 1):
        w = read(D / f"{i}-windows.json.gz")
        assert all(all_rows[k]["status"] != "screened" for k in w)
        all_rows.update(w)
        last = float("inf")
        seen = set()
        with gzip.open(D / f"{i}-paths.jsonl.gz") as f:
            for line in f:
                v = json.loads(line)
                assert v["tile"] in w and v["triage_only"]
                assert last >= v["rank_m"] == v["drop_m"] * cal["median"]
                assert (
                    v["drop_m"] * cal["p90"] >= 150
                    and v["high_m"] - v["floor_m"] >= 150
                    and v["upper_m"] >= 50
                )
                last = v["rank_m"]
                seen.add((v["tile"], v["cells"][-1]))
        assert len(seen) == sum(v.get("terminals", 0) for v in w.values())
        for k, v in read(D / f"{i}-lots.json.gz").items():
            assert (
                v["land"] != "clear" and v["result"] != "pass" and len(v["travel"]) == 7
            )
            assert v["fit"]["status"] == gate.floor_status(v["fit"])
            if v["boundary_ok"]:
                assert all(
                    max(b.get("width_m", 0), b.get("depth_m", 0)) <= 5
                    for b in v["boundaries"].values()
                )
    assert len(all_rows) == 3805 and d["screened"] == sum(
        v["status"] == "screened" for v in all_rows.values()
    )
    assert read(D / "remaining.json") == {
        k: v for k, v in all_rows.items() if v["status"] != "screened"
    }


def test_new_lidar():
    v = read(D / "2-native.json")
    assert sorted(
        i["inputs"]["return_15_25_m"] for i in v.values() if i["status"] == "fail"
    ) == [54.054931640625, 83.52685546875, 117.974609375]
    for i in v.values():
        if i["status"] == "pending_lidar":
            assert i["grid"]["missing"] == 131395
        else:
            assert not i["grid"]["missing"] and all(
                q["identical"] for q in i["grid"]["windows"]
            )
            assert gate.us.evaluate(i["inputs"])["gates"] == i["gates"]
    x = read(D / "extensions.json")
    assert x["UT|Weber|160080007+160090003"]["grid"]["missing"] == 801890
    assert x["UT|Cache|11-095-0015+11-015-0001"]["reason"]["pad"]["width_m"] > 5
