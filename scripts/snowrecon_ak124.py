"""Serial USGS Alaska retry and alternate work-unit audit."""

import json
import time
import hashlib
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch
import xml.etree.ElementTree as ET

import requests
import snowrecon_ak123 as old
from snowrecon_ak123 import p, read, save

D = old.D.parent / "snowrecon_us_ak124"
W = Path("/tmp/sra124-UsaA")
AWS = "https://usgs-lidar-public.s3.us-west-2.amazonaws.com/"
DGGS = "https://elevation.alaska.gov/"
AGENT = "SnowRecon/21.24 (public lidar validation; github.com/Horizon88/land-app)"
M = 2**20
THROTTLE = {429, 503}
AUTH = {401, 403, 499}


def utc():
    return datetime.now(timezone.utc)


def retry_seconds(value, now):
    if not value:
        return 0
    if value.isdigit():
        return int(value)
    return max(0, (parsedate_to_datetime(value) - now).total_seconds())


def delay(retry, k):
    return max(120, retry) * 2**k


def first_time():
    last = next(v for v in reversed(old.history(old.D)) if v.get("status") == 429)
    t = datetime.fromisoformat(last["utc"])
    return max(
        t + timedelta(seconds=max(1800, last["retry_after"])),
        t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1),
    )


def wait(until):
    while (left := (until - utc()).total_seconds()) > 0:
        print("Waiting until", until, flush=True)
        time.sleep(left + 0.2)


def schedule(events, host, tile):
    calls = [x for x in events if x.get("host") == host]
    if any(x["status"] in AUTH for x in calls):
        raise OSError("host requires authorization")
    limited = [x for x in calls if x["status"] in THROTTLE]
    if len({x["tile"] for x in limited}) >= 2:
        raise OSError("two throttled tiles")
    if sum(x["tile"] == tile for x in limited) >= 3:
        raise OSError("retry limit")
    return max(
        (
            datetime.fromisoformat(x["end"]) + timedelta(seconds=x["wait_s"])
            for x in limited
        ),
        default=None,
    )


def get(tile, kind, url, cap, params=None, data=None):
    host = urlsplit(url).hostname
    log = old.history(D)
    until = schedule(log, host, tile)
    if until:
        wait(until)
    previous = [x for x in log if x.get("host") == host and x["tile"] == tile]
    if kind == "LPC" and len(previous) >= 3:
        raise OSError("attempt limit")
    if sum(x.get("bytes", 0) for x in log) + cap > 2 * p.GiB:
        raise RuntimeError("meter")
    p.guard()
    event = dict(
        **p.desk.df(),
        host=host,
        tile=tile,
        kind=kind,
        url=url,
        bytes=0,
        status="transport error",
        retry_after=None,
        wait_s=0,
    )
    assert event["free"] >= 6 * p.GiB
    print(event["utc"], kind, tile, flush=True)
    try:
        with requests.Session() as session:
            session.trust_env = False
            with session.request(
                "POST" if data else "GET",
                url,
                headers={"User-Agent": AGENT, "Accept-Encoding": "identity"},
                params=params,
                data=data,
                stream=True,
                timeout=(15, 100),
                allow_redirects=False,
            ) as resp:
                event.update(
                    status=resp.status_code, retry_after=resp.headers.get("Retry-After")
                )
                if resp.status_code in THROTTLE:
                    k = sum(x["status"] in THROTTLE for x in previous)
                    event["wait_s"] = delay(
                        retry_seconds(event["retry_after"], utc()), k
                    )
                if resp.status_code != 200:
                    raise OSError(f"HTTP {resp.status_code}")
                body = bytearray()
                for part in resp.iter_content(256 * 1024):
                    event["bytes"] += len(part)
                    if event["bytes"] > cap:
                        raise OSError("size limit")
                    body.extend(part)
                return bytes(body)
    finally:
        event.update(end=utc().isoformat())
        with patch.object(p.desk, "D", D):
            p.desk.log(**event)
        print(event["status"], event["bytes"], flush=True)


def controls_ok(same_project, controls):
    if same_project:
        return True
    return (
        len(
            {
                c["id"]
                for c in controls
                if abs(c["vertical_delta_m"]) <= 0.5
                and abs(c["return_delta_m"]) <= 0.5
                and c["steep_unchanged"]
            }
        )
        >= 2
    )


def store(path, blob):
    p.guard()
    path.write_bytes(blob)
    return dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())


def control(r):
    blob = get(r["tile"], "OPR", r["control"], 32 * M)
    r["opr"] = store(W / "native.tif", blob)


def start():
    D.mkdir(exist_ok=True)
    if not W.exists():
        p.stage("start")


def blank():
    return [
        dict(
            r,
            checks=dict.fromkeys(["class_2", "density", "raw", "aligned"]),
            sources={},
            status="pending",
        )
        for r in old.queue()
    ]


