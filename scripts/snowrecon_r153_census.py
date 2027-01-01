"""Build the exclusion ledger and connected components before any northern native fit."""

from snowrecon_r153_land import *
import snowrecon_r151_bounds as bounds
import re
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

CENSUS153 = Path("docs/snowrecon_r153_census.json")


def previous():
    seen = {}
    for name, pin in S["pins"].items():
        if not name.startswith(("docs/", "data/")):
            continue
        assert digest(name) == pin
        raw = Path(name).read_bytes()
        for key in set(re.findall(rb'"([a-f0-9]{64})"', raw)):
            seen.setdefault(key.decode(), name)
        if name.endswith("plots.geojson"):
            for f in json.loads(raw)["features"]:
                if f.get("geometry"):
                    seen[few.c.digest(belt.shape(f["geometry"]))] = name
    return seen


LANE6 = S["publishedLane6"]


def lane6(ref=LANE6):
    product = json.loads(pinned(ref, "docs/snowrecon_b71_r6.json"))
    return {k for x in product["cards"] for k in x.get("lots", {})}


def screen():
    seen = previous()
    rows = {}
    for pref in ("02", "03", "05"):
        rows.update(read(T / ("land" + pref)))
    geoData = load("osm")
    overlay(rows, ((key, sh.STRtree(arr)) for key, arr in geoData.items()))
    survivors = {}
    for k, row in rows.items():
        g = sh.from_wkb(row.pop("wkb"))
        fp = row.pop("fp")
        if k in seen or fp in seen or r.gid(g) in seen:
            row.update(
                stop="prior", source=seen.get(k) or seen.get(fp) or seen[r.gid(g)]
            )
            continue
        for name in [
            "protection",
            "national",
            "forest2025",
            "A45",
            "building",
            "piste",
            "lift",
            "resort",
            "development",
        ]:
            v = row["layers"].get(name)
            if v:
                row.update(stop=name)
                break
        else:
            survivors[k] = g
    for f in sorted(T.glob("sample0*")):
        for k, x in read(f).items():
            if k not in rows:
                assert x["stop"]
                rows[k] = dict(x, code=f.name[-5:])
    print(Counter(v.get("stop") for v in rows.values()), flush=True)
    other = lane6()
    for k in other.intersection(rows):
        row = rows[k]
        if "stop" in row:
            row["also"] = row["stop"]
        row.update(stop="lane 6", laneSource=LANE6)
        survivors.pop(k, None)
    assert not other.intersection(survivors)
    save("eligible", survivors)
    dump(T / "allrows", rows)


def graph():
    raw = load("eligible")
    ids = sorted(raw)
    arr = np.array([raw[k] for k in ids])
    a, b = sh.STRtree(arr).query(arr, predicate="intersects")
    sel = a < b
    a, b = a[sel], b[sel]
    cut = sh.intersection(arr[a], arr[b])
    ok = sh.length(cut) > 0
    overlaps = []
    for j in np.flatnonzero(sh.area(cut) > 0):
        v = local(cut[j])
        ok[j] = v.buffer(-2.5).is_empty
        overlaps.append([int(a[j]), int(b[j]), v.area, width(v), bool(ok[j])])
    a, b = a[ok], b[ok]
    n, labs = connected_components(
        coo_matrix((np.ones(len(a)), (a, b)), shape=(len(ids),) * 2), directed=False
    )
    groups = [np.flatnonzero(labs == j).tolist() for j in range(n)]
    geom = {}
    rows = {}
    for i, members in enumerate(groups):
        g = sh.union_all(arr[members])
        v = local(g)
        if not v.is_valid:
            v = v.buffer(0)
        x = rows[str(i)] = dict(area=v.area, size=len(members))
        if v.area < 30000:
            x.update(reason="area", limit=30000, margin=30000 - v.area)
            continue
        inner = v.buffer(-10)
        diagonal = max(
            (
                math.hypot(e - w, n - s)
                for w, s, e, n in sh.bounds(sh.get_parts(inner))
                if np.isfinite(w)
            ),
            default=0,
        )
        x["diagonal"] = diagonal
        if diagonal < 300:
            x.update(reason="inset diagonal", limit=300, margin=300 - diagonal)
            continue
        x["keys"] = bounds.tilekeys(g)
        geom[str(i)] = g
    print(
        len(ids),
        len(groups),
        len(geom),
        sum(len(x["keys"]) for x in rows.values() if "keys" in x),
        flush=True,
    )
    save("north", geom)
    dump(
        T / "components",
        dict(
            ids=ids,
            groups=groups,
            rows=rows,
            edges=np.stack([a, b], axis=1).tolist(),
            overlaps=overlaps,
        ),
    )


