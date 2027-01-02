"""Offline audit of Run 169 public response metadata and unchanged controls."""

import datetime, hashlib, json
from pathlib import Path
from snowrecon_r169_fetch import pins, read, classify_redirect, UNCAPTURED
import snowrecon_inputs as inp
from snowrecon_stale import changes


def verify(d):
    assert (
        hashlib.sha256(Path("scripts/snowrecon_moj2026.json").read_bytes()).hexdigest()
        == "74f239931a43e64bb6262ef663deb703a00838ab7b2474017899f29a17861f60"
    )
    assert d["archiveRequests"] == len(d["rows"]) == d["unavailable"] == 10
    assert d["scope"] == dict(
        region="Hokkaido",
        honshu=0,
        lane19Intersection=0,
        reason="No parcel geometry obtained",
    )
    assert (
        d["matched"]
        == d["newPins"]
        == d["newRoad"]
        == d["newDEM"]
        == d["redirectsFollowed"]
        == 0
    )
    assert (
        d["status"] == "unresolved"
        and d["census"] == "blocked"
        and d["terrain"] == "untested"
        and d["discretion"] == "not assessed"
    )
    earlier = read(inp.R168)
    prior = {x["file"]: x for x in earlier["rows"]}
    assert d["source"] == earlier["source"] and d["source"]["limitM"] == 1000
    assert d["totalHa"] == earlier["totalHa"] == 6347.2748093493965
    assert d["rows"][0]["liveHa"] == 130.88918684061107
    assert d["rows"][0]["id"] == "R169-01397"
    previous = None
    for pin, x in zip(pins(), d["rows"]):
        name = pin["url"].split("/")[-1]
        assert x["pin"] == pin and x["file"] == name and name.startswith("01")
        assert set(x) == {
            "id",
            "file",
            "pin",
            "town",
            "liveHa",
            "corridorHa",
            "band",
            "status",
            "reason",
            "attempts",
            "redirectTarget",
        }
        assert x["id"] == "R169-" + name[:5] and x["status"] == "unavailable"
        assert all(
            x[k] == prior[name][k] for k in ("town", "liveHa", "corridorHa", "band")
        )
        (r,) = x["attempts"]
        assert (
            r["http"] == 302
            and r["bytes"] == 0
            and r["sha256"] == hashlib.sha256(b"").hexdigest()
        )
        assert {"location", "contentLength", "redirectClass"} <= r.keys()
        assert x["redirectTarget"] == r["location"] == UNCAPTURED
        assert r["contentLength"] == UNCAPTURED
        assert (
            r["redirectClass"]
            == classify_redirect(pin["url"], r["location"])
            == "unknown"
        )
        assert r["free"] >= 5 * 2**30 + pin["bytes"]
        start = datetime.datetime.fromisoformat(r["start"])
        end = datetime.datetime.fromisoformat(r["end"])
        assert end >= start and (
            previous is None or (start - previous).total_seconds() >= 5
        )
        previous = end
    assert not any(
        s in json.dumps(d)
        for s in ("/Users/", "/private/", "/tmp/", ".cache/", "file://")
    )
    assert read(inp.R167)["frontier"][0]["crb"]["median"] == 55.71096128072058
    old = read(inp.R166)["roads"]
    assert (
        next(x for x in old if x.get("config") == "3555227")["road"]
        == 2155.870057157733
    )
    assert (
        next(x for x in old if x["id"].startswith("6721e09"))["road"]
        == 1992.5262592543108
    )


if __name__ == "__main__":
    from check_snowrecon_privacy import check_r169

    verify(read(inp.R169))
    check_r169()
    assert not changes(inp.R169)
    print(
        "Run 169 · ten ordered requests, pins, disk, controls, privacy and freshness OK"
    )
