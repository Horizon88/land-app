from catalog78 import *
import rasterio, fiona
from measure import n as evidence


def roads(p):
    with fiona.open("zip://" + str(measure.roadfile("32007"))) as ds:
        lines = [
            transform(project(4326, 32611), sh.geometry.shape(v.geometry))
            for v in ds.filter(
                bbox=transform(project(32611, 4326), p.envelope.buffer(5000)).bounds
            )
            if v.properties["MTFCC"] in ("S1100", "S1200", "S1400")
        ]
        assert lines
        return sh.union_all(lines)


def nv(keys):
    with ThreadPoolExecutor(6) as pool:
        for k in keys:
            f = lots.stem("NV", k)
            dest = f.with_suffix(".lidar")
            if dest.exists():
                continue
            p = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
            g = transform(project(32611, 4326), p)
            folder = W / f.stem
            row = read(f)
            print(k, flush=True)
            candidates = []
            for url in products("NV", p):
                with rasterio.open(lidar.window(url, 0, 131071)) as ds:
                    if (
                        ds.res == (1, 1)
                        and ds.crs.to_epsg() in [26911, 32611]
                        and all(
                            abs(v - round(v)) < 0.001
                            for v in (ds.transform.c, ds.transform.f)
                        )
                    ):
                        candidates.append(url)
            mosaic.acquire(f.stem, p, candidates, pool, epsg=32611)
            meta = read(folder / "block.info")
            result = dict(grid=meta, status="pending_lidar")
            if not meta["missing"]:
                x, _, _, y = meta["bounds"]
                t = measure.nw.measure(
                    folder,
                    k,
                    g,
                    np.load(folder / "block.npy", mmap_mode="r"),
                    rasterio.transform.from_origin(x, y, 1, 1),
                    roads(p),
                )
                assert not t["missing"] and t["fit"]["floor_m"] == row["fit"]["floor_m"]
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
                layers = [
                    {
                        a: dict(
                            width_m=b.get("width_m", 0), depth_m=b.get("depth_m", 0)
                        )
                        for a, b in each.items()
                    }
                    for each in row.get("layers", [row["boundaries"]])
                ]
                assert gate.us.evaluate(data)["gates"] == gates
                result.update(
                    status=gate.decision(
                        data,
                        row["fit"],
                        native_verified=True,
                        lots=layers,
                        cat_clear=t["routes"]["cat"]["clear"],
                        descent_clear=t["routes"]["return"]["clear"],
                        land=row["land"],
                    ),
                    inputs=data,
                    gates=gates,
                    steep_pct=t["steep_pct"],
                    longest_m=t["steep_max_run_m"],
                    exposure=t["exposure"],
                    safe={a: v["clear"] for a, v in t["routes"].items()},
                )
            print(result["status"], flush=True)
            write(dest, result)
            (folder / "block.npy").unlink()


def retry():
    keys = queue("UT")[:10]
    selected = []
    for k in keys:
        f = lots.stem("UT", k).with_suffix(".lidar")
        if f.exists() and "error" in read(f):
            f.unlink()
            selected.append(k)
    with patch.object(n, "ranked", lambda: [("UT", k) for k in keys]), patch.object(
        n, "budget", lambda: int((W / "bytes").read_text())
    ), patch.object(n, "products", lambda p: list(products("UT", p))):
        n.run(selected)


if __name__ == "__main__":
    nv(queue("NV"))
