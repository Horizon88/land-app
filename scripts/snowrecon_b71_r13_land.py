"""Join the 5 m perimeter and the complete approach to the pinned town archive."""

from snowrecon_b71_r13_native import *
from snowrecon_b71_r12_permit import measure_lots
import zipfile, fiona


def city(g):
    for t in read(T / "public/log.json"):
        if not t["name"].endswith(".zip"):
            continue
        f = T / "public" / t["name"]
        assert hashfile(f) == t["sha256"]
        z = zipfile.ZipFile(f)
        layer = next(x for x in z.namelist() if K in x and x.endswith(".shp"))
        # Decode Japanese ZIP entries independently of GDAL filename support.
        for s in ["shp", "shx", "dbf", "prj"]:
            (T / ("zone." + s)).write_bytes(z.read(layer[:-3] + s))
        with fiona.open(T / "zone.shp", encoding="CP932") as src:
            cut = sh.union_all(
                [sh.make_valid(shape(row.geometry)).intersection(g) for row in src.filter(bbox=g.bounds)]
            )
            yield dict(
                name=f.name,
                sha256=t["sha256"],
                layer="Urban planning" if f.name.startswith("A09") else "Use district",
                m2=v.local(cut).area if cut.area else 0,
            )


def band(g):
    keys = v.tilekeys(g)
    used = [u for u in keys if path(u).exists() and path(u).stat().st_size]
    if not used or len(keys) > 250:
        return dict(keys=len(keys), coverage="unresolved")
    z, tf = v.source(g, used)[:2]
    inside = v.r3.geometry_mask([core.to_metres(g, 3857)], z.shape, tf, invert=True, all_touched=True)
    pixels = z[inside & np.isfinite(z)]
    return dict(
        keys=len(keys),
        missing=int(inside.sum() - len(pixels)),
        min=float(pixels.min()) if len(pixels) else None,
        max=float(pixels.max()) if len(pixels) else None,
    )


def main():
    init()
    gs = pickle.loads((T / "wholeN").read_bytes())
    tree = sh.STRtree(gs)
    labels = read(T / "labels")
    hashes = ids(gs)
    sources = {"protection", "national", "A45"}
    cache = {}
    for q in select():
        h = q["shape"]
        if (T / ("land13" + h)).exists():
            continue
        g = geom(q)
        m = v.local(g)
        r = ledger()["results"][h]
        x = read(T / ("route" + h))
        paths = v.paths5(x)
        cat = read(T / ("flow" + h))["cat"]
        if cat.get("path"):
            paths["cat"] = v.local(sh.LineString(cat["path"]))
        access = paths["access"]
        own = {members(K)[str(i)] for i in q["group"]}
        rows = {}
        used = []
        candidates = sorted(tree.query(v.geo(sh.union_all([m.buffer(6), access]).envelope.buffer(1))))
        fresh = [
            i
            for i in candidates
            if hashes[i] not in cache
            and (v.local(gs[i]).distance(m) <= 5 or v.local(gs[i]).intersects(access))
        ]
        if fresh:
            for i, (info, _) in zip(fresh, measure_lots(K, gs[fresh])):
                name = hashes[i]
                cache[name] = dict(
                    number=labels[name],
                    bounds=band(gs[i]),
                    cuts=info["clips"],
                    retained_m2=info["retained_m2"],
                    original_m2=info["original_m2"],
                )
        for i in candidates:
            raw = gs[i]
            part = v.local(raw)
            if part.distance(m) > 5 and not part.intersects(access):
                continue
            name = hashes[i]
            other = m.difference(part) if name in own else m
            overlap = part.intersection(other)
            length = part.intersection(access).length
            if length:
                used.append(part)
            stop = r["perimeter"].get(name, {}).get("stop")
            if stop in sources or not stop:
                if any(not c["accepted"] for c in cache[name]["cuts"].values()):
                    stop = "permitted remainder" if cache[name]["retained_m2"] else "no remainder"
                elif stop in sources:
                    stop = None
            rows[name] = dict(
                cache[name],
                member=name in own,
                gap=part.distance(other),
                shared=part.boundary.intersection(other.boundary).length,
                overlap=overlap.area,
                strip=part.buffer(-2.5).is_empty,
                access=length,
                roles=[j for j, p in paths.items() if p.intersects(part)],
                eligibility=stop
                or ("eligible" if name in own or name in r["perimeter"] else "unresolved"),
            )
        assert set(r["perimeter"]) | own <= set(rows)
        zz = zones(g, K) + list(city(g))
        for t in zz:
            t.pop("geometry", None)
        print(h[:8], len(rows), flush=True)
        write(
            T / ("land13" + h),
            dict(lots=rows, gap=access.difference(sh.union_all(used)).length, zones=zz),
        )


if __name__ == "__main__":
    main()
