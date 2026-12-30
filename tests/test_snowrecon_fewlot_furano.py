"""Furano report and guard contracts, without network access."""

from pathlib import Path
import sys
import urllib.request
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_fewlot_furano as run
from check_snowrecon_fewlot_furano import validate


def test_guard():
    with run.guarded():
        run.view.allowed(run.URL)
        for key in run.inputs.cached_payload(run.inputs.BACKLOG_105)["preflight"]:
            run.view.allowed(run.native.PREFIX + key + ".png")
        for url in (
            "https://www.geospatial.jp/ckan/",
            run.URL + "?other",
            "https://example.org/moj.zip",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)


def test_connections():
    edges = {k: set("abc") - {k} for k in "cab"}
    assert run.initial(edges) == [
        ("a",),
        ("b",),
        ("c",),
        ("a", "b"),
        ("a", "c"),
        ("b", "c"),
        ("a", "b", "c"),
    ]
    edges["c"].add("d")
    assert run.grow([("a", "b", "c")], edges) == [("a", "b", "c", "d")]
    assert run.best(dict(graded_3m=130, graded_5m=129)) < 130
    assert run.best(dict(median=130)) == 130


def test_report():
    d = run.inputs.cached_payload(run.inputs.FEWLOT_FURANO)
    validate(d)
    assert len(d["cells"]) == 836
    assert sum(x["version"] == "v1" for x in d["cells"].values()) == 396
    assert all(x["version"] == "v2" for x in d["cells"].values() if x["town"] == "占冠村")
    with pytest.raises(ValueError, match="pitch|scope"):
        validate(dict(d, pitch_max_lots=10))
    with pytest.raises(ValueError, match="budget"):
        validate(dict(d, peak_bytes=run.view.LIMIT + 1))
    with pytest.raises(ValueError, match="order"):
        validate(dict(d, rows=d["rows"][::-1]))


def test_no_lookup_and_disjoint_leads():
    report = run.inputs.cached_payload(run.inputs.FEWLOT_FURANO)
    leads = [r for r in report["rows"] if r["gate"] == "pending_moj"]
    assert leads and all(r["lane"] == "pending_moj" and "moj2026_audit" in r["needs"] for r in leads)
    assert all(r["lot_count"] <= 3 for r in leads)
    assert len({i for r in leads for i in r["lots"]}) == sum(r["lot_count"] for r in leads)
    assert [r["fingerprint"] for r in sorted(leads, key=run.ranking)] == report["sites"]
    packet = run.packet(report)
    assert packet.startswith("lot_count,") and packet.count("AMX 2024 (unaudited)") == len(leads)
    assert "地番" not in packet and "所在" not in packet
    assert all("#snowrecon-furano-amx" in line for line in packet.splitlines()[1:])
    first = leads[0]
    changed = [dict(r, cat=False) if r is first else r for r in report["rows"]]
    with pytest.raises(ValueError, match="gates"):
        validate(dict(report, rows=changed))
