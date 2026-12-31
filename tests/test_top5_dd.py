"""Offline checks for the five ranked layouts. Replay ranking separately with Node."""

from pathlib import Path
import hashlib, re, sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_top5_dd as dd

inputs = dd.read(dd.OUT / "inputs.json")
cards = dd.read(dd.OUT / "cards.json")


def test_ranking_layout_identity():
    assert dd.PINS["ranking"] == [[r["id"], r["score"]] for r in dd.ROWS]
    assert len(inputs) == 5 and inputs.keys() == cards.keys()
    assert sum(len(r["lots"]) for r in dd.ROWS) == 7
    for r in dd.ROWS:
        assert inputs[r["id"]]["lots"] == r["lots"]
        assert cards[r["id"]]["rank"] == r["rank"]
    for other in (["a"], ["a", "c"], ["a", "a"], ["a", "b", "c"]):
        with pytest.raises(ValueError):
            dd.exact(["a", "b"], other)


@pytest.mark.parametrize("r", dd.ROWS, ids=[r["county"] for r in dd.ROWS])
def test_evidence(r):
    key = r["id"]
    e = dd.read(dd.OUT / (key + ".json"))
    i = inputs[key]
    assert len(i["checks"]) == 7
    assert all(
        v["checked"] and v["sources"] and v["value"] for v in i["checks"].values()
    )
    assert (
        i["travel_km"]
        == e["travel_km"]
        == dd.top.travel(dd.read(Path("docs/snowrecon_access.json")), key)
    )
    assert len(i["travel_km"]) == 7 and all(v > 0 for v in i["travel_km"].values())
    s = e["owner_screen"]
    assert set(r["lots"]) == e["lots"].keys() == s["owner"]["classes"].keys()
    assert set(s["owner"]["classes"].values()) <= {
        "ranch_entity",
        "other",
        "unknown",
        "timber_or_resource_company",
    }
    assert all(
        l["deed"] == "not_available_public" and l["recorder"] and l["state_search"]
        for l in e["lots"].values()
    )
    assert e["sale"]["radius_m"] == 250 and i["sale_status"] == "unknown"
    a = e["access"]
    assert abs(sum(x["length_m"] for x in a["crossings"]) / a["total_m"] - 1) < 0.01
    assert {x["rights"] for x in a["crossings"]} <= {"not_queryable", "no_record_found"}
    assert i["legal"] in {
        "unknown",
        "no_public_access_found",
        "depends_on_unverified_row",
    }
    assert a["unknown_m"] > 0 and i["winter"] == "unknown"
    body = dd.draft(dd.packet(r))
    assert "unsent" in body.lower() and " + ".join(r["lots"]) in body
    if r["rank"] in (3, 4):
        assert (
            s["external"] == dd.C
            and "flags" not in s
            and s["status"] == "owner not checked"
        )
        assert dd.C in cards[key]["external"]
    else:
        assert (
            s["flags"].keys() == e["lots"].keys()
            and s["status"] == "no resort or club evidence"
        )
    if r["rank"] == 3:
        assert r["lots"] == ["1710000000103"]
        assert i["after"] == "reject" and i["before"] is None
        assert e["ranked_lidar"]["gates"]["capacity"]["margin"] == -0.0686039786242305
    else:
        assert i["after"] == i["before"]
    if r["rank"] == 1:
        assert len(e["boundary_strips"]) == 4
        assert (
            max(x["max_depth_m"] for x in e["boundary_strips"]) == 0.18199077210204767
        )


def test_no_bypass_or_personal_data():
    script = Path(dd.__file__).read_text()
    assert not re.search(
        r"verify\s*=\s*False|unverified_context|proxies=|User-Agent", script
    )
    sources = dd.read(dd.OUT / "sources.json")
    assert sum(x == "not_checked (403 ×1)" for x in sources["attempts"].values()) == 4
    digest = hashlib.sha256()
    for path in sorted(dd.OUT.glob("*.json")):
        raw = path.read_bytes()
        digest.update(raw)
        assert not re.search(
            rb'"[^"]*(?:name|address|holder|grantee|email|phone)"\s*:|[\w.-]+@[\w.-]+',
            raw,
            re.I,
        )
    assert (
        digest.hexdigest()
        == "cc9e28f1f5c68f81afd8ab385cba6d23cd365e1b60e79da50ef063916d67f98c"
    )
