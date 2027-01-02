from terrain128 import *
import native121 as nt
from controls110 import stops
import snowrecon_neighbour_evidence as ne
from contextlib import contextmanager
from pyproj import Transformer
import traceback

n = nt.n


def roads(g):
    shapes = ne.county_shapes()
    for code, (_, p) in shapes.items():
        if not p.intersects(g.envelope.buffer(0.025)):
            continue
        name = f"tl_2025_{code}_roads.zip"
        dest = m.W / name
        if dest.exists():
            continue
        src = ne.w.CACHE / name
        if src.is_file():
            import shutil

            shutil.copyfile(src, dest)
        else:
            data = requests.get(
                "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name
            ).content
            assert data.startswith(b"PK")
            dest.write_bytes(data)
    with patch.object(ne, "county_shapes", return_value=shapes), patch.object(
        ne.w, "CACHE", m.W.resolve()
    ):
        return ne.roads(g, g.centroid.x)


def acquire(k, p, urls, v):
    log = []
    with nt.tiles(v) as raw:

        def window(url, a, z):
            if not log or log[-1]["url"] != url:
                if log:
                    log[-1]["used"] = m.stamp()
                log.append(dict(url=url, start=m.stamp()))
            path = raw(url, a, z)
            if len(log) > 1 and "deleted" not in log[-2]:
                assert not (m.W / log[-2]["url"].split("/")[-1]).exists()
                log[-2]["deleted"] = m.stamp()
            log[-1]["fetched"] = m.stamp()
            return path

        v["tiles"] = log
        with patch.object(n.mosaic, "window", window):
            n.mosaic.acquire(k, p, urls, nt.Serial(), 32612)
        log[-1]["used"] = m.stamp()
    log[-1]["deleted"] = m.stamp()


def measure(k, g, p, v):
    folder = m.W / k
    meta = v["grid"] = read(folder / "block.info")
    if meta["missing"]:
        v.update(status="pending_lidar")
        return
    x, _, _, y = meta["bounds"]
    t = rio.transform.from_origin(x, y, 1, 1)
    z = np.load(folder / "block.npy", mmap_mode="r")
    distance = roads(g)
    if distance is None:
        v.update(status="road coverage unknown")
        return
    r = n.nw.measure(folder, k, g, z, t, distance)
    a = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    t3 = t * rio.Affine.scale(3)
    reproject(
        z,
        a,
        src_transform=t,
        dst_transform=t3,
        src_crs=32612,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    fit0 = load("layouts")[k]["pre"]
    assert abs(r["fit"]["floor_m"] - fit0["floor_m"]) < 1e-6
    result = stops(a.astype(float), t3, p, distance, fit0["floor_m"])
    v.update(
        status="measured",
        stops=result,
        days=r.get("days"),
        vertical_m=r["gates"]["floor"]["value"],
        steep_pct=r["steep_pct"],
        longest_m=r["steep_max_run_m"],
        exposure=r["exposure"],
        clear={i: o["clear"] for i, o in r["routes"].items()},
    )
    print(k, result["longest_m"], result["above_within"], v["days"], flush=True)


def process():
    table = load("native") if (m.D / "native.json").exists() else {}
    parts = read(m.W / "qualified")
    for k, urls in load("products").items():
        if k in table:
            continue
        v = table[k] = dict(
            cached_bytes=0,
            status="no matching inventory tile",
            lead=False,
            rule10="unresolved",
        )
        if urls:
            try:
                g = transform(edge.ll, sh.from_wkb(parts[k]))
                epsg, p, _ = gate.rt.project(n.nw.n.row(k, g))
                assert epsg == 32612
                acquire(k, p, urls, v)
                measure(k, g, p, v)
            except Exception as ex:
                traceback.print_exc()
                v.update(status="pending_lidar", error=type(ex).__name__)
                if isinstance(ex, (NameError, TypeError, AttributeError, KeyError)):
                    raise
            finally:
                (m.W / k / "block.npy").unlink(missing_ok=True)
        m.save("native", table)


if __name__ == "__main__":
    with run.live(), patch.object(nt, "m", m), patch.object(
        n.lidar, "get", requests.get
    ), patch.object(n.lidar, "W", m.W), patch.object(n.mosaic, "W", m.W):
        process()
