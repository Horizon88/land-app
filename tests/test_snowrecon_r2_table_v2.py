import hashlib
import json
from pathlib import Path
from unittest.mock import patch
import sys

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_r2_table_v2 as v


def read(path):
    return json.loads(path.read_bytes())


def test_table():
    table = read(v.TABLE)
    assert table["diagnostic"] and table["shadow_only"]
    assert table["headline"] == dict(
        r0_sites_10m=104,
        r0_confirmed=11,
        r0_measured=55,
        r2_sites_10m=38,
        r2_holds=5,
        r2_checked=25,
        additional_10m=32,
        additional_held=0,
        additional_checked=19,
    )
    for state, row in table["rows"].items():
        assert row["controls"] == read(v.ROOT / "data/snowrecon_us_ladder_validation.json")["summary"]
        assert row["floor_shift"]["would_change"] == 0
        assert row["r2_discretion"]["holds"] == "pending"
        if state in ("OR", "NV"):
            assert row["r0_lidar"] == "pending"
        assert set(row["citations"]) == set(row) - {"citations"}
        for keys in row["citations"].values():
            assert keys
            for key in keys:
                src = table["sources"][key]
                assert src["commit"] in v.PINS.values() and src["file"].endswith(".json")


def display_fields():
    return {
        c["snowrecon_id"]: dict(
            would_pass_if_R2=c["would_pass_if_R2"],
            would_pass_if_R2_lidar=c["would_pass_if_R2_lidar"],
            **c["lidar_v2"]
        )
        for s in v.DOSSIERS
        for c in read(v.SHADOW / (s.lower() + ".json"))["rows"]
    }


def test_shards_match_routes():
    routes = read(v.ROOT / "data/snowrecon_us_r2_route_detail.json")["rows"]
    sites = display_fields()
    assert len(routes) == 25 and len(sites) == 40
    for r in routes:
        line = sites[r["id"]]
        assert line["lidar"] == ("fails" if r["lidar_flip"] else "holds")
        assert (
            line["would_pass_if_R2_lidar"]
            == {"pass": "yes", "fail": "no", "discretion": "discretion"}[r["shadow_verdict"]]
        )
        for k in ("return_delta_m", "steep_delta_m", "failed"):
            assert line[k] == r[k]
    unchecked = set(sites) - {r["id"] for r in routes}
    assert len(unchecked) == 15
    assert all(sites[k]["lidar"] == sites[k]["would_pass_if_R2_lidar"] == "not_checked" for k in unchecked)
    for site in sites.values():
        assert set(site) <= {
            "would_pass_if_R2",
            "would_pass_if_R2_lidar",
            "lidar",
            "return_delta_m",
            "steep_delta_m",
            "failed",
        }


def test_only_pass_representatives_count():
    plan = read(v.ROOT / (v.DATA + "lidar_audit_idwanv.plan.json"))
    index = {r["id"]: r for r in plan["sites"]}
    audit = read(v.ROOT / (v.DATA + "lidar_audit_idwanv.json"))
    for state in ("WA", "ID", "NV"):
        assert v.r0_checks(state, None, index) == "pending"
        assert v.r0_checks(state, audit, index) == read(v.TABLE)["rows"][state]["r0_lidar"]


def test_offline_rebuild():
    import subprocess
    import pytest

    for sha in v.PINS.values():
        if subprocess.run(
            ["git", "cat-file", "-e", sha + "^{commit}"], cwd=v.ROOT, stderr=subprocess.DEVNULL
        ).returncode:
            pytest.skip("Full replay needs the cited PR commits")
    table, overlay = v.build()
    assert table == read(v.TABLE) and overlay["sites"] == display_fields()
    for state in v.DOSSIERS:
        path = v.SHADOW / (state.lower() + ".json")
        assert v.refresh(state, read(path), overlay["sites"]) == read(path)

    def missing(pr, path):
        if pr in (302, 304) and path.endswith(("mtwy.json", "idwanv.json")):
            return None
        return v.pinned(pr, path)

    pending, companion = v.build(missing)
    assert companion == overlay
    for state, row in pending["rows"].items():
        final = table["rows"][state]
        assert row["r0_lidar"] == "pending"
        assert all(value == final[k] for k, value in row.items() if k not in ("r0_lidar", "citations"))
    assert all(
        value == table["headline"][k]
        for k, value in pending["headline"].items()
        if k not in ("r0_measured", "r0_confirmed")
    )


def test_original_shards_unchanged():
    # Canonical hashes from the base branch also work in a shallow checkout.
    expected = {
        "mt": "7f15e03855f15a67157b30d60a667d5dab9ba3de6b8cf0e9d7b0e0d7368aee93",
        "id": "a7ae758eb274038292df81eb9a94195175c1ed860580e8b68d01f2918233a8d8",
        "wa": "f5f2a03b33f7082c5c8d0b9966b876d4170aeb363e3412f0787f46160ed2b6b7",
        "or": "f1b5fa26dae54905927a7ec80798dde169363b73cccd23cd5297758adf65af02",
        "nv": "374c32150e302df45aeac89cbc4901b59763342b7812f92024b96bbd857836db"
    }
    for state, digest in expected.items():
        shard = read(v.SHADOW / (state + ".json"))
        for card in shard["rows"]:
            del card["lidar_v2"], card["would_pass_if_R2_lidar"]
        assert hashlib.sha256(json.dumps(shard, sort_keys=True).encode()).hexdigest() == digest
