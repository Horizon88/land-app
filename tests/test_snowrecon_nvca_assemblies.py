import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_nvca_assemblies as a
    from snowrecon_inputs import cached_payload


def test_edge_and_cap():
    box = a.sh.box
    lots = {str(i):box(i*30, 0, (i+1)*30, 20) for i in range(7)}
    lots["short"] = box(0, -10, 19.99, 0)
    lots["corner"] = box(-20, 20, 0, 40)
    groups = list(a.grow(lots, ("0",)))
    assert [len(group) for group, _ in groups] == [2, 3, 4, 5]
    assert all(link["shared_m"] == 20 for _, links in groups for link in links)
    assert not list(a.grow(lots, ("0", "2")))


@pytest.mark.parametrize("blocked", ["public", "tribal"])
def test_no_bridge(blocked):
    lots = {str(i):a.sh.box(i*30, 0, (i+1)*30, 30) for i in range(3)}
    middle = lots["1"].buffer(-1)
    fees = [middle] if blocked == "public" else []
    ctx = ([({},g) for g in fees], a.sh.STRtree(fees),
           a.sh.STRtree([middle] if blocked == "tribal" else []), None)
    assert a.classify(lots["1"], ctx) == blocked
    private = {k:g for k,g in lots.items() if a.classify(g, ctx) == "private"}
    assert not list(a.grow(private, ("0",)))


def test_allowlist(monkeypatch):
    def query(url, params):
        assert url == a.nv.SERVICE
        if "returnCountOnly" in params:
            return {"count": 1}
        if "returnIdsOnly" in params:
            return {"objectIds":[1]}
        assert params["outFields"] == "APN,Acres,County,PIN"
        return {"features":[{"properties":{"extra":1}}]}
    monkeypatch.setattr(a.nv.mt, "query", query)
    with pytest.raises(ValueError, match="Unexpected parcel"):
        a.parcels((0,0,1,1))


def test_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "WORK", tmp_path)
    monkeypatch.setattr(a.shutil, "disk_usage", lambda _: type("Disk", (), {"free":5*a.nv.GIB-1}))
    with pytest.raises(SystemExit):
        a.guard()


@pytest.mark.parametrize("ret,tier", [(144.99,"fail"), (145,"discretion"), (149.99,"discretion"), (150,"pass")])
def test_discretion(ret, tier):
    row = dict(vert_above_floor_m=200, ski_ac_above_floor=500, road_m=200, steep_sustained=False,
               return_15_25_m=ret, transport=True, models=a.us.capacity(500,200))
    assert a.us.evaluate(row)["tier"] == tier
    if tier == "discretion":
        assert a.us.evaluate(dict(row, road_m=1001))["tier"] == "fail"
        assert a.us.evaluate(dict(row, vert_above_floor_m=None, ski_ac_above_floor=None))["tier"] == "unverified"


def test_publication():
    seeds = json.loads((a.OUT / "seeds.json").read_bytes())
    report = json.loads((a.OUT / "report.json").read_bytes())
    cards = cached_payload(a.PRODUCT)["rows"]
    assert report["free_before"] >= 5*a.nv.GIB and report["peak_scratch_bytes"] < 2*a.nv.GIB
    for deck, file in a.SOURCES.items():
        path = a.OUT.parent / (file + ".json")
        assert a.us.file_digest(path) == seeds["source_sha256"][deck]
        for r in json.loads(path.read_bytes())["rows"]:
            if deck != "snake-schell" and r["area"].endswith(", NV"):
                assert any(s["id"] == r["snowrecon_id"] and s["tier"] == r["tier"] for s in seeds["rows"])
    assert all(s["fit"]["floor_m"] is not None for s in seeds["rows"] if s["status"] == "seed")
    assert not any(s["status"] == "seed" and s["binding_gate"] in ("floor","steep") for s in seeds["rows"])
    assert sum(report["tiers"].values()) == report["screened"]
    assert sum(report["binding_gates"].values()) == report["screened"] - report["passes"]
    assert a.nv.swan.pass_sites(cards) == report["sites"]
    assert len(report["sites"]) == report["distinct_pass_sites"]
    assert [r["snowrecon_id"] for r in cards] == report["new_ids"]
    assert report["passes"] == sum(r["passed"] for r in cards)
    assert not set(report["also_in"]).intersection(r["parcel"] for r in cards)
    for group in report["assemblies"]:
        assert 2 <= len(group["parcels"]) <= 5
        assert len(group["edges"]) == len(group["parcels"]) - 1
        reached = {group["edges"][0]["a"]}
        for edge in group["edges"]:
            assert edge["shared_m"] >= 20 and edge["a"] in reached and edge["b"] not in reached
            reached.add(edge["b"])
        assert reached == set(group["parcels"])
        if group["diagnostic"]:
            assert not any(a.ids(v)==tuple(group["parcels"]) for v in cards)
    for path in a.OUT.iterdir():
        assert not re.search("Website|SiteCity|SITE_|FullStreetAddress|Owner|Mail|Situs", path.read_text(), re.I)


def test_assembly_gate_replay():
    report = json.loads((a.OUT / "report.json").read_bytes())
    results = Counter()
    for item in report["assemblies"]:
        gates = item["gates"]
        fields = dict(vert_above_floor_m=gates["floor"]["value"], ski_ac_above_floor=gates["floor"]["ski_ac"],
                      road_m=gates["road"]["value"], steep_sustained=bool(gates["steep"]["value"]),
                      transport=bool(gates["transport"]["value"]), return_15_25_m=gates["intermediate"]["value"],
                      models=a.us.capacity(gates["floor"]["ski_ac"], gates["floor"]["value"]))
        if item["drop"] < a.us.CFG["minimum_vertical_m"]:
            fields["drop"] = item["drop"]
        decision = a.us.evaluate(fields)
        assert decision["gates"] == gates
        assert (decision["tier"],decision["binding_gate"]) == (item["tier"],item["binding_gate"])
        if not item["diagnostic"]:
            results[item["tier"]] += 1
        if item["tier"] in ("pass","discretion"):
            assert item["floor_m"] is not None and not item["diagnostic"]
    assert results == +Counter(report["tiers"])
