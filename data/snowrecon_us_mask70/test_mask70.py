import sys, re, json
from pathlib import Path
from collections import Counter

sys.path[:0] = ["scripts", "data/snowrecon_us_ak64", str(Path(__file__).parent)]
from mask70 import D, read, qualifies, fits, sh, project
from screen70 import prior
from audit64 import status
from snowrecon_owner_blocks import groups


def test_grid():
    assert len(read(D / "ak0b.geojson")["features"]) == 9
    for s, total, good in [("NV", 2047, 291), ("AK", 1394, 1057)]:
        grid = read(D / (s + ".json"))
        assert all(v.startswith("USS") for v in grid["stations"].values())
        if s == "AK":
            assert len(grid["stations"]) == 37
        assert len(grid["nodes"]) == total
        assert sum(map(qualifies, grid["nodes"])) == good
        for n in grid["nodes"]:
            assert n["n"] == len(n["stations"]) and not (n["x"] % 2000 or n["y"] % 2000)
            assert set(n["stations"]) <= grid["stations"].keys()
        for n in grid["nodes"][::79]:
            f = fits(s, n["lon"], n["lat"])
            assert all(n[k] == v for k, v in f.items())
    for n, r, ok in [(5, 0.8, False), (6, 0.39999, False), (6, 0.4, True)]:
        assert qualifies(dict(n=n, r2=r, floor_m=0)) == ok
    for f in read(D / "mask.geojson")["features"]:
        assert sh.geometry.shape(f["geometry"]).is_valid


def test_evidence_only():
    masks = [
        sh.geometry.shape(f["geometry"]) for f in read(D / "mask.geojson")["features"]
    ]
    claims = read("data/snowrecon_us_lidar_claims.json")
    for s, total, count in [("NV", 1721, 6), ("AK", 1732, 1281)]:
        refs = prior(s)
        ledger = {r["parcel"]: r for r in read(D / (s + "-final.json"))}
        assert len(ledger) == total
        for k, r in ledger.items():
            assert (r["reason"] == "prior") == bool(refs[k])
            if refs[k]:
                assert set(r["citations"]) == refs[k]
            if r["reason"] == "mask edge":
                assert r["outside_m2"] > 0
        layouts = read(D / (s + "-triage.json"))
        assert len(layouts) == count and not layouts.keys() & claims.keys()
        for key, row in layouts.items():
            ids = key.split("+")
            assert ids == sorted(set(ids)) and 1 <= len(ids) <= 5
            assert any(ledger[i]["reason"] == "candidate" for i in ids)
            for i in ids:
                r = ledger[i]
                assert r["reason"] == "candidate" or r.get("addition") == "tested"
                if r["reason"] == "candidate":
                    assert max(r["edge_m"], r.get("sma_edge_m", 0)) <= 5
                assert (
                    max(
                        r.get(k, 0)
                        for k in [
                            "clip_width_m",
                            "clip_depth_m",
                            "sma_width_m",
                            "sma_depth_m",
                        ]
                    )
                    <= 5
                )
                assert not refs[i] and "neighbours" in r
            assert fits(s, *row["origin"]) == row["fit"]
            assert any(m.covers(sh.Point(*row["origin"])) for m in masks)
            assert qualifies(row["fit"]) and len(row["getting_there_km"]) == 7
            assert row["relief_m"] == max(
                0, row["high_m"] - max(row["low_m"], row["fit"]["floor_m"])
            )
            assert (
                row["reason"] in ("short relief", "short return")
                and min(row["return_span_m"], row["relief_m"]) < 150
            )
            assert row["status"] == ("AK-0 unverified" if s == "AK" else "triage only")
            assert row["rule10"] == "unresolved"
            assert status(row["fit"], "ifsar5") == "no_verified_lidar"
    assert len(read(D / "lidar.json")) == 2
    assert all(not v["products"] for v in read(D / "lidar.json").values())


def test_scoped_privacy():
    run = read(D / "run.json")
    assert min(*run["df_free_KiB"], run["after_KiB"]) >= 5 * 2**20
    assert 0 < run["bytes_received"] < run["limit"] == 2**31
    for path in [*D.glob("*.json"), *D.glob("*.geojson")]:
        raw = path.read_text()
        assert not re.search(
            r'(?i)"[^"]*(?:mailing|address|holder|grantee|owner_name|taxpayer|street|subname|phone|agent_name)[^"]*"\s*:',
            raw,
        )
        assert not re.search(
            r"(?i)\b(?:P\.?O\.? Box|LLC|Incorporated|Trustee)\b|@", raw
        )
    for v in read(D / "kenai.json").values():
        assert set(v) == {"block", "category"} and v["category"] == "private"
        assert v["block"] is None or isinstance(v["block"], int)
    for s in ["AK", "NV"]:
        for r in read(D / (s + "-final.json")):
            assert r.get("owner") in (None, "private", "not_available")
        for r in read(D / "rule10.json")[s]["lots"].values():
            assert (
                r["irs"] in ("owner_fields_missing", "no_match (142 orgs compared)")
                and r["nearest_polygon_m"] > 5
            )


def test_connected_subsets_keep_benchmark():
    a, b, c = "40111705101010000", "40111707101010000", "40111708101010000"
    options = set(groups({a: {c}, b: {c}, c: {a, b}}, {c}))
    assert {(a, b, c), (a, c), (c,)} <= options
