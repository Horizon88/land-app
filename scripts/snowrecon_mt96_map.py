"""Local UTM 12N map of the measured footprint, unmodified routes and exposure cells."""

from snowrecon_mt96 import (
    D,
    stage,
    site,
    ids,
    links,
    save,
    read,
    f,
    sh,
    transform,
    b,
    P,
    key,
)
import numpy as np
from scipy.ndimage import gaussian_filter, maximum_filter
from PIL import Image
from rasterio.features import geometry_mask
import snowrecon_exposure as ex


def build():
    folder = stage("native")
    grid = site["grid"]
    z, t, _ = b.idaho.b.grid(grid)
    lon = site["fit"]["lon"]
    project = f.n.w.projector(lon)[0]

    def local(g):
        return transform(project, sh.geometry.shape(g))

    polygons = {i: local(g) for i, g in read(D / "polygons.json").items()}
    p = sh.union_all([polygons[i] for i in ids])
    routes = read(D / "routes.json")
    line = transform(project, sh.LineString(routes["return_line"]["polyline"]))
    mask = geometry_mask([p], z.shape, t, invert=True)
    target = geometry_mask(
        [line.buffer(ex.PARAM["reach_m"], quad_segs=64)], z.shape, t, invert=True
    )
    dest = ex.flow(z, target)
    angle = ex.slope(z, 1)
    source = mask & ex.band(angle) & target.ravel()[dest]
    hit = dest[source]
    hy, hx = np.divmod(hit, z.shape[1])
    touch = sh.line_interpolate_point(
        line, sh.line_locate_point(line, sh.points(t.c + hx + 0.5, t.f - hy - 0.5))
    )
    iy = np.floor(t.f - sh.get_y(touch)).astype(int)
    ix = np.floor(sh.get_x(touch) - t.c).astype(int)
    above = np.zeros_like(mask)
    above[source] = z[source] > z[iy, ix]
    assert int(above.sum()) == site["exposure"]["area_m2"]
    y, x = np.gradient(gaussian_filter(z, 4))
    shade = np.nan_to_num(
        np.clip((0.74 + 0.55 * x - 0.5 * y) / np.sqrt(1 + x * x + y * y), 0, 1), nan=0
    )
    rgb = np.uint8((0.42 + 0.58 * shade[:, :, None]) * [191, 213, 186])
    rgb[angle > 35] = [204, 125, 80]
    rgb[maximum_filter(above, 7)] = [167, 10, 72]
    rgb[~mask] = [232, 237, 229]
    Image.fromarray(rgb).resize(
        (z.shape[1] // 2, z.shape[0] // 2), Image.Resampling.LANCZOS
    ).save(D / "terrain.webp", quality=88)

    def xy(q):
        return [[round(x - t.c, 2), round(t.f - y, 2)] for x, y in q.coords]

    def rings(q):
        return [xy(g.exterior) for g in sh.get_parts(q) if g.area]

    roads = read(D / "roads.json")
    overlay = local(read(D / "title.json")["NCED"]["geometry"])
    lines = {
        i: transform(project, sh.LineString(v["polyline"])) for i, v in routes.items()
    }
    out = dict(
        w=z.shape[1],
        h=z.shape[0],
        lots={i: rings(g) for i, g in polygons.items()},
        routes={i: xy(g) for i, g in lines.items()},
        roads=[
            xy(transform(project, sh.LineString(x["line"]))) for x in roads["segments"]
        ],
        easement=rings(overlay),
        overlap_m={i: q.intersection(overlay).length for i, q in lines.items()},
    )
    save(D / "map.json", out)
    save(D / "neighbours.json", links)
    save(
        D / "dossier.json",
        dict(
            key=key,
            ids=ids,
            fit=site["fit"],
            identity=site["identity"],
            native=site["native"],
            gates=site["measurement"]["gates"],
            travel=site["travel_km"],
            exposure=site["exposure"],
            checks=read(P / "handoff.json")[key],
            claim=False,
            promote=False,
            verdict="steep terrain review",
        ),
    )
    print(
        out["overlap_m"],
        [
            (i, (round(g.centroid.x - t.c), round(t.f - g.centroid.y)))
            for i, g in polygons.items()
        ],
        flush=True,
    )


if __name__ == "__main__":
    build()
