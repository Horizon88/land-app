"""Offline checks for the dated review."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path("scripts").resolve()))
from check_snowrecon_story import safe

D = Path(__file__).resolve().parent
R = Path("docs/snowrecon_us/report-ready/baker-186")
E = Path("docs/snowrecon_us/eor123")


def data(k):
    return json.loads((D / (k + ".json")).read_bytes())


def test_reproduction():
    rows = data("replay")
    assert [v["primary"] for v in rows] == [True, False, False]
    assert [len(v["roles"]) for v in rows] == [4, 5, 5]
    assert [v["days"] for v in rows] == [
        3.026256740609783,
        3.165512101288796,
        3.250834770154872,
    ]
    for v in rows:
        raw = (E / (v["id"] + ".json")).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == v["sha256_summary"]
        j = json.loads(raw)
        assert j["sha256"] == v["sha256_native"] and j["valid"] == j["cells"]
        assert (
            v["start_m"] - v["floor_m"] == 637.4308462941176
            and v["return_m"] == 186.7119140625
        )
        assert (
            v["exposure"] == j["route"]["exposure"] and v["exposure"]["area_m2"] == 1820
        )
        assert len(v["travel"]) == 7 and v["stops"] == 868
        assert [i for i, m in v["track_m"].items() if m > 0] == ["B02035"]
        for i, role in v["roles"].items():
            if i != "B02035":
                assert (role["role"] == "centroid_only") == (
                    role["without_days_upper_bound"] >= 3
                )
    assert rows[1]["roles"]["B02067"]["role"] == "centroid_only"
    assert rows[2]["roles"]["B02067"]["role"] == "connector for B02061"
    assert data("control") == json.loads(Path("data/s2p90/control.json").read_bytes())


def test_edges_and_control():
    old = json.loads((E / "neighbors.json").read_bytes())
    actual = {(v["lot"], v["neighbor"]) for v in data("neighbors")}
    assert actual == {
        (i, j)
        for i, v in old.items()
        for j, g in v["neighbors"].items()
        if g["edge_m"] > 0
    }
    assert len(actual) == 50
    c = data("comparison")
    assert c["reference_complete_mail"] == c["reference_records"] == 2
    assert all(
        not any(
            v[k]
            for k in [
                "built",
                "high_value",
                "club_trigger",
                "entity_or_contract",
                "full_mail",
            ]
        )
        for v in c["lots"].values()
    )
    assert data("sos")["parent_control"] == "unknown"


def test_access():
    assert not data("inventory")["public_right_found"]
    a = data("access")["segments"]
    assert len(a) == 11 and all(
        not v["public_right_found"]
        and v["winter"] == "unknown"
        and v["right"] == "no_record_found"
        for v in a
    )
    assert all(v["line"][-1] == n["line"][0] for v, n in zip(a, a[1:]))
    assert data("zones")[0]["covers"]
    assert data("peak")["status"] == "unknown" and not data("peak")["photos"]
    assert all(v["documents"] == "unknown" for v in data("patents").values())


def test_publication():
    report = json.loads((R / "evidence.json").read_bytes())
    safe(report)
    assert report["outcome"] == "report_ready_with_stated_unknowns"
    deck = json.loads(Path("docs/dossiers/us-eor123.json").read_bytes())
    for v in report["options"]:
        assert any(
            v["plot"] == "D-us-eor123-" + r["id"]
            and r["label"] == "OR · " + " + ".join(v["id"].split("-"))
            for r in deck
        )
    for p in [*D.glob("*.json"), *R.glob("*")]:
        assert "lead" not in p.read_text().lower()
    log = data("http")
    assert sum(x["bytes"] for x in log) == data("disk")["bytes_read"]
    for i, v in enumerate(log):
        assert v["free"] >= 6 * 2**30
        if v["status"] in (401, 403, 429, 499, 503):
            assert not any(w["host"] == v["host"] for w in log[i + 1 :])
    for tag in ("MVUM", "EDW"):
        assert [x["status"] for x in log if x["tag"] == tag] == ["error", "error"]


def test_match_overrides_terrain():
    import runpy

    verdict = runpy.run_path(str(D / "build.py"))["verdict"]
    checks = data("comparison")["lots"]
    assert verdict(checks) == "report_ready_with_stated_unknowns"
    for key in ["full_mail", "entity_or_contract", "club_trigger"]:
        override = {**checks, "B02035": {**checks["B02035"], key: True}}
        assert verdict(override) == "ruled_out: resort or club land"
