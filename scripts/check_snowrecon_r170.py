"""Verify against pinned controls without any requests or local caches."""

from datetime import datetime
import json
from snowrecon_r170 import inp, read, held, LANE
from snowrecon_r170_sources import DISTRICTS, PAGE, url, CAT, pins
from check_snowrecon_r169 import verify as verify_previous
from snowrecon_stale import changes


def verify(d):
    old = read(inp.R169)
    verify_previous(old)
    assert (
        d["source"] == old["source"]
        and d["totalHa"] == old["totalHa"] == 6347.2748093493965
    )
    assert d["rows"][0]["liveHa"] == 130.88918684061107
    assert d["scope"] == dict(
        region="Hokkaido",
        lane19=LANE,
        sha256="2bd7e386d48b1e5cf4fcf1f50ee013f0beac92544c5c4047eb02a9cf8637b2c2",
        honshuReference=131895,
        intersection=0,
        newGeometry=0,
    )
    assert (
        d["status"] == "unresolved"
        and d["terrain"] == "untested"
        and d["census"] == "blocked"
        and d["discretion"] == "not assessed"
    )
    assert d["archiveChecks"] == d["catalogueReads"] == len(d["rows"]) == 10
    assert (
        d["newRoad"]
        == d["newDEM"]
        == d["redirectsFollowed"]
        == d["archiveDownloads"]
        == 0
    )
    previous = None
    receipts = []
    for r, before, p in zip(d["rows"], old["rows"], pins()):
        a, c = r["archive"], r["catalogue"]
        assert (
            r["pin"] == p
            and r["status"] == "unavailable"
            and r["id"] == "R170-" + r["file"][:5]
        )
        assert all(
            r[k] == before[k] for k in ("town", "file", "band", "liveHa", "corridorHa")
        )
        assert not set(r).intersection(
            {"lots", "lot_count", "members", "base", "score"}
        )
        assert (
            a["url"] == p["url"]
            and a["http"] == 302
            and a["location"] == "https://aigid.jp/2026/12/3563/"
        )
        assert a["contentLength"] == "0" and a["redirectClass"] == "different host"
        assert c["url"] == CAT + r["file"][:5] and c["http"] == 503
        if previous:
            assert (datetime.fromisoformat(a["start"]) - previous).total_seconds() >= 5
        previous = datetime.fromisoformat(a["end"])
        receipts.extend([a, c])
    f = d["forest"]
    assert f["page"]["url"] == PAGE and f["page"]["http"] == 503
    receipts.append(f["page"])
    assert len(f["districts"]) + 1 == d["forestRequests"] == 5
    for k in DISTRICTS:
        r = f["districts"][k]
        assert r["url"] == url(k) and r["http"] is None and r["error"] == "gaierror"
        receipts.append(r)
    assert len({r["url"] for r in receipts}) == 25
    for r in receipts:
        assert not r.get("zip") and r["free"] >= 6 * 2**30
        assert datetime.fromisoformat(r["end"]) >= datetime.fromisoformat(r["start"])
    assert f["towns"] == held() and f["released"] == 0
    assert f["held"] == sum(t["held"] for t in f["towns"]) == 293962
    assert not any(
        s in json.dumps(d)
        for s in ("/Users/", "/private/", "/tmp/", ".cache/", "file://")
    )


if __name__ == "__main__":
    from check_snowrecon_privacy import check_r170

    verify(read(inp.R170))
    check_r170()
    assert not changes(inp.R170)
    print("Run 170 · 25 public receipts, 16 holds, controls, freshness and privacy OK")
