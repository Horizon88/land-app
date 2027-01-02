"""Explicit Run 171 public checks. No redirects or automatic retries."""

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.request import build_opener
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from snowrecon_r170_sources import CAT, DISTRICTS, PAGE, url, pins, now, NoRedirect

ROOT = Path.home() / ".cache/snowrecon/r171"
NOTICE = "https://aigid.jp/2026/12/3563/"


def sources():
    codes = [p["url"].split("/")[-1][:5] for p in pins()]
    assert len(codes) == 10 and codes[0] == "01397"
    return (
        [CAT + quote(" OR ".join(codes[i : i + 2])) for i in range(0, 10, 2)]
        + [PAGE]
        + [url(k) for k in DISTRICTS]
    )


def request(key, source):
    receipt = ROOT / (key + ".json")
    if receipt.exists():
        return json.loads(receipt.read_text())
    subprocess.run(["df", "-h", "/"], check=True)
    free = shutil.disk_usage("/").free
    if free < 6 * 2**30:
        raise RuntimeError("disk guard")
    r = dict(url=source, start=now(), free=free, http=None)
    with receipt.open("x") as out:
        try:
            try:
                response = build_opener(NoRedirect).open(source, timeout=40)
            except HTTPError as err:
                response = err
            with response:
                r.update(
                    http=response.code,
                    location=response.headers.get("Location"),
                    contentLength=response.headers.get("Content-Length"),
                    mime=response.headers.get_content_type(),
                )
                limit = (512 if source.endswith(".zip") else 8) * 2**20
                raw = response.read(limit)
                r.update(
                    size=len(raw),
                    sha256=hashlib.sha256(raw).hexdigest(),
                    limitReached=len(raw) == limit,
                )
                if response.code == 200 or key == "notice":
                    (ROOT / (key + ".private")).write_bytes(raw)
        except (URLError, OSError) as err:
            r["error"] = type(getattr(err, "reason", err)).__name__
        r["end"] = now()
        json.dump(r, out)
    print(key, r, flush=True)
    return r


def run(n):
    assert n in (1, 2, 3)
    if n == 1:
        request("notice", NOTICE)
    old = []
    for i in range(1, n):
        old.extend(json.loads((ROOT / f"{i}-{j}.json").read_text()) for j in range(10))
    if (
        old
        and time.time()
        - max(dt.datetime.fromisoformat(x["end"]).timestamp() for x in old)
        < 7200
    ):
        raise RuntimeError("too early")
    for j, source in enumerate(sources()):
        if any(x["url"] == source and x["http"] == 403 for x in old):
            path = ROOT / f"{n}-{j}.json"
            if not path.exists():
                path.write_text(
                    json.dumps(dict(url=source, http=None, end=now(), skip="prior 403"))
                )
            continue
        request(f"{n}-{j}", source)
        time.sleep(1)


if __name__ == "__main__":
    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    run(int(sys.argv[1]))


def photo_url(point):
    from urllib.parse import urlencode

    lon, lat = point
    return "https://commons.wikimedia.org/w/api.php?" + urlencode(
        dict(
            action="query",
            format="json",
            generator="geosearch",
            ggsnamespace=6,
            ggscoord=f"{lat}|{lon}",
            ggsradius=5000,
            ggslimit=50,
            prop="imageinfo|coordinates",
            iiprop="url|extmetadata",
            iiextmetadatafilter="ImageDescription|LicenseShortName|LicenseUrl|Artist",
        )
    )


def photos():
    os.umask(0o077)

    def load(name):
        return json.loads(Path(f"docs/snowrecon_{name}.json").read_text())

    points = {}
    for x in load("r166")["roads"]:
        points.setdefault(x["town"], x["point"])
    for x in load("snow_r141")["sites"].values():
        points.setdefault(x["town"], x["point"])
    for x in load("otaru_r143")["backup"]["rows"]:
        if x["town"] == "伊達市":
            points.setdefault(x["town"], x["paths"]["lift"][0])
    assert len(points) == 5
    for town, point in points.items():
        if request("photo-" + town, photo_url(point))["http"] == 403:
            break
        time.sleep(2)
