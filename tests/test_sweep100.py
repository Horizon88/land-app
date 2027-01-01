"""Offline reconciliation for the Park replay and the missing MT corner cohort."""

import hashlib, json, re, sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    from check_snowrecon_story import safe
    import snowrecon_search_gate2 as gate
D = ROOT / "docs/snowrecon_us/sweep100"


def read(stem):
    return json.loads((D / (stem + ".json")).read_bytes())


def test_replay():
    old = read("../site93/park")
    new = read("park")
    assert (
        new["grid_sha256"]
        == old["grid"]["sha256"]
        == "1157bab2515b0e1edb2dd4e0f2568d813e9688d52c5fb4b49d7e69c5cc5e234f"
    )
    assert new["identity"] == old["identity"] and len(new["identity"]) == 4
    rows = new["layouts"]
    assert (
        rows.keys() == old["layouts"].keys()
        and len(rows) == 26
        and len(new["skipped"]) == 36
    )
    pair = rows[new["pair"]]
    assert new["decision"] == "discretion_final" and pair["short_m"] == 2.1502685546875
    assert (pair["starts"], pair["below_floor_starts"], pair["arcs"]) == (
        70471,
        27554,
        126166,
    )
    assert sum(x["starts"] for x in rows.values()) == 1031587
    ties = []
    for k, x in rows.items():
        fit = old["layouts"][k]["fit"]
        assert (
            x["fit_sha256"]
            == hashlib.sha256(json.dumps(fit, sort_keys=True).encode()).hexdigest()
        )
        assert x["floor_m"] == fit["floor_m"]
        assert (
            x["return_m"]
            == old["layouts"][k]["measurement"]["return_m"]
            <= pair["return_m"]
        )
        assert (
            150 - x["return_m"] == x["short_m"]
            and x["starts"] >= x["ends"] > 0
            and not x["reaching150"]
        )
        if set(new["pair"].split("+")) <= set(k.split("+")):
            ties.append(x["return_m"])
    assert ties == [147.8497314453125] * 7


def test_cohort():
    peaks = read("peaks")
    assert len(peaks) == 168 and set(peaks) == {
        i for i, v in read("../corners97/peaks").items() if "missing" in v
    }
    assert all(
        "high_m" in x and "corners97/lots.json" in x["previous"] for x in peaks.values()
    )
    assert sum(x["cell_gap_m"] <= 5 for x in peaks.values()) == 105
    keep = {i for i, x in peaks.items() if x["cell_gap_m"] <= 5 and x["fit"]["n"] >= 5}
    blocks = read("blocks")
    assert (
        len(keep) == 33
        and len(blocks) == 29
        and keep <= set().union(*(x["lots"] for x in blocks))
    )
    ranked = sorted((b for b in blocks if b["known"]), key=lambda b: -b["product"])
    assert [x.get("rank") for x in ranked[:10]] == list(range(1, 11))
    for b in blocks:
        p = peaks[b["corner"]]
        assert b["corner"] in keep and b["product"] == b["area_m2"] * (
            p["high_m"] - p["fit"]["provisional_m"]
        )
    trio = "40111705101010000+40111707101010000+40111708101010000"
    assert not keep.intersection(trio.split("+"))
    assert "sweetgrass/close.json" in read("../corners97/layouts")[trio]["prior"]
    assert read("summary")["benchmark"].endswith(trio)


def test_layouts():
    rows = read("layouts")
    boundary = read("boundary")
    assert set(boundary) == set(read("land")) and len(boundary) == 36
    assert len(read("neighbours")) == 10
    assert (
        len({frozenset(x["lots"]) for x in rows.values()})
        == len(rows)
        == read("summary")["layouts"]
    )
    for group in [list(rows.values()) + read("summary")["controls"], read("blocks")]:
        flags = [x["land"] == gate.EXCLUDED for x in group]
        assert flags == sorted(flags)
    for block in read("blocks"):
        if "rank" not in block:
            continue
        root = block["corner"]
        links = read("neighbours")[root]
        graph = {
            i: {j for j, v in d.items() if v["reason"] == "same group"}
            for i, d in links.items()
        }
        assert all(
            links[i][j]["connected"]
            and links[i][j]["gap_m"] == 0
            and links[i][j]["depth_m"] <= 5
            and (links[i][j]["shared_m"] or links[i][j]["overlap_m2"])
            for i in graph
            for j in graph[i]
        )
        expected = {
            frozenset(v)
            for v in gate.same_owner(graph, dict.fromkeys(graph, 1), [root])
            if len(v) <= 3
        }
        assert expected == {
            frozenset(x["lots"]) for x in rows.values() if x["block"] == block["id"]
        }
    assert sum("grid" in x for x in rows.values()) == 8
    assert sum(x["land"] == gate.EXCLUDED for x in rows.values()) == 5
    assert read("summary")["native"] == 0
    for x in rows.values():
        if "grid" in x:
            assert x["native"]["missing"] > 0 and not any(
                y["valid"] for y in x["identity"]
            )
            assert x["reason"].startswith("pending_lidar") and "measurement" not in x
    for x in rows.values():
        assert (
            len(x["travel_km"]) == 7
            and not x["claim"]
            and not x["promote"]
            and x["reason"] not in ("queued", "pass")
        )
        if "screen" in x:
            assert x["screen"]["source_sha256"] == x["source_sha256"]
        if "grid" not in x:
            continue
        assert (
            x["fit"]["status"] == "qualified"
            and x["road_m"] <= 1000
            and x["land"] != gate.EXCLUDED
        )
        assert all(
            max(v["width_m"], v["depth_m"]) <= 5
            for i in x["lots"]
            for v in boundary[i]["sources"].values()
        )
        best = x["screen"]["best"]
        assert (
            best["upper_m"] >= 50
            and best["above_m"] == best["high_m"] - x["fit"]["floor_m"] >= 150
        )
        if "measurement" in x:
            assert not x["native"]["missing"] and all(
                v["different"] == 0 and v["resolution_m"] == 1 for v in x["identity"]
            )
            assert x["under_150_m"] == 150 - x["measurement"]["return_m"]


def test_privacy_and_budget():
    for p in [*D.glob("*.*"), D.parent / "discretion-mt/park-49052034401010000.md"]:
        body = p.read_text()
        safe(json.loads(body) if p.suffix == ".json" else body)
        assert not re.search(
            r'"(Owner\w*|grantee|holder_name|address|mailing|street|zip)"\s*:',
            body,
            re.I,
        )
    for stage in ["park", "mt"]:
        log = read(stage + "-requests")
        assert log["reserved"] <= log["limit"] == 2**30
        assert all(
            x["method"] == "GET" and x["free_bytes"] >= 6 * 2**30
            for x in log["requests"]
        )
        disk = read(stage + "-disk")
        assert disk["removed"] and min(disk["before"], disk["after"]) >= 6 * 2**30
