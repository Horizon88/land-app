"""Run 119 boundary and integrity tests. No cache or live requests required."""

from pathlib import Path
import sys
import urllib.request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_furano_midlot as run
from check_snowrecon_furano_midlot import check, check_sources, check_seeds


def test_return_cutoffs():
    row = dict(relief_1a=150, median=145, p25=135)
    mode, miss = run.classify(row)
    assert mode == "natural" and miss["shortfall_m"] == "5"
    assert run.classify(dict(row, median=144.999)) == (None, None)
    assert run.classify(dict(row, p25=134.99)) == (None, None)
    assert run.classify(dict(row, median=150)) == ("natural", None)
    assert run.classify(dict(row, graded_3m=150, graded_5m=150)) == ("graded", None)
    row.update(median=None, graded_3m=149.78, graded_5m=150)
    assert run.classify(row)[1]["shortfall_m"] == "0.22"
    assert run.classify(dict(row, graded_5m=149.99)) == (None, None)
    assert run.classify(dict(row, graded_5m=None)) == (None, None)


def test_seed_thresholds():
    r = dict(coverage_ratio=1, town=run.TOWNS[0], lot_count=2, median=110)
    assert run.eligible(r)
    assert not run.eligible(dict(r, coverage_ratio=0.999))
    assert not run.eligible(dict(r, lot_count=4))
    r.update(median=109, graded_3m=120, graded_5m=119.99)
    assert not run.eligible(r)
    assert run.eligible(dict(r, graded_5m=120))


def test_no_other_hosts_or_whole_archives(monkeypatch):
    monkeypatch.setattr(run, "space", lambda: None)
    with run.guard([]):
        for url in ("https://www.geospatial.jp/", run.m.URL):
            with pytest.raises(ValueError):
                urllib.request.urlopen(url)


def test_report():
    d = run.inputs.cached_payload(run.inputs.FURANO_MIDLOT)
    check(d)
    source = run.inputs.cached_payload(run.inputs.FEWLOT_FURANO)
    with pytest.raises(ValueError, match="scratch"):
        check_sources(dict(d, peak_bytes=400 * run.MB + 1), source)
    with pytest.raises(ValueError, match="seed census"):
        check_seeds(dict(d, seeds=d["seeds"][1:]), source, {})
    k = next(iter(d["parcels"]))
    d["parcels"][k] = next(g for i, g in d["parcels"].items() if i != k)
    with pytest.raises(ValueError, match="parcel geometry"):
        check(d)


def test_bounded_growth_and_closest_misses():
    from check_snowrecon_furano_midlot import check_growth

    d = run.inputs.cached_payload(run.inputs.FURANO_MIDLOT)
    s = d["summary"]
    assert s["truncated"] == s["at_cap"] == 123
    assert s["counts"] == dict(
        generated=242821,
        intermediate=247,
        added_area=3275,
        seam=73588,
        total_area=70,
        capped=162505,
        selected=3136,
    )
    seed = next(r for r in d["seeds"] if r.get("growth", {}).get("seam"))
    a = seed["growth"]
    with pytest.raises(ValueError, match="growth accounting"):
        check_growth(dict(seed, growth=dict(a, capped=a["capped"] + 1)))
    with pytest.raises(ValueError, match="overlap count"):
        check_growth(dict(seed, growth=dict(a, seam_rejections=[])))
    misses = s["graded_misses"]
    assert [r["fingerprint"][:8] for r in misses] == ["86f1dedc", "428f0ef3"]
    assert [g["shortfall_m"] for g in misses[0]["grids"]] == ["2.8177900580534", "3.05138470144226"]
    for miss in misses:
        row = next(v for v in d["variants"] if v["fingerprint"] == miss["fingerprint"])
        assert row["lot_count"] == 6 and run.classify(row) == (None, None)
