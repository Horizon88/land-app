from grid import *
import requests, threading, subprocess, fcntl, pyogrio
from concurrent.futures import ThreadPoolExecutor
from snowrecon_utah import SOURCE
from snowrecon_fs_edge_corners import batches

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
    with requests.request(
        kw.pop("method", "GET"), url, stream=True, timeout=65, **kw
    ) as r:
        buf = bytearray()
        for part in r.iter_content(65536):
            charge(len(part))
            buf.extend(part)
        r._content = bytes(buf)
        r._content_consumed = True
        r.raise_for_status()
        return r


def mask():
    return transform(xy, sh.geometry.shape(read(D / "mask.geojson")["geometry"]))


def pad():
    f = (
        "/vsizip/"
        + str(Path(".west/close66/UT.zip").resolve())
        + "/PADUS4_0_StateUT.gdb"
    )
    m, _, g, cs = pyogrio.raw.read(
        f, layer="PADUS4_0Fee_State_UT", columns=["Own_Type", "Mang_Name", "Loc_Mang"]
    )
    d = dict(zip(m["fields"], cs))
    target = np.isin(d["Mang_Name"], ["USFS", "BLM"]) | (
        (d["Mang_Name"] == "SLB")
        & np.array(["Trust Lands" in str(x) for x in d["Loc_Mang"]])
    )
    return sh.get_parts(sh.from_wkb(g[target])), sh.get_parts(
        sh.from_wkb(g[d["Own_Type"] != "PVT"])
    )


def query(c, **kw):
    v = get(
        SOURCE.format(c.replace(" ", "")) + "/query",
        method="POST",
        data=dict(f="json", **kw),
    ).json()
    if v.get("error"):
        raise ValueError(str(v["error"]["code"]))
    assert not v.get("exceededTransferLimit")
    return v


def one(item):
    c, j, batch = item
    path = W / f"{c}.{j}.ids"
    if path.exists():
        return
    try:
        v = query(
            c,
            where="OWN_TYPE = 'Private'",
            geometry=json.dumps(
                dict(paths=batch, spatialReference=dict(wkid=5070)),
                separators=(",", ":"),
            ),
            geometryType="esriGeometryPolyline",
            inSR=5070,
            spatialRel="esriSpatialRelIntersects",
            distance=5.3,
            units="esriSRUnit_Meter",
            returnIdsOnly="true",
        )
        save(path, v["objectIds"] or [])
        print(c, j, len(v["objectIds"] or []), flush=True)
    except Exception as e:
        print(c, j, type(e).__name__, str(e)[:65], flush=True)


def routes():
    m = mask()
    t = sh.STRtree(pad()[0])
    for c, p in counties().items():
        if not p.intersects(m):
            continue
        path = W / (c + ".edge")
        if path.exists():
            continue
        clip = transform(project(32612, 5070), p.intersection(m)).buffer(6)
        forest = sh.union_all(
            sh.make_valid(t.geometries[t.query(clip)]).tolist()
        ).boundary
        line = clip.intersection(forest)
        path.write_bytes(line.wkb)
        print(c, int(line.length), flush=True)


def jobs():
    for path in sorted(W.glob("*.edge")):
        for j, part in enumerate(
            batches(sh.from_wkb(path.read_bytes()).simplify(0.25), 2200)
        ):
            yield path.stem, j, part


if __name__ == "__main__":
    W.mkdir(exist_ok=True, parents=True)
    routes()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, jobs()))
