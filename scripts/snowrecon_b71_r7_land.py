"""Mask only the registered lane-6 footprints, one prefecture at a time."""

from snowrecon_b71_r7_archives import *
import snowrecon_core as core
import snowrecon_hok_b71_r4 as r
import snowrecon_japan as japan
import snowrecon_scan as scan
import shutil, requests, zipfile
import shapely as sh
from shapely.geometry import shape, mapping
from functools import lru_cache

CACHE = Path.home() / ".cache/snowrecon"
PRESERVED = CACHE / "preserved-pr197-scan"


def guard():
    if shutil.disk_usage(T).free < 6 * 2**30:
        raise RuntimeError("pause downloads below 6 GiB")


def get(url, out):
    assert url.startswith(("https://nlftp.mlit.go.jp/", "https://cyberjapandata.gsi.go.jp/"))
    guard()
    for attempt in range(2):
        try:
            with requests.get(url, timeout=60, stream=True, allow_redirects=False) as res:
                if res.status_code in (401, 403) or res.is_redirect:
                    raise PermissionError(url)
                if res.status_code == 404:
                    return False
                res.raise_for_status()
                with out.with_suffix(".part").open("wb") as f:
                    for b in res.iter_content(262144):
                        guard()
                        f.write(b)
            out.with_suffix(".part").replace(out)
            return True
        except requests.RequestException:
            if attempt:
                raise


def resource(pref, a):
    if pref == "01" and a == "A45":
        return CACHE / "r142/A45shp.zip"
    name = f"A13-15_{pref}_GML.zip" if a == "A13" else f"A45-24_{pref}_SHP.zip"
    for root in [
        CACHE / "hok-b71-r5",
        PRESERVED,
        PRESERVED / "p1",
        CACHE / "closed",
        CACHE / "tohoku-sweep",
        CACHE / "honshu-belt-sweep",
        T,
    ]:
        if (root / name).is_file():
            return root / name
    url = f"https://nlftp.mlit.go.jp/ksj/gml/data/{a}/{name[:6]}/{name}"
    if not get(url, T / name):
        raise FileNotFoundError(url)
    return T / name


@lru_cache(None)
def hold():
    if not japan.N03.is_file():
        japan.N03 = PRESERVED / "ci-home" / japan.N03.name
    names = {n for _, n in japan.LISTED}
    return [
        sh.make_valid(shape(x["geometry"]))
        for x in scan.boundaries()
        if x["properties"]["N03_004"] in names
    ]


def cut(site, parts):
    q = [sh.intersection(site, p) for p in parts if site.intersects(p)]
    return sh.union_all(q)


def polygons(g):
    if g.geom_type == "Polygon":
        return [g] if g.area else []
    return [a for p in getattr(g, "geoms", []) for a in polygons(p)]


def land(pref, group):
    path = T / ("land" + pref)
    if path.exists():
        return
    windows = {x["id"]: sh.make_valid(shape(x["window"])) for x in group}
    zone = sh.union_all(list(windows.values()))
    remaining = dict(windows)
    layers = {k: {} for k in windows}
    sources = {}

    def apply(k, name, hit):
        g = remaining[k]
        clipped = sh.union_all(polygons(hit))
        if not clipped.is_empty:
            remaining[k] = sh.union_all(polygons(g.difference(clipped)))
        layers[k][name] = dict(
            ha=core.to_metres(clipped, core.local_crs(windows[k])).area / 10000,
            geometry=mapping(clipped) if not clipped.is_empty else None,
        )

    for a, pairs in [
        ("A13", [("protection", "10.shp"), ("national", "08.shp")]),
        ("A45", [("A45", "sectionofunit.shp")]),
    ]:
        f = resource(pref, a)
        sources[f.name] = hashfile(f)
        for name, suffix in pairs:
            hits = defaultdict(list)
            ix = sh.STRtree(list(remaining.values()))
            ids = list(remaining)
            for geom in r.vector(f, zone, suffix):
                for i in ix.query(geom, predicate="intersects"):
                    k = ids[i]
                    hits[k].append(geom.intersection(remaining[k]))
            for k in windows:
                apply(k, name, sh.union_all(hits[k]))
        if f.parent == T:
            f.unlink()
    rows = {}
    for x in group:
        k = x["id"]
        crs = core.local_crs(windows[k])
        if pref == "01":
            apply(k, "道有林 hold", cut(remaining[k], hold()))
        apply(k, "operating", cut(remaining[k], [shape(v["geometry"]) for v in x["near"]]))
        g = remaining[k]
        rows[k] = dict(
            original=core.to_metres(windows[k], crs).area / 10000,
            ha=core.to_metres(g, crs).area / 10000,
            layers=layers[k],
            geometry=mapping(g) if not g.is_empty else None,
        )
    write(path, dict(pins=sources, rows=rows))


def all_land():
    grouped = defaultdict(list)
    for x in seeds():
        grouped[x["pref"]].append(x)
    for pref, group in grouped.items():
        print(pref, len(group), flush=True)
        land(pref, group)


if __name__ == "__main__":
    all_land()
