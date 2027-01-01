import os
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_retry90 as r
    import snowrecon_union90_idwa as u
    from check_snowrecon_story import safe


def data(name):
    return r.read(r.D / (name + ".json"))


def test_rank_and_retries():
    sites = data("sites")
    assert list(sites) == list(r.selected())
    assert Counter((v["batch"], v["status"]) for v in sites.values()) == {
        ("retry", "adjacency_pending"): 16,
        ("deferred", "county geometry"): 37,
        ("deferred", "adjacency_pending"): 23,
    }
    assert list(data("deferred")) == list(r.read(r.OLD / "pending.json"))[60:]
    assert len(data("deferred")) == 353
    for key, v in sites.items():
        roots = set(key.split("+"))
        assert roots <= v["screen"].keys()
        if v["status"] == "adjacency_pending":
            assert v["reason"] and set(v["state_only"]) == roots
        else:
            assert set(v["contacts"]) == roots
        if v["county"] in ["King", "Yakima", "Pierce"]:
            assert v["ownership"] == "unverified" and not any(
                v.get("groups", {}).values()
            )
        assert len(v["travel"]) == 7


def test_tnm_keeps_exact_cells():
    old = r.read(r.OLD / "layouts.json")
    missing = {k: x for v in data("tnm").values() for k, x in v["missing"].items()}
    assert len(missing) == 16
    assert missing == {
        k: v["terrain"]["missing"]
        for k, v in old.items()
        if v["status"] == "pending_lidar"
    }
    assert all(
        v["checked"] and v["urls"] and not v["new"] for v in data("tnm").values()
    )


def test_new_layouts():
    sites = data("sites")
    layers = data("layers")
    layouts = data("layouts")
    for key, x in layouts.items():
        ids = key.split("+")
        assert len(ids) <= 5 and len(x["travel"]) == 7
        for parent in x["parents"]:
            site = sites[parent]
            assert all(set(ids) <= set(site["groups"][i]) for i in ids)
            assert all(site["screen"][i]["land"] != r.gate.EXCLUDED for i in ids)
        if any(
            max(z["width_m"], z["depth_m"]) > 5 for i in ids for z in layers[i].values()
        ):
            assert x["status"] == "boundary review"
        assert x["status"] not in ("pass", "candidate", "queued")
        if not x.get("grid"):
            continue
        t = x["terrain"]
        assert x["fit"]["floor_m"] == t["fit"]["floor_m"]
        if t["missing"]:
            assert x["status"] == "pending_lidar"
        else:
            assert t["return_m"] == 65.74951171875
            assert (
                x["status"]
                == r.gate.decision(
                    r.f.inputs(t),
                    x["fit"],
                    native_verified=True,
                    lots=[layers[i] for i in ids],
                    cat_clear=t["cat_clear"],
                    descent_clear=t["return_clear"],
                    land=x["land"],
                )
                == "fail"
            )
    assert Counter(x["status"] for x in layouts.values() if "grid" in x) == {
        "pending_lidar": 15,
        "fail": 6,
    }
    for v in data("grids").values():
        assert v["identity"] and all(
            x["different"] == 0 and x["resolution_m"] == 1 for x in v["identity"]
        )


def test_public_masks():
    box = u.sh.box
    area = box(0, 0, 10, 10)
    assert u.cut(area, None, [area]).is_empty
    assert (
        u.cut(
            area,
            box(0, 0, 6, 10),
            [box(0, 0, 1, 10), box(2, 0, 3, 10), box(4, 0, 5, 10)],
        ).area
        == 30
    )
    groups = data("unions")["groups"]
    assert set(groups) == set(u.GROUPS)
    for name, row in groups.items():
        assert list(row["counties"]) == u.GROUPS[name]
        if name == "Salmon":
            assert row["sha256"] is None and row["area_m2"] is None
            continue
        assert row["features"] > 0 and row["area_m2"] > 0
        assert (
            row["sha256"]
            == sha256(
                b"".join(bytes.fromhex(x["sha256"]) for x in row["counties"].values())
            ).hexdigest()
        )


def test_scope():
    s = data("summary")
    assert 0 < s["bytes"] <= 2**31 and min(s["free_bytes"]) >= 6 * 2**30
    assert (
        s["sha256"] == r.c.SHA == sha256(Path(r.gate.__file__).read_bytes()).hexdigest()
    )
    assert (
        data("calibration")["ranking"] == r.read(r.OLD / "calibration.json")["ranking"]
    )
    assert (
        len(s["controls"]) == 9 and s["controls"][0]["land"] == "operating land review"
    )
    assert all(x["land"] == r.gate.EXCLUDED for x in s["controls"][1:])
    assert s["controls"][-1]["label"] == "Yellowstone Club"
    for p in r.D.glob("*.json"):
        safe(r.read(p))


def test_reserved_idaho_work_and_prior_holds():
    groups = data("unions")["groups"]
    covered = {name for v in groups.values() for name in v["counties"]}
    assert covered.isdisjoint({"Benewah", "Shoshone"})
    reserved = r.read(r.OLD.parent / "id79/review.json")["rows"]
    assert len(reserved) == 519 and not set(reserved).intersection(data("layouts"))
    old = r.read(r.OLD / "layouts.json")
    benewah = [x for x in old.values() if x.get("grid") == "Benewah"]
    assert len(benewah) == 31 and all(
        150 - x["terrain"]["return_m"] == 0.985595703125 for x in benewah
    )
    pair = r.read(r.OLD / "sites.json")[r.g.BON]["best"]
    assert old[pair]["terrain"]["days"] == 2.3162677174122224
    for k, v in data("layouts").items():
        if v.get("source") == "#622":
            assert v["terrain"] == old[k]["terrain"]
