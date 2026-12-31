"""Run from repository root. No network, private inputs or registry text."""

import os, sys, re, hashlib
from pathlib import Path
import pytest

sys.path.insert(0, str(Path("scripts").resolve()))
os.environ.setdefault("SG_WORK", os.devnull)
import publish as p
import screen as s

REVIEW = p.read(p.OUT / "review.json")
L = REVIEW["layouts"]


def test_boundaries_subdivision_and_affiliation():
    for distance in [0, 4.999, 5]:
        assert s.decision(False, distance, False, False, True) == s.BLOCK
    assert s.decision(False, 5.001, False, False, False) == "clear"
    for a, b in ((True, False), (False, True)):
        assert s.decision(False, None, a, b, True) == "unresolved"
    assert s.decision(False, None, True, True, True) == s.BLOCK
    assert s.decision(True, None, False, False, True) == s.BLOCK
    assert p.verdict([dict(outcome="clear"), dict(outcome=s.BLOCK)]) == s.BLOCK
    assert (
        p.verdict([dict(outcome="clear", built_on="present", high_assessed_value=True)])
        == "clear"
    )
    record = dict(entity="TOKEN_A", addresses=["TOKEN_B"], managers=["TOKEN_C"])
    for key, expected in (
        ("entity", "entity"),
        ("parent", "parent"),
        ("developer", "developer"),
    ):
        assert s.classify(record, {"entity": "TOKEN_D", key: "TOKEN_A"}) == expected
    assert s.classify(record, dict(entity="TOKEN_C")) == "manager"
    assert (
        s.classify(record, dict(entity="TOKEN_D", addresses=["TOKEN_B"])) == "address"
    )
    assert s.classify(record, dict(entity="TOKEN_D", addresses=["TOKEN_E"])) is None


def test_membership_and_provenance():
    assert p.CLOSE["preferred"] == "base-east"
    assert p.EAST == p.ROWS[p.RANK]["lots"]
    assert p.RANK == REVIEW["roles"]["base_east"]
    assert set(L[p.TRIO]["lots"]) == set(
        "40111708101010000 40111705101010000 40111707101010000".split()
    )
    with pytest.raises(ValueError):
        p.exact(p.EAST, L[p.TRIO]["lots"])
    assert set(p.HAND["added_lots"]) == {"43169519101010000"}
    assert L[p.BW]["revision"] == p.PIN
    assert L[p.BW]["travel"]["km"] == p.HAND["getting_there_km"]
    access = p.read(Path("docs/snowrecon_access.json"))
    for k, x in L.items():
        assert set(x["lots"]) == set(p.ROWS[k]["lots"])
        assert x["travel"]["km"] == p.top.travel(access, k)
        assert len(x["travel"]["km"]) == 7
        assert len(x["checks"]) == 7 and all(v["checked"] for v in x["checks"].values())
        assert x["sale"]["radius_m"] == 250 and x["sale"]["checked_on"] == "2026-12-30"
        for lot, v in x["lots"].items():
            f = v["flags"]
            assert f["ratio"] == f["per_ha"] / f["median_per_ha"]
            assert f["built_on"] == "none" and not f["high_assessed_value"]
            assert p.flags.valuation(3, 1, 1 / p.flags.HA)["high_assessed_value"]
            assert v["rule10"]["outcome"] == x["rule10"] == "unresolved"
            if k != p.BW:
                assert v["rule10"]["operating_boundary_m"] is None
                assert not v["rule10"]["plat"]
    assert REVIEW["sources"]["registry"]["http"] == 403
    assert REVIEW["historical_patent"]["us"] == "Yes"
    assert L[p.RANK]["coverage"]["percentage"] == 0.07826894490309232
    assert REVIEW["benchmark_cultural_pct"] == 0.05228187751703812


def test_chains_and_packets():
    a = REVIEW["approaches"]
    seg = a["benchmark"]["segments"]
    assert len(seg) == 18 and all(r["prior_match"] for r in seg)
    assert [r["length_m"] for r in seg if r["winter"] != "unknown"] == [
        19.808054486620467
    ]
    for key, rows in (("benchmark", seg), ("broadwater", a["broadwater"]["crossings"])):
        assert abs(sum(r["length_m"] for r in rows) - a[key]["total_m"]) < 0.01
    assert a["broadwater"]["terminal"]["ROUTE_ID"] == "C000014E"
    for file in ("sweet_grass.md", "broadwater.md"):
        text = (p.OUT / file).read_text()
        assert "unsent" in text
        lines = [x.split(" | ") for x in text.splitlines() if x.startswith("| ")][1:]
        assert (
            len(lines) == len({r[1] for r in lines}) == len({r[2] for r in lines}) == 7
        )


def test_privacy():
    raw = (p.OUT / "review.json").read_bytes()
    assert not re.search(
        rb'"(?:ownername|address|holder|grantee|email|phone|contacts|mailing|entity|parent|managers)"\s*:|[\w.-]+@[\w.-]+',
        raw,
        re.I,
    )
    assert (
        hashlib.sha256(raw).hexdigest()
        == "35841bd87bd5b68231c5e7ab635f775d903078f0df019cc5119cc665aff52d95"
    )


def test_statewide_and_unit():
    assert REVIEW["osm"]["candidates"] > 4
    assert "no affiliation radius" in REVIEW["osm"]["scope"]
    tags = {
        "addr:" + k: k
        for k in ("housenumber", "street", "city", "state", "postcode", "unit")
    }
    a = s.postal_reference(tags)
    b = s.postal_reference(dict(tags, **{"addr:unit": "other"}))
    assert a and a != b
    assert (
        s.classify(dict(entity="A", addresses=a), dict(entity="B", addresses=a))
        == "address"
    )
    assert (
        s.classify(dict(entity="A", addresses=a), dict(entity="B", addresses=b)) is None
    )
    assert p.verdict([{"outcome": "clear"}, {"outcome": "unresolved"}]) == "unresolved"


def test_retry_and_public_filters(monkeypatch):
    import retry

    assert {
        "Spanish Peaks Mountain Club",
        "Moonlight Basin",
        "CrossHarbor",
        "Maverick Mountain",
        "Whitefish Mountain",
    } <= set(s.SUPPLEMENT)
    records = REVIEW["osm"]["directory"]
    assert records["rows"] == records["mailing_fields"] == 7
    assert records["brands"] == 6
    assert all(
        row["rule10"]["directory_match"] is None for row in L[p.TRIO]["lots"].values()
    )
    src = p.read(p.OUT / "retry.json")["sources"]
    assert src["search"]["attempts"] == [403]
    for k in ("catalog", "service", "archive", "geodatabase"):
        assert src[k]["attempts"] == ["ConnectTimeout"] * 3

    class Response:
        content = b"Business Name,PageCount,Mailing Address\nUNREQUESTED,1,TOKEN"

        def raise_for_status(self):
            pass

    def get(url, params, timeout):
        assert url == s.DIRECTORY
        assert params == {
            "Business Name": ",".join(x for x in s.SUPPLEMENT if "," not in x)
        }
        return Response()

    monkeypatch.setattr(s, "guarded", get)
    assert s.directory()[1]["status"] == "incomplete"
