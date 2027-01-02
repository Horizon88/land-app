"""Guard native-only results, masks, eligibility and the geographic scope."""

import sys, re
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_front117 as f
    from snowrecon_publish_front117 import D, read, log, selected
    from snowrecon_publish_block115 import status
    from check_snowrecon_story import safe


def test_inventory():
    rows = read(D / "inventory.json")
    assert len(rows) == len(f.source()) == 805
    assert Counter(x["status"] for x in rows) == {
        "prior measured corridor": 264,
        "queued": 526,
        "shortlist": 15,
    }
    assert list(selected()) == list(range(14, 29))
    for x, (_, source) in zip(rows, f.source()):
        assert x["triage_only"] and "native" not in x
        assert x["proxy_m"] == source["coarse_return_m"]
        assert x["p90_m"] >= 150
        assert (x["status"] == "prior measured corridor") == (x["origin"] in (1, 5))
        assert x["county"] in ("Boise", "Valley")
    # Remove every provisional node and require the same ranking.
    old = f.read

    def without_nodes(path):
        data = old(path)
        if path.name == "corridors.json":
            for v in data:
                v.pop("node", None)
        return data

    with patch.object(f, "read", without_nodes), patch.object(f, "save") as out:
        f.inventory()
        assert out.call_args.args[1] == rows


def test_native_only():
    data = read(D / "results.json")
    assert len(data) == 15
    assert max(t["eligible_return_m"] for t in data) == 117.040771484375
    assert [x["position"] for x in data if x["margin_m"] < 0] == [24, 27, 28]
    for v in data:
        i = v["position"]
        folder = D / str(v["source_rank"])
        grid = read(folder / "native.json")[0]
        assert not grid["info"]["missing"] and grid["tests"]
        assert all(
            t["valid"] and not t["different"] and t["resolution_m"] == 1
            for t in grid["tests"]
        )
        raw = read(D / f"stop-{i}.json")
        assert raw["terrain"] == v["native"] and not raw["qualifying"]
        assert v["estimate_m"] != v["native"]["return_m"]
        assert raw["fit"]["status"] == "qualified" and len(v["travel"]) == 7
        assert v["eligible_short_m"] == 150 - v["eligible_return_m"] > 5
        assert read(D / f"route-{i}.json")["clear"]
        if v["margin_m"] < 0:
            alt = read(folder / "starts.json")[str(i)]["above_in_reach"]
            assert alt["start_m"] >= v["floor_m"] and alt["road_m"] <= 1000
            assert v["eligible_return_m"] == alt["return_m"] < v["native"]["return_m"]
    for x in read(D / "parcels.json").values():
        assert x["neighbors"] and not x["screen"]["inside_or_5m"]
        assert "improved" in x["flags"] and "high_value" in x["flags"]
        assert all(
            max(a["depth_m"], a["width_m"]) <= 5 for a in x["flags"]["layers"].values()
        )


def test_freeze():
    result = read(log / "result.json")
    assert result["status"] == "free_sources_exhausted" and result["reopen_if"]
    assert read(log / "winter.json")["OSVUM"] == "unknown"
    assert len(result["rows"]) == 7
    assert all(
        x["margin_m"] >= 0
        and x["return_m"] == 172.4990234375
        and x["road_m"] == 179.29998685675005
        and x["exposure_m2"] == 184
        for x in result["rows"]
    )
    single = result["rows"][-1]
    assert single["days"] < 3 and "capacity" in single["label"]
    assert len(read(log / "queue.json")) == 39 and all(
        len(x["lots"]) > 3 for x in read(log / "queue.json")
    )
    for margin in (
        -257.42980343981844,
        -164.99746786214428,
        -44.985198910878125,
        -2.5263786105383588,
    ):
        assert status(True, margin, "discretion") == "start_below_floor"
    for reason in ("contact_only", "ownership_unverified"):
        assert (
            status(reason == "same record", 1, "discretion") == "ownership_unverified"
        )


def test_east():
    ledger = read(D / "east.json")
    rows = ledger["rows"]
    assert len(rows) == 1520 and sum(x["excluded"] for x in rows) == 7
    assert rows[-7]["excluded"] and not any(x["excluded"] for x in rows[:-7])
    groups = read(D / "groups.json")
    assert len(groups) == 91
    idx = {k: i for i, group in enumerate(groups) for k in group}
    for row in rows:
        for k in row.get("same_edges", []):
            assert row["county"] == "41023" and idx[row["key"]] == idx[k]
            assert any(
                v["lot"] == k and v["shared_m"] > 0 and v["same_record"]
                for v in ledger["graph"][row["key"]]["links"]
            )


def test_privacy_meter():
    for folder in [D, log]:
        for p in folder.rglob("*.json"):
            safe(read(p))
            assert not re.search(
                r"RP\d{2}N\d{2}E|\b\d{17}\b(?!\.)",
                re.sub(r"\d+\.\d+", "", p.read_text()),
            )
    for file in ("report.md", "README.md", "index.html"):
        safe((D / file).read_text())
        assert "lead" not in (D / file).read_text().lower()
    disk = read(log / "disk.json")
    assert disk["metered"] <= disk["limit"] == 2**29 and disk["removed"]
    calls = read(log / "requests.json")
    assert len(calls["winter"]["requests"]) == 2
    assert all(
        "?" not in x["url"] and x["free_bytes"] >= 6 * 2**30
        for v in calls.values()
        for x in v["requests"]
    )


def test_public_map_labels(tmp_path):
    from check_snowrecon_privacy import check_dossiers
    from snowrecon_dossiers import US
    from snowrecon_maps117 import SITES, record
    import shutil

    for name, sources in SITES.items():
        path = ROOT / "docs/dossiers" / f"us-{name}.json"
        expected = dict(record(US, name, source) for source in sources)
        assert {r["id"]: r["label"] for r in read(path)} == {
            key: row["id"] for key, row in expected.items()
        }
        shutil.copyfile(path, tmp_path / path.name)
    check_dossiers(tmp_path)
