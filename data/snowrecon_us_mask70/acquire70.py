"""Spatial discovery only on published R0 polygons. Attributes are allowlisted."""

from mask70 import D, W, read, save, sh, transform, project, windows
import requests, subprocess, threading, json, os, fcntl, time
from concurrent.futures import ThreadPoolExecutor
from snowrecon_ak_matsu_land import geometry
from snowrecon_nv_sweep import SERVICE

AK = read("data/snowrecon_ak_blocks/sources.json")
MASK = {
    f["properties"]["range"]: sh.geometry.shape(f["geometry"])
    for f in read(D / "mask.geojson")["features"]
}
B = ["anchorage", "kenai", "matsu"]
lock = threading.Lock()


def charge(n):
    with lock, (W / "bytes").open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        v = int(f.read() or 0) + n
        if v >= 2**31:
            raise RuntimeError("byte ceiling")
        f.seek(0)
        f.truncate()
        f.write(str(v))
        f.flush()


def get(url, **kw):
    free = int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
    assert free >= 5 * 2**20
    with (W / "df").open("a") as f:
        print(free, file=f)
    with requests.get(url, stream=True, timeout=65, **kw) as r:
        buf = bytearray()
        for part in r.iter_content(65536):
            charge(len(part))
            buf.extend(part)
        r._content = bytes(buf)
        r._content_consumed = True
        r.raise_for_status()
        return r


def query(url, **params):
    d = get(url + "/query", params=dict(f="json", **params)).json()
    if "error" in d:
        raise ValueError(str(d["error"].get("code")))
    return d


def source(name):
    if name in B:
        return AK[name]["url"], list(AK[name]["fields"])[0] + (
            {"kenai": ",OWN_TYPE_1", "matsu": ",GENOWN"}.get(name, "")
        )
    if name == "sma":
        return AK[name], "ADMIN_AGENCY_CODE"
    return SERVICE, "APN,County"


def area(name):
    return MASK["Southcentral" if name in B + ["sma"] else name]


def collect(name):
    url, fields = source(name)
    mask = area(name)
    folder = W / name
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / "ids"
    if not path.exists():
        ids = set()
        for p in sh.get_parts(mask):
            d = query(
                url,
                where="1=1",
                returnIdsOnly="true",
                inSR=4326,
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, p.bounds)),
                spatialRel="esriSpatialRelIntersects",
            )
            ids.update(d["objectIds"] or [])
        save(path, sorted(ids))
    ids = read(path)
    print(name, len(ids), flush=True)
    step = 25 if name == "sma" else 90
    for j in range(0, len(ids), step):
        dst = folder / str(j)
        if dst.exists():
            continue
        chunk = ids[j : j + step]
        d = query(
            url,
            objectIds=",".join(map(str, chunk)),
            outFields=fields,
            returnGeometry="true",
            outSR=4326,
            geometryPrecision=9,
        )
        assert not d.get("exceededTransferLimit") and len(d["features"]) == len(chunk)
        rows = []
        for v in d["features"]:
            if not v.get("geometry"):
                continue
            p = sh.make_valid(geometry(v["geometry"]))
            if p.is_empty or not p.intersects(mask):
                continue
            a = {k: v["attributes"][k] for k in fields.split(",")}
            if name == "sma":
                p = p.intersection(mask.envelope.buffer(0.002))
            rows.append([a, sh.geometry.mapping(p)])
        save(dst, rows)
    print("done", name, flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(collect, [k for k in MASK if k != "Southcentral"] + B + ["sma"]))
