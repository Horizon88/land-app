"""Run existing native measurement and exact-identity checks. GET-only source adapter."""

import sys, threading, requests, re, shutil
from unittest.mock import patch
from snowrecon_field97 import f, a, b, D, W, r, read, save, sh, transform
from types import SimpleNamespace

n = f.n
r.LOG = D / "native-requests.json"
r.log = (
    read(r.LOG)
    if r.LOG.exists()
    else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
)
lock = threading.Lock()


def chunk(method, url, headers, count, expected):
    assert method == "GET" and count
    with lock:
        if r.log["reserved"] + count > r.budget:
            raise RuntimeError("2 GiB")
        r.log["reserved"] += count
        item = dict(
            method="GET",
            url=url,
            date=r.DAY,
            free_bytes=r.guard(),
            source="USGS native",
            range=headers["Range"],
            http=None,
        )
        r.log["requests"].append(item)
    try:
        with requests.get(
            url, headers=headers, stream=True, allow_redirects=False, timeout=45
        ) as response:
            item["http"] = response.status_code
            content = response.headers.get("Content-Range", "")
            if response.status_code != 206 or (expected and content != expected):
                raise OSError(str(response.status_code))
            body = response.raw.read(count)
            if len(body) != count:
                raise OSError("short read")
            item["bytes"] = count
            return response.headers, body
    finally:
        with lock:
            save(r.LOG, r.log)


def size(url, **kw):
    headers, _ = chunk("GET", url, {"Range": "bytes=0-0"}, 1, None)
    return SimpleNamespace(
        raise_for_status=lambda: None,
        headers={"Content-Length": headers["Content-Range"].split("/")[-1]},
    )


def one(k, job, x):
    epsg, p, inv = f.gate.rt.project(job)
    g = transform(inv, p.buffer(500).envelope)
    file = W / (k + ".json")
    if not file.exists():
        d = r.data(
            "USGS TNM",
            f.gate.rt.TNM,
            dict(
                bbox=",".join(map(str, g.bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        )
        if d is None or d.get("total") != len(d["items"]):
            raise OSError("incomplete TNM")
        save(file, sorted({v["downloadURL"] for v in d["items"]}))
    products = x["products"] = read(file)
    if not products:
        return "pending_lidar · no native product"
    eligible = [u for u in products if not re.search(r"Phase[_ ]?6|QL2", u, re.I)]
    if not eligible:
        return "pending_lidar · two controls unavailable"
    assert all(u.startswith("https://prd-tnm.s3.amazonaws.com/") for u in eligible)
    if not (W / (k + ".info")).exists():
        if r.guard() - p.envelope.area * 6 < 6 * 2**30:
            raise RuntimeError("disk reserve")
        save(file, eligible)
        with patch.object(requests, "head", size), patch.object(
            n.audit, "fetch_range", chunk
        ):
            b.window(k)
    info = read(W / (k + ".info"))
    x["identity"] = checks = read(W / (k + ".identity"))
    assert checks and all(
        t["different"] == 0 and t["resolution_m"] == 1 for t in checks
    )
    x["native"] = info
    if info["missing"]:
        return "pending_lidar · native holes"
    target = W / "results" / k
    if not target.exists():
        b.idaho.b.replay((k, dict(x, extension=False, county=k), job["geometry"]))
    raw = x["measurement"] = read(target)
    if raw["missing"]:
        return "pending_lidar · native holes"
    if raw["line"]:
        z, t, _ = b.idaho.b.grid(k)
        line = transform(n.w.projector(job["lon"])[0], sh.LineString(raw["line"]))
        mask = n.audit.geometry_mask([p], z.shape, t, invert=True)
        x["exposure"] = a.e.exposure(z, t, mask, line)
    boundary = read(D / "boundary.json")
    return f.gate.decision(
        b.raw_inputs(raw),
        x["fit"],
        native_verified=True,
        lots=[boundary[i]["sources"] for i in x["lots"]],
        cat_clear=raw["cat_clear"],
        descent_clear=raw["return_line_clear"],
        land=x["land"],
    )


def run():
    b.W = b.idaho.b.W = b.rb.W = n.WORK = n.audit.WORK = a.e.WORK = W
    b.rb.disk = a.e.guard = n.guard = n.audit.guard = b.idaho.b.disk = r.guard
    (W / "results").mkdir(exist_ok=True)
    (W / "bytes").write_text("0")
    jobs = read(W / "jobs")
    outcomes = {}
    for key, x in read(W / "layouts").items():
        if "grid" not in x:
            continue
        k = x["grid"]
        print(k, flush=True)
        try:
            x["reason"] = one(k, jobs[k], x)
        except OSError as exc:
            x["reason"] = "pending_lidar · " + type(exc).__name__
        finally:
            shutil.rmtree(W / ("tiles-" + k), ignore_errors=True)
        outcomes[key] = x
        print(x["reason"], flush=True)
        save(W / "measured", outcomes)


if __name__ == "__main__":
    run()
