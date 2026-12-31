import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_wa_lpc_pdal as a
from check_snowrecon_story import safe

OUT = a.ROOT / "data/snowrecon_us_wa_lpc"
RESULT = a.p.read(OUT / "results.json")


def test_pending_and_handoffs():
    assert set(RESULT["rows"]) == set(a.WA[:3])
    cards = a.p.read(a.p.PUBLIC / "lidar-ept.json")
    for uid, r in RESULT["rows"].items():
        source = a.ROWS[uid]
        assert r["status"] == "pending_lidar" and not {"score", "tier", "claim", "assessment"} & r.keys()
        assert r["coverage"]["3"]["required"] == source["required_cells"]
        for c in r["coverage"].values():
            assert c["missing_at_least"] == c["required"] - c["at_most"]
            assert c["at_most"] * 100 < c["required"] * 99
        for k in ["adjacent", "lots", "basis", "outside_block", "outside_layout"]:
            assert r["neighbours"][k] == source[k]
        lines = cards[uid if uid != a.WA[2] else "PNW-53053-0718201000"]
        assert r["reason"] in lines and str(r["coverage"]["1"]["missing_at_least"]) in lines[-1]
        safe(lines)
    safe(RESULT)


def test_ground_and_controls():
    assert RESULT["strip_ground_points"] == 0
    assert a.e.pipeline("local", a.STRIP, "test", 32610)[1]["expression"] == "Classification == 2"
    for i in (0, 2):
        c = RESULT["rows"][a.WA[i]]["control"]
        ref, obs = c["reference"], c["observed"]
        assert a.e.compare(ref, obs)["delta"] == c["delta"]
        assert not c["eligible"] and not a.usable_lpc([2], c["covered_1m"], 57600, ref, obs, True)
        assert a.usable_lpc([2], 99, 100, ref, ref, True)
        assert not a.usable_lpc([2, 5], 100, 100, ref, ref, True)
        assert not a.usable_lpc([2], 100, 100, ref, ref, False)
        assert not a.usable_lpc([2], 100, 100, ref, dict(ref, return_m=ref["return_m"] + 0.500001), True)


def test_shared_binary(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "ROOT", tmp_path)
    monkeypatch.setattr(a, "W", tmp_path)
    (tmp_path / "tooling").write_text(
        '{"pdal":{"prefix":"~/shared","executable":"~/shared/bin/pdal","version":"2.10.2"}}'
    )
    calls = []

    def run(args, text):
        calls.append(args)
        return "pdal 2.10.2"

    monkeypatch.setattr(a.subprocess, "check_output", run)
    assert a.pdal()[1] == RESULT["pdal"]
    assert calls == [[Path.home() / "shared/bin/pdal", "--version"]]


def test_meter_and_privacy():
    log = a.p.read(OUT / "sources.json")
    safe(log)
    assert (
        log["bytes"]
        == sum(r["size"] for r in log["requests"]) + sum(r["bytes"] for r in log["ranges"])
        <= 2**31
    )
    assert min(log["min_free_bytes"], log["finish_free_bytes"]) >= 5 * 2**30
    assert all(
        "outFields" not in (r.get("params") or {}) or r["params"]["outFields"] != "*"
        for r in log["requests"]
    )
