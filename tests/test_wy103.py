"""Offline replay of batch, eligibility, privacy and evidence checks."""

import sys
from collections import Counter

sys.path.insert(0, "scripts")
from snowrecon_wy103 import OUT, DOC, read, gate, wy, batches, stop, normalize, sh
from check_snowrecon_story import safe


def test_stop_and_layouts():
    assert stop([1, 0, 0]) and not stop([0]) and not stop([0, 1])
    report = read(OUT / "stop.json")
    assert report["reason"] and not report["native"]
    order = batches()
    for i, r in enumerate(report["batches"], 1):
        d = read(OUT / f"batch{i}.json")
        assert [a["root"] for a in d["blocks"]] == [a["root"] for a in next(order)]
        assert len(d["blocks"]) == r["blocks"] == 16
        assert len(d["layouts"]) == r["layouts"] == 21 + i
        assert r["clears"] == d["clears"] == 0
        assert r["best_m"] == max(x["coarse"]["drop_m"] or 0 for x in d["layouts"].values())
        for x in d["layouts"].values():
            assert x["coarse"]["triage_only"] and not x["coarse"]["upper_keep"]
            assert x["status"] in ["return test", "no connected 15–25° descent"]
            assert (x["coarse"]["drop_m"] is None) == x["status"].startswith("no connected")
            lots = set(x["lots"])
            assert 1 <= len(lots) <= 5 and all(not wy.large(d["layers"][k]["layers"]) for k in lots)
            connected = {x["root"]}
            for _ in lots:
                connected.update({j for k in connected for j in d["graph"][k] if j in lots})
            assert connected == lots
    assert stop([x["clears"] for x in report["batches"]])
    retry = read(OUT / "retry.json")
    assert len(retry) == 3 and all(x["status"] == "unresolved" for x in retry.values())


def test_nevada():
    coverage = read(OUT / "coverage.json")
    assert len(coverage["regions"]) == 9 and not coverage["errors"]
    residuals = list(coverage["residuals657"].values())
    assert len(residuals) == 114 and sum(x >= 100 for x in residuals) == 60
    refs = read(OUT / "citations.json")
    assert "nv91/steep terrain review" in refs["6510019"]
    assert "R2-NV-8090013" in refs["8090013"]
    cited = {normalize(a) for a in refs}
    strip = read(OUT / "strip.json")
    assert len(strip) == 5286
    for k, x in strip.items():
        assert x["gap_m"] <= 1000 and len(x["sha256"]) == 64 and x["reason"]
        assert (normalize(k.split("|")[-1]) in cited) == (x["reason"] == "prior ledger")
        if x["reason"] == "prior ledger":
            assert "peak" not in x
    corners = read(OUT / "corners.json")
    assert set(corners) == {k for k, x in strip.items() if x["reason"] == "floor_triage"}
    blocks = read(OUT / "blocks.json")
    assert not blocks["verified"] and not blocks["native"]
    assert len(blocks["held"]) == 58
    for k, x in corners.items():
        assert x["ownership"] == "ownership_unverified" and not x["candidate"]
        assert x["retain"] == (x["floor_triage"]["n"] >= 5) == (k in blocks["held"])
        if x["retain"]:
            assert "|Elko|" in k and "neighbors" in x
        assert strip[k]["peak"]["nf_m"] <= 5
        f = x["fit"]
        assert gate.floor_status(f) == f["status"]
        assert f["n"] == len(f["stations"]) and all(a["ghcn"].startswith("USS") for a in f["stations"])
    changed = corners["East Humboldt|ndwr|Elko|7520902"]
    assert changed["floor_triage"]["n"] == 5
    f = changed["fit"]
    assert f["n"] == 6 and f["floor_m"] == 2442.5921944246443
    assert gate.site_fit(sh.Point(f["lon"], f["lat"])) == f


def test_publication():
    data = read(DOC / "summary.json")
    assert list(data)[-1] == "excluded" and data["excluded"] == read(wy.DOC / "summary.json")["excluded"]
    assert all(x["status"] == gate.EXCLUDED for x in data["excluded"])
    assert len(data["cards"]) == 103 and all(len(x["getting_there_km"]) == 7 for x in data["cards"])
    assert read(OUT / "control.json")["40111707101010000"] == 0.9009776540697114
    for f in [*OUT.glob("*.json"), DOC / "summary.json"]:
        safe(read(f))
        assert all(
            k not in f.read_text().lower()
            for k in ["ownername", "mailaddres", "mailcity", "grantee", "@", "wkb_hex", '"geometry"']
        )
    log = read(OUT / "disk.json")
    assert all(x["bytes"] <= 2**30 and x["minimum_before"] >= 6 * 2**30 for x in log["runs"].values())
    assert log["cleanup"] and all(x["deleted"] for x in log["cleanup"].values())
