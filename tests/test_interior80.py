import gzip, hashlib, json, re, sys
from collections import Counter

sys.path.insert(0, "scripts")
from check_snowrecon_story import safe
from snowrecon_interior80 import read, OUT, DOC, OLD, PIN, ROOT, gate, reg

data = read(DOC / "cards.json")


def test_controls():
    d = read(OUT / "controls.json")
    assert (
        d["module"] == PIN
        and hashlib.sha256((ROOT / "scripts/snowrecon_search_gate2.py").read_bytes()).hexdigest()
        == d["sha256"]
    )
    assert gate.decision.__kwdefaults__["discretion_with_steep_review"]
    assert d["ranking"][0]["lots"] == ["40111705101010000", "40111707101010000", "40111708101010000"]
    assert d["ranking"][0]["result"] == "steep terrain review"
    assert (d["floor"], d["inputs"]["return_15_25_m"], d["inputs"]["vert_above_floor_m"]) == (
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    )
    assert d["ranking"][-1]["land"] == gate.EXCLUDED
    assert d["ranking"][-1]["lots"] == ["25033610101010000", "25033611101010000", "25033614101010000"]
    assert len(data["blocked"]) == 4 and all(x["within_5m"] for x in data["blocked"].values())
    assert gate.same_owner({"a": {"b"}, "b": {"a"}}, {"a": 1, "b": 2}, ["a"]) == [("a",)]


def test_seams():
    old = read(OLD / "seams.json")
    rows = data["seams"]
    assert len(rows) == 38 and set(rows) == {k for k, x in old.items() if x["missing"]}
    assert all(
        x["status"] == "partial" and x["reason"] and x["missing"] == old[k]["missing"] and not x["new"]
        for k, x in rows.items()
    )
    assert sum(x["missing"] for x in rows.values()) == 25472135
    assert sum(x["terminals"] for x in rows.values()) == 3541
    h = read(OLD / "harney.json")["layouts"]
    assert len(h) == 294 and all(x["n"] == 2 and x["status"] == "no_R0_floor" for x in h.values())


def test_ranking_and_coverage():
    jobs = read(OUT / "schedule.json")["jobs"]
    cores = read(OUT / "coverage.json")
    assert (
        len(cores) == 493 and set(jobs) == set(cores) and all(not x["missing"] for x in cores.values())
    )
    previous = {}
    ids = set()
    under = 0
    outside = 0
    counts = Counter()
    anchors = set()
    with gzip.open(OUT / "paths.jsonl.gz") as f:
        for line in f:
            r = json.loads(line)
            safe(r)
            group = r["region"]
            counts[group] += 1
            assert r["land"] and r["keep"] and r["triage_only"] and r["upper_m"] >= 50
            assert (
                r["rank_m"]
                == gate.shortlist(r["drop_m"], reg.CAL["corridor"]["calibration"])["rank_m"]
                <= previous.get(group, float("inf"))
            )
            previous[group] = r["rank_m"]
            under += r["bottom_m"] < r["floor_m"]
            outside += not jobs[r["id"].split(".")[0]]["hint"]
            ids.add(r["id"])
            anchors.update(r.get("anchors", []))
    assert (
        len(ids) == sum(x["terminals"] for x in cores.values()) == 30155
        and under == 4013
        and outside > 0
    )
    assert counts == {k: v["kept"] for k, v in data["stats"].items()}
    assert anchors == set(data["lots"]) and len(anchors) == 69


def test_sites():
    d = read(OUT / "land.json")
    assert len(d["rings"]) == 48
    assert all(k in r["adjoining"] for k, r in d["rings"].items())
    assert Counter(x["status"] for x in d["layouts"].values()) == {
        "review": 2,
        "fail": 8,
        "floor_near_miss": 5,
        "boundary review": 12,
    }
    for name, x in d["layouts"].items():
        members = set(name.split("+"))
        assert 1 <= len(members) <= 5
        assert any(members <= set(r["additional"]) | {k} for k, r in d["rings"].items() if k in members)
        if "fit" in x:
            assert len(x["getting_there_km"]) == 7
        if x["status"] == "floor_near_miss":
            assert (x["fit"]["n"], x["fit"]["r2"]) == (5, 0.7969245888625947) and "lidar" not in x
    assert read(DOC.parent / "ranges79/cards.json")["near"].items() <= data["near"].items()
    assert all(gate.floor_status(r["fit"]) == "floor_near_miss" for r in data["near"].values())
    assert not read(OUT / "summary.json")["candidates"]
    native = read(OUT / "native.json")
    assert len(native) == 10
    for k, v in native.items():
        m = v["measurement"]
        r = d["layouts"][k]
        assert all(p["native"] == p["verified"] for p in v["tiles"])
        assert m["required"] > 0 and not m["missing"] and m["fit"]["floor_m"] == r["fit"]["floor_m"]
        assert v["decision"] == r["status"] != "pass"
        assert gate.floor_status(r["fit"]) == "qualified"
        if r["status"] == "review":
            assert r["rule10"] == "unresolved" and m["return_m"] == 172.336669921875
            assert all(x["clear"] for x in m["routes"].values())
            route = r["public_checks"]["route_easement_m"]["return"]
            assert route["pad"] == route["nced"] == route["total"] > 0
            assert r["hold"] and r["winter_access"] == r["sale"] == "unknown"


def test_privacy_and_budget():
    for d in [OUT, DOC]:
        for p in d.glob("*.json"):
            safe(read(p))
            assert not re.search(
                rb'"(?:ownername\d*|mail\w*|accountno|legal|locationad|grantee|EIN|applicant|address|holder|lessee|claimant|parent_name)"\s*:',
                p.read_bytes(),
                re.I,
            )
    log = read(OUT / "meter.json")
    for r in log["runs"].values():
        assert r["bytes"] == sum(x["bytes"] for x in r["requests"]) <= 2**31
        assert r["minimum"] >= 5 * 2**30
    assert all(min(x) >= 5 * 2**30 for x in log["disk"].values())
