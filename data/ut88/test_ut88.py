import gzip, hashlib, json, sys, re
from pathlib import Path
from collections import Counter

sys.path[:0] = ["scripts"]
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate

D = Path(__file__).parent
r = json.loads((D / "review.json").read_text())
base = json.loads(Path("data/ut85/review.json").read_text())


def test_comparison():
    assert r["compare_only"] and not r["candidates"] and not r["claims"]
    assert r["attention"].keys() == base["attention"].keys()
    assert sum(map(len, r["contacts"].values())) == 20
    for key, v in r["attention"].items():
        assert all(v[k] == a for k, a in base["attention"][key].items())
        assert v["historical"]["n"] == len(v["historical"]["stations"]) == 25
        assert v["fit"]["n"] == len(v["fit"]["stations"]) == 23
        assert v["shortfall_m"] == 8.24549801861895 and v["return_m"] == 196.0751953125
        assert v["recovery"] == "ownership_unverified" and "403" in v["reason"]
    h = r["higher"]
    assert (
        h["recovery"] == "ownership_unverified"
        and h["own"]["vertical_m"] == 307.9347663248086
    )
    assert h["return_m"] == 196.0751953125
    for row in [h, *r["attention"].values(), *r["options"].values()]:
        if "fit" in row:
            f = row["fit"]
            assert f == gate.site_fit(gate.sh.Point(f["lon"], f["lat"]))
    assert set(r["manual"].values()) == {"ownership_unverified"}
    assert {"UT|Grand|04-0025-0079", "UT|Summit|CD-759", "UT|Summit|CD-762"} <= set(
        r["manual"]
    )
    assert not set(r["manual"]).intersection(r["selected"])
    assert all(
        not v["same"]
        for v in r["flags"]["checks"].values()
        if v["identity"] == "ownership_unverified"
    )


def test_coverage():
    assert len(r["traces"]) == 175 and not r["traces"].keys() & base["traces"].keys()
    assert len(r["groups"]) == 4 and sum(v["prior"] for v in r["groups"].values()) == 15
    for name, v in r["groups"].items():
        group = [
            a for a in r["traces"].values() if a["group"] == name and not a["prior"]
        ]
        assert len(group) == v["corridors"] == 40 and not any(a["cited"] for a in group)
        assert sum(a["off"] for a in group) == v["off_public"]
    assert len(r["options"]) == 70 and len(r["new"]) == 15
    assert not any(v.get("neighbour_errors") for v in r["lots"].values())
    assert len(r["near"]) == 2


def test_lidar():
    prior = {k for k, v in base["options"].items() if "cap" in v["status"]}
    assert len(prior) == 27 and all(r["options"][k]["status"] == "fail" for k in prior)
    assert set(r["selected"]) == prior | set(base["backup"]) | set(r["new"])
    for key, missing, ret in zip(
        base["backup"], [148935, 192778], [34.345947265625, 79.3035888671875]
    ):
        a = r["options"][key]
        assert (
            a["initial"]["grid"]["missing"] == a["lidar"]["grid"]["required"] == missing
        )
        assert a["lidar"]["inputs"]["return_15_25_m"] == ret and a["status"] == "fail"
        assert "2013" in a["lidar"]["grid"]["windows"][0]["url"]
    for k, v in r["options"].items():
        if len(v["parts"]) > 1:
            assert v["basis"] == "same_owner"
            for j in v["parts"]:
                flag = r["flags"]["checks"][j]
                assert flag["identity"] == "checked" and set(
                    k.split("|")[-1].split("+")
                ) <= set(flag["same"])
        if k not in r["selected"]:
            continue
        f = v["fit"]
        assert (
            f == gate.site_fit(gate.sh.Point(f["lon"], f["lat"]))
            and f["status"] == "qualified"
        )
        assert len(v["travel"]) == 7
        a = v["lidar"]
        grid = a["grid"]
        assert all(w["identical"] and "/1m/" in w["url"] for w in grid["windows"])
        assert not grid["missing"]
        layers = []
        for key in v["parts"]:
            lot = r["lots"][key]
            assert lot["boundary_ok"] and set(lot["boundaries"]) == {
                "pad",
                "sma",
                "state",
            }
            layers.append(
                {
                    j: {i: b.get(i, 0) for i in ("width_m", "depth_m")}
                    for j, b in lot["boundaries"].items()
                }
            )
            assert all(max(b.values()) <= 5 for b in layers[-1].values())
        assert (
            gate.decision(
                a["inputs"],
                f,
                native_verified=True,
                lots=layers,
                cat_clear=a["safe"]["cat"],
                descent_clear=a["safe"]["return"],
                land=v["land"],
            )
            == a["status"]
        )


def test_exclusions_and_privacy():
    assert len(r["excluded"]["extensions"]) == 30
    assert "230440010" in r["excluded"]["Weber #481/#496"]
    assert "16-014-0002" in r["excluded"]["Cache"]
    for table in [r["traces"], r["flags"]["checks"]]:
        excluded = [a["land"] == gate.EXCLUDED for a in table.values()]
        assert any(excluded) and excluded == sorted(excluded)
    assert all(r["flags"]["checks"]["UT|Weber|220060005"]["confirmed"].values())
    assert r["module"] == "0105f9648868dce15ed3caf315d675a05dd22e5d"
    assert (
        r["sha256"]
        == hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest()
        == "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"
    )
    assert (
        r["meter"]["minimum_free_bytes"] >= 6 * 2**30
        and 0 < r["meter"]["acquired_bytes"] < 2**31
    )
    for v in [r]:
        safe(v)
        assert not re.search(
            r"owner_name|owner_address|owner_city|registry_number|mailing_address|agent_name|\bP\.?O\.? Box\b|@",
            json.dumps(v),
            re.I,
        )


def test_exclusion_propagates():
    assert r["meter"]["checks"] == r["meter"]["preflight"]
    assert r["meter"]["preflight_min_bytes"] >= 6 * 2**30
    for rows in (
        r["options"].values(),
        r["lots"].values(),
        [r["options"][k] for k in r["selected"]],
    ):
        order = [a["land"] == gate.EXCLUDED for a in rows]
        assert any(order) and order == sorted(order)
    assert r["cross"]["UT|Cache|16-007-0002"] == ["UT|Cache|16-007-0001"]
    for v in r["options"].values():
        if any(r["lots"][i]["land"] == gate.EXCLUDED for i in v["parts"]):
            assert v["reason"] and v["status"] == v["land"] == gate.EXCLUDED
        assert v["status"] != "pass"


def test_disk_and_review():
    log = json.loads((D / "disk.json").read_text())
    assert len(log["before"]) == len(log["outer_preflight"]) == r["meter"]["checks"]
    assert min(log["before"]) * 1024 == r["meter"]["preflight_min_bytes"]
    assert Counter(r["options"][k]["status"] for k in r["new"]) == {
        "fail": 7,
        "steep terrain review": 3,
        gate.EXCLUDED: 5,
    }
    for k in r["selected"][:3]:
        a = r["options"][k]
        assert a["status"] == "steep terrain review" and a["land"] == "unresolved"
        assert a["lidar"]["safe"]["cat"] and a["lidar"]["safe"]["return"]
        assert a["lidar"]["inputs"]["return_15_25_m"] == 180.55712890625
