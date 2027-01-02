"""Anonymous, ordered public photo checks. Never fetch a prior denial."""

import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

session_agent = (
    "SnowRecon/21.27 public summit photo research (github.com/Horizon88/land-app)"
)
D = Path(__file__).resolve().parent
W = Path(".west/usac-scratch/ruth127")
R = Path("docs/snowrecon_us/report-ready/baker-186")
LOG = D / "sources.json"


def load(p):
    return json.loads(p.read_bytes())


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def plan():
    old = load(D.parent / "snowrecon_us_baker126/requests.json")
    for name in ["Peakbagger", "SummitPost", "USFS"]:
        v = next(v for v in old if v["tag"] == name + " Mount Ruth")
        assert v["status"] == 403
        yield {
            **{
                k: v[k]
                for k in ("host", "utc", "status", "url", "retry_after", "bytes")
            },
            "source": name,
            "prior": True,
            "matches": None,
        }
    phrase = '"Mount Ruth" Oregon'
    yield "USGS", "https://www.usgs.gov/search", {"keywords": phrase}
    yield (
        "USGS archive",
        "https://www.sciencebase.gov/catalog/items",
        {"q": phrase, "format": "json", "max": 50},
    )
    yield "BLM", "https://search.usa.gov/search", {"affiliate": "blm", "query": phrase}
    yield "Oregon", "https://www.oregon.gov/Pages/search-results.aspx", {"q": phrase}
    yield "Oregon digital", "https://oregondigital.org/catalog", {"q": phrase}
    lon, lat = load(R / "peak.json")["peak"]["point"]
    for source, params in [
        (
            "Commons category",
            {
                "generator": "categorymembers",
                "gcmtitle": "Category:Mount Ruth (Oregon)",
                "gcmtype": "file",
                "gcmlimit": 50,
            },
        ),
        (
            "Commons name",
            {
                "generator": "search",
                "gsrsearch": '"Mount Ruth" Oregon',
                "gsrnamespace": 6,
                "gsrlimit": 50,
            },
        ),
        (
            "Commons location",
            {
                "generator": "geosearch",
                "ggscoord": f"{lat}|{lon}",
                "ggsradius": 10000,
                "ggsnamespace": 6,
                "ggslimit": 100,
            },
        ),
    ]:
        yield (
            source,
            "https://commons.wikimedia.org/w/api.php",
            dict(
                action="query",
                format="json",
                prop="imageinfo",
                iiprop="url|extmetadata",
                iiurlwidth=480,
                **params,
            ),
        )
    for q in [
        '"Mount Ruth" Oregon',
        '"Mt Ruth" Elkhorns',
        '"Mount Ruth" Wallowa',
        '"Mount Ruth" Baker',
        '"Mount Ruth"',
        "Ruth Elkhorn Oregon",
    ]:
        yield (
            "Flickr CC " + q,
            "https://www.flickr.com/search/",
            {"text": q, "license": "4,5,6,9,10"},
        )


def run():
    W.mkdir(exist_ok=True)
    log = load(LOG) if LOG.exists() else []
    session = requests.Session()
    session.trust_env = False
    session.headers.update({"User-Agent": session_agent})
    for i, task in enumerate(plan()):
        if i < len(log):
            continue
        if isinstance(task, dict):
            log.append(task)
            save(LOG, log)
            continue
        name, url, params = task
        host = urlsplit(url).hostname
        previous = [r for r in log if r["host"] == host]
        assert not any(r["status"] in (401, 403, 499) for r in previous)
        stop = any(
            r["status"] in (429, "error")
            or isinstance(r["status"], int)
            and r["status"] >= 500
            for r in previous
        )
        if previous and not stop:
            time.sleep(
                max(
                    0,
                    10.2
                    - (
                        time.time()
                        - datetime.fromisoformat(previous[-1]["utc"]).timestamp()
                    ),
                )
            )
        free = shutil.disk_usage(".").free
        assert free >= 6 * 2**30
        row = {
            "source": name,
            "url": requests.Request("GET", url, params=params).prepare().url,
            "host": host,
            "utc": datetime.now(timezone.utc).isoformat(),
            "bytes": 0,
            "free": free,
            "status": "stopped" if stop else "error",
            "matches": None,
            "retry_after": None,
        }
        log.append(row)
        if not stop:
            try:
                with session.get(
                    row["url"], stream=True, timeout=(7, 18), allow_redirects=False
                ) as res:
                    row.update(
                        status=res.status_code,
                        retry_after=res.headers.get("Retry-After"),
                    )
                    if res.status_code == 200:
                        raw = res.raw.read(5000001, decode_content=True)
                        row["bytes"] = len(raw)
                        assert len(raw) <= 5000000
                        (W / str(i)).write_bytes(raw)
                    elif res.is_redirect:
                        print("redirect", res.headers["Location"].split("?")[0])
            except (requests.RequestException, OSError) as ex:
                row["failure"] = type(ex).__name__
        save(LOG, log)
        print(i, name, row["status"], row["bytes"])


if __name__ == "__main__":
    run()


def review():
    """Classify only the inspected responses. Never infer absence from a shell or an error."""
    from bs4 import BeautifulSoup

    log = load(LOG)
    assert len(log) == 17
    for i, r in enumerate(log):
        if r.get("prior"):
            r["finding"] = "Prior denial retained. No retry."
        elif i == 3:
            r["finding"] = "Redirect to search without the query"
        elif i == 4:
            assert load(W / str(i))["total"] == 0
            r.update(matches=0, finding="No ScienceBase results")
        elif i == 5:
            r["finding"] = "Accepted request without a completed search result"
        elif i == 6:
            assert (
                "Mount Ruth"
                not in BeautifulSoup(
                    (W / str(i)).read_bytes(), "html.parser"
                ).get_text()
            )
            r["finding"] = "Search shell only"
        elif i == 7:
            r["finding"] = "Redirect to challenge. Stopped."
        elif i in (8, 9):
            assert load(W / str(i)) == {"batchcomplete": ""}
            r.update(matches=0, finding="No file returned")
        elif i == 10:
            raw = load(W / str(i))
            assert (
                len(raw["query"]["pages"]) == 28
                and "ruth" not in str(raw).lower()
                and "continue" not in raw
            )
            r.update(
                matches=0, finding="28 files within 10 km. None identified Mount Ruth."
            )
        elif i == 15:
            raw = (W / str(i)).read_text()
            assert (
                "Rainier from First Burroughs Mountain" in raw
                and "Sunrise view of Mount Rainier" in raw
            )
            r.update(
                matches=0, finding="Both results describe Mount Rainier in Washington."
            )
        else:
            assert (
                "no matches for"
                in BeautifulSoup((W / str(i)).read_bytes(), "html.parser").get_text()
            )
            r.update(matches=0, finding="No results on public CC page")
    save(LOG, log)


def publish():
    log = load(LOG)
    assert all("finding" in r for r in log)
    peak = load(R / "peak.json")
    assert (
        peak["status"] == "unknown"
        and not peak["photos"]
        and any(v["matches"] is None for v in log)
    )
    peak["photo_review"] = {"checked": log[-1]["utc"], "sources": log}
    save(R / "peak.json", peak)
    p = R / "evidence.json"
    report = load(p)
    report["peak"] = peak
    report["sale_recheck"] = load(D / "sale.json")
    p.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n")
