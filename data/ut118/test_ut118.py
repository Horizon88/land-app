import pytest
from desk118 import grade, shortlist, get117
from report118 import m, page, build
from report114 import eligibility
from check_snowrecon_story import safe
from pathlib import Path


def test_guard(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / m.marker).touch()
    unmarked = tmp_path / "unmarked"
    unmarked.mkdir()
    for path in [shared, unmarked]:
        with pytest.raises(ValueError):
            m.validate(path, [shared])
    (unmarked / m.marker).touch()
    (unmarked / "link").symlink_to(shared)
    with pytest.raises(ValueError):
        m.validate(unmarked, [shared])
    log = m.load("disk")
    assert sum(v["bytes"] for v in log["requests"]) == log["bytes"] <= 0.3 * 2**30
    assert [r["stage"] for r in log["cleanup"]] == ["start", "desk", "metadata", "end"]
    for v in log["requests"]:
        if v["status"] == "queued_disk":
            assert v["bytes"] == 0
            continue
        assert v["utc"] and v["free_kib"] >= (7 if v["kind"] == "native" else 6) * 2**20
        if v["kind"] == "metadata":
            assert v["bytes"] <= 1000000


def test_queue():
    assert (
        m.load("calibration") == get117("calibration")
        and m.load("calibration")["hashes"] == 70
    )
    assert grade(dict(n=5, r2=0.9)) == "floor_near_miss"
    assert (
        eligibility(-134.17776362629957, {"return": 1}, "clear", True)
        == "floor failure"
    )
    for r in m.load("rings"):
        assert (
            r["block_match"]
            and r["verified_edge_m"] > 0
            and r["status"] == "queued_disk"
            and r["other_contacts"] == "unknown"
        )
    assert len(m.load("rings")) == 2
    old = get117("corners")
    rows = m.load("desk")
    assert [r["key"] for r in rows] == [v["key"] for v in shortlist(old)[2:]]
    results = m.load("results")
    assert len(rows) == len(results) == len(m.load("catalog")) == 6
    for r in rows:
        k = r["key"]
        v = results[k]
        src = next(x for x in old if x["block"] == k[:3])
        assert src["identity"] == "available" and all(
            src["flags"][i] == r["flags"][i] for i in r["lots"]
        )
        assert r["fit"] == r["available_fit"] and len(r["travel"]) == 7
        if r["scope"] == "missing_cache":
            assert not v["new_bytes"] and "endpoints" not in v
        if "endpoints" in v:
            assert (
                v["valid_required_cells"] == v["grid"]["required"] > 0
                and not v["grid"]["missing"]
            )
            assert all(w["identical"] for w in v["grid"]["windows"] if w.get("cells"))
            assert (
                sum(p.get("new_required_cells", 0) for p in v["products"])
                == v["valid_required_cells"]
            )
            assert not v["endpoints"]["supported"]
            assert v["endpoints"]["longest"]["return_m"] != r["r_median_m"]
    assert (
        results["B02-2"]["endpoints"]["longest_m"]
        >= results["B02-1"]["endpoints"]["longest_m"]
    )


def test_publish():
    for p in m.D.glob("*.json"):
        safe(m.load(p.stem))
    assert build() == page.read_text()
    assert "lead" not in build().lower()
    assert len(m.load("fields")) == 10
