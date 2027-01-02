"""Offline publication checks. Add --terrain to replay from the local OSM and GSI caches."""

from datetime import datetime
from urllib.parse import urlparse
import json
import sys

from snowrecon_r172 import data, sites, archive_controls, vector, offline, PIN, inp
from snowrecon_stale import changes
from snowrecon_dossiers import DOC, OUT, navigation
from check_snowrecon_privacy import check_r172, check_dossiers


def verify(d, cards):
    expected = sites()
    rows = d["rows"]
    assert len(rows) == 12 and rows.keys() == cards.keys() == expected.keys()
    # B71 lane 21 pre-registration d3dc84fcc. No new search sets.
    assert not {k[:8] for k in rows} & {"8cf7ac42", "8c53ee76", "f226383c", "e68a3285"}
    assert {x["town"] for x in rows.values()} == {
        "小樽市",
        "留寿都村",
        "伊達市",
        "赤井川村",
    }
    assert d["osm"] == PIN and d["rehearsal"] == dict(
        expected=archive_controls(),
        matched=[],
        stage="archive verification",
        ready=False,
    )
    for k, x in rows.items():
        assert all(x[name] == v for name, v in expected[k].items())
        assert x["stop"] == "local maximum" and 0 < x["length"] <= 5000
        card = cards[k]
        assert x["peak"] == card["peak"]
        if not x["peak"]:
            assert not card["photos"] and card["status"] == "unknown"
            continue
        peak = x["peak"]
        az, distance = vector(x["top"], peak["point"])
        assert abs(distance - peak["distance"]) < 1e-6 and distance <= 5000
        assert abs((az - x["bearing"] + 180) % 360 - 180) <= 45
        assert (
            peak["node"] == 12666147819
            and peak["name"] == "奥手稲山"
            and peak["elevation"] == 948.8
        )
        assert len(card["photos"]) == 2 and k.startswith("6ffb780b")
        for i, p in enumerate(card["photos"]):
            r = d["requests"][f"image{i}"]
            assert (
                r["http"] == 200 and r["sha256"] == p["sha256"] and p["url"] == r["url"]
            )
            assert (
                p["source"].startswith("https://commons.wikimedia.org/wiki/File:")
                and "Oku-Teine" in p["source"]
            )
            assert p["embed"] and p["credit"] and p["licence"] == "CC BY-SA 4.0"
            assert p["licenceUrl"] == "https://creativecommons.org/licenses/by-sa/4.0"
    assert sum(bool(x["peak"]) for x in rows.values()) == 1
    main = next(x for k, x in rows.items() if k.startswith("f7d3736202f7"))
    assert [main["median"], main["road"]] == [179.4794851945877, 256.86534506392366]
    assert (
        next(x["road"] for x in rows.values() if x.get("config") == "3555227")
        == 2155.870057157733
    )
    assert (
        next(x["road"] for k, x in rows.items() if k.startswith("6721e09"))
        == 1992.5262592543108
    )
    old = data("r171")
    assert (
        d["cells"]
        == dict(rusutsu=old["targets"][0]["liveHa"], total=old["totalHa"])
        == dict(rusutsu=130.88918684061107, total=6347.2748093493965)
    )
    assert len(d["requests"]) <= 60
    blocked = set()
    last = None
    for r in sorted(d["requests"].values(), key=lambda x: x["start"]):
        host = urlparse(r["url"]).hostname
        assert (
            host
            in {
                "commons.wikimedia.org",
                "thumb.wikimedia.org",
                "ja.wikipedia.org",
                "www.peakbagger.com",
                "www.summitpost.org",
                "www.flickr.com",
                "www.city.sapporo.jp",
            }
            - blocked
        )
        if r["http"] == 403:
            blocked.add(host)
        now = datetime.fromisoformat(r["start"])
        assert last is None or (now - last).total_seconds() >= 1
        last = now
    assert json.loads((OUT / "reports.json").read_text())["r172"] == "r172"
    directory = json.loads((OUT / "r172.json").read_text())
    targets = json.loads((OUT / "targets.json").read_text())["targets"]
    assert [x["plot"] for x in directory] == list(rows)
    for x in directory:
        k = x["plot"]
        assert x["id"] == k and x["geometry"]["coordinates"] == rows[k]["top"]
        assert targets[k] == (
            "r166" if rows[k]["status"] == "road review with penalty" else "otaru-r143"
        )
    page = DOC / "snowrecon_r172.html"
    assert page.read_text() == navigation(page, page.read_text())


def check():
    d = data("r172")
    verify(d, data("peaks_hokkaido"))
    assert changes(inp.R172) == []
    check_r172()
    check_dossiers()
    if "--terrain" in sys.argv:
        assert all(d[k] == v for k, v in offline().items())


if __name__ == "__main__":
    check()
    print("Run 172 · scope, controls, photos, receipts, navigation and privacy OK")
