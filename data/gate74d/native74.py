"""Native window checks for new S3 lot intersections after the eleven replays."""

from lots74 import *
from measure import n
from select71 import PRODUCTS
import mosaic, lidar
from unittest.mock import patch


def ranked():
    priority = {}
    for s, path, r in hits():
        if not path.exists():
            continue
        for a in read(path):
            if not a.get("shape"):
                continue
            k = a["area"] + "|" + a["parcel"]
            f = stem(s, k)
            if not f.exists():
                continue
            q = read(f)
            if (
                q["fit"]["status"] != "qualified"
                or not q["boundary_ok"]
                or q.get("neighbour_errors")
                or q["land"] != "unresolved"
            ):
                continue
            priority[s, k] = max(
                priority.get((s, k), (0, 0)), (r["rank_m"], a["length_m"])
            )
    return sorted(priority, key=lambda i: priority[i], reverse=True)


def products(p):
    geo = transform(inv, p.buffer(70))
    d = edges.get(
        PRODUCTS,
        params=dict(
            datasets="Digital Elevation Model (DEM) 1 meter",
            bbox=",".join(map(str, geo.bounds)),
            max=100,
            outputFormat="JSON",
        ),
    ).json()
    assert not d["errors"] and len(d["items"]) == d["total"]
    urls = {r["downloadURL"] for r in d["items"] if "_1M_12_" in r["downloadURL"]}
    for path in Path(".west/ut72").glob("UT*.list"):
        for key in read(path):
            m = re.search("one_meter_x([0-9]+)y([0-9]+)", key)
            if not m:
                continue
            x, y = [int(a) * 10000 for a in m.groups()]
            if p.buffer(65).intersects(sh.box(x, y - 10000, x + 10000, y)):
                urls.add("https://prd-tnm.s3.amazonaws.com/" + key)
    return sorted(urls, key=lambda a: ("one_meter" in a, a))


def run(selected=None):
    keys = ranked()
    print(keys, flush=True)
    mosaic.W = WORK
    with ThreadPoolExecutor(5) as pool:
        # First completed tranche, before later probe results arrived.
        for k in selected if selected is not None else [
            "Tooele|06-003-0-0009",
            "Tooele|06-010-0-0015",
            "Tooele|06-010-0-0023",
            "Morgan|00-0002-7431",
        ]:
            s = "UT"
            assert (s, k) in keys
            f = stem(s, k)
            out = f.with_suffix(".lidar")
            if out.exists():
                continue
            p = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
            g = sh.make_valid(transform(inv, p))
            folder = WORK / f.stem
            try:
                if budget() > 2050000000:
                    raise RuntimeError("budget")
                urls = products(p)
                candidates = []
                for url in urls:
                    with rasterio.open(lidar.window(url, 0, 131071)) as ds:
                        if (
                            ds.res == (1, 1)
                            and ds.crs.to_epsg() in [26912, 32612]
                            and all(
                                abs(v - round(v)) < 0.001
                                for v in (ds.transform.c, ds.transform.f)
                            )
                        ):
                            candidates.append(url)
                mosaic.acquire(f.stem, p, candidates, pool)
                meta = read(folder / "block.info")
                result = dict(grid=meta, status="pending_lidar")
                if not meta["missing"]:
                    x, _, _, y = meta["bounds"]
                    t = nw.measure(
                        folder,
                        k,
                        g,
                        np.load(folder / "block.npy", mmap_mode="r"),
                        rasterio.transform.from_origin(x, y, 1, 1),
                        roads(p),
                    )
                    check = read(f)
                    assert (
                        t["fit"]["floor_m"] == check["fit"]["floor_m"]
                        and not t["missing"]
                    )
                    gates = t["gates"]
                    data = dict(
                        drop=t["relief_m"],
                        road_m=t["road_m"],
                        steep_sustained=not gates["steep"]["pass"],
                        return_15_25_m=t["return_m"],
                        transport=bool(t["routes"]["cat"]["line"]),
                        vert_above_floor_m=gates["floor"]["value"],
                        ski_ac_above_floor=gates["floor"]["ski_ac"],
                        models={
                            gate.us.CFG["active"]: dict(days_without_refill=t["days"])
                        },
                    )
                    assert gate.us.evaluate(data)["gates"] == gates
                    layers = {
                        a: dict(
                            width_m=b.get("width_m", 0), depth_m=b.get("depth_m", 0)
                        )
                        for a, b in check["boundaries"].items()
                    }
                    result.update(
                        status=gate.decision(
                            data,
                            check["fit"],
                            native_verified=True,
                            lots=[layers],
                            cat_clear=t["routes"]["cat"]["clear"],
                            descent_clear=t["routes"]["return"]["clear"],
                            land=check["land"],
                        ),
                        inputs=data,
                        gates=gates,
                        steep_pct=t["steep_pct"],
                        longest_m=t["steep_max_run_m"],
                        exposure=t["exposure"],
                        safe={a: v["clear"] for a, v in t["routes"].items()},
                    )
                save(out, result)
                print(
                    k,
                    result["status"],
                    result.get("inputs", {}).get("return_15_25_m"),
                    flush=True,
                )
            except (OSError, RuntimeError, ValueError) as e:
                print(k, status(e), flush=True)
                save(out, dict(status="pending_lidar", error=status(e)))


if __name__ == "__main__":
    run()
