"""Offline evidence checks. Do not request live parcel or registry records."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_us72 as x
    from check_snowrecon_story import safe
C = x.read(x.OUT / "cache.json")
H = x.read(x.OUT / "handoff.json")
V = x.read(x.OUT / "valley.json")


def test_codes():
    (codes,) = C["irs"]["codes"]
    assert set(codes) == set(x.CODES) | {"classification"}
    assert C["irs"]["count"] == 1
    assert (codes["SUBSECTION"], codes["NTEE_CD"]) == ("03", "E12")
    assert x.category(dict(codes, NAME=""), set()) == "non_club_exempt"
    assert (
        x.category(dict(codes, NAME="", SUBSECTION="07", NTEE_CD="N99"), set())
        == "ski_or_club"
    )
    assert x.category(dict(codes, NAME="reference"), {"reference"}) == "ski_or_club"


def test_holds():
    assert len(C["holds"]) == 8 and set(C["holds"]) == set(x.ROOT["holds"])
    assert not C["mapped_distance_accepted"]
    assert x.ownership([1, 2]) == "multi_owner_assemblage"
    assert x.ownership([1, None]) == "ownership_unverified"
    assert (
        x.verdict("multi_owner_assemblage", False, False, False, True)
        == "multi_owner_assemblage"
    )
    assert x.verdict("same_owner", False, True, False).startswith("unresolved")
    assert x.verdict("same_owner", True, False, False) == x.BLOCKED
    assert x.verdict("same_owner", False, True, True) == x.BLOCKED
    assert x.verdict("same_owner", False, False, False, True) == "clear"
    for j, r in C["holds"].items():
        assert r["ownership"] == "same_owner" and r["result"].startswith("unresolved")
        assert r["fit"] == x.ROOT["layouts"][j]["fit"] and x.m.qualifies(r["fit"])
        assert (x.OUT / r["lines"]).exists() and len(r["travel_km"]) == 7
        assert r["clear"]["cat"] and r["clear"]["return"]
        for i in j.split("+"):
            v = C["lots"][i]
            assert (
                v["block"] == 1
                and v["zone"] == "FR40"
                and not v["trigger"]
                and not v["county_subdivisions"]
            )
            assert v["state_built"] and not v["county_built"] and not v["high_value"]
            assert all(t["depth_m"] <= 5 for t in v["cuts"].values())
    assert all(
        "/Elevation/1m/" in r["url"] and "0.5m" not in r["url"]
        for r in x.ROOT["dem"]["windows"]
    )


def test_pair():
    assert C["best"] == "17-008-0002+17-008-0003" == "+".join(H["lots"])
    assert H["records"] == 1 and H["kind"] == "ranch_entity"
    assert H["travel_km"] == C["holds"][C["best"]]["travel_km"] != x.ROOT["travel_km"]
    assert H["easements"]["easement_label"] == "none_mapped"
    assert H["for_sale"] == "unknown" and H["glo"]["sections"]
    w = H["access"]["county_and_terminal"]
    assert w["unknown_m"] + w["county_m"] + w["udot_m"] == pytest.approx(w["total_m"])
    assert H["access"]["legal"] == "unknown"


@pytest.mark.parametrize(
    "error",
    [
        requests.exceptions.SSLError(),
        requests.HTTPError(response=type("R", (), {"status_code": 403})()),
        requests.ReadTimeout(),
    ],
)
def test_retry_once(tmp_path, monkeypatch, error):
    monkeypatch.setattr(x, "W", tmp_path)
    (tmp_path / "Blaine.edge").write_bytes(b"")
    with (
        patch.object(x.sh, "from_wkb") as line,
        patch.object(x.m.edge, "batches", return_value=[[]]),
        patch.object(x.time, "sleep") as wait,
        patch.object(x.m, "post", side_effect=error) as post,
    ):
        line.return_value.length = x.D["counties"]["Blaine"]["edge_m"]
        x.retry("Blaine")
        x.retry("Blaine")
        wait.assert_called_once_with(5)
        post.assert_called_once()
        assert x.read(tmp_path / "Blaine.retry")["status"] == "pending_retry"


def test_valley():
    report = x.read(x.OUT / "retry.json")
    assert report["Blaine"]["error"] == "ReadTimeout"
    assert all(r["attempts"] == 2 for r in report.values())
    assert len(V) == 660 and report["Valley"]["count"] == 675
    assert sum(v["status"] == x.BLOCKED for v in V.values()) == 37
    for v in V.values():
        s = v["screen"]
        if s["operating"]["trigger"] or any(
            s[i] for i in ["unit_match", "irs_match", "record_match", "operating_name"]
        ):
            assert v["status"] == x.BLOCKED and "triage" not in v
        if "triage" in v:
            assert v["edge_m"] <= 5 and v["triage"]["status"] in [
                "no floor",
                "relief short",
            ]
    assert (
        max(v["triage"].get("relief_m", 0) for v in V.values() if "triage" in v)
        == 32.44140625
    )


def test_scope():
    for p in x.OUT.glob("*.json"):
        safe(x.read(p))
        assert not re.search(
            r'"(?:name|ein|street|city|zip|owner|owner_name|mail\w*|address\w*|organization|grantee|holder)"\s*:',
            p.read_text(),
            re.IGNORECASE,
        )
    for v in V.values():
        assert set(v["screen"]) == {
            "operating_name",
            "record_match",
            "unit_match",
            "irs_match",
            "exempt_owner_review",
            "comparable",
            "excluded",
            "operating",
        }
    m = x.read(x.OUT / "meter.json")
    assert m["minimum_free"] == min(m["free_bytes"]) >= 5 * 2**30 and m["bytes"] < 2**31
    keys = [j for k in x.read(x.n.CLAIMS) for j in k.split("+")]
    assert len(keys) == len(set(keys))


def test_valley_exempt_classification():
    flagged = [v for v in V.values() if v["screen"]["exempt_owner_review"]]
    assert len(flagged) == 17
    assert all(
        not v["screen"]["excluded"] and not v["screen"]["irs_match"] for v in flagged
    )
    assert x.m.Counter(v["status"] for v in flagged) == {
        "cited": 16,
        "boundary review": 1,
    }
    row = dict(C["irs"]["codes"][0], NAME="reference")
    with patch.object(x, "postal", return_value=("test",)):
        index = x.exempt_index([row], set())
        for names, unit in [(["reference"], None), ([], ("test",))]:
            assert x.matches(index["non_club_exempt"], names, unit)
            assert not x.matches(index["ski_or_club"], names, unit)
        club = x.exempt_index([dict(row, SUBSECTION="07", NTEE_CD="N99")], set())
        assert x.matches(club["ski_or_club"], [], ("test",))
