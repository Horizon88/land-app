import sys
from datetime import datetime
from unittest.mock import patch
import pytest

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_ak124 as ak
    from check_snowrecon_story import safe


def test_protocol():
    assert [ak.delay(0, k) for k in range(3)] == [120, 240, 480]
    assert ak.delay(180, 1) == 360
    assert ak.retry_seconds("Sat, 02 Jan 2027 08:03:00 GMT", ak.first_time()) == 180
    for status in ak.AUTH:
        with pytest.raises(OSError):
            ak.schedule([dict(host="test", status=status)], "test", "a")
    events = [
        dict(host="test", status=code, tile=tile)
        for code, tile in [(429, "a"), (503, "b")]
    ]
    with pytest.raises(OSError):
        ak.schedule(events, "test", "c")
    with pytest.raises(OSError):
        ak.schedule(events[:1] * 3, "test", "a")
    assert ak.schedule(events, "other", "c") is None


def test_project_gate():
    good = dict(
        id="first", vertical_delta_m=0.5, return_delta_m=-0.5, steep_unchanged=True
    )
    other = dict(good, id="second")
    assert ak.controls_ok(True, [])
    for controls in [
        [],
        [good],
        [good, good],
        [good, dict(other, return_delta_m=0.50001)],
        [good, dict(other, steep_unchanged=False)],
    ]:
        assert not ak.controls_ok(False, controls)
    assert ak.controls_ok(False, [good, other])


def test_logged_attempts():
    events = ak.old.history(ak.D)
    safe(events)
    calls = [e for e in events if "host" in e]
    assert datetime.fromisoformat(calls[0]["utc"]) >= ak.first_time()
    assert sum(e["bytes"] for e in calls) <= 2 * ak.p.GiB
    for i, e in enumerate(calls):
        assert e["free"] >= 6 * ak.p.GiB and "retry_after" in e
        before = calls[:i]
        deadline = ak.schedule(before, e["host"], e["tile"])
        if deadline:
            assert datetime.fromisoformat(e["utc"]) >= deadline
        if e["status"] in ak.THROTTLE:
            k = sum(
                b["tile"] == e["tile"]
                and b["host"] == e["host"]
                and b["status"] in ak.THROTTLE
                for b in before
            )
            assert e["wait_s"] >= ak.delay(
                ak.retry_seconds(e["retry_after"], datetime.fromisoformat(e["end"])), k
            )
        if e["kind"] == "LPC":
            assert (
                sum(b["kind"] == "LPC" and b["tile"] == e["tile"] for b in before) < 3
            )
    assert all(x["after"]["free"] >= 5 * ak.p.GiB for x in events if "stage" in x)


def test_no_promotion():
    for path in ak.D.glob("*.json"):
        safe(ak.read(path))
    rows = ak.read(ak.D / "tiles.json")
    assert [r["tile"] for r in rows] == ["63526771", "63536773", "6VVP00456"]
    for r in rows:
        assert not r["lead"] and not r["solver_run"] and r["fit"]["floor_m"] is None
        assert r["status"] in ("pending", "laz_463_fail", "laz_463")
        if r["status"] == "pending":
            assert all(v is None for v in r["checks"].values())
        else:
            assert r["supported"] == sum(c["returns"] > 0 for c in r["cells"])
            assert len(r["cells"]) == 14
            assert (r["status"] == "laz_463") == all(r["checks"].values())


def test_window_evidence():
    log = ak.old.history(ak.D)
    rows = ak.read(ak.D / "tiles.json")
    assert [e["status"] for e in log if e.get("kind") == "LPC"] == [200, 200, 429, 429]
    assert [r["supported"] for r in rows] == [14, 9, 14]
    for r in rows:
        assert r["status"] == "laz_463_fail"
        assert r["checks"] == dict(
            class_2=True, density=r["supported"] == 14, raw=False, aligned=False
        )
        for mode in ("raw", "aligned"):
            for field in ("pairs", "above_half_m"):
                assert r[mode][field] == sum(c[mode][field] for c in r["cells"])
            assert r[mode]["max_abs_m"] == max(
                c[mode]["max_abs_m"] or 0 for c in r["cells"]
            )
        events = [e for e in log if e.get("tile") == r["tile"]]
        assert (
            sum(e["bytes"] for e in events if e["kind"] == "OPR") == r["opr"]["bytes"]
        )
        if "EPT" in r["sources"]:
            ept = r["sources"]["EPT"]
            assert ept["same_project"] and ept["manifest_path"].endswith(
                r["url"].split("/LPC")[1]
            )
            assert ept["project"] == r["sources"]["LPC"]["project"].split("/")[-1]
            assert {
                e["kind"].split("/")[-1][:-4]
                for e in events
                if e["kind"].startswith("EPT ept-data/")
            } == set(ept["nodes"])
        else:
            assert r["bytes_expected"] == r["sources"]["LPC"]["bytes"]
    cleanup = [e for e in log if e.get("removed_bytes")]
    assert [e["stage"].split()[0] for e in cleanup] == [r["tile"] for r in rows]
    assert (
        cleanup[0]["after"]["utc"]
        < cleanup[1]["before"]["utc"]
        < cleanup[2]["before"]["utc"]
    )
