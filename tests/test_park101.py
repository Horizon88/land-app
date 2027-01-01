"""Evidence-only checks. Never request live records."""

import re, sys, json
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_dossier101 as d
    from snowrecon_park95 import excluded
    import snowrecon_rank_mt61 as base
    from check_snowrecon_story import safe


def load(key):
    return d.read(d.D / (key + ".json"))


def test_park():
    p = load("../sweep100/park")
    row = p["layouts"][p["pair"]]
    assert row["short_m"] == 150 - row["return_m"] == 2.1502685546875
    assert p["decision"] == "discretion_final"
    x = load("control")
    assert (
        x["travel"] == load("../site93/park")["layouts"][p["pair"]]["travel"]
        and len(x["travel"]) == 7
    )
    assert not any(any(t.values()) for t in x["flags"].values())
    assert (
        x["easement"]["percentage"]
        == max(v["pct"] for v in x["easement"]["checked_layers"].values())
        == 0
    )
    assert x["easement"]["easement_label"] == "none_mapped"
    assert len(x["sale"]) == 4 and not any(
        any(v["within250_m"].values()) for v in x["sale"]
    )
    assert not any(v.get("matched") or v.get("inside") for v in x["operating"])
    assert (
        sum(v.get("intersections", 0) - v.get("complete", 0) for v in x["operating"])
        == 21
    )
    assert load("supplement")["moonlight"] == dict(
        match=False, rows=68, complete=68, truncated=False
    )
    adjacent = load("../sweetgrass-result/park-checks")["rows"]["49052034301010000"]
    assert adjacent["subdivision_m2"] > 0 and not excluded(
        False, adjacent["subdivision_m2"], False
    )
    assert not excluded(False, 0, True) and excluded(False, 1, True)


def test_winter():
    assert d.winter({"class": "S1200", "length_m": 5}, {}) == "unknown"
    assert d.winter({"source": "MDT", "length_m": 5}, {}) == "unknown"
    x = load("winter")
    assert x["verified_m"] == 316.2665050629637 and x["total_m"] == sum(
        v["length_m"] for v in x["segments"]
    )
    assert sum(v["format"] == "pdf" for v in load("minutes")) == 12


def test_carbon():
    rows = load("windows")
    before = load("../sweep100/layouts")
    assert (
        set(rows) == {k for k, x in before.items() if "native" in x} and len(rows) == 8
    )
    assert max(v["drop_m"] for v in rows.values()) == 418.36767578125
    for k, v in rows.items():
        assert v["missing"] == before[k]["native"]["missing"] > 0 and v["valid"] == 0
        assert v["status"] == "pending_lidar_final" and v["fit"] == before[k]["fit"]
        assert v["dem"] == before[k]["products"] and all(
            "Phase6_D24" in u for u in v["lpc"]
        )
        assert len(v["msdi"]) == 3 and all(
            abs(t["window_pct"] - 100) < 1e-7 for t in v["msdi"]
        )
    assert (
        load("red-lodge")[0]["complete"] == 15 and not load("red-lodge")[0]["matched"]
    )


def test_controls():
    evidence = load("controls")
    assert len(evidence) == 3
    for key, x in evidence.items():
        assert not x["accepted"] and not base.independent(x["controls"])
        if "QL2" in key:
            continue
        assert len(x["controls"]) == 2
        for c in x["controls"]:
            trial = base.compare(c["reference"], c["observed"])
            assert (
                trial["delta"] == c["delta"]
                and trial["same_steep"]
                and not trial["accepted"]
            )
    a = dict(accepted=True, offset=[0, 0])
    assert not base.independent([a, a]) and not base.independent([a])
    assert base.independent([a, dict(a, offset=[0, 240])])
    assert not base.strict(99, 100, [0.5001]) and not base.strict(98, 100, [0])
    assert base.strict(99, 100, [-0.5, 0.5])


def test_privacy_and_meter():
    blocked = set()
    total = 0
    for p in d.D.glob("*.*"):
        body = p.read_text()
        safe(json.loads(body) if p.suffix == ".json" else body)
        assert not re.search(
            r'"(?:owner\w*|grantee|holder_name|address|mailing|street|zip)"\s*:',
            body,
            re.I,
        )
    for stage in ("park", "control", "carbon", "products", "second"):
        log = load(stage + "-requests")
        total += log["reserved"]
        assert log["reserved"] <= log["limit"] == 2**30
        for v in log["requests"]:
            assert (
                v["url"] not in blocked
                and v["method"] == "GET"
                and v["free_bytes"] >= 6 * 2**30
            )
            assert "glorecords.blm.gov" not in v["url"] and "sosmt.gov" not in v["url"]
            if v["http"] in (401, 403):
                blocked.add(v["url"])
        assert load(stage + "-disk")["removed"]
    assert blocked == {d.fs} and total < 2**30
