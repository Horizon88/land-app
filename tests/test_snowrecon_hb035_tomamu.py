import sys
from functools import lru_cache
from pathlib import Path
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_hb035_tomamu as run
import check_snowrecon_hb035_tomamu as check


@pytest.fixture(scope="module")
def report():
    return run.inputs.cached_payload(run.inputs.HB035_TOMAMU)


def test_reconcile(report):
    check.validate(report)


def test_live_gates(report):
    policy = run.inputs.policy()
    assert policy["mesh_src"] == "G02-12" and policy["SNOWRECON_FLOOR_POLICY"] == "v1"
    assert not policy["regions"] and policy["tbar_role"] == "gate"
    assert not policy.get("return_graded") and not policy.get("allow_skithrough")
    assert run.inputs.STEEP_LIMIT == 100 and run.b.MIN_SHARED_M == 10
    assert all(r["status"] != "pass" for r in report["blocks"])
    assert report["blocks"][0]["needs"] == ["mesh_src=G02-22", "Kamikawa v2"]


def test_all_neighbors_when_pinned_archive_available(report, monkeypatch):
    if not (run.v.CACHE / report["identity"]["archive"]).exists():
        pytest.skip("local MOJ archive unavailable")
    monkeypatch.setattr(run.core, "transformer", lru_cache(128)(run.core.transformer))
    lot, items, identity = run.identity(run.parent())
    lots, _ = run.census(lot, items, sh.geometry.shape(report["osm"]["geometry"]))
    assert identity == report["identity"]
    assert [run.c.digest(x[0]) for x in lots] == [x["hash"] for x in report["lots"]]


def test_seam_review(report):
    r = report["blocks"][1]
    assert r["status"] == "sliver_review"
    geoms = [sh.geometry.shape(report["lots"][i]["geometry"]) for i in r["lots"]]
    actual = run.seams(r, geoms)[0]
    for key in ("area_m2", "width_m", "pct"):
        assert 0 < actual[key] == pytest.approx(r["seams"][0][key])
    assert actual["width_m"] <= 5


def test_no_buffer_and_one_clear_descent():
    mask = sh.box(0, 0, 1, 1)
    clear = sh.LineString([(0, 1.01), (1, 1.01)])
    cross = sh.LineString([(0, 0.5), (1, 0.5)])
    assert run.v.avoid(mask, dict(cat=clear, natural=cross, graded=clear))["verdict"] == "steep_warning"
    assert run.v.avoid(mask, dict(cat=cross, natural=clear))["verdict"] == "fail"
    assert run.v.avoid(mask, dict(cat=clear, natural=cross))["verdict"] == "fail"


@pytest.mark.parametrize(
    "host",
    ["www.geospatial.jp", "www.moj.go.jp", "data.source.coop", "cyberjapandata.gsi.go.jp.invalid"],
)
def test_network_denied(host):
    with pytest.raises(ValueError, match="network denied"):
        run.allowed(f"https://{host}/")
