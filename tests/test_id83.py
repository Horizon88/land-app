import hashlib
import os
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=str(Path(os.devnull))),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_id83 as s
    from check_snowrecon_story import safe


def get(name):
    return s.read(s.D / (name + ".json"))


def test_corner_requires_edge_chain():
    a, b, c = s.sh.box(0, 0, 1, 1), s.sh.box(1, 1, 2, 2), s.sh.box(0, 1, 1, 2)
    assert not s.connected(a, b)
    assert s.connected(a, c) and s.connected(c, b)
    ring = get("chain")
    assert len(ring) == 2 and all(
        x["same"]
        and not x["edge"]
        and x["gap_m"] == x["shared_m"] == x["overlap_m2"] == 0
        for x in ring
    )
    assert not any(
        x["edge"] and x["same"] for rows in get("neighbours").values() for x in rows
    )


def test_affiliation():
    unit = ("A", "B", "C", "D")
    assert s.exact_match(unit, {unit})
    assert not s.exact_match(None, {None})
    assert not s.exact_match(unit[:3], {unit[:3]})
    for i in range(4):
        assert not s.exact_match(unit, {unit[:i] + ("X",) + unit[i + 1 :]})
    category = s.cats.category({"SUBSECTION": "03", "NTEE_CD": "N", "NAME": ""}, set())
    assert category == "non_club_exempt"
    assert s.gate.land_status(irs_category=category) == "unresolved"
    screen = get("screen")
    r = screen["Idaho"]["rows"]["RP38N14E270010A"]
    assert r["tuple_match"] and r["name_match"] and r["land"] == "operating land review"
    assert r["match_types"] == ["runs"] and r["matched_parcels"] == 5
    assert len(screen["Blaine"]["rows"]) == 3
    for k in screen["Blaine"]["rows"]:
        for subject in ["Sun Valley - Dollar Mountain", "Sun Valley - Bald Mountain"]:
            assert get("areas")[k][subject]["gap_m"] > 5
    assert all(
        v["tuple_available"] and not v["tuple_match"] and v["map"]["gap_m"] > 5
        for v in screen["Blaine"]["rows"].values()
    )


def test_grid_and_dossier():
    d = get("gap")
    assert (
        d["grid"]["sha256"] == s.read(s.c.DOC / "run.json")["grids"]["IDW13"]["sha256"]
    )
    assert d["fit"]["floor_m"] == 1440.6985506877672
    assert d["starts"] == 92543 and d["reaching150"] == 0
    assert d["short_m"] == 150 - d["best"][0]["drop_m"] == 2.030029296875
    assert d["decision"] == "discretion_final"
    body = (s.D.parent / "discretion-id/RP38N14E270010A.md").read_text().lower()
    assert "pass" not in body and "lead" not in body
    assert "147.969970703125" in body


def test_cascades_and_decisions():
    rows = get("corridors")
    assert Counter(r["county"][:2] for r in rows) == {"41": 40, "53": 40}
    assert len({r["id"] for r in rows}) == 80
    assert all(r["triage_only"] and not r.get("prior") for r in rows)
    assert sum(r["land"] == "parcel review" for r in rows) == 2
    prior = {
        r["id"]
        for d in ["windows76", "gate74-cascades"]
        for r in s.read(s.D.parent / d / "cards.json")["rows"]
    }
    legacy = s.read(s.D.parent / "cascades/cards.json")
    assert len(legacy) == 15
    assert not any(
        h["lot"] and h["lot"] in old["key"]
        for row in rows
        for h in row["intersections"]
        for old in legacy
    )
    assert not prior.intersection(x["id"] for x in rows)
    assert [x["rank_m"] for x in rows] == sorted(
        (x["rank_m"] for x in rows), reverse=True
    )
    cards = get("report")
    assert len(cards) == 6 and list(cards)[-1] == "RP38N14E270010A"
    for k, v in cards.items():
        assert len(v["getting_there_km"]) == 7
        l = v["lidar"]
        assert not l["missing"] and l["return_m"] < 150
        if v["county"] == "Idaho":
            continue
        assert v["checks"] and all(
            x["different"] == 0 and x["resolution_m"] == 1 for x in v["checks"]
        )
        layers = (
            get("boundaries")[k]["sources"]
            if k.startswith("RP")
            else get("klamath")["lots"][k]["layers"]
        )
        assert (
            s.decision(l, v["land"], layers)
            == v["outcome"]
            == ("boundary review" if k == "RP1M0000001240" else "fail")
        )


def test_privacy_disk_controls():
    for f in s.D.glob("*.json"):
        safe(s.read(f))
    r = get("run")
    assert r["bytes"] == sum(r["meters"]) < 2**31 and min(r["free_bytes"]) >= 5 * 2**30
    assert (
        hashlib.sha256(Path(s.gate.__file__).read_bytes()).hexdigest()
        == r["sha256"]
        == s.c.SHA
    )
    t = get("calibration")
    assert t["ranking"] == s.read(s.c.DOC / "calibration.json")["ranking"]
    assert t["corridor"]["fit"]["floor_m"] == 2236.420707153126
    assert t["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert t["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741


def test_run_only_review():
    assert s.classify_match(["runs"]) == "operating land review"
    assert s.classify_match(["ski_areas", "runs"]) == s.gate.EXCLUDED
    assert s.classify_match(["runs"], verified=True) == s.gate.EXCLUDED
    assert s.classify_match([], near=True) == "operating land review"
    assert s.classify_match([]) == "unresolved"


def test_subject_polygon_or_run_buffer():
    lot = s.sh.box(0, 0, 1, 1)

    def result(kind, gap):
        feature = {"kind": kind, "g": s.sh.box(1 + gap, 0, 3 + gap, 2).wkb_hex}
        with (
            patch.object(s, "read", return_value=[feature]),
            patch.object(
                s.b.n.w,
                "projector",
                return_value=(
                    lambda x, y: (s.np.asarray(x) * 10000, s.np.asarray(y) * 10000),
                ),
            ),
        ):
            return s.subject_land([], lot, True, False)

    assert result("ski_areas", -0.5) == s.gate.EXCLUDED
    assert result("ski_areas", 0.0005) == s.gate.EXCLUDED
    assert result("ski_areas", 0.00051) == "operating land review"
    assert result("runs", -0.5) == "operating land review"


def test_exact_operator_excludes_without_map_trigger():
    assert s.subject_land([], None, False, True) == s.gate.EXCLUDED
