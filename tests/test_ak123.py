"""Offline #463 evidence and lifecycle checks."""

from datetime import datetime
import sys
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_ak123 as ak
    from check_snowrecon_story import safe


def tiles():
    return ak.read(ak.D / "tiles.json")


def test_priority_and_floors():
    ledger = tiles()
    assert len(ledger) == 3
    assert [v["tile"] for v in ledger] == ["63526771", "63536773", "6VVP00456"]
    for v, source in zip(ledger, ak.queue()):
        assert all(v[k] == value for k, value in source.items() if k != "status")
        fit = v["fit"]
        assert fit["floor_m"] is None and (fit["n"] < 6 or fit["r2"] < 0.4)
        assert not v["solver_run"] and not v["lead"]
        assert v["control"].endswith(v["tile"] + ".tif")
        assert v["url"].endswith(v["tile"] + ".laz")


def test_checks():
    for t in tiles():
        if t["status"] == "pending (throttled)":
            assert all(
                t["checks"][k] is None for k in ("class_2", "density", "raw", "aligned")
            )
            assert t["supported"] is t["raw"] is t["aligned"] is None
            continue
        assert t["laz_bytes"] == t["bytes_expected"]
        assert t["control_resolution_m"] <= 1
        cells = t["cells"]
        assert len(cells) == 14
        assert t["supported"] == sum(c["returns"] > 0 for c in cells)
        assert t["checks"]["density"] == (t["supported"] == 14)
        assert t["checks"]["class_2"] == (t["ground_points"] > 0)
        for mode in ("raw", "aligned"):
            rows = [c[mode] for c in cells]
            for field in ("pairs", "above_half_m"):
                assert sum(s[field] for s in rows) == t[mode][field]
            assert t[mode]["max_abs_m"] == max(
                (s["max_abs_m"] for s in rows if s["pairs"]), default=None
            )
            assert (
                all(s["pairs"] and s["max_abs_m"] <= 0.5 for s in rows)
                == t["checks"][mode]
            )
        assert t["status"] == (
            "laz_463" if all(t["checks"].values()) else "laz_463_fail"
        )


def test_meter_and_stop():
    log = ak.history(ak.D)
    safe(tiles())
    safe(log)
    calls = [r for r in log if "kind" in r]
    last = [r for r in ak.history(ak.prior) if r.get("status") == 429][-1]
    assert calls[0]["utc"][:13] > last["utc"][:13]
    assert (
        datetime.fromisoformat(calls[0]["utc"]) - datetime.fromisoformat(last["utc"])
    ).total_seconds() >= last["retry_after"]
    assert all(c["free"] >= 6 * ak.p.GiB for c in calls)
    assert sum(c["bytes"] for c in calls) < 2 * ak.p.GiB
    assert all(v["after"]["free"] >= 5 * ak.p.GiB for v in log if "stage" in v)
    assert not any(c["status"] == 429 for c in calls[:-1])
    assert log[0]["stage"] == "start"
    events = iter(log[1:])
    for t in tiles():
        laz = next(events)
        assert laz["kind"] == t["tile"] + " LAZ"
        if laz["status"] == 429:
            assert t["status"] == "pending (throttled)"
            assert next(events)["stage"] == t["tile"] + " stopped"
            break
        opr = next(events)
        assert opr["kind"] == t["tile"] + " OPR"
        assert laz["bytes"] == t["laz_bytes"] and opr["bytes"] == t["opr_bytes"]
        cleanup = next(events)
        assert cleanup["stage"] == t["tile"] + " checked and deleted"
        assert cleanup["removed_bytes"] > 0 and cleanup["paths"] >= 3
    assert not list(events)


def test_throttle_replay():
    (event,) = [e for e in ak.history(ak.D) if e.get("status") == 429]
    assert event["retry_after"] == 120 and event["bytes"] == 0
    assert tiles() == ak.throttled(ak.queue(), event)
    assert [r["transfer"] for r in tiles()] == ["HTTP 429"] + [
        "not requested after host stop"
    ] * 2
    with patch.object(ak.p, "get", side_effect=AssertionError("host stopped")):
        ak.run()
