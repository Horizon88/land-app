"""At most twelve native DEM checks. Every card remains diagnostic."""

from layouts import *
import mosaic, lidar, snowrecon_rank_nw as nw
from select71 import PRODUCTS

mosaic.W = lidar.W = measure.W = W


def roads(geo):
    fwd, inv, epsg = w.projector(geo.centroid.x)
    with patch.object(measure, "xy", fwd), patch.object(measure, "inv", inv):
        measure.county.cache_clear()
        return measure.roads(transform(fwd, geo))


def measure_one(site, lotdata, folder, *, catalog=None, road_source=None):
    geo = transform(ll, sh.from_wkb(site["shape"]))
    fwd, inv, epsg = w.projector(geo.centroid.x)
    p = polygon(transform(fwd, geo))
    if catalog is not None:
        urls = sorted(set(catalog(p)))
    else:
        query = edges.get(
            PRODUCTS,
            params=dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=",".join(map(str, transform(inv, p.buffer(70)).bounds)),
                max=100,
                outputFormat="JSON",
            ),
        ).json()
        assert not query["errors"] and query["total"] == len(query["items"])
        urls = sorted(
            {
                a["downloadURL"]
                for a in query["items"]
                if a["downloadURL"].endswith(".tif")
            }
        )
    print(folder.name, len(urls), flush=True)
    eligible = []
    for url in urls:
        with rio.open(lidar.window(url, 0, 131071)) as ds:
            if (
                ds.res == (1, 1)
                and ds.crs.to_epsg() in (epsg, epsg - 5700)
                and all(
                    abs(x - round(x)) < 0.001 for x in (ds.transform.c, ds.transform.f)
                )
            ):
                eligible.append(url)
    if not eligible:
        return dict(
            status="pending_lidar", products=len(urls), reason="no native aligned DEM"
        )
    with ThreadPoolExecutor(5) as pool:
        mosaic.acquire(folder.name, p, eligible, pool, epsg)
    meta = read(folder / "block.info")
    if meta["missing"]:
        return dict(
            status="pending_lidar", grid=meta, reason="incomplete native coverage"
        )
    x, _, _, y = meta["bounds"]
    r = nw.measure(
        folder,
        folder.name,
        geo,
        np.load(folder / "block.npy", mmap_mode="r"),
        from_origin(x, y, 1, 1),
        road_source(p) if road_source else roads(geo),
    )
    assert r["fit"]["floor_m"] == site["fit"]["floor_m"] and not r["missing"]
    gs = r["gates"]
    inputs = dict(
        drop=r["relief_m"],
        road_m=r["road_m"],
        steep_sustained=not gs["steep"]["pass"],
        return_15_25_m=r["return_m"],
        transport=bool(r["routes"]["cat"]["line"]),
        vert_above_floor_m=gs["floor"]["value"],
        ski_ac_above_floor=gs["floor"]["ski_ac"],
        models={gate.us.CFG["active"]: dict(days_without_refill=r["days"])},
    )
    assert gate.us.evaluate(inputs)["gates"] == gs
    result = gate.decision(
        inputs,
        site["fit"],
        native_verified=True,
        lots=[lotdata[str(i)]["cuts"] for i in site["parts"]],
        cat_clear=r["routes"]["cat"]["clear"],
        descent_clear=r["routes"]["return"]["clear"],
        land="unresolved",
    )
    return dict(
        status=result,
        grid=meta,
        inputs=inputs,
        gates=gs,
        steep_pct=r["steep_pct"],
        longest_m=r["steep_max_run_m"],
        exposure=r["exposure"],
        clear={k: v["clear"] for k, v in r["routes"].items()},
        shortfall_m=150 - r["return_m"],
    )


def run():
    data = {p.stem: read(p) for p in W.glob("*.layouts")}
    queue = sorted(
        (v for d in data.values() for v in d["sites"] if "shape" in v),
        key=lambda v: (-v["route_m"], v["rank"]),
    )
    for v in queue:
        folder = W / ("native-" + str(v["rank"]) + "-" + "-".join(map(str, v["parts"])))
        if (folder / "result").exists():
            continue
        if len(list(W.glob("native-*"))) > 11:
            break
        folder.mkdir(exist_ok=True)
        try:
            r = measure_one(v, data[v["county"]]["records"], folder)
        except Exception as e:
            print(type(e).__name__, flush=True)
            if isinstance(e, (AssertionError, KeyError, TypeError, AttributeError)):
                raise
            r = dict(
                status="pending_lidar",
                reason=type(e).__name__,
                code=getattr(getattr(e, "response", None), "status_code", None),
            )
        write(folder / "result", r)
        print(folder.name, r["status"], flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