def lpc():
    wait(first_time())
    start()
    target = D / "tiles.json"
    rows = read(target) if target.exists() else blank()
    for r in rows:
        prior = [e for e in old.history(D) if e.get("kind") == "LPC"]
        limited = [e for e in prior if e["status"] in THROTTLE]
        if len(limited) >= 2 and r["status"] == "pending":
            break
        retry = any(e["tile"] == r["tile"] for e in limited)
        if "LPC" in r["sources"] and not (retry and r["status"] == "pending"):
            continue
        key = r["tile"]
        record = r["sources"]["LPC"] = dict(
            project=r["url"].split("Projects/")[1].split("/LAZ/")[0]
        )
        try:
            path = W / "local.laz"
            if not path.exists():
                content = get(key, "LPC", r["url"], r["bytes_expected"])
                if len(content) != r["bytes_expected"]:
                    raise OSError("partial transfer")
                record.update(store(path, content))
                del content
            else:
                assert path.stat().st_size == r["bytes_expected"]
                record.update(
                    bytes=path.stat().st_size,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                )
            if not (W / "native.tif").exists():
                control(r)
            else:
                r["opr"] = dict(
                    bytes=(W / "native.tif").stat().st_size,
                    sha256=hashlib.sha256((W / "native.tif").read_bytes()).hexdigest(),
                )
            old.verify(r)
            record.update(outcome=r["status"])
        except OSError as e:
            record["outcome"] = str(e) if type(e) is OSError else type(e).__name__
            r["status"] = "pending"
        save(target, rows)
        p.stage(key + " LPC " + record["outcome"])
        if record["outcome"] in ("HTTP 429", "HTTP 503") and not limited:
            return lpc()
        if r != rows[-1]:
            time.sleep(3)


def run(fn):
    with patch.object(p, "D", D), patch.object(p, "W", W), patch.object(old, "W", W):
        fn()


def windows():
    from pyproj import Transformer
    import shapely as sh

    tr = Transformer.from_crs(26906, 4326, always_xy=True)
    for r in read(D / "tiles.json"):
        if r["status"] != "pending":
            continue
        centers = old.samples(r["fit"])
        bounds = tr.transform_bounds(
            *(centers.min(axis=0) - 11), *(centers.max(axis=0) + 11)
        )
        yield r, sh.box(*bounds)


def inventory():
    import shapely as sh

    events = old.history(D)
    assert (
        len([x for x in events if x.get("kind") == "LPC" and x["status"] in THROTTLE])
        >= 2
    )
    out = {}
    target = D / "index.json"
    for prefix in ("AK", "Anchorage"):
        try:
            data = get(
                "index",
                "EPT prefixes",
                AWS,
                4 * M,
                params={"list-type": 2, "prefix": prefix, "delimiter": "/"},
            )
            root = ET.fromstring(data)
            out[prefix] = dict(
                prefixes=[
                    v.text for v in root.findall(".//{*}CommonPrefixes/{*}Prefix")
                ],
                truncated=root.findtext("{*}IsTruncated"),
            )
        except OSError as e:
            out[prefix] = str(e) if type(e) is OSError else type(e).__name__
        print(out[prefix], flush=True)
        save(target, out)
    url = read(Path("data/snowrecon_us_lidar_ept/sources.json"))["portals"]["index"][
        "url"
    ]
    try:
        data = get("index", "EPT boundaries", url, 64 * M)
        catalog = json.loads(data)["features"]
        hits = {r["tile"]: [] for r, g in windows()}
        boxes = list(windows())
        for f in catalog:
            if not f.get("geometry"):
                continue
            g = sh.geometry.shape(f["geometry"])
            for r, box in boxes:
                if g.intersects(box):
                    hits[r["tile"]].append(f.get("properties", {}))
        print(str(hits)[:1800], flush=True)
        save(W / "hits", hits)
        out["boundaries"] = dict(
            url=url,
            sha256=hashlib.sha256(data).hexdigest(),
            features=len(catalog),
            hits={k: len(v) for k, v in hits.items()},
        )
    except OSError as e:
        out["boundaries"] = str(e) if type(e) is OSError else type(e).__name__
    save(target, out)


def portal():
    import shapely as sh

    out = {}
    for r, box in windows():
        key = r["tile"]
        try:
            matches = json.loads(
                get(
                    key,
                    "DGGS spatial query",
                    DGGS + "query.json",
                    4 * M,
                    data={"geojson": json.dumps(sh.geometry.mapping(box))},
                )
            )
            out[key] = dict(
                bounds=list(box.bounds),
                datasets=[
                    {
                        k: t[k]
                        for k in [
                            "project_id",
                            "dataset_id",
                            "project_name",
                            "dataset_name",
                            "files",
                            "bytes",
                        ]
                    }
                    for t in matches
                ],
            )
            print(
                key,
                [
                    (v["dataset_id"], v["project_name"], v["dataset_name"])
                    for v in matches
                ],
                flush=True,
            )
        except OSError as e:
            out[key] = str(e) if type(e) is OSError else type(e).__name__
        save(D / "portal.json", out)


