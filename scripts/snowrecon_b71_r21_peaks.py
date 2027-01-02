"""Follow D8 from actual lift tops. No profile or terrain gate uses coarse DEM."""

from snowrecon_b71_r21_void import *
from snowrecon_b71_r16_bounds import elevation, pins16
import osmium
from pyproj import Geod

geod = Geod(ellps="WGS84")


def reported():
    return {
        d["id"]: (k, d)
        for k, t in product19()["packet"].items()
        for d in t["drawings"]
        if d["id"] == t["selected"][0] or d["gap"] == 0.8052340839412295
    }


pins = {}


@lru_cache(128)
def raster(z, x, y):
    if z != 17:
        return elevation(x, y, z - 13)
    u = f"{z}/{x}/{y}"
    f = locate20(u)
    if f.exists() and f.stat().st_size:
        pins[u] = hashfile(f)
        return core.read_tile(f, True)


def value(p):
    for z in [17, 15]:
        h = core.elev_at(*p, zoom=z, loader=raster)
        if h is not None:
            return h


def ll(x, y, z):
    s = 256 * 2**z
    return [
        360 * (x + 0.5) / s - 180,
        math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / s)))),
    ]


def trace(top):
    p = top
    track = [p]
    levels = []
    for z in (17, 15, 14):
        i, j = [int(c * 256) for c in core.tile_xy(p[1], p[0], z)]

        def height(x, y):
            a = raster(z, x // 256, y // 256)
            return float(a[y % 256, x % 256]) if a is not None else math.nan

        for _ in range(5000):
            h = height(i, j)
            if not math.isfinite(h):
                break
            options = []
            for dx, dy in product(range(-1, 2), repeat=2):
                m = height(i + dx, j + dy)
                if m > h:
                    options.append(((m - h) / math.hypot(dx, dy), dx, dy))
            if not options:
                break
            _, dx, dy = max(options)
            i += dx
            j += dy
            p = ll(i, j, z)
            track.append(p)
            levels.append(z)
    return track, levels


def run():
    setup20()
    old = read(J / "peaks")
    path = CACHE / "hok-b71-r10/tohoku.osm.pbf"
    assert hashfile(path) == old["02321"]["pin"]
    names = {}
    for n0 in (
        osmium.FileProcessor(path)
        .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
        .with_filter(osmium.filter.TagFilter(("natural", "peak"), ("natural", "volcano")))
    ):
        if n0.tags.get("name"):
            names[n0.id] = dict(
                node=n0.id,
                natural=n0.tags["natural"],
                name=n0.tags["name"],
                point=[n0.location.lon, n0.location.lat],
                published=n0.tags.get("ele"),
            )
    rows = {}
    for h, (k, d) in reported().items():
        top = d["lift"]["line"][-1]
        track, levels = trace(top)
        bearing, _, span = geod.inv(*top, *track[-1])
        if not span:
            bearing = geod.inv(*d["lift"]["line"][0], *top)[0]
        pool = (
            names.values()
            if k != "15225"
            else [
                dict(node=t["node"], name=t["name"], point=t["point"], published=None)
                for t in old[k]["near"] + old["review"]["near"]
            ]
        )
        candidates = {}
        for x in pool:
            az, _, m = geod.inv(*top, *x["point"])
            if m > 5000:
                continue
            diff = abs((bearing - az + 180) % 360 - 180)
            end = geod.inv(*track[-1], *x["point"])[2]
            dem = value(x["point"])
            candidates[x["node"]] = dict(x, delta=diff, m=m, dem=dem, end=end)
        matched = [x for x in candidates.values() if x["end"] <= 10]
        valid = [
            x
            for x in candidates.values()
            if x["delta"] <= 45 and (x["dem"] is not None or x["published"])
        ]
        selected = (
            min(matched, key=lambda t: t["end"])
            if matched
            else max(valid, key=lambda t: float(t["published"] or t["dem"]), default=None)
        )
        rows[h] = dict(
            town=k,
            top=top,
            track=track,
            levels=levels,
            bearing=bearing,
            span=span,
            pin=old[k]["pin"],
            candidates=list(candidates.values()),
            peak=selected,
        )
        print(
            h[:8],
            span,
            bearing,
            selected,
            [(t["name"], int(t["delta"]), t["dem"]) for t in candidates.values()],
            flush=True,
        )
    write(U / "peaks", dict(rows=rows, native=pins, coarse=pins16))


if __name__ == "__main__":
    run()
