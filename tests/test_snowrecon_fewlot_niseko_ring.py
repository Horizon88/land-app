import sys
import urllib.request
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_fewlot_niseko_ring as run
import check_snowrecon_fewlot_niseko_ring as check


def test_reconcile():
    data = run.inputs.cached_payload(run.inputs.RING115)
    check.validate(data)
    assert [len(data["towns"][t]["cells"]) for t in run.TOWNS] == [
        108,
        17,
        12,
        172,
        65,
        32,
        10,
        616,
    ]
    assert data["town_order"][0] == "共和町" and data["town_order"][-1] == "札幌市"
    assert "筆ID" not in data["fields"]
    assert not any("地番" in r or "所在" in r for r in data["rows"])


def test_guard():
    with patch.object(run.native, "allowed", run.allowed), run.native.guarded():
        run.allowed(run.AMX)
        for url in (
            "https://www.geospatial.jp/",
            "https://www.moj.go.jp/",
            run.AMX + "?extra",
            run.AMX.replace("coop/", "coop.example/"),
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)


def test_connected():
    edges = {i: set() for i in range(4)}
    for i in range(2):
        edges[i].add(i + 1)
        edges[i + 1].add(i)
    pairs = run.grow([(k,) for k in edges], edges)
    assert pairs == [(0, 1), (1, 2)]
    assert run.grow(pairs, edges) == [(0, 1, 2)]
    assert not run.extend(dict(median=129.99999, graded=None))
    assert run.extend(dict(median=130))
    assert run.extend(dict(graded=130))


def test_cached_guard(tmp_path):
    cap = run.Budget(0, tmp_path)
    assert not cap.reserve({(1, 2)})
    assert cap.missing == {"17/1/2"}
    assert not cap.manifest


def test_seam():
    # A synthetic fixture in the existing tile grid, never a survey record.
    d = run.inputs.cached_payload(run.inputs.RING115)
    cell = d["towns"][run.TOWNS[0]]["cells"][0]
    key = cell["amx"][0]
    left = run.tile_box(key)
    right = run.tile_box(cell["amx"][len({k.split("/")[-1] for k in cell["amx"]})])
    area = run.b.cell(cell["mesh"])
    joined = left.union(right).intersection(area).buffer(-0.000001)
    assert joined.intersects(left) and joined.intersects(right)

    class Archive:
        def get(self, keys):
            return True

        def features(self, k):
            if k in parts:
                yield {}, joined.intersection(run.tile_box(k).buffer(0.00001))

    parts = {key}
    assert not run.parcels(Archive(), [cell], area)[0]
    parts.update(run.tiles(joined, 16))
    result = run.parcels(Archive(), [cell], area)[0]
    assert len(result) == 1
    assert next(iter(result.values())).symmetric_difference(joined).area < 1e-14


def test_policy():
    assert run.inputs.policy()["mesh_src"] == "G02-12"
    assert run.inputs.policy()["tbar_role"] == "gate"
    assert not run.inputs.policy().get("return_graded")
    assert run.packet([]).splitlines() == [
        "lot_count,town,geometry_sha256,lane,needs,basis"
    ]


def test_ranking_and_audit_hold():
    data = run.inputs.cached_payload(run.inputs.RING115)
    assert data["finds"]
    # A larger assembly cannot displace a smaller one via a better view.
    first = data["finds"][0]
    assert run.rank(first) < run.rank(
        dict(first, lot_count=first["lot_count"] + 1, needs=[])
    )
    for row in data["finds"]:
        assert row["gate"] == row["lane"] == "pending_moj"
        assert "moj2026_audit" in row["needs"]
        assert "id" not in row and "audit" not in row
        assert row["lot_count"] <= data["lot_policy"]["pitch_max_lots"]
        assert row["needs"].count("tbar_flag") == int(not row["tbar"])
        assert row["needs"].count("return_graded") == int(
            not run.inputs.natural_pass(row)
        )


def test_cell_order():
    towns = run.census()
    assert list(towns) == run.TOWNS
    for name, rows in towns.items():
        assert rows == sorted(
            rows,
            key=lambda r: (
                r["km"]["niseko"],
                r["km"]["rusutsu"] if name == "札幌市" else 0,
                -r["margin_cm"],
                r["mesh"],
            ),
        )
