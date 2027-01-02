"""Run from repo root with PYTHONPATH=scripts. Only anonymous aggregates leave memory."""

import json, os, shutil, time, datetime as dt
from pathlib import Path
from urllib.parse import urlsplit
from collections import Counter
import requests

D = Path(__file__).resolve().parent
W = Path(".west/carbon125").resolve()
os.environ["SNOW_NEIGHBOUR_WORK"] = str(W)
import snowrecon_carbon116 as t
from snowrecon_carbon116 import sh, read, save, projected

old = read(Path("docs/snowrecon_us/carbon116/carbon.json"))
sources = old["sources"]
log = D / os.getenv("JOURNAL", "requests.json")
events = read(log) if log.exists() else []


def get(url, params=None, tag="page", retry=False, headers=None):
    host = urlsplit(url).hostname
    history = [
        e
        for name in ("requests", "ranges", "checks", "tree", "roadlog", "more")
        if (D / (name + ".json")).exists()
        for e in read(D / (name + ".json"))
    ]
    if any(
        e["url"] == url.split("?")[0] and e["status"] in (401, 403, 429, 503)
        for e in history
    ):
        raise RuntimeError("previously blocked source")
    for i in range(2 if retry else 1):
        free = shutil.disk_usage(".").free
        assert free >= 6 * 2**30 and sum(e["bytes"] for e in history) < 2**30 - 20000000
        if (
            sum(
                e["host"] == host and e["status"] in (429, 503) and e["attempt"] == 1
                for e in history
            )
            >= 2
        ):
            raise RuntimeError("host stopped")
        e = dict(
            host=host,
            url=url.split("?")[0],
            tag=tag,
            utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            attempt=i + 1,
            free=free,
            bytes=0,
            status="unavailable",
            retry_after=None,
        )
        try:
            r = requests.get(
                url,
                params=params,
                timeout=24,
                headers={
                    **(headers or {}),
                    "User-Agent": "SnowRecon/125 public land and winter access research",
                },
            )
            e.update(
                status=r.status_code,
                bytes=len(r.content),
                retry_after=r.headers.get("Retry-After"),
            )
        except requests.RequestException:
            if retry and i == 0:
                continue
            raise
        finally:
            events.append(e)
            save(log, events)
        if r.status_code in (429, 503) or r.status_code < 500 or not retry or i == 1:
            r.raise_for_status()
            return r


def api(url, params):
    x = get(
        url, params, "overlay", "fs.usda" in url or "arcgis" in url and "Permit" in url
    ).json()
    if "error" in x:
        raise ValueError(x["error"]["code"])
    return x


t.api = api


def land():
    W.mkdir(exist_ok=True)
    if not (W / "block").exists():
        t.block()
    t.layers()
    t.wy_service = lambda n: sources["wy" + str(n)]
    t.conservation()
    t.maps()
    t.affiliation()
    save(
        D / "operating.json",
        dict(areas=read(W / "affiliation"), flags=read(W / "block")["flags"]),
    )


if __name__ == "__main__":
    land()
