import hashlib, sys, re
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_exposure_finish as f
    import snowrecon_exposure_blocks as b


def test_controls_and_budget():
    packet = f.read(f.e.OUT / "finish.json")
    report = f.read(f.e.OUT / "measurements.json")
    assert set(packet["controls"]) == set(f.CONTROLS)
    for k, x in packet["controls"].items():
        for field, v in x.items():
            if field != "grid":
                assert v == report["sites"][k][field]
    for run in packet["runs"].values():
        assert 0 <= run["bytes_reserved"] <= run["limit"] == 2**31
        assert min(run["start_free"], run["end_free"]) >= 5 * 2**30
    with patch.object(f.n.shutil, "disk_usage") as usage:
        usage.return_value.free = 5 * 2**30 - 1
        with pytest.raises(SystemExit):
            f.guard()
    assert packet["summary"]["parents"]["after"] == {"computed": 128, "not_computed": 4}
    assert packet["summary"]["alternatives"]["after"] == {
        "computed": 345,
        "not_computed": 16,
    }
    assert all(
        v["status"] == "not_computed" and "No R0 floor" in v["reason"]
        for v in report["alternatives"]["R2-NV-8090013"].values()
    )
    assert all(x["status"] != "pending" for x in report["sites"].values())


def test_cache(tmp_path):
    p = tmp_path / "native.tif"
    p.write_bytes(b"test")
    p.with_suffix(".tif.sha256").write_text(hashlib.sha256(p.read_bytes()).hexdigest())
    assert f.cached("/tiles/" + p.name, tmp_path) == p

    def request(uid):
        f.a.rio.open("/vsicurl/http://127.0.0.1:9999/tiles/native.tif")

    with patch.dict(f.os.environ, USGS_CACHE=str(tmp_path)), patch.object(
        f.e, "acquire", request
    ), patch.object(f.a.rio, "open") as reader:
        assert f.acquire("grid") == [p.name]
        reader.assert_called_once_with(p)
    p.write_bytes(b"changed")
    assert f.cached("/tiles/" + p.name, tmp_path) is None


def test_contact():
    p = f.sh.box(0, 0, 100, 100)
    for x, y, expected in [
        (100, 0, True),
        (100, 100, False),
        (100.01, 0, False),
        (95, 0, True),
        (94, 0, False),
    ]:
        assert b.contact(p, f.sh.box(x, y, x + 100, y + 100))["connected"] == expected


def test_blocks():
    packet = f.read(f.e.OUT / "finish.json")
    cards = f.read(f.e.CARDS)
    for pid, count, size, margin in [
        (f.BEN, 11, 57, -0.98046875),
        (f.POW, 8, 4, -9.1593017578125),
    ]:
        r = packet["blocks"][pid]
        (root,) = r["roots"]
        assert len(r["ledger"]) == count + 1 and len(r["layouts"]) == size
        assert r["parent"]["margin_m"] == margin
        assert str(abs(margin)) in " ".join(cards[pid]["block"])
        assert r["best"] == b.best(r["layouts"], root)
        for i, d in r["ledger"].items():
            assert set(d) == {"block", "reason", "contacts"}
            assert d["block"] in (pid, None)
            if i != root:
                assert d["reason"] and d["contacts"][root]["gap_m"] == 0
        for k, x in r["layouts"].items():
            lots = k.split("+")
            assert root in lots and len(lots) <= 5
            for i in set(lots) - {root}:
                assert (
                    r["ledger"][i]["block"] == pid
                    and r["ledger"][i]["contacts"][root]["connected"]
                )
            assert len(x["getting_there_km"]) == 7
            if x["status"] == "pending":
                assert pid == f.POW and "28148615201010000" in lots
                assert x["1m"]["missing"] == 933724 and x["3m"]["missing"] == 103744
            else:
                assert (
                    x["status"] == "measured" and x["margin_m"] == x["return_m"] - 150
                )
            assert not {"claim", "tier"} & x.keys()
        assert r["layouts"][r["best"]]["exposure"]["status"] == "computed"
    assert not re.search(
        "ownername|displaynam|mailing|grantee|holder_name|parcel_add|@",
        (f.e.OUT / "finish.json").read_text(),
        re.I,
    )