def census():
    d = read(T / "components")
    lots = read(T / "allrows")
    towns = read(T / "towns")
    cells = read(T / "cells")
    gs = load("north")
    cache = ROOT / "r153-coarse"
    cache.mkdir(exist_ok=True)
    ks = sorted(set(k for g in gs.values() for k in bounds.keys(g)))
    print(len(ks), "coarse keys", flush=True)
    import snowrecon_r151_cells as tiles

    with patch.object(tiles, "CACHE", cache), ThreadPoolExecutor(2) as pool:
        list(pool.map(tiles.acquire, ks))
    bounds.CACHE = cache
    d["coarsePins"] = {p.name: digest(p) for p in sorted(cache.glob("14-*.png"))}
    assert digest(C / "station.npz") == M["sha256"]["station.npz"]
    with np.load(C / "station.npz") as f:
        origin = f["station"].tolist()
    resorts = sh.STRtree(local(sh.force_2d(np.array(load("osm")["resort"]))))
    for i, x in d["rows"].items():
        members = [lots[d["ids"][j]] for j in d["groups"][int(i)]]
        x["towns"] = sorted({v["code"] for v in members})
        if i not in gs:
            continue
        v = local(gs[i])
        if not v.is_valid:
            v = v.buffer(0)
        p = v.representative_point()
        lon, lat = geo(p).coords[0]
        x.update(bounds.coarse(v, None))
        x.update(
            marginCM=max(cells[j]["margin"] for v in members for j in v["cells"]),
            morioka=G.inv(lon, lat, *origin)[2],
            resort=p.distance(resorts.geometries[resorts.nearest(p)]),
            view=dict(clear=[], reason="outside pinned sightline DSM"),
        )
        print(i, x["drop"], flush=True)

    def order(i):
        x = d["rows"][i]
        return (
            -x["marginCM"],
            -x["drop"],
            not 15 <= (x["grade"] or 0) <= 25,
            x["morioka"],
            x["resort"],
            not x["view"]["clear"],
            -x["area"],
        )

    for code, row in towns.items():
        if row["status"] != "verified":
            continue
        cellset = [(k, v) for k, v in cells.items() if code in v["towns"]]
        row["tiers"] = {
            key: dict(
                count=len(seq),
                wholeCellM2=sum(local(hs.climate.mesh_cell(k)).area for k in seq),
            )
            for key in set(v["stop"] for k, v in cellset)
            for seq in [[k for k, v in cellset if v["stop"] == key]]
        }
        row["blocks"] = Counter(
            "1–3" if v["size"] <= 3 else "4–5" if v["size"] <= 5 else "6+"
            for v in d["rows"].values()
            if code in v["towns"]
        )
    d.update(
        lane6=dict(head=LANE6, reserved=len(lane6()), intersection=[]),
        towns=towns,
        cells=cells,
        lots=lots,
        queue=sorted(gs, key=order),
        projected=len({k for i in gs for k in d["rows"][i]["keys"]}),
        scope=digest("scripts/snowrecon_r153_scope.json"),
        osm=read(T / "osmpins"),
        sources=read(T / "sourcePins"),
    )
    dump(CENSUS153, inp.stamped(inp.R153_CENSUS, d))


if __name__ == "__main__":
    screen()
    graph()
    census()
