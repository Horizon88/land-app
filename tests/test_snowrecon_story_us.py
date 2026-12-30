import sys
from pathlib import Path

import pytest
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_story_us as us


def test_rebuild_and_coverage():
    us.generate(check=True)
    notes = us.read(us.NOTES)
    manifest = us.read(us.SOURCES)
    base = {k: v for k, v in manifest["sources"].items() if not k.startswith("us_")}
    rebuilt, facts, log = us.build(notes, {"sources": base})
    assert rebuilt["sources"] == manifest["sources"]
    assert facts == us.read(us.FACTS)
    plots = facts["plots"]
    assert len(plots) == 705
    assert notes["records"].keys() == plots.keys() | {us.SWEET + "@central-mt"}
    for pid, row in notes["records"].items():
        assert "| " + pid + " |" in log
        for layer in ("easement", "montana"):
            if layer in row:
                assert pid in notes["sources"][row[layer]]["observation"]["m2"]
    assert plots[us.SWEET]["owner_type"]["value"] == "private"
    assert "recording unverified" in plots[us.SWEET]["easements"]["value"]
    assert all(row["sales"]["unknown"] for row in plots.values())


def test_marker_only_and_no_title_from_proximity():
    gaz = us.read(us.GAZ)
    plots = us.read(us.FACTS)["plots"]
    for pid, row in plots.items():
        match = gaz["records"][pid]["operating"]
        if match.get("inside") == "marker":
            assert row["resort"]["name_en"] == gaz["areas"][match["id"]]["name"]
        else:
            assert row["resort"]["unknown"]
        if "value" in row["owner_type"]:
            link = row["owner_type"]["sources"][0]["url"]
            assert "dd-" in link or link.endswith("/alaska/anchorage.json")
            if link.endswith("/alaska/anchorage.json"):
                assert row["owner_type"]["sources"][0]["kind"] == "blm"
    assert sum("opened" in p["resort"] for p in plots.values()) == 84
    notes = us.read(us.NOTES)
    notes["sources"][notes["wiki"]]["snapshot"]["count"] += 1
    with pytest.raises(ValueError):
        us.build(notes, us.read(us.SOURCES))


def test_boundary_slivers_and_queries():
    g = box(-110, 45, -109, 46)
    assert us.overlap(g, box(-109, 45, -108, 46)) == 0
    assert us.overlap(g, box(-108, 45, -107, 46)) is None
    assert 0 < us.overlap(g, box(-109.0000001, 45, -109, 45.0000001)) < 1
    for _, _, url in us.layer_queries({"a": g}):
        assert "outFields=OBJECTID" in url or "returnCountOnly=true" in url
    _, url = next(us.cad_queries({"a": g}, {"a": ["Sweet Grass County, MT"]}))
    assert "outFields=PropType" in url and "returnGeometry=false" in url


def test_reviewed_sources_and_slivers():
    notes = us.read(us.NOTES)
    plots = us.read(us.FACTS)["plots"]
    slivers = set()
    areas = us.read(us.SOURCES)["sources"]["areas"]["url"]
    for pid, facts in plots.items():
        row = notes["records"][pid]
        if facts["resort"].get("unknown"):
            assert facts["resort"]["searched"] == [
                areas,
                notes["sources"][notes["wiki"]]["url"],
            ]
        values = [
            notes["sources"][row[layer]]["observation"]["m2"][pid]
            for layer in ("easement", "montana")
            if layer in row
        ]
        tiny = max((v for v in values if v is not None), default=1) < 1
        assert (facts["easements"].get("value") == "boundary alignment review") == tiny
        if tiny:
            slivers.add(pid)
    assert len(slivers) == 11 and "CW-MT-06090623101010000" in slivers
    assert "CW-MT-25033610101010000" not in slivers  # second layer exceeds 1 m²
    assert (
        sum(
            pid.startswith("AK-MOA-") and v["owner_type"].get("value") == "private"
            for pid, v in plots.items()
        )
        == 10
    )
