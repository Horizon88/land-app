from mosaic import *
import snowrecon_neighbour_evidence as n


def roadfile(code):
    name = f"tl_2025_{code}_roads.zip"
    if (CACHE / name).exists():
        return CACHE / name
    dest = W / name
    if not dest.exists():
        dest.write_bytes(
            get("https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name).content
        )
    return dest


@lru_cache(None)
def county():
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as ds:
        return {
            f.properties["GEOID"]: transform(xy, sh.geometry.shape(f.geometry))
            for f in ds
            if f.properties["STATEFP"] in ("49", "16", "56")
        }


def codes(p):
    return [k for k, q in county().items() if q.intersects(p.envelope.buffer(5000))]


def roads(p):
    area = transform(inv, p.envelope.buffer(5000))
    lines = []
    for k in codes(p):
        with fiona.open("zip://" + str(roadfile(k).resolve())) as ds:
            lines.extend(
                transform(xy, sh.geometry.shape(v.geometry))
                for v in ds.filter(bbox=area.bounds)
                if v.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            )
    assert lines
    return sh.union_all(lines)


def travel():
    g = candidates()
    jobs = [
        [k, None, None, sh.geometry.mapping(sh.make_valid(transform(inv, p)))]
        for k, p in g.items()
    ]
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    save(W / "travel", {k: n.travel(data, k) for k in g})


def run():
    g = candidates()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(roadfile, sorted({c for i, k in targets() for c in codes(g[k])})))
    travel()
    for i, k in targets():
        folder = W / str(i)
        path = folder / "result"
        if path.exists() or not (folder / "block.npy").exists():
            continue
        meta = read(folder / "block.info")
        if meta["missing"]:
            continue
        p = g[k]
        z = np.load(folder / "block.npy", mmap_mode="r")
        x, _, _, y = meta["bounds"]
        t = rasterio.transform.from_origin(x, y, 1, 1)
        r = nw.measure(folder, k, sh.make_valid(transform(inv, p)), z, t, roads(p))
        assert r["fit"] == load(W / "triaged.gz")[k]["fit"]
        save(path, r)
        print(i, r.get("return_m"), r.get("assessment"), flush=True)


if __name__ == "__main__":
    run()
