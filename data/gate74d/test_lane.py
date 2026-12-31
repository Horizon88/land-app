import sys, json, gzip
from pathlib import Path

sys.path.insert(0, "scripts")
import snowrecon_search_gate2 as gate
from check_snowrecon_story import safe

D = Path(__file__).parent


def read(name):
    p = D / name
    return json.loads(
        gzip.decompress(p.read_bytes()) if name.endswith(".gz") else p.read_bytes()
    )


def test_controls():
    v = read("calibration.json")
    assert set(v["ranking"][0]["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert v["ranking"][-1]["land"] == gate.EXCLUDED
    c = v["corridor"]
    assert c["keep"] and c["bottom_m"] < c["fit"]["floor_m"]
    assert len(c["ratios"]) >= 8
    assert v["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert v["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741


def test_paths():
    cal = read("calibration.json")["corridor"]["calibration"]
    for s, r in read("summary.json")["regions"].items():
        w = read(s + "-windows.json.gz")
        assert (
            len(w)
            == r["scheduled"]
            == r["screened"] + r["pending_budget"] + r.get("pending_retry", 0)
        )
        assert sum(v.get("kept", 0) for v in w.values()) == r["kept"]
        seen = set()
        last = float("inf")
        with gzip.open(D / (s + "-paths.jsonl.gz")) as f:
            for raw in f:
                p = json.loads(raw)
                safe(p)
                assert p["triage_only"] and p["drop_m"] * cal["p90"] >= 150
                assert last >= p["rank_m"] == p["drop_m"] * cal["median"]
                last = p["rank_m"]
                assert p["upper_m"] >= 50 and p["high_m"] - p["floor_m"] >= 150
                assert w[p["tile"]]["status"] == "screened"
                seen.add((p["tile"], p["cells"][-1]))
        assert (
            len(seen)
            == r["terminals"]
            == sum(v.get("terminals", 0) for v in w.values())
        )


def test_sites():
    r = read("reported.json")["rows"]
    assert len(r) == 14 and sum("inputs" in v for v in r.values()) == 11
    assert sum(v.get("discretion_review", False) for v in r.values()) == 2
    for k, v in r.items():
        assert v["result"] in ("fail", "pending_lidar")
        if v.get("discretion_review"):
            assert v["safe"]["cat"] and v["safe"]["return"] and v["steep_review"]
            assert 150 - v["inputs"]["return_15_25_m"] == 1.780029296875
        if k.startswith("Cache"):
            assert (
                v["basis"] == "same_owner"
                and 150 - v["inputs"]["return_15_25_m"] == 5.7373046875
            )
    a = read("citations.json")
    exclude = (
        set(a["cache669"])
        | set(read("../ut71/prior.json.gz"))
        | {
            x
            for k in a["additional"] + a["reported"]
            for x in k.split("|")[1].split("+")
        }
    )
    lots = read("lots.json")
    assert len(lots) == 42 and sum("lidar" in v for v in lots.values()) == 4
    for k, v in lots.items():
        if k.startswith("UT"):
            assert k.split("|")[2] not in exclude
        assert len(v["travel"]) == 7 and not v.get("neighbour_errors")
        assert v["land"] != "clear" and v["result"] != "pass"
        if "lidar" in v:
            assert (
                v["boundary_ok"]
                and v["fit"]["status"] == "qualified"
                and not v["lidar"]["grid"]["missing"]
            )
            assert all(
                max(b.get("width_m", 0), b.get("depth_m", 0)) <= 5
                for b in v["boundaries"].values()
            )
    for v in read("nevada.json").values():
        assert (
            v["result"] in ("fail", "pending_lidar")
            and v["basis"] == "ownership_unverified"
        )
        if "lidar" in v:
            assert v["grid"]["epsg"] == 32611 and not v["grid"]["missing"]


def test_floors():
    ranks = read("ranks.json")
    assert {252, 253, 279, 524, 591} <= {v.get("rank") for v in ranks.values()}
    for k, v in ranks.items():
        f = v["fit"]
        assert len(f["stations"]) == f["n"]
        assert (
            f["status"]
            == gate.floor_status(f)
            == ("floor_near_miss" if k.startswith("UT") else "no_R0_floor")
        )
    rows = read("AK-blocks.json.gz")
    assert len(rows) == 1281
    for v in rows.values():
        assert v["status"] == "AK-0 unverified" and v["result"] == "no_R0_floor"
        assert v["fit"]["n"] == 0 and v["ghcn_only"]["n"] == len(
            v["ghcn_only"]["stations"]
        )


def test_privacy_and_budget():
    for p in [*D.glob("*.json"), *D.glob("*.json.gz")]:
        safe(read(p.name))
    s = read("summary.json")
    assert not s["claims"] and not s["promotions"]
    assert (
        s["acquired_bytes"] <= 2**31
        and min(s["minimum_free_bytes"], s["after_bytes"]) >= 5 * 2**30
    )
