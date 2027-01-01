import gzip, json, re, sys
from collections import Counter
import pytest

sys.path.insert(0, "scripts")
from snowrecon_coverage88 import OUT, DOC, read, b, e, gate, reg, sh, keys, v
from check_snowrecon_story import safe


def test_windows():
    d = read(OUT / "inventory.json")
    assert len(d["WY"]) == 1859 and len(d["EOR"]) == 542 and len(d["NW"]) == 38
    assert set(d["WY"]) == {k for k, p in keys(reg.a.state("WY"))}
    counties = v.a.counties()
    assert set(d["EOR"]) == {k for k, p in keys(sh.union_all([counties[c] for c in v.c.mask.COUNTIES]))}
    assert set(d["NW"]) == set(read(b.OUT / "seams.json"))
    assert not set(d["NW"]) & set(d["EOR"])
    for r in d["NW"].values():
        assert r["status"] == "partial_final (nodata)"
    for k in ("WY", "EOR"):
        counts = Counter(r["status"] for r in d[k].values())
        assert set(counts) <= {"full scan", "upper-terrain exclusion"}
        reported = read(DOC / "summary.json")["windows"][{"WY": "Wyoming", "EOR": "Eastern Oregon"}[k]]
        assert reported["total"] == reported["full"] + reported["upper"] == sum(counts.values())
        for x in d[k].values():
            if x["status"] == "full scan":
                assert x["cells"] == 1440000
            else:
                assert x["max_m"] + 1 < x["min_floor_m"] + 150
                assert x["max_m"] == max(tiles[t]["maximum"] for t in x["tiles"])


tiles = read(OUT / "tiles.json")


def test_wy_ledger():
    d = read(OUT / "inventory.json")["WY"]
    land = read(OUT / "wy-land.json")
    assert set(land["blocked"]) == set(b.previous_blocks()) and len(land["blocked"]) == 4
    paths = list(map(json.loads, gzip.open(OUT / "wy.jsonl.gz")))
    assert (
        len(paths)
        == len({p["id"] for p in paths})
        == sum(x["terminals"] for x in d.values() if x.get("source") == "v20.88")
    )
    cal = reg.CAL["corridor"]["calibration"]
    assert [p["rank_m"] for p in paths] == sorted([p["rank_m"] for p in paths], reverse=True)
    assert any(p["bottom_m"] < p["floor_m"] for p in paths)
    for p in paths:
        assert p["keep"] and p["rank_m"] == gate.shortlist(p["drop_m"], cal)["rank_m"]
        assert p["high_m"] >= p["floor_m"] + 150 and p["upper_m"] >= 50
    assert set(land["contacts"]) == {p["id"] for p in paths if p["reason"] == "parcel check"}
    assert set(land["roots"]) == {
        h["lot"]
        for r in land["contacts"].values()
        for h in r.get("hits", [])
        if h.get("reason") == "contact"
    }
    assert all(len(r) == 7 for r in land["getting_there_km"].values())


def test_extension():
    d = read(OUT / "batches.json")
    assert set(d) == {"Wallowas", "Elkhorns", "Blue"}
    prior = list(map(json.loads, gzip.open(e.OUT / "ranked.jsonl.gz")))
    for k, g in d.items():
        expected = [r["id"] for r in prior if r["region"] == k and r["selection"] == "lower ranked"]
        seen = []
        streak = 0
        for batch in g["batches"]:
            assert streak < 3
            rows = batch["rows"]
            complete = len(rows) == 20 and all(
                r["land"] == "public corridor" and r["sma_uncovered_m"] == r["pad_uncovered_m"] == 0
                for r in rows
            )
            streak = streak + 1 if complete else 0
            assert batch["consecutive"] == streak
            seen.extend(r["id"] for r in rows)
        assert len(seen) + g["remaining"] == len(expected) and seen == expected[: len(seen)]
        if g["remaining"]:
            assert streak == 3
        else:
            assert g["stop"] == "exhausted"
    assert read(DOC / "summary.json")["harney"] == dict(n=2, status="no_R0_floor")


