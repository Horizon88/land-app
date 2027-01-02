"""A point inside the reported outline would prompt review, never prove a sale."""

import json
import shutil
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from shapely.geometry import Point, shape

from .search import D, R, load, save, session_agent


def locations(data):
    if isinstance(data, list):
        for v in data:
            yield from locations(v)
    if isinstance(data, dict):
        if "latitude" in data and "longitude" in data:
            try:
                yield (float(data["longitude"]), float(data["latitude"]))
            except (TypeError, ValueError):
                pass
        for v in data.values():
            yield from locations(v)


def run():
    p = D / "sale.json"
    assert not p.exists()
    key = load(R / "evidence.json")["options"][0]["id"]
    lots = {
        k: shape(v)
        for k, v in load(R.parents[1] / "eor123/locations.json")[key][
            "outlines"
        ].items()
    }
    assert len(lots) == 4
    pages = []
    with requests.Session() as s:
        s.trust_env = False
        s.headers.update({"User-Agent": session_agent})
        for url in [
            "https://rmlscentral.com/",
            "https://www.zillow.com/baker-county-or/land/",
        ]:
            free = shutil.disk_usage(".").free
            assert free >= 6 * 2**30
            row = {
                "url": url,
                "host": urlsplit(url).hostname,
                "utc": datetime.now(timezone.utc).isoformat(),
                "status": "error",
                "free": free,
                "bytes": 0,
                "retry_after": None,
                "lots": {k: "unknown" for k in lots},
            }
            pages.append(row)
            try:
                with s.get(
                    url, stream=True, timeout=(7, 18), allow_redirects=False
                ) as res:
                    row.update(
                        status=res.status_code,
                        retry_after=res.headers.get("Retry-After"),
                    )
                    if res.status_code == 200:
                        body = res.raw.read(3000001, decode_content=True)
                        row["bytes"] = len(body)
                        assert len(body) <= 3000000
                        pts = set()
                        for tag in BeautifulSoup(body, "html.parser").select(
                            'script[type="application/ld+json"],script[type="application/json"]'
                        ):
                            try:
                                pts.update(locations(json.loads(tag.get_text())))
                            except ValueError:
                                continue
                        row["point_count"] = len(pts)
                        for k, g in lots.items():
                            if any(g.covers(Point(x, y)) for x, y in pts):
                                row["lots"][k] = "point review"
            except (requests.RequestException, OSError) as exc:
                row["failure"] = type(exc).__name__
            save(p, pages)
