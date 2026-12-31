import gzip, hashlib, json, sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), "scripts"]
import snowrecon_search_gate2 as gate
from check_snowrecon_story import safe

D = Path(__file__).parent


def get(k):
    path = D / k
    return json.load(gzip.open(path) if k.endswith(".gz") else open(path))


r = get("report.json")
lots = get("lots.json.gz")["lots"]


def test_pin_privacy():
    for f in D.glob("*.json*"):
        a = get(f.name)
        assert a["pin"] == "0105f9648868dce15ed3caf315d675a05dd22e5d"
        assert (
            a["sha256"] == hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest()
        )
        assert a["discretion_with_steep_review"] is True
        safe(a)
    assert (
        r["meter"]["minimum_free_bytes"] >= 5 * 2**30
        and r["meter"]["acquired_bytes"] < 2**31
        and r["meter"]["checks"] > 0
    )

    def unique(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)

    assert json.load(
        open("data/snowrecon_us_lidar_claims.json"), object_pairs_hook=unique
    )
    assert not r["claims"] and not r["promotions"]


def test_leaders():
    nv = get("NV.json.gz")["leaders"]
    ut = get("UT.json.gz")["leaders"]
    assert len(nv) == 11774 and sum(v["off"] for v in nv.values()) == 572
    for v in nv.values():
        bottom, length = v.get("union", v["pad"])
        assert v["off"] == (bottom or length >= 0.5) == ("lots" in v)
    assert len(ut) == 40 and all(v["lots"] and not v["cited"] for v in ut.values())
    assert len(get("kenai.json.gz")["inventory"]) == 1281
    assert len(r["near"]) == 9 and all(
        gate.floor_status(v) == "floor_near_miss" for v in r["near"].values()
    )
    assert lots["NV|Elko|8090013"]["fit"]["status"] == "no_R0_floor"


def test_strict():
    from controls78 import strict

    assert (
        strict(99, 100, [0.5])
        and not strict(98, 100, [0])
        and not strict(100, 100, [0.5000001])
    )
    assert r["gap"]["missing"] == 113341 and len(r["gap"]["footprints"]) == 2
    assert all(
        a["covered"] < 0.99 * 113341 and a["outside_half"]
        for a in r["gap"]["checks"].values()
    )
    assert r["gap"]["result"] == "pending_lidar_final"


def test_footprints():
    assert len(r["cards"]) == 21
    for key, a in r["cards"].items():
        assert a["fit"] == gate.site_fit(
            gate.sh.Point(a["fit"]["lon"], a["fit"]["lat"])
        )
        b = a["lidar"]
        assert b["grid"]["missing"] == 0 and b["grid"]["required"] > 0
        assert all(w["identical"] and "/1m/" in w["url"] for w in b["grid"]["windows"])
        layers = []
        for k in a["parts"]:
            part = lots[k]
            assert part["boundary_ok"] and not part.get("neighbour_errors")
            layers.append(
                {
                    name: {m: v.get(m, 0) for m in ("width_m", "depth_m")}
                    for name, v in part["boundaries"].items()
                }
            )
            assert all(max(d.values()) <= 5 for d in layers[-1].values())
        assert (
            gate.decision(
                b["inputs"],
                a["fit"],
                native_verified=True,
                lots=layers,
                cat_clear=b["safe"]["cat"],
                descent_clear=b["safe"]["return"],
                land=a["land"],
            )
            == b["status"]
        )
        assert b["status"] in ("fail", "steep terrain review") and len(a["travel"]) == 7
        if len(a["parts"]) > 1:
            assert a["identity"] == "same_owner" and all(
                lots[k]["identity"] == "checked" for k in a["parts"]
            )
    assert (
        r["cards"]["UT|Cache|16-014-0002"]["lidar"]["status"] == "steep terrain review"
    )
    for a in lots.values():
        if a["identity"] == "ownership_unverified":
            assert all(e["comparison"] != "same_owner" for e in a["neighbours"])
        if a.get("ski_gap_m", 6) <= 5:
            assert a["land"] == "operating land review"
        assert a["land"] != "clear"


def test_cache_ring_and_rule10():
    ledger = get("lots.json.gz")
    checks = ledger["cache_checks"]
    groups = ledger["cache_extensions"]
    excluded = r["cache_review"]["excluded"]
    assert len(excluded) == 4 and list(checks)[-4:] == excluded
    assert all(
        checks[i]["entity_match"] and checks[i]["land"] == gate.EXCLUDED
        for i in excluded
    )
    assert not set(excluded).intersection(i for k in groups for i in k.split("+"))
    assert len(groups) == 30 and list(groups) == r["cache_review"]["groups"]
    assert len(checks) == 19 and all(a["comparable"] for a in checks.values())
    assert r["cache_review"]["controls"] >= 77
    for key, row in lots.items():
        if not key.startswith("UT|Cache|"):
            continue
        i = key.split("|")[-1]
        assert not checks[i]["entity_match"] and not checks[i]["mailing_match"]
        assert row["land"] == "unresolved"
        for edge in row["neighbours"]:
            if edge["connected"] and edge["comparison"] == "same_owner":
                assert "+".join(sorted([i, edge["parcel"]])) in groups
    for i in ["16-014-0001", "16-011-0005"]:
        assert groups[i + "+16-014-0002"]["ring_only"] == [i]
    assert "16-011-0005+16-014-0001+16-014-0002" in groups
    assert all(
        a["result"].startswith("pending") and a["land"] == "unresolved"
        for a in groups.values()
    )
