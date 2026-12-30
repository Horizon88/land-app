import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_furano_followup as f
from check_snowrecon_furano_followup import check


@pytest.mark.parametrize("value,tier", [("145.00", "discretion"), ("144.99", "fail"), ("150.00", None)])
def test_exact_boundary(value, tier):
    metrics = f.rule.terrain(dict(median=value, p25=150, relief_1a=150))
    result = f.rule.review(metrics, floor="pass", other_gates=True)
    assert (result and result["tier"]) == tier


def test_frontier():
    def review(v, p25=150):
        return f.classify(dict(median=v, p25=p25, relief_1a=150), "natural")

    assert review("140.00")["frontier"]
    assert not review("140.00")["within_margin"]
    assert not review("139.9999").get("frontier")
    assert not review("145", 134).get("frontier")
    assert review("145")["within_margin"]
    assert f.classify(dict(graded_3m=150, graded_5m=145, relief_1a=150), "graded")["within_margin"]
    assert review(None)["status"] == "incomplete"


def test_guard(monkeypatch):
    monkeypatch.setattr(f, "require_space", lambda: None)
    f.allowed(f.AMX)
    for url in [
        "https://www.geospatial.jp/",
        "https://www.moj.go.jp/",
        f.AMX + "x",
        next(iter(f.URLS.values())) + ".html",
    ]:
        with pytest.raises(ValueError):
            f.allowed(url)


def test_report():
    d = f.inputs.cached_payload(f.inputs.FURANO_FOLLOWUP)
    check(d)
    d["cards"][0]["cat"]["heights"][0] += 10
    with pytest.raises(ValueError, match="cat"):
        check(d)


def test_guard_under_four_gib(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(f.shutil, "disk_usage", lambda _: SimpleNamespace(free=4 * 2**30 - 1))
    with pytest.raises(ValueError, match="4 GiB"):
        f.allowed(f.AMX)


def test_model_transform():
    # Use a recorded footprint so both Shapely APIs see exactly the same points.
    row = f.inputs.cached_payload(f.inputs.FURANO_FOLLOWUP)["cards"][0]
    g = f.sh.geometry.shape(row["base"][0])
    crs = f.core.local_crs(g)
    projected = f.model_transform(f.sh.transform)(g, f.core.transformer(4326, crs), interleaved=False)
    assert projected.equals_exact(f.core.to_metres(g, crs), 1e-8)


def test_reject_changed_needs():
    d = f.inputs.cached_payload(f.inputs.FURANO_FOLLOWUP)
    candidate = next(r for r in d["cards"] if "parent" in r)
    candidate["needs"].append("verify-doyu")
    with pytest.raises(ValueError, match="growth order"):
        check(d)
