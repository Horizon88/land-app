"""Verification from tracked ledgers. Do not reacquire parcels or terrain."""

import sys, gzip, json, subprocess
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, "scripts")
import snowrecon_private90 as lane
from snowrecon_private90 import OUT, DOC, read, sp, gate, prev
from check_snowrecon_story import safe

summary = read(DOC / "summary.json")


def test_pins_and_benchmarks():
    for module in [sp, gate]:
        f = Path(module.__file__)
        assert f.read_bytes() == subprocess.check_output(
            ["git", "show", lane.PIN + ":scripts/" + f.name]
        )
    assert gate.decision.__kwdefaults__["discretion_with_steep_review"]
    d = read(Path("data/s2p90/control.json"))
    assert d["modes"]["S2"] == d["modes"]["S2-P"]
    c = read(prev.OUT / "controls.json")
    assert c["floor"] == 2236.420707153126
    assert (
        c["inputs"]["return_15_25_m"] == 482.558837890625
        and c["inputs"]["vert_above_floor_m"] == 804.4054647218741
    )
    assert (
        c["ranking"][0]["result"] == "steep terrain review" and c["ranking"][1]["land"] == gate.EXCLUDED
    )


def test_order_and_bounds():
    counts = Counter()
    top = Counter()
    for st in ["WY", "EOR"]:
        windows = read(OUT / (st + "-windows.json"))
        c = summary["coverage"][st]
        assert len(windows) == c["total"]
        assert sum("pending" in r for r in windows.values()) == c["pending"]
        for r in windows.values():
            if "bounds" in r:
                assert r["bounds"][2] == r["terminals"] == 0
            if "pending" not in r:
                assert r["cells"] == 1440000
        rows = list(map(json.loads, gzip.open(OUT / (st + "-paths.jsonl.gz"))))
        assert len(rows) == sum(x.get("terminals", 0) for x in windows.values()) == c["verified"]
        previous = defaultdict(lambda: float("inf"))
        seen = defaultdict(set)
        for r in rows:
            safe(r)
            region = r["region"]
            k, origin, sink = r["id"].split(".")
            assert len(windows[k]["patches"][0]["sha256"]) == 64
            assert int(origin) == r["line"][0] and int(sink) == r["line"][-1]
            assert r["rank_m"] <= previous[region]
            previous[region] = r["rank_m"]
            assert gate.shortlist(r["drop_m"], lane.cal)["keep"]
            assert r["high_m"] >= r["node"][2] + 150 and r["upper_m"] >= 50
            point = tuple(r["terminal"])
            if point in seen[region]:
                assert r["reason"].startswith("same terminal as ")
                continue
            seen[region].add(point)
            counts[region] += 1
            assert r["order"] == counts[region]
            if r["reason"] == "parcel check":
                top[region] += 1
    assert len(summary["ranges"]) == 9
    for region, x in summary["ranges"].items():
        assert x["private"] == counts[region]
        assert top[region] == x["selected"] == min(40, counts[region])


def test_prior_lots_and_exclusions():
    refs, native = lane.archived()
    assert {595, 603, 615} <= refs["19820210000500"]
    assert summary["carbon"]["manual"] == "recorded instrument"
    prior = read(prev.DOC / "five.json")
    assert len(prior) == 16 and all(
        r["status"] == "floor_near_miss" and not r["candidate"] for r in prior
    )
    excluded = {r["id"] for r in summary["excluded"]}
    assert {"41163530000200", "41163530000300", "41063-204905-6400"} <= excluded
    checked = set()
    for st in ("WY", "OR"):
        p = OUT / (st + "-terrain.json")
        if not p.exists():
            continue
        for k, r in read(p).items():
            if "measurement" not in r:
                continue
            assert not set(r["lots"]) & native
            assert k not in excluded and r["rule10"] != gate.EXCLUDED
            assert 1 <= len(r["lots"]) <= 5 and len(r["getting_there_km"]) == 7
            assert r["fit"]["status"] == "qualified"
            assert all(
                max(x["depth_m"], x["width_m"]) <= 5 for layers in r["layers"] for x in layers.values()
            )
            assert all(t["native"] == t["verified"] for t in r["tiles"])
            checked.add(k)
    assert len(checked) <= 15
    assert set(r["id"] for r in summary["results"] if r["source"] == "new") == checked
    for r in summary["results"]:
        if r["source"] == "#623":
            old = read(
                prev.OUT
                / (
                    "OR-terrain.json"
                    if r["id"].startswith("41") and "-" in r["id"]
                    else "WY-terrain.json"
                )
            )[r["id"]]
            assert old["measurement"]["return_m"] == r["metrics"]["return_m"]


def test_disk_and_privacy():
    for r in read(OUT / "disk.json").values():
        assert r["bytes"] <= 2**31 and r["minimum_before"] >= 6 * 2**30
    for p in [*OUT.glob("*.json"), *DOC.glob("*.json")]:
        safe(read(p))


def test_complete_and_covered():
    assert not any(x["pending"] for x in summary["coverage"].values())
    assert sum(x["private"] for x in summary["ranges"].values()) == 597
    assert sum(x["selected"] for x in summary["ranges"].values()) == 240
    seen = set()
    for st, file in [("WY", "wy-land"), ("EOR", "or-contacts")]:
        rows = list(map(json.loads, gzip.open(OUT / (st + "-paths.jsonl.gz"))))
        ids = {x["id"] for x in rows if x["reason"] == "parcel check"}
        seen.update(ids)
        contacts = read(OUT / (file + ".json"))
        if st == "WY":
            contacts = contacts["contacts"]
        assert set(contacts) == ids
        if all(
            (lane.union.W / (k + ".union")).exists()
            for k in read(lane.union.DOC / "coverage.json")["counties"]
        ):
            assert lane.verify(st) == len(rows)
    assert set(read(OUT / "previous.json")) == seen


def test_owner_proof_and_caps():
    for d in read(OUT / "or-land.json")["groups"].values():
        for k in d["layouts"]:
            if "+" not in k:
                continue
            blocks = {d["lots"][i]["block"] for i in k.split("+")}
            assert len(blocks) == 1 and None not in blocks
    for root, d in read(OUT / "wy-land.json")["rings"].items():
        for group in d["layouts"]:
            lots = set(group.split("+"))
            connected = {root}
            for _ in range(4):
                connected |= {
                    r["lot"]
                    for lot in connected
                    for r in d["adjoining"].get(lot, [])
                    if r["lot"] in lots and r["same"] and r["edge_m"] > 0
                }
            assert root in lots and connected == lots and len(lots) <= 5


def test_near_and_alternatives():
    near = {r["id"] for r in summary["near"]}
    assert len(near) == 22
    assert all(not r["candidate"] and r["n"] == len(r["stations"]) == 5 for r in summary["near"])
    native = {r["id"] for r in summary["results"]}
    assert not near & native
    assert {"36192530013500", "36192530013500+36192530023100"} <= native
    assert sum(r["source"] == "#623" for r in summary["results"]) == 3
    assert sum(r["source"] == "new" for r in summary["results"]) == 6
