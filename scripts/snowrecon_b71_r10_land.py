"""Offline eligibility and upper bounds for whole parcels."""

from snowrecon_b71_r10_osm import *
from snowrecon_b71_r10_scope import SCOPE, inputs
from snowrecon_b71_r7_land import CACHE, PRESERVED, hold, shape, r
from snowrecon_b71_r9_native import prior, C9
import numpy as np, collections, re
from functools import lru_cache


def exclusions():
    s = read(SCOPE)
    hashes = set(s["reserved"])
    for p, b in inputs():
        assert s["files"][p] == sha(b), p
        if "_census" in p:
            continue  # component lists include unmeasured lots
        hashes.update(x.decode() for x in re.findall(rb"\b[a-f0-9]{64}\b", b))
    # Rebuild member signatures where the previous ledger stores only ordinal block IDs.
    a = read(r.C4)
    groups = (
        read("docs/snowrecon_hok_b71_r4_ledger.json")["rows"].keys()
        | read("docs/snowrecon_r152.json")["results"].keys()
    )
    groups.update(k[1:] for k in read("docs/snowrecon_r153.json")["results"] if k.startswith("H"))
    blocks = [
        sorted(a["ids"][j] for j in a["groups"][int(i)])
        for i in groups
        if i.isdigit() and len(a["groups"][int(i)]) <= 5
    ]
    write(T / "excluded", dict(hashes=sorted(hashes), blocks=blocks))


@lru_cache(None)
def excluded():
    d = read(T / "excluded")
    return set(d["hashes"]), set(map(tuple, d["blocks"]))


@lru_cache(None)
def windows():
    a = read("docs/snowrecon_b71_r6.json")["cards"]
    w = [shape(x["window"]) for x in a if x.get("window")]
    for rows in [prior, read(C9)["rows"]]:
        w.extend(shape(x["window"]) for x in rows.values())
    return sh.STRtree(w)


@lru_cache(None)
def resorts():
    assert hashfile(SKI) == SKI.stem
    return sh.STRtree(
        [
            sh.force_2d(shape(t["geometry"]))
            for t in read(SKI)["features"]
            if t["properties"]["status"] == "operating" and t.get("geometry")
        ]
    )


def region(k):
    return "hok" if k.startswith("01") else "tohoku" if int(k[:2]) <= 7 else "chubu"


def whole(k):
    with gzip.open(T / ("whole" + k)) as f:
        return sh.from_wkb(f.read().splitlines())


def ids(gs):
    return [
        sha(w) for w in sh.to_wkb(sh.normalize(sh.transform(gs, lambda a: np.round(a, 6))), byte_order=1)
    ]


def osm(k, gs):
    src = T / (region(k) + ".db")
    assert src.is_file()
    bins = set()
    for a, b, c, d in (sh.bounds(gs) * 10).astype(int):
        bins.update((x, y) for x in range(a, c + 1) for y in range(b, d + 1))
    with sqlite3.connect(src) as db:
        groups = collections.defaultdict(set)
        for x, y in bins:
            for key, b in db.execute("select kind,w from ways where x=? and y=?", (int(x), int(y))):
                groups[key].add(b)
    for key in ["piste", "winter", "lift", "building"]:
        q = sh.from_wkb(list(groups[key]))
        bad = ~sh.is_valid(q)
        q[bad] = sh.make_valid(q[bad])
        yield key, sh.STRtree(q)


def layers(pre, zone):
    from snowrecon_b71_r10_restore import pins as sources

    pins = sources()
    for kind, name, suffix in [
        ("A13", "protection", "10.shp"),
        ("A13", "national", "08.shp"),
        ("A45", "A45", "sectionofunit.shp"),
    ]:
        file = (
            ("A13-15_" + pre + "_GML.zip")
            if kind == "A13"
            else ("A45shp.zip" if pre == "01" else "A45-24_" + pre + "_SHP.zip")
        )
        p = next(
            (
                root / file
                for root in [CACHE / "hok-b71-r5", CACHE / "r142", PRESERVED, PRESERVED / "p1", T]
                if (root / file).is_file()
            ),
            None,
        )
        if p is None:
            yield name, None
            continue
        assert hashfile(p) == pins[file]
        parts = (
            r.prior.load_kind(
                p, "hoan" if name == "protection" else "kokuyu", zone, simplify=False, windowed=True
            )
            if kind == "A13"
            else list(r.vector(p, zone, suffix))
        )
        sh.prepare(parts)
        yield name, sh.STRtree(parts)


def remove(gs, active, tree, key):
    a, b = tree.query(gs[active])
    if not len(a):
        return np.array([], int)
    g = tree.geometries[b]
    h = gs[active[a]]
    mask = sh.intersects(g, h)
    if key not in ["piste", "lift", "operating", "window"]:
        i = np.flatnonzero(mask & ~sh.covers(g, h))
        mask[i] = ~sh.touches(g[i], h[i])
        if key in ["national", "A45"]:
            i = np.flatnonzero(mask)
            clipped = sh.intersection(g[i], h[i])
            mask[i] = ~sh.is_empty(sh.buffer(core.to_metres(clipped, 32654), -2.5))
    return np.unique(active[a[mask]])


def land(pre):
    disk()
    codes = [k for k, d in read(T / "towns").items() if k.startswith(pre) and d["file"]]
    assert codes
    active = {}
    flags = {}
    missing = []
    for k in codes:
        gs = whole(k)
        labels = ids(gs)
        banned = excluded()[0]
        f = np.array(["reserved" if h in banned else "" for h in labels], dtype="U20")
        if len(gs):
            for key, tree in [("window", windows()), ("operating", resorts())] + (
                [("hold", sh.STRtree(hold()))] if pre == "01" else []
            ):
                f[remove(gs, np.flatnonzero(f == ""), tree, key)] = key
            if (T / (region(k) + ".db")).exists():
                for key, tree in osm(k, gs):
                    f[remove(gs, np.flatnonzero(f == ""), tree, key)] = key
            elif region(k) == "tohoku":
                missing = ["building", "piste", "lift", "winter"]
            else:
                raise FileNotFoundError(region(k))
        active[k] = gs
        flags[k] = f
        print(k, collections.Counter(f), flush=True)
    zone = sh.box(*sh.total_bounds(np.concatenate(list(active.values())))).buffer(0.001)
    for key, tree in layers(pre, zone):
        print(pre, key, flush=True)
        if tree is None:
            missing.append(key)
            continue
        for k, g in active.items():
            f = flags[k]
            f[remove(g, np.flatnonzero(f == ""), tree, key)] = key
    for k, f in flags.items():
        write(T / ("land" + k), dict(flags=f.tolist(), missing=missing))
        print(k, collections.Counter(f), missing, flush=True)


if __name__ == "__main__":
    import sys

    if not (T / "excluded").exists():
        exclusions()
    for pre in sys.argv[1:]:
        land(pre)
