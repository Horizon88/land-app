"""Private search input only. Do not run traversal before module approval."""

from geometry90 import *


def parts(g):
    if g.geom_type == "Polygon":
        return [g] if g.area else []
    return [p for t in getattr(g, "geoms", []) for p in parts(t)]


def polygons(items):
    return sh.union_all([p for g in items for p in parts(g)]) if items else sh.Polygon()


def digest(g):
    return hashlib.sha256(sh.to_wkb(sh.normalize(g), byte_order=1)).hexdigest()


def extract():
    sources = {
        k: {
            int(i): (c, a, sh.from_wkb(h))
            for f in sorted(W.glob(k + "-*.gz"))
            for i, (c, a, h) in read(f).items()
        }
        for k in ["parcels", "sma"]
    }
    import snowrecon_nv_sweep as nv

    with nv.fiona.open("zip://" + str(nv.mt.CACHE / "tl_2025_us_county.zip")) as src:
        counties = {
            v.properties["NAME"]: transform(
                project(4269, 32611), sh.make_valid(sh.geometry.shape(v.geometry))
            )
            for v in src
            if v.properties["STATEFP"] == "32"
        }
    pad = padtrees()[0]
    for r in queue:
        i = r["order"]
        path = W / f"union-{i}"

        idx = read(W / f"index-{i}")
        info = dict(range=region(r), x=r["x"], y=r["y"], gaps={})
        for k, s in sources.items():
            if k not in idx:
                info["gaps"][k] = idx[k + "_error"]
            elif not set(idx[k]) <= s.keys():
                info["gaps"][k] = len(set(idx[k]) - s.keys())
        if info["gaps"]:
            write(path, info)
            continue
        rect = square(r)

        def clip(p):
            return sh.make_valid(sh.clip_by_rect(p, *rect.bounds))

        lots = [sources["parcels"][j] for j in idx["parcels"]]
        sma = [sources["sma"][j] for j in idx["sma"]]
        gross = polygons([clip(g) for _, _, g in lots])
        private = polygons([clip(g) for c, _, g in sma if c == "PVT"])
        other = polygons([clip(g) for c, _, g in sma if c != "PVT"])
        usable = private.difference(other).difference(local(pad, rect))
        result = polygons([gross.intersection(usable)])
        if result.is_empty:
            result = sh.Polygon()
        assert result.is_valid
        info.update(
            counties=dict(Counter(c for c, _, _ in lots)),
            parcels=len(lots),
            sma_objects=len(sma),
            source_sha256=digest(result),
            area_m2=result.area,
            private_without_parcel_m2=usable.difference(gross).area,
        )
        gap = usable.difference(gross)
        info["missing_by_county_m2"] = {
            c: gap.intersection(p).area
            for c, p in counties.items()
            if p.intersects(rect)
        }
        path.with_suffix(".wkb").write_bytes(result.wkb)
        write(path, info)
        print(i, info["range"], len(lots), round(result.area), flush=True)


if __name__ == "__main__":
    extract()
