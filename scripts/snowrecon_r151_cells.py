"""Survey mesh cells with land inside the geodesic band."""

from snowrecon_r151 import *
from snowrecon_candidate_book import PIN
import snowrecon_r146 as terrain


def cells():
    area = towns()
    pts = {}
    for x, y in CENTRES.values():
        for i in range(int(80 * x) - 83, int(80 * x) + 84):
            for j in range(int(120 * y) - 90, int(120 * y) + 91):
                p = [(i + 0.5) / 80, (j + 0.5) / 120]
                dist = min(G.inv(*p, *c)[2] for c in CENTRES.values())
                if 39000 < dist < 81000:
                    pts[opp.snow.mesh_code(*p[::-1])] = p
    keys = list(pts)
    polys = np.array([opp.snow.mesh_cell(k) for k in keys])
    tree = sh.STRtree(polys)
    members = collections.defaultdict(dict)
    for code, (name, g) in area.items():
        for part in sh.get_parts(g):
            idx = tree.query(part, predicate="intersects")
            for j, h in zip(idx, sh.intersection(polys[idx], part)):
                if h.area:
                    row = members[keys[j]]
                    row[code] = row.get(code, 0) + core.to_metres(h, 32654).area
    values = depths(members)
    manifest = {}

    @lru_cache(128)
    def load(z, x, y):
        key = f"{z}-{x}-{y}.png"
        for folder in (opp.scan.resorts.CACHE, opp.scan.routes.CACHE):
            f = folder / key
            if f.exists() and f.stat().st_size:
                manifest[key] = digest(f)
                return core.read_tile(f, japan=True)

    out = {}
    for k in sorted(members):
        x, y = pts[k]
        z = core.elev_at(x, y, zoom=14, loader=load)
        if z is None:
            z = core.elev_at(x, y, zoom=15, loader=load)
        if z is None and f"Copernicus_DSM_COG_10_N{int(y)}_00_E{int(x)}_00_DEM" in PIN:
            a, tf = terrain.dsm(int(x), int(y))
            i, j = map(int, ~tf * (x, y))
            if a[j, i] >= 0:
                z = float(a[j, i])
        v = snow([x, y], z, "Kamikawa" if x > 141.6 else "Shiribeshi", values)
        tier = (
            "strict"
            if v["strict"]
            else (
                "wide"
                if v["wide"]
                else (
                    "live-only"
                    if v["live"] == "pass"
                    else "fail" if v["mesh"]["G02-12"] is not None else "missing"
                )
            )
        )
        out[k] = dict(tier=tier, areas=members[k], **v)
    dump(T / "cells", dict(rows=out, pins={**manifest, **terrain.pins}))
    print(collections.Counter(x["tier"] for x in out.values()))


CACHE = Path.home() / ".cache/snowrecon/r151"


def acquire(key):
    from urllib.request import urlopen
    from urllib.error import HTTPError, URLError

    belt.guard()
    z, x, y = key
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{z}-{x}-{y}.png"
    if f.exists():
        return f
    url = r.dem.GSI.format(layer="dem_png" if z == 14 else "dem1a_png", z=z, x=x, y=y)
    for trial in range(2):
        try:
            with urlopen(url, timeout=20) as stream:
                raw = stream.read()
            assert raw.startswith(b"\x89PNG")
            break
        except HTTPError as e:
            if e.code == 404:
                raw = b""
                break
            if e.code < 500 or trial:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if trial:
                raise
    f.write_bytes(raw)
    return f


def complete():
    d = read(T / "cells")
    missing = {
        k: v for k, v in d["rows"].items() if v["live"] == "pass" and v["z"] is None
    }
    keys = {
        (14, *map(int, core.tile_xy(*v["point"][::-1], 14))) for v in missing.values()
    }
    print("missing", len(missing), len(keys), flush=True)
    with belt.ThreadPoolExecutor(2) as pool:
        files = dict(zip(sorted(keys), pool.map(acquire, sorted(keys))))

    @lru_cache(None)
    def load(*k):
        f = files[k]
        d["pins"][f.name] = digest(f)
        return core.read_tile(f, True) if f.stat().st_size else None

    values = depths(missing)
    for k, v in missing.items():
        p = v["point"]
        alt = core.elev_at(*p, zoom=14, loader=load)
        v.update(snow(p, alt, v["region"], values))
        v["tier"] = "strict" if v["strict"] else "wide" if v["wide"] else "live-only"
    dump(T / "cells", d)
    print(collections.Counter(x["tier"] for x in d["rows"].values()), flush=True)


if __name__ == "__main__":
    cells()
    complete()
