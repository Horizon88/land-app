"""Native UTM 11 replay on the already cut #548 East Humboldt layouts."""

from native74 import *
import fiona


def run_nv():
    mosaic.W = WORK
    lidar.W = WORK
    lots = read(PRE / "NV-blocks")["lots"]
    rows = load(OUT / "NV-blocks.json.gz")
    catalog = read(OUT / "NV-catalog.json")
    ll = project(32611, 4326)
    xy = project(4326, 32611)
    path = Path.home() / ".cache/snowrecon/us/tl_2025_32007_roads.zip"
    bounds = read(OLD / "NV-final.json")
    by = {v["parcel"]: v for v in bounds}
    with ThreadPoolExecutor(4) as pool, fiona.open("zip://" + str(path)) as ds:
        for k, v in catalog.items():
            if not v.get("products"):
                continue
            r = rows[k]
            if "lidar" in r:
                continue
            ids = k.split("+")
            p = sh.union_all([sh.geometry.shape(lots[i]) for i in ids])
            g = sh.make_valid(transform(ll, p))
            folder = WORK / k
            layers = [
                {
                    name: dict(
                        width_m=by[i].get(prefix + "_width_m", 0),
                        depth_m=by[i].get(prefix + "_depth_m", 0),
                    )
                    for name, prefix in [("pad", "clip"), ("sma", "sma")]
                }
                for i in ids
            ]
            road = sh.union_all(
                [
                    transform(xy, sh.geometry.shape(f.geometry))
                    for f in ds.filter(
                        bbox=transform(ll, p.envelope.buffer(5000)).bounds
                    )
                    if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                ]
            )
            assert not road.is_empty
            if budget() > 2080000000:
                break
            mosaic.acquire(k, p, v["products"], pool, epsg=32611)
            meta = read(folder / "block.info")
            r.update(grid=meta, lots=layers)
            if meta["missing"]:
                continue
            x, _, _, y = meta["bounds"]
            t = nw.measure(
                folder,
                k,
                g,
                np.load(folder / "block.npy", mmap_mode="r"),
                rasterio.transform.from_origin(x, y, 1, 1),
                road,
            )
            assert (
                not t["missing"]
                and t["required"]
                and t["fit"]["floor_m"] == r["fit"]["floor_m"]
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
                models={gate.us.CFG["active"]: dict(days_without_refill=t["days"])},
            )
            assert gate.us.evaluate(data)["gates"] == gates
            r["result"] = gate.decision(
                data,
                r["fit"],
                native_verified=True,
                lots=layers,
                cat_clear=t["routes"]["cat"]["clear"],
                descent_clear=t["routes"]["return"]["clear"],
                land=r["land"],
            )
            r["lidar"] = dict(
                inputs=data,
                gates=gates,
                safe={a: b["clear"] for a, b in t["routes"].items()},
                exposure=t["exposure"],
                steep_pct=t["steep_pct"],
                longest_m=t["steep_max_run_m"],
            )
            print(k, r["result"], t["return_m"], flush=True)
            dump(OUT / "NV-blocks.json.gz", rows)
    dump(OUT / "NV-blocks.json.gz", rows)
    save(OUT / "nevada.json", rows)


if __name__ == "__main__":
    run_nv()
