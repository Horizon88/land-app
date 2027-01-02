import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path("scripts").resolve()))
from check_snowrecon_story import safe

D = Path(__file__).parent
R = Path("docs/snowrecon_us/report-ready/baker-186")


def read(p):
    return json.loads(p.read_bytes())


def test_unknown_not_absence():
    peak = read(R / "peak.json")
    log = read(D / "sources.json")
    assert peak["photo_review"] == {"checked": log[-1]["utc"], "sources": log}
    assert any(v["matches"] is None for v in log)
    assert peak["status"] == "unknown" and peak["photos"] == []
    assert peak["peak"]["distance_m"] == 6119.8978753111305
    assert peak["peak"]["bearing_deg"] == 326.6059550705778
    assert "Columbia Hill" in peak["reason"] and peak["peak"]["elevation_m"] == 2603
    assert len(log) == 17 and all(
        v["finding"] and v["matches"] in (None, 0) for v in log
    )
    assert [v["source"] for v in log[:3]] == ["Peakbagger", "SummitPost", "USFS"]
    assert all(v["prior"] and v["status"] == 403 for v in log[:3])


def test_pacing_and_anonymous_cc():
    last = {}
    rows = read(D / "sources.json") + read(D / "sale.json")
    safe(rows)
    stopped = set()
    for row in rows:
        url = urlsplit(row["url"])
        host = url.hostname
        assert (
            url.scheme == "https"
            and not url.username
            and host == row["host"]
            and host not in stopped
        )
        q = parse_qs(url.query, keep_blank_values=True)
        assert set(q) <= {
            "keywords",
            "q",
            "format",
            "max",
            "affiliate",
            "query",
            "action",
            "prop",
            "iiprop",
            "iiurlwidth",
            "generator",
            "gcmtitle",
            "gcmtype",
            "gcmlimit",
            "gsrsearch",
            "gsrnamespace",
            "gsrlimit",
            "ggscoord",
            "ggsradius",
            "ggsnamespace",
            "ggslimit",
            "text",
            "license",
        }
        assert "login" not in url.path
        if "flickr" in host:
            assert host == "www.flickr.com" and url.path == "/search/"
            assert set(q) == {"text", "license"} and q["license"] == ["4,5,6,9,10"]
        if row["status"] in (401, 403, 499, 429):
            stopped.add(host)
        if not row.get("prior"):
            assert row["free"] >= 6 * 2**30
        t = datetime.fromisoformat(row["utc"])
        if host in last:
            assert (t - last[host]).total_seconds() >= 10
        last[host] = t
    assert "www.flickr.com" in last and "api.openverse.org" not in last
    assert all("county" not in h and "glorecords" not in h for h in last)


def test_sale():
    report = read(R / "evidence.json")
    assert report["outcome"] == "report_ready_with_stated_unknowns"
    assert report["sale_recheck"] == read(D / "sale.json")
    lots = report["options"][0]["id"].split("-")
    assert len(lots) == 4
    for page in report["sale_recheck"]:
        assert page["lots"] == dict.fromkeys(lots, "unknown")
