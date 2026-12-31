"""No network or personal records required for the W2 regressions."""
from hashlib import sha256
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_gallatin_w2 as g

audit = g.read(g.OUT / "audit.json")
contacts = {r["lot"]: r for r in audit["contacts"]}


def test_connected_corner_and_no_cross_owner_bridge():
    parcels = {"parent": g.sh.box(0, 0, 1, 1), "corner": g.sh.box(1, 1, 2, 2),
               "bridge": g.sh.box(1, 0, 2, 1)}
    basis = dict.fromkeys(parcels, "same_owner")
    group = g.connected("parent", parcels, basis)
    assert ("corner", "parent") not in group
    assert ("bridge", "corner", "parent") in group
    assert ("parent",) in group  # Never replace the parent with an extension.
    for basis["bridge"] in ("different_owner", "unknown"):
        assert g.connected("parent", parcels, basis) == [("parent",)]


def test_sweet_grass_first_north_west():
    ob = g.ob
    parcels = {k: g.transform(ob.mt.project, g.sh.geometry.shape(v))
               for k, v in ob.load(ob.OUT)["benchmark_parcels"].items()}
    first, north, west = ob.SWEET_IDS[:3]
    assert tuple(sorted([first, north, west])) in g.connected(
        first, parcels, dict.fromkeys(parcels, "same_owner"))


def test_census_and_gap():
    prior = g.read(g.n.OUT / "adjacency.json")["lots"][g.ROOT]["neighbours"]
    assert len(contacts) == len(prior) == 8
    for row in prior:
        r = contacts[row["lot"]]
        assert (r["basis"], r["contact"]) == (row["basis"], row["contact"])
        assert (r["edge_m"] > 0) == (r["contact"] == "edge")
        assert r["cadastral_overlap"] is None and r["reason"]
        if r["basis"] == "same_owner":
            assert r["edge_m"] == 0 and len(r["possible_bridges"]) == 2
            for bridge in r["possible_bridges"]:
                b = contacts[bridge["lot"]]
                assert b["basis"] == bridge["basis"] == "different_owner"
                assert b["edge_m"] > 0 and bridge["shared_m"] > 0
    assert contacts["06025613101010000"]["road_m"] == 0
    assert contacts["06025614101010000"]["edge_m"] == 1613.7831040689548
    gap = audit["nearest_line_m"]
    assert abs(gap - audit["recorded_gap_m"]) < .001
    assert contacts["06025624201010000"]["gap_intersection_m"] == gap
    assert audit["legal"] == audit["winter"] == "unknown"
    assert audit["outcome"] == "no_eligible_neighbours"
    assert audit["parent_forest_fee_overlap"]["max_depth_m"] < 5


def test_exact_layout_and_parent_preserved():
    ledger = g.read(g.n.OUT / "layouts.json")
    assert audit["parent"] == ledger[g.ROOT]
    assert audit["eligible_layouts"] == g.classify([(g.ROOT,)], ledger)
    for site in audit["existing_sites"]:
        lots = site.split("-")[1:]
        assert g.ROOT not in lots
        assert g.classify([lots[::-1]], ledger)[0] in audit["existing_blocks"]
        assert g.classify([lots + [g.ROOT]], ledger)[0]["status"] == "needs_measurement"
    assert len(audit["existing_sites"]) == 2
    parent, = audit["parent"]["fits"].values()
    assert parent["assessment"] == "pass" and parent["return_m"] == 155.86669921875
    assert parent["cat_clear"] and parent["return_clear"]
    assert audit["exposure"] == g.read(g.n.DATA/"snowrecon_us_exposure/measurements.json")["sites"][g.SITE]
    assert audit["ranking"].startswith("unchanged")


def test_redacted_and_consistent():
    raw = (g.OUT / "audit.json").read_bytes()
    assert not re.search(rb'"[^"]*(?:name|address|holder|grantee|email|phone|token)"\s*:|[\w.-]+@[\w.-]+', raw, re.I)
    assert sha256(raw).hexdigest() == "6131fbc945e3eface6af9bc82d69e3d11ff39b58da088ac1d88a76a3694e02be"
    assert audit["bytes_read"] < 2**31
    card = g.read(g.OUT.parent / "top5-pair/cards.json")[g.SITE]
    assert card["lines"][-4:] == g.lines(audit)
    assert Path("docs", card["contacts"]) == g.OUT / "audit.json"
