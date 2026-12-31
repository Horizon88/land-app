"""Apply Run 143 A4 to the lift, continuous descent, terminal and access transects."""

from snowrecon_r149_land import *
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt

folder = Path.home() / ".cache/snowrecon/r149"


def file149(k):
    p = native(k)
    if p.exists():
        return p
    name = belt.tilefile(k).name
    for root in [STORE, folder]:
        if (root / name).exists():
            return root / name
    return folder / name


def acquire149(k):
    belt.guard()
    f = file149(k)
    if f.exists():
        return
    z, x, y = k
    try:
        data = r.dem.fetch(r.dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y), tries=2)
        assert data.startswith(b"\x89PNG")
    except r.HTTPError as e:
        if e.code != 404:
            raise
        data = b""
    f.write_bytes(data)


@lru_cache(96)
def loader(x, y, z):
    f = file149((z, x, y))
    return r.v.read(f, digest(f)) if f.exists() and f.stat().st_size else None


def paths(x):
    return {
        **{k: project(sh.LineString(v)) for k, v in x["paths"].items()},
        "base": project(sh.Point(x["point"])),
    }


def survey_a4():
    import snowrecon_crb_sites as sites

    init()
    d = read(T / "selected")
    g = sh.union_all([survey.pp[k] for k in d["lots"]])
    lines = {k: paths(v) for k, v in d["choices"].items()}
    folder.mkdir(exist_ok=True)
    lidar.load = loader
    pins = {}
    for rad in (500, 1000, 1600, 2200):
        area = geo(
            sh.union_all([v for a in lines.values() for v in a.values()])
            .buffer(rad)
            .envelope
        )
        keys = sorted(r.keys(area, 17))
        with belt.ThreadPoolExecutor(2) as pool:
            list(pool.map(acquire149, keys))
        pins.update({"/".join(map(str, k)): digest(file149(k)) for k in keys})
        src = lidar.surface(area)
        z, tf, _ = lidar.resample(area, *src[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        dest, rev = old.u.flow(z)

        def coords(cells):
            if not len(cells):
                return []
            j, i = np.unravel_index(cells, z.shape)
            return (
                sh.get_coordinates(geo(sh.points(*(tf * (i + 0.5, j + 0.5)))))
                .round(8)
                .tolist()
            )

        result = {}
        for k, group in lines.items():
            result[k] = {}
            for name, line in group.items():
                target = rasterize(
                    [line], out_shape=z.shape, transform=tf, all_touched=True
                ).astype(bool)
                info, cells, path = old.u.upstream(target, z, slope, dest, rev)
                dist, nearest = distance_transform_edt(~target, return_indices=True)
                above = (dist * 3 <= 100) & (slope > 35) & (z > z[tuple(nearest)])
                result[k][name] = dict(
                    **info,
                    path=coords(path),
                    cells=coords(cells),
                    steepAbove=int(above.sum()) * 9,
                    missing=int((target & ~np.isfinite(z)).sum())
                )
        edge = any(v["edge"] for group in result.values() for v in group.values())
        print(rad, edge, src[2], len(pins), flush=True)
        if not edge:
            break
    detail = {}
    for k, x in d["choices"].items():
        p = x["paths"]
        detail[k] = sites.detail(
            g, dict(reference=dict(path=p["descent"], runout=p["runout"]))
        )
    dump(
        T / "a4",
        dict(
            radius=rad,
            edge=edge,
            coverage=src[2],
            pins=pins,
            terrain=detail,
            exposure=result,
        ),
    )


if __name__ == "__main__":
    survey_a4()
