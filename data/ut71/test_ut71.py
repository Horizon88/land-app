import sys, re
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).parent),
    "scripts",
    "data/snowrecon_us_ak64",
    "data/snowrecon_us_mask70",
]
from report import (
    D,
    load,
    read,
    qualifies,
    local,
    sh,
    inv,
    check10,
    state_gate,
    basis,
    Counter,
)
from proxy import descent, np
from snowrecon_owner_blocks import groups


def test_offline_grid():
    grid = load(D / "nodes.json.gz")
    assert grid["step_m"] == 2000 and grid["epsg"] == 32612
    nodes = grid["nodes"]
    assert len(nodes) == 54989 and sum(map(qualifies, nodes)) == 13918
    assert all(v.startswith("USS") for v in grid["stations"].values())
    for n in nodes:
        assert not (n["x"] % 2000 or n["y"] % 2000)
        assert (
            len(n["stations"]) == n["n"]
            and set(n["stations"]) <= grid["stations"].keys()
        )
    for n in nodes[::311]:
        assert all(n[k] == v for k, v in local(*inv(n["x"], n["y"])).items())
    assert not qualifies(dict(n=5, r2=1, floor_m=2))
    assert not qualifies(dict(n=6, r2=0.39999, floor_m=2))


def test_edges_and_dedupe():
    mask = sh.geometry.shape(read(D / "mask.geojson")["geometry"])
    sh.prepare(mask)
    prior = load(D / "prior.json.gz")
    assert (
        len({c for cites in prior.values() for c in cites if c.startswith("#551/")})
        == 25
    )
    assert {
        "230120211",
        "231280034",
        "230440009",
        "230440010",
        "230440012",
        "230130001",
    } <= prior.keys()
    ledger = load(D / "ledger.json.gz")
    assert sum(v["parts"] for v in ledger) == sum(
        read(D / "run.json")["records"].values()
    )
    t = load(D / "triage.json.gz")
    assert len(t) == 436
    for row in ledger:
        if row.get("parcel") in prior:
            assert row["reason"] == "prior" and row["cite"]
        if row["reason"] != "candidate":
            continue
        k = row["county"] + "|" + row["parcel"]
        assert k in t
        for source in ["pad", "sma", "state"]:
            b = row[source]
            assert (
                b["ok"]
                and b["gap_m"] <= 5
                and b.get("depth_m", 0) <= 5
                and b.get("width_m", 0) <= 5
            )
    claims = read("data/snowrecon_us_lidar_claims.json")
    for k, v in {**t, **load(D / "extensions.json.gz")}.items():
        assert not set(k.split("|")[1].split("+")) & prior.keys()
        assert k.split("|")[1] not in claims
        assert mask.covers(sh.Point(*v["origin"]))
        assert v["fit"] == local(*v["origin"])
        assert v["reason"] in ("triage only", "no pixel center")
        assert "assessment" not in v and len(v["getting_there_km"]) == 7
    assert sum(v["rule10"].startswith("not a lead") for v in t.values()) == 38
    assert all(v["rule10"].startswith("not a lead") for v in list(t.values())[-38:])


def test_descent_and_rule10():
    z = np.zeros((3, 6))
    z[1, 1:5] = [100, 97, 98, 95]
    active = z > 0
    assert descent(z, active, 10, 10) == (3, 3)
    active[1, 2] = False
    active[1, 4] = False
    assert descent(z, active, 10, 10) == (0, 0)
    assert check10(False, {}) == "unresolved"
    assert check10(True, {}).startswith("not a lead")
    assert check10(False, {"control": {"unit_match": True}}).startswith("not a lead")
    assert basis(["a", "b"], dict(a=dict(block=1), b=dict(block=2))) == "multiple"
    assert (
        basis(["a", "b"], dict(a=dict(block=None), b=dict(block=None)))
        == "ownership_unverified"
    )
    assert not state_gate(dict(TILE_INDEX="50cm", PATH="femahq-2020/QL2/DEMs/"))
    a, b, c = "40111705101010000", "40111707101010000", "40111708101010000"
    assert (a, b, c) in set(groups({a: {c}, b: {c}, c: {a, b}}, {c}))


def test_native_evidence():
    cards = read(D / "cards.json")
    assert sum("+" not in k for k in cards) == 15
    assert sum(v["status"] == "measured" for v in cards.values()) == 8
    assert cards["Cache|16-021-0001+16-021-0002"]["basis"] == "same_owner"
    assert cards["Davis|040580022"]["terrain"]["assessment"] == "fail"
    pair = cards["Davis|040570001+040580022"]
    assert pair["basis"] == "ownership_unverified"
    assert (
        pair["terrain"]["assessment"] == "discretion"
        and pair["terrain"]["margin_m"] == -1.780029296875
    )
    for k, v in cards.items():
        assert v["rule10"] == "unresolved"
        if v["status"] == "pending_lidar":
            assert v["grid"]["missing"] > 0 and "terrain" not in v
            continue
        assert v["grid"]["missing"] == 0 and v["terrain"]["fit"] == v["fit"]
        assert all(
            w["identical"] and "_1M_12_" in w["url"] for w in v["grid"]["windows"]
        )
        assert v["terrain"]["assessment"] in ("fail", "discretion")
        assert "avalanche_exposure" in v["terrain"]["exposure"]


def test_meter_and_scoped_privacy():
    meta = read(D / "run.json")
    assert min(meta["free_before_requests_KiB"] + [meta["after_KiB"]]) >= 5 * 2**20
    assert 0 < meta["acquired_bytes"] < meta["limit"] == 2**31
    flags = read(D / "flags.json")
    assert flags["reference"] == 77
    for c in flags["counties"].values():
        for row in c["lots"].values():
            assert set(row) <= {
                "block",
                "kind",
                "irs",
                "control",
                "built",
                "has_plat",
                "plat_match",
                "high_assessed",
                "zone_records",
                "tuple_available",
            }
            assert row["kind"] in (
                "unverified",
                "family_trust_or_estate",
                "company_or_llc",
                "unknown",
            )
            assert row["block"] is None or type(row["block"]) == int
    import gzip

    for p in [*D.glob("*.gz"), *D.glob("*.json"), *D.glob("*.geojson")]:
        raw = (
            gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
        ).decode()
        assert not re.search(
            r'(?i)"(?:name|owner|mailing|holder|grantee|address|street|owner_name|phone|subdiv_name|name_one)"\s*:|@|\bP\.?O\.? Box\b',
            raw,
        )