def test_near():
    rows = read(DOC / "five.json")
    ctx = read(b.OUT.parent / "snowrecon_us_carbon86/context.json")
    assert len(rows) == 16 and {r["id"] for r in rows} == set(ctx)
    for r in rows:
        m = ctx[r["id"]]["measurement"]
        assert not r["candidate"] and r["status"] == gate.floor_status(r["fit"]) == "floor_near_miss"
        assert r["fit"]["n"] == 5 and r["fit"]["floor_m"] is None
        assert [s["id"] for s in r["station_records"]] == r["fit"]["stations"]
        assert all(
            r[k] == m[k] for k in ["fit", "return_m", "road_m", "relief_m", "steep_pct", "exposure"]
        )
        assert len(r["getting_there_km"]) == 7
    assert read(DOC / "summary.json")["carbon"]["manual"] == "recorded instrument"


def test_controls_and_meter():
    assert read(OUT / "controls.json") == read(b.OUT / "controls.json")
    assert gate.decision.__kwdefaults__["discretion_with_steep_review"]
    for name, r in read(OUT / "meter.json").items():
        assert r["bytes"] == sum(t["bytes"] for t in r["requests"]) <= 2**31
        assert r["minimum_before"] == min(t["before"] for t in r["requests"]) >= 6 * 2**30
        assert r["minimum_after"] >= 5 * 2**30
    for path in [*OUT.glob("*.json"), *DOC.glob("*.json")]:
        safe(read(path))
        assert not re.search(
            rb'"(?:ownername\d*|mailaddres|name|address|contact_name|zip|holder|mnam|accountno|registry_id|grantee)"\s*:',
            path.read_bytes(),
            re.I,
        )


@pytest.mark.parametrize(
    "key",
    [
        "Cache",
        "Weber 57",
        "220060005",
        "Powder Mountain",
        "RP38N14E270010A",
        "Madison",
        "Yellowstone Club",
        "204905-6400",
    ],
)
def test_exclusion_order(key):
    sg, yc = read(OUT / "controls.json")["ranking"]
    match = gate.land_status(
        inside=key in ("204905-6400", "Yellowstone Club"),
        affiliated=key not in ("204905-6400", "Yellowstone Club"),
    )
    assert match == yc["land"] == gate.EXCLUDED
    assert gate.sort_key(sg) < gate.sort_key(dict(land=match, rank_m=sg["rank_m"]))


def test_unknown_neighbours():
    # Mailing or contact data alone never supply a common owner block.
    for g in read(OUT / "or-land.json")["groups"].values():
        for group in g["layouts"]:
            ids = group.split("+")
            if len(ids) > 1:
                blocks = {g["lots"][i]["block"] for i in ids}
                assert len(blocks) == 1 and None not in blocks


@pytest.mark.parametrize("state", ["OR", "WY"])
def test_measurements(state):
    d = read(OUT / (state + "-terrain.json"))
    measured = [r for r in d.values() if "measurement" in r]
    assert len(measured) <= 10
    seen = set()
    for r in measured:
        assert not seen.intersection(r["lots"])
        seen.update(r["lots"])
        assert r["rule10"] != gate.EXCLUDED and 0 < len(r["lots"]) <= 5
        assert all(t["verified"] == t["native"] for t in r["tiles"])
        assert r["fit"]["status"] == "qualified" and len(r["getting_there_km"]) == 7
        assert all(max(t["depth_m"], t["width_m"]) <= 5 for x in r["layers"] for t in x.values())
        if state == "WY":
            assert not set(r["lots"]) & set(read(OUT / "wy-parts.json")["ambiguous_areas_m2"])
        assert "204905-6400" not in r["lots"]


def test_decisions_and_overrides():
    report = read(DOC / "summary.json")
    assert Counter(r["state"] for r in report["results"]) == {"WY": 10, "OR": 6}
    assert all(r["status"] == "fail" for r in report["results"])
    excluded = {r["id"] for r in report["excluded"]}
    assert set(b.previous_blocks()) <= excluded
    assert "41063-204905-6400" in excluded
    matches = {k for k, r in read(OUT / "affiliation.json")["comparisons"].items() if r["match"]}
    assert matches == {"41163530000200", "41163530000300"} <= excluded
    for key, row in read(OUT / "WY-terrain.json").items():
        if matches.intersection(row["lots"]):
            assert row["status"] == gate.EXCLUDED
    assert {p["id"] for p in report["results"]}.isdisjoint(excluded)
