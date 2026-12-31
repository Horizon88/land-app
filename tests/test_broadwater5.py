from pathlib import Path
import sys, re
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_broadwater5 as b
    from check_snowrecon_story import safe


def packet():
    return b.read(b.OUT / "comparison.json")


def test_boundaries():
    p = b.sh.box(0, 0, 100, 100)
    corner = b.contact(p, b.sh.box(100, 100, 200, 200))
    assert not corner["connected"] and corner["shared_m"] == 0
    overlap = b.contact(p, b.sh.box(95, 0, 200, 100))
    assert overlap["connected"] and 4.999999 <= overlap["depth_m"] <= 5
    assert not b.contact(p, b.sh.box(94, 0, 200, 100))["connected"]
    assert not b.contact(p, b.sh.box(100.01, 0, 200, 100))["connected"]


def test_complete_ledger():
    d = packet()
    for anchor, count in [(b.ROOT, 8), (b.EAST, 6)]:
        neighbours = {i for i, v in d["ledger"].items() if anchor in v["contacts"]}
        assert len(neighbours) == count
        prior = b.read(b.n.OUT / "adjacency.json")["lots"][anchor]["neighbours"]
        assert neighbours == {x["lot"] for x in prior}
    graph = {k: set() for k in d["lots"]}
    for k, v in d["ledger"].items():
        assert set(v) == {"block", "reason", "contacts"} and v["block"] in (b.PID, None)
        for i, c in v["contacts"].items():
            if c["type"] == "corner":
                assert c["shared_m"] == 0 and not c["connected"]
            if k in graph and c["connected"]:
                assert v["block"] == b.PID
                graph[k].add(i)
                graph[i].add(k)
    assert {b.n.key(ids) for ids in b.n.ob.groups(graph)} == set(d["layouts"])
    assert len(d["layouts"]) == 29
    assert set(b.BASE["layout_keys"]) <= d["layouts"].keys()


def test_comparisons():
    d = packet()
    rows = d["layouts"]
    assert d["floor_m"] == b.FLOOR
    old = b.read(b.n.OUT / "layouts.json")
    retries = {
        k
        for k in b.BASE["layout_keys"]
        if old[k]["fits"][str(b.FLOOR)]["status"] != "measured"
    }
    assert len(retries) == 8 and retries == {
        k for k, r in rows.items() if r["retry_416"]
    }
    for k, r in rows.items():
        assert k.count("+") < 5 and len(r["getting_there_km"]) == 7
        assert not {"tier", "claim", "score"} & r.keys()
        if r["status"] == "reserve":
            assert k.count("+") >= 3 and k not in retries
        elif r["status"] == "pending":
            assert any(x["missing"] > 0 for x in r["cells"].values())
        else:
            assert r["status"] == "measured"
            assert all(x["missing"] == 0 for x in r["cells"].values())
            assert r["return_margin_m"] == r["return_m"] - 150
            if r["assessment"] in ("pass", "steep terrain review"):
                assert r["cat_clear"] and r["return_clear"]
            if r["assessment"] == "discretion":
                assert -5 <= r["shortfall"]["margin"] < 0
            if r["descent"]:
                x = r["exposure"]["avalanche_exposure"]
                assert x["min_deg"] == 30 and x["max_deg"] == 50 and x["reach_m"] == 50
    assert rows[b.ROOT]["return_m"] == 197.781494140625
    assert rows[b.PAIR]["return_m"] == 287.39208984375
    assert rows[b.ROOT]["assessment"] == rows[b.PAIR]["assessment"] == "pass"
    assert sum(x["status"] == "measured" for x in rows.values()) == 24
    assert all(rows[k]["status"] == "measured" for k in retries)
    assert rows["43169521302010000+43169527302020000"]["assessment"] == "discretion"
    assert b.choice(rows, False) == d["fewest_terrain_lots"] == "43169519101010000"
    for k in (d["fewest_terrain_lots"], d["best"], d["both_corners"]):
        path = rows[k]["edge_route"]
        assert (
            path["connected"]
            and path["clear"]
            and path["max_deg"] <= 25
            and path["endpoint_gap_m"] <= 2.13
        )
    best = d["best"]
    assert b.choice(rows) == best and rows[best]["high"]["distance_m"] <= 5
    assert b.ROOT in best and rows[best]["road_link"]["connected"]
    handoff = b.read(b.OUT / "handoff.json")
    assert set(handoff["added_lots"]) == set(best.split("+")) - {b.ROOT}
    assert handoff["layout"] == best
    # Failure of a larger variant must never overwrite its sub-layouts.
    altered = {
        k: (dict(v, assessment="fail") if k.count("+") >= 2 else v)
        for k, v in rows.items()
    }
    b.choice(altered)
    for k in (b.ROOT, b.PAIR):
        assert altered[k]["assessment"] == "pass"


def test_privacy_and_limits():
    d = b.read(b.OUT / "sources.json")
    assert (
        min(d["start_free"], d["end_free"], *(g["free"] for g in d["grids"]))
        >= 5 * 2**30
    )
    assert 0 < d["meter"] <= d["limit"] == 2**31
    for f in [*b.OUT.glob("*.json"), b.CARD]:
        assert not re.search(
            r"OwnerName|owner_?[12]|mailing|grantee|holder_name|parcel_add|@",
            f.read_text(),
            re.I,
        )
    with patch.object(b.n.shutil, "disk_usage") as usage:
        usage.return_value.free = 5 * 2**30 - 1
        with pytest.raises(SystemExit):
            b.guard()


def test_prior_leads_and_grid_control():
    d = packet()
    control = b.read(b.OUT / "window-check.json")
    assert 0 < control["bytes_reserved"] <= control["limit"] == 2**31
    assert min(control["start_free"], control["end_free"]) >= 5 * 2**30
    cards = b.read(b.CARD)
    assert set(control["checks"]) == {d["best"], d["best"] + "+43169529101010000"}
    for key, check in control["checks"].items():
        row = d["layouts"][key]
        rec = row["published_lead"]
        assert rec["id"] == "MB-" + key.replace("+", "-")
        assert (rec["verdict"], rec["lidar"]) == ("lead_with_open_items", "confirmed")
        assert rec["published"] == check["published_window"]
        assert rec["comparison"] == check["comparison_window"]
        assert rec["change_m"]["return_m"] == -15.37939453125
        note = cards["published"][rec["id"]]
        for field, value in rec["published"].items():
            assert row[field] == rec["comparison"][field]
            assert rec["change_m"][field] == row[field] - value
            assert str(value) in note and str(row[field]) in note
    east = d["layouts"][b.PAIR]["audit_414"]
    assert east["measurement"]["return_m"] == 287.39208984375
    assert east["reference"]["return_m"] == 287.665283203125
    assert all(str(x["return_m"]) in cards["eastern"] for x in east.values())
    for f in [*b.OUT.glob("*.json"), b.CARD]:
        safe(b.read(f))
