"""Evidence-only closeout. No registry or network calls."""

import hashlib, json, re, sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_sweet_grass_close as sg

d = sg.route.read(sg.OUT)
rows = d["layouts"]


def test_unchanged_benchmark_and_exact_claim():
    assert (
        hashlib.sha256(sg.sg.OUT.read_bytes()).hexdigest()
        == "c230973cf8b3be2192a74f43910a4cc2282f20783b84b55d41c0819da89531e0"
    )
    assert d["benchmark"] == "MT-4794AFC2C63919B1"
    assert d["source"]["source_m"] == 1 and d["source"]["grid_m"] == 3
    assert 0 < d["lidar_bytes"] < 2**31
    assert all(w["cog"] for w in d["source"]["windows"])
    assert {k for k in rows} == {"-".join(g) for g in sg.groups()}
    assert len(rows) == 28
    assert len(d["neighbors"]) == 15
    assert {k for k, r in d["neighbors"].items() if r["same_owner"]} == set(sg.sg.IDS.values())
    for key, r in rows.items():
        assert r["reason"]
        if key in sg.D["rows"]:
            for field in ("return_m", "vertical_m", "steep_max_run_m", "road_m"):
                assert r[field] == sg.D["rows"][key][field]
        if not r["connected"]:
            assert "No continuous" in r["reason"]
    claim = sg.route.read(sg.CLAIMS)["+".join(sorted(sg.sg.IDS.values()))]
    assert claim["id"] == sg.FULL and sorted(d["variants"][sg.FULL]["lots"]) == sorted(
        sg.sg.IDS.values()
    )
    assert rows["west"]["return_m"] == 149.034912109375 and "road" in rows["west"]["failed"]
    eligible = {
        k: r
        for k, r in rows.items()
        if len(r["lots"]) <= 3
        and r["connected"]
        and r["cat_hits"] == r["return_hits"] == 0
        and not set(r["failed"]) - {"steep"}
    }
    ranked = sg.road_ranking(rows)
    assert set(ranked) == set(eligible)
    assert ranked[:4] == ["base-east", "base-east-south", "base", "base-south"]
    assert d["preferred"] == ranked[0]
    assert rows["base-east"]["days"] == 5.316185817208832
    assert rows["base-east-south"]["days"] == 5.65356255232333
    assert all(rows[key]["status"] == "confirmed_with_steep_review" for key in ranked[4:])
    for key in ("base-north-east", "base-north-west"):
        assert rows[key]["cat_loop"]["polyline"][-1] == rows[key]["return_line"]["polyline"][0]
    best = rows[d["preferred"]]
    assert best["road_lot"] == sg.sg.IDS["east"] and best["road_m"] == 0
    assert best["cat_loop"]["polyline"][-1] == best["return_line"]["polyline"][0]
    assert best["nearest_published_plowed_m"] == pytest.approx(
        d["route"]["nearest_published_plowed_m"] - sg.PATH["boundary_gap_m"]
    )


def test_road_and_title():
    a = d["route"]
    assert sum(r["length_m"] for r in a["segments"]) == pytest.approx(22900, rel=0.01)
    assert a["total_m"] == pytest.approx(sg.PATH["boundary_gap_m"] + sg.PATH["length_m"])
    assert a["winter"] == "unknown" and any(r["winter"] == "unknown" for r in a["segments"])
    assert a["legal"] == "no_public_access_found" and any(r["legal"] == "unknown" for r in a["segments"])
    assert all(r["sections"] and r["jurisdiction"] and r["length_m"] > 0 for r in a["segments"])
    assert a["segments"][-1]["winter"] == "plowed"
    assert d["easements"]["easement_pct"] == pytest.approx(
        100 * d["easements"]["overlap_m2"] / sg.FOOT.area
    )
    base = d["title"]["glo"][sg.sg.IDS["base"]]
    assert base["rows"][0]["accession"] == "SER-25-2022-0004"
    assert len(d["title"]["subsurface"]) == 5
    access = sg.route.read(sg.ROOT / "docs/snowrecon_access.json")
    for k, v in d["variants"].items():
        assert v["owner_type"] == "ranch_entity"
        assert list(v["getting_there"].values()) == [
            access["plots"][k][i] / 10 for i in [1, 3, 7, 11, 13, 19, 21]
        ]


def test_privacy_and_unsent_drafts():
    assert not re.search(
        r"ownername|lessee|claimant|grantee|mailaddr|situs|holder_name|@", json.dumps(d), re.I
    )
    with patch("requests.Session.send", side_effect=AssertionError("offline only")):
        for name, url in [(d["road_draft"], sg.ROADS), (d["title"]["deed"]["draft"], sg.CLERK)]:
            text = (sg.ROOT / "docs/snowrecon_records_requests" / name).read_text()
            assert re.findall(r"https://[^)]+", text) == [url] and "Unsent" in text
            assert "@" not in text
    code = Path(sg.__file__).read_text()
    assert not re.search(r"\.post\(|\.send\(|smtplib|mailto:", code, re.I)


def test_steep_review_requires_both_clear_routes_and_no_other_miss():
    reviews = {k for k, r in rows.items() if r["status"] == "confirmed_with_steep_review"}
    assert len(reviews) == 12
    assert {"base-north-west", "base-north-east", "-".join(sg.sg.IDS)} <= reviews
    for r in rows.values():
        assert r["status"] == sg.classify(r)
        if r["status"] != r["strict_status"]:
            assert r["strict_status"] == "fails_on_lidar"
            assert (
                r["connected"]
                and set(r["failed"]) == {"steep"}
                and r["cat_hits"] == r["return_hits"] == 0
            )
    r = rows["base-north-east"]
    for changes in [
        dict(cat_hits=1),
        dict(return_hits=None),
        dict(connected=False),
        dict(failed={"road": -1, "steep": -1}),
    ]:
        assert sg.classify(dict(r, **changes)) == "fails_on_lidar"
    assert (
        sg.route.read(sg.CLAIMS)["+".join(sorted(sg.sg.IDS.values()))]["status"]
        == rows["-".join(sg.sg.IDS)]["status"]
    )