def ept():
    import subprocess
    import numpy as np
    from pyproj import Transformer

    rows = read(D / "tiles.json")
    (r,) = [v for v in rows if v["status"] == "pending"]
    key = r["tile"]
    project = r["sources"]["LPC"]["project"].split("/")[-1]
    (hit,) = [h for h in read(W / "hits")[key] if h["name"] == project]
    prefix = AWS + project + "/"

    def cached(rel):
        path = W / rel.split("/")[-1]
        if not path.exists():
            store(path, get(key, "EPT " + rel, prefix + rel, 32 * M))
        return path

    meta = read(cached("ept.json"))
    assert (
        meta["srs"]["horizontal"] == "3857"
        and meta["dataType"] == "laszip"
        and meta["points"] == hit["count"]
    )
    manifest = read(cached("ept-sources/manifest.json"))
    (src,) = [s for s in manifest if s["path"].endswith(r["url"].split("/LPC")[1])]
    assert src["inserted"]
    tr = Transformer.from_crs(26906, 3857, always_xy=True)
    centers = old.samples(r["fit"])
    x, y, X, Y = tr.transform_bounds(
        *(centers.min(axis=0) - 12), *(centers.max(axis=0) + 12)
    )

    def touches(b):
        return b[0] <= X and b[1] <= Y and b[3] >= x and b[4] >= y

    assert [s for s in manifest if touches(s["bounds"])] == [src]
    details = dict(
        project=project,
        manifest_path=src["path"],
        manifest_points=src["points"],
        url=prefix + "ept.json",
        bounds_3857=[x, y, X, Y],
        source_bounds=src["bounds"],
        same_project=src["path"].endswith(r["url"].split("/LPC")[1]),
        nodes={},
    )

    def hierarchy(k):
        page = read(cached("ept-hierarchy/" + k + ".json"))
        for node, count in page.items():
            d, i, j, z = map(int, node.split("-"))
            b = meta["bounds"]
            width = (b[3] - b[0]) / 2**d
            lo = [b[c] + v * width for c, v in enumerate([i, j, z])]
            if touches(lo + [v + width for v in lo]):
                if count == -1:
                    assert node != k
                    hierarchy(node)
                elif count > 0:
                    details["nodes"][node] = count

    hierarchy("0-0-0-0")
    print(details, flush=True)
    cloud = []
    for node in details["nodes"]:
        csv = W / (node + ".csv")
        if not csv.exists():
            path = cached("ept-data/" + node + ".laz")
            pipe = [
                str(path),
                dict(type="filters.crop", bounds=f"([{x},{X}],[{y},{Y}])"),
                dict(type="filters.expression", expression="Classification == 2"),
                dict(
                    type="writers.text",
                    filename=str(csv),
                    order="X,Y,Z,Classification",
                    keep_unspecified=False,
                    precision=8,
                ),
            ]
            p.guard()
            subprocess.run(
                [old.lpc.PDAL, "pipeline", "--stdin"],
                input=json.dumps(pipe).encode(),
                check=True,
            )
            path.unlink()
        if len(csv.read_text().splitlines()) > 1:
            cloud.append(np.loadtxt(csv, delimiter=",", skiprows=1).reshape(-1, 4))
    pts = np.vstack(cloud) if cloud else np.empty((0, 4))
    assert np.all(pts[:, 3] == 2)
    if len(pts):
        details["z_range_m"] = [float(pts[:, 2].min()), float(pts[:, 2].max())]
        print(details["z_range_m"], flush=True)
        assert (
            src["bounds"][2] - 0.01
            <= pts[:, 2].min()
            <= pts[:, 2].max()
            <= src["bounds"][5] + 0.01
        )
        pts[:, 0], pts[:, 1] = tr.transform(*pts[:, :2].T, direction="INVERSE")
    if not (W / "native.tif").exists():
        control(r)
    blob = (W / "native.tif").read_bytes()
    r["opr"] = dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
    if not controls_ok(details["same_project"], []):
        raise ValueError("Different project requires two independent controls")
    with patch.object(old, "ground", return_value=pts):
        old.verify(r)
    r["sources"]["EPT"] = dict(details, outcome=r["status"])
    save(D / "tiles.json", rows)


def collect():
    lpc()
    pending = list(windows())
    if not pending:
        return
    limited = [
        x for x in old.history(D) if x.get("kind") == "LPC" and x["status"] in THROTTLE
    ]
    if len(limited) < 2:
        return
    inventory()
    hits = read(W / "hits") if (W / "hits").exists() else {}
    if len(pending) == 1:
        r = pending[0][0]
        project = r["sources"]["LPC"]["project"].split("/")[-1]
        if any(t["name"] == project for t in hits.get(r["tile"], [])):
            ept()
            result = next(
                x["status"] for x in read(D / "tiles.json") if x["tile"] == r["tile"]
            )
            p.stage(r["tile"] + " EPT " + result)
            return
    portal()
    p.stage("DGGS catalogue")


if __name__ == "__main__":
    run(collect)
