from snowrecon_r151_land import *
import snowrecon_otaru_r142 as prior
import snowrecon_r145 as m


def save(k, x):
    (T / k).write_bytes(pickle.dumps(x))


def load(k):
    return pickle.loads((T / k).read_bytes())


def window():
    boxes = []
    for f in T.glob("pool*"):
        _, pool = load(f.name)
        if pool:
            boxes.append(
                sh.box(*sh.total_bounds([v[0] for v in pool.values()]))
                .buffer(0.001)
                .envelope
            )
    return sh.union_all(boxes)


def vector(file, zone, suffix=".shp", code=None):
    import zipfile, pyogrio.raw

    with zipfile.ZipFile(file) as archive:
        names = [
            a
            for a in archive.namelist()
            if a.lower().endswith(suffix) and (not code or code in a)
        ]
    assert names
    for name in names:
        raw = pyogrio.raw.read(
            f"/vsizip/{file.resolve()}/{name}", columns=[], bbox=zone.bounds
        )[2]
        arr = sh.from_wkb(raw)
        arr = arr[sh.intersects(zone, arr)]
        bad = ~sh.is_valid(arr)
        arr[bad] = sh.buffer(arr[bad], 0)
        yield from arr


def layers():
    assert prior.pins() == read(inp.HOK_B71_CENSUS)["sources"]
    zone = window()
    sh.prepare(zone)
    A = m.few.b.japan.CACHE
    for k in (
        "hoan",
        "kokuyu",
        "A45",
        "private_plan",
        "agriculture",
        "farmland",
        "A09",
        "A29",
    ):
        if (T / k).exists():
            continue
        if k in ("hoan", "kokuyu", "private_plan"):
            parts = prior.load_kind(
                A / "A13-15_01_GML.zip", k, zone, simplify=False, windowed=True
            )
        elif k in ("agriculture", "farmland"):
            parts = list(
                vector(
                    A / "A12-15_01_GML.zip",
                    zone,
                    "05.shp" if k == "agriculture" else "06.shp",
                )
            )
        else:
            parts = list(
                (vector if k == "A45" else prior.layer)(
                    prior.D / ("A45shp.zip" if k == "A45" else k + ".zip"),
                    zone,
                    code="SectionofUnit" if k == "A45" else None,
                )
            )
        # Divide very large polygons into non-overlapping spatial index pieces.
        small = []
        for g in parts:
            if sh.get_num_coordinates(g) < 1000:
                small.append(g)
                continue
            x, y, u, v = g.bounds
            for a in np.arange(math.floor(x * 20), math.ceil(u * 20)):
                for b in np.arange(math.floor(y * 20), math.ceil(v * 20)):
                    q = sh.clip_by_rect(g, a / 20, b / 20, (a + 1) / 20, (b + 1) / 20)
                    if not q.is_empty:
                        small.append(q if q.is_valid else q.buffer(0))
        save(k, small)
        print(k, len(small), flush=True)


def screen():
    core.transformer = lru_cache(96)(core.transformer)
    pool = {}
    counts = {}
    for f in sorted(T.glob("pool*")):
        counts[f.name[4:]], part = load(f.name)
        assert not pool.keys() & part.keys()
        pool.update(part)
    assert not pool.keys() & exclusions()[0]
    cells = read(T / "cells")["rows"]
    passing = {
        k: TIERS.index(v["tier"]) for k, v in cells.items() if v["tier"] in TIERS
    }
    tree = sh.STRtree([opp.snow.mesh_cell(k) for k in passing])
    ranks = np.array(list(passing.values()))
    for i, (g, x) in pool.items():
        js = tree.query(g, predicate="intersects")
        if not len(js):
            continue
        if len(set(ranks[js])) == 1:
            x["tier"] = int(ranks[js[0]])
            x["shares"] = (np.eye(3)[x["tier"]] * sum(x["shares"])).tolist()
        else:
            cut = sh.intersection(tree.geometries.take(js), g)
            shares = (
                np.bincount(
                    ranks[js], weights=sh.area(core.to_metres(cut, 32654)), minlength=3
                )
                / x["area"]
            )
            x.update(
                shares=shares.tolist(), tier=int(np.argmax(shares.cumsum() >= 0.5))
            )
    osm = osm_layers()
    for name in (
        "resort",
        "winter",
        "piste",
        "lift",
        "building",
        "hoan",
        "kokuyu",
        "A45",
        "private_plan",
        "agriculture",
        "farmland",
        "A09",
        "A29",
    ):
        tree = osm[name] if name in osm else sh.STRtree(load(name))
        sh.prepare(tree.geometries)
        for i, (g, x) in pool.items():
            if "stop" in x:
                continue
            js = tree.query(g, predicate="intersects")
            if not len(js):
                continue
            polys = tree.geometries.take(js)
            cut = (
                g
                if sh.covers(polys, g).any()
                else sh.union_all(sh.intersection(polys, g))
            )
            z = core.to_metres(cut, 32654)
            if z.area or name in ["piste", "lift", "resort"]:
                rec = dict(m2=z.area, length=z.length)
                x.setdefault("overlaps", {})[name] = rec
                if name in ["hoan", "kokuyu", "A45"] and z.area < x["area"]:
                    lot = core.to_metres(g, 32654)
                    if not z.intersects(lot.buffer(-5)):
                        a, b = 0.0, 5.0
                        for _ in range(28):
                            mid = (a + b) / 2
                            if z.intersects(lot.buffer(-mid)):
                                a = mid
                            else:
                                b = mid
                        rec.update(
                            depthM=a, review=True, percent=z.area * 100 / x["area"]
                        )
                if name not in [
                    "private_plan",
                    "agriculture",
                    "farmland",
                    "A09",
                    "A29",
                ]:
                    x["stop"] = name
        print(name, sum("stop" not in x for g, x in pool.values()), flush=True)
    save("filtered", (counts, pool))


if __name__ == "__main__":
    layers()
    screen()
