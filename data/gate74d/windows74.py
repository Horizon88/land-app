"""Schedule whole windows with 1 km of terrain on all four sides."""

from sites import *
from grid import counties
from mask70 import windows
import edges
from snowrecon_nv_sweep import IMAGE
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import math, sys, json
from dem import tiles
from screen import raw

edges.W = WORK
SIZE = 8000
CRS = {"UT": 32612, "NV": 32611, "AK": 3338}


def budget():
    meter = WORK / "bytes"
    if not meter.exists():
        meter.write_text(str(pinned()["meter"]))
    with edges.lock, meter.open() as stream:
        edges.fcntl.flock(stream, edges.fcntl.LOCK_SH)
        return int(stream.read())


def schedule():
    budget()
    old = load(D / "ledger.json.gz")
    shapes = raw()
    excluded = set(load(D / "prior.json.gz")) | set(cache669.LOTS)
    for s in (*read(D / "cards.json"), *dossier("review")["follow"]):
        excluded.update(s.split("|")[1].split("+"))
    save(
        OUT / "citations.json",
        dict(
            prior="data/ut71/prior.json.gz",
            prior_count=len(load(D / "prior.json.gz")),
            cache669=cache669.LOTS,
            reported=list(read(D / "cards.json")),
            additional=list(dossier("review")["follow"]),
            dossier=DOSSIER,
        ),
    )
    ut = {}
    weights = defaultdict(float)
    for r in old:
        c = r["county"]
        key = r.get("parcel")
        if not key or key in excluded:
            continue
        g = sh.union_all(shapes[c, key])
        if g.is_empty:
            continue
        ut[c + "|" + key] = g.wkb_hex
        index = tuple(int(v // SIZE) * SIZE for v in g.centroid.coords[0])
        if r["reason"] in ["candidate", "mask edge", "outside", "own R0"]:
            weights[index] += min(g.area / 1e6, 4)
    dump(WORK / "UT.geo.gz", ut)
    print("Utah ledger priority windows", len(weights), flush=True)
    for s, code in CRS.items():
        grid = load(D / "nodes.json.gz") if s == "UT" else read(OLD / (s + ".json"))
        halo = sh.geometry.shape(load(OUT / (s + "-hint.json.gz"))["halo"])
        groups = defaultdict(dict)
        for node in grid["nodes"]:
            key = (node["x"] // SIZE * SIZE, node["y"] // SIZE * SIZE)
            if s == "UT":
                name = next(
                    (
                        n
                        for n, p in county_shapes.items()
                        if p.covers(sh.Point(node["x"], node["y"]))
                    ),
                    "other",
                )
            else:
                name = node["range"]
            priority = weights[key] if s == "UT" else 0
            g = groups[name]
            g[key] = max(g.get(key, -1), priority + float(node["floor_m"] is not None))
        queue = []
        seen = set()
        for name, values in groups.items():
            for j, (key, val) in enumerate(
                sorted(values.items(), key=lambda v: (-v[1], v[0]))
            ):
                if key not in seen:
                    seen.add(key)
                    queue.append(
                        dict(x=key[0], y=key[1], area=name, order=j, priority=val)
                    )
        queue.sort(key=lambda q: (q["order"], -q["priority"]))
        for q in queue:
            q["hint"] = halo.intersects(
                sh.box(q["x"], q["y"], q["x"] + SIZE, q["y"] + SIZE)
            )
        dump(OUT / (s + "-queue.json.gz"), queue)
        print(s, len(queue), len(groups), flush=True)


def sources():
    wanted = set()
    for s, q in tasks():
        x, y = q["x"], q["y"]
        wanted.update(
            tiles(
                transform(
                    project(CRS[s], 4326),
                    sh.box(x - 1100, y - 1100, x + SIZE + 1100, y + SIZE + 1100),
                )
            )
        )
    ids = {}
    keys = sorted(wanted)
    for i in range(0, len(keys), 30):
        data = edges.get(
            IMAGE.rsplit("/", 1)[0] + "/query",
            params=dict(
                f="json",
                where="Name IN (" + ",".join(map(repr, keys[i : i + 30])) + ")",
                outFields="Name,Resolution_X,OBJECTID",
                returnGeometry="false",
            ),
        ).json()
        assert not data.get("exceededTransferLimit")
        for f in data["features"]:
            a = f["attributes"]
            if abs(float(a["Resolution_X"] or 0) - 1 / 10800) < 1e-10:
                ids[a["Name"]] = a
    save(OUT / "sources.json", ids)
    print(len(keys), len(ids), sorted(wanted - set(ids))[:8])


def locks(s, q):
    x, y = q["x"], q["y"]
    g = transform(
        project(CRS[s], 4326),
        sh.box(x - 1100, y - 1100, x + SIZE + 1100, y + SIZE + 1100),
    )
    ids = read(OUT / "sources.json")
    return sorted(ids[n]["OBJECTID"] for n in tiles(g))


def dest(s, q):
    return WORK / f"locked-{s}-{q['x']}-{q['y']}.tif"


def fetch(item):
    s, q = item
    path = dest(s, q)
    if path.exists() or budget() > 1810000000:
        return
    x, y = q["x"], q["y"]
    b = (x - 1000, y - 1000, x + SIZE + 1000, y + SIZE + 1000)
    try:
        r = edges.get(
            IMAGE,
            params=dict(
                mosaicRule=json.dumps(
                    dict(mosaicMethod="esriMosaicLockRaster", lockRasterIds=locks(s, q))
                ),
                bbox=",".join(map(str, b)),
                bboxSR=CRS[s],
                imageSR=CRS[s],
                size="1000,1000",
                format="tiff",
                pixelType="F32",
                interpolation="RSP_BilinearInterpolation",
                f="image",
            ),
        )
        with rasterio.MemoryFile(r.content) as mem, mem.open() as ds:
            assert (
                ds.shape == (1000, 1000)
                and ds.crs.to_epsg() == CRS[s]
                and max(abs(u - v) for u, v in zip(ds.bounds, b)) < 0.001
            )
        tmp = path.with_suffix(".part")
        tmp.write_bytes(r.content)
        tmp.rename(path)
        print(path, budget(), flush=True)
    except Exception as ex:
        print(path, type(ex).__name__, flush=True)
        path.with_suffix(".error").write_text(type(ex).__name__)


def tasks():
    queues = {s: load(OUT / (s + "-queue.json.gz")) for s in CRS}
    ut = queues["UT"]
    ut.sort(key=lambda q: (q["order"] != 0, -q["priority"], q["order"]))
    ak = queues["AK"]
    ak.sort(key=lambda q: (q["order"] % 7, q["order"]))
    for i in range(len(queues["UT"])):
        yield "UT", queues["UT"][i]
        if i % 3 == 0 and i // 3 < len(queues["NV"]):
            yield "NV", queues["NV"][i // 3]
        if i % 5 == 0 and i // 5 < len(queues["AK"]):
            yield "AK", queues["AK"][i // 5]


if __name__ == "__main__":
    pinned()
    if "schedule" in sys.argv:
        county_shapes = counties()
        for p in county_shapes.values():
            sh.prepare(p)
        schedule()
    elif "sources" in sys.argv:
        sources()
    else:
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(fetch, list(tasks())[: int(sys.argv[1])]))
