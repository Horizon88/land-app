from pathlib import Path
import importlib.util as util
import time, requests, json, threading
from urllib.parse import urlsplit
from unittest.mock import patch
from contextlib import contextmanager
from email.utils import parsedate_to_datetime

spec = util.spec_from_file_location("meter120", "data/ut118/meter118.py")
m = util.module_from_spec(spec)
spec.loader.exec_module(m)
m.D = Path("data/ut120")
m.W = Path(".west/ut120-scratch")
m.marker = ".lane-UsaD120"
m.shared.extend([Path(".west/ut118-scratch"), Path(".west/ut119-scratch")])
send = requests.Session.request
lock = threading.Lock()


def wait(value):
    try:
        return max(60, int(value))
    except (TypeError, ValueError):
        try:
            return max(60, parsedate_to_datetime(value).timestamp() - time.time())
        except Exception:
            return 60


def request(session, method, url, **kw):
    with lock:
        book = m.load("disk")
        host = urlsplit(url).hostname
        history = [x for x in book["requests"] if x["host"] == host]
        if (
            any(x["status"] in (401, 403) for x in history)
            or sum(x["status"] == 429 for x in history) >= 2
        ):
            raise RuntimeError("host stopped")
        if history:
            last = history[-1]
            time.sleep(
                max(
                    0,
                    last["at"]
                    + max(last.get("pause", 0), 2 if "arcgis.com" in host else 0)
                    - time.time(),
                )
            )
        params = kw.get("params") or kw.get("data") or {}
        tile = "Range" in (kw.get("headers") or {})
        rec = dict(
            host=host,
            at=time.time(),
            kind="native" if tile else "metadata",
            bytes=0,
            status="network error",
            **m.stamp()
        )
        if isinstance(params, dict) and "geometry" in params and "Parcels_" in url:
            extent = params["geometry"]
            if params.get("geometryType") == "esriGeometryPolyline":
                xy = [point for line in json.loads(extent)["paths"] for point in line]
                extent = [
                    min(x for x, y in xy),
                    min(y for x, y in xy),
                    max(x for x, y in xy),
                    max(y for x, y in xy),
                ]
            else:
                extent = list(map(float, extent.split(",")))
            rec.update(
                kind="SGID",
                extent=extent,
                epsg=params["inSR"],
                county=url.split("Parcels_")[1].split("/")[0],
            )
        limit = min((1 << 30) - book["bytes"], 32 << 20)
        if rec["free_kib"] < 6 * 2**20 or limit <= 0:
            raise RuntimeError("queued_disk")
        book["requests"].append(rec)
        try:
            kw.update(stream=True, timeout=45, allow_redirects=False)
            with send(session, method, url, **kw) as r:
                rec["status"] = r.status_code
                data = r.raw.read(limit, decode_content=True)
                rec["bytes"] = max(len(data), r.raw.tell())
                if rec["bytes"] >= limit:
                    raise ValueError("meter limit")
                r._content = data
                r._content_consumed = True
                if data.startswith(b"{"):
                    rec["status"] = r.json().get("error", {}).get("code", r.status_code)
                if rec["status"] == 429:
                    rec["pause"] = (
                        wait(r.headers.get("Retry-After")) + time.time() - rec["at"]
                    )
                if rec["status"] not in (200, 206) or tile and rec["status"] != 206:
                    raise ValueError("service error")
                return r
        finally:
            book["bytes"] += rec["bytes"]
            m.save("disk", book)


def metered():
    return patch.object(requests.Session, "request", request)


if __name__ == "__main__":
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
    old = json.load(open("data/ut119/population.json"))
    ext = json.load(open("data/ut119/extensions.json"))
    assert all(not v["candidate"] for v in old.values()) and all(
        v["status"] in ("centroid_only", "no_layout") for v in ext.values()
    )
    m.save(
        "prior",
        dict(
            result="v21.19: no terrain-clear extension",
            originals=len(old),
            checked=len(ext),
            centroid_only=sum(v["status"] == "centroid_only" for v in ext.values()),
            terrain_clear=0,
        ),
    )
    m.cleanup("Part 0")
