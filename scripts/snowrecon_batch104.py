"""One-site coarse replay, keeping the source calibration and the S3 flood."""

from snowrecon_remainder104 import (
    Counter,
    OLD,
    US,
    W,
    b,
    ctypes,
    edge,
    f,
    field,
    np,
    patch,
    paths,
    permitted_footprint,
    r,
    read,
    s,
    save,
    sh,
    sp,
    stage,
    subprocess,
    sys,
    transform,
    u,
)
from functools import lru_cache

MIN = 150 / paths.ratio["p90"]


@lru_cache(None)
def masks():
    sma = W / "sma"
    result = {
        k: u.index(sh.from_wkb(np.load(W / "strip" / (k + ".npy"), allow_pickle=True)))
        for k in ("pad", "tribal")
    }
    result["sma"] = u.index(
        [sh.from_wkb((sma / str(i)).read_bytes()) for i in read(sma / "ids")]
    )
    return result


@lru_cache(None)
def upper():
    lib = W / "upper.so"
    subprocess.run(
        [
            "clang++",
            "-std=c++17",
            "-O3",
            "-shared",
            "-fPIC",
            "-isysroot",
            "/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk",
            "scripts/snowrecon_gate74.cpp",
            "-o",
            lib,
        ],
        check=True,
    )
    fun = ctypes.CDLL(str(lib)).upper74
    fun.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 3 + [ctypes.c_void_p]
    fun.restype = None
    return fun


def check(p, floor):
    z, t = paths.grid(p)
    digest = sp.source_hash(p)
    rec = dict(source_sha256=digest, threshold_m=MIN, maximum_m=None, starts=0)
    peaks = np.empty(2)
    for path in sp.paths(z, t, private=p, source_sha256=digest):
        drop = path["drop_m"]
        if rec["maximum_m"] is None:
            rec["maximum_m"] = drop
        if drop < MIN:
            break
        start = int(path["cells"][0])
        upper()(z.ctypes.data, z.shape[1], z.shape[0], start, peaks.ctypes.data)
        high, rise = map(float, peaks)
        rec["starts"] += 1
        v = dict(
            drop_m=drop,
            start=start,
            upper_m=rise,
            high_m=high,
            above_m=None if floor is None else high - floor,
        )
        rec.setdefault("longest", v)
        if rise >= 50 and (floor is None or high - floor >= 150):
            rec["best"] = v
            break
    return rec


def roads(full):
    for code, (_, p) in f.n.county_shapes().items():
        if not p.intersects(full.envelope.buffer(0.025)):
            continue
        name = f"tl_2025_{code}_roads.zip"
        dest = s.W / name
        if dest.exists():
            continue
        if (f.n.w.CACHE / name).exists():
            dest.symlink_to(f.n.w.CACHE / name)
        else:
            blob = r.get(
                "Census roads",
                "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name,
                limit=40 * 2**20,
            )
            if blob:
                dest.write_bytes(blob)
    with patch.object(f.n.w, "CACHE", s.W):
        return f.n.roads(full, full.centroid.x)


def historical():
    excluded = {
        **read(OLD / "citations.json")["excluded"],
        **{k: "closed #668" for k in read(OLD / "handoff.json")},
    }
    excluded.update(
        {k: "Park closed" for k in read(US / "sweep100/park.json")["layouts"]}
    )
    return excluded


def batch(n):
    name = "mt%03d" % n
    folder = stage(name)
    assert len(list(folder.glob("state*"))) == len(read(folder / "top"))
    polys = field.polygons()
    rows = {}
    ledger = {}
    neighbours = {}
    shapes = {}
    old = historical()
    for block, g in field.blocks():
        root = block["corner"]
        adj = neighbours[root] = g["links"]
        box = sh.box(*sh.total_bounds([polys[i] for i in adj])).buffer(10).envelope
        layers = {k: edge.clip(t, box) for k, t in masks().items()}
        layers["state"] = sh.from_wkb((folder / ("state" + root)).read_bytes())
        full = transform(edge.ll, box)
        lines = roads(full)
        project = f.n.w.projector(full.centroid.x)[0]
        raw = {}
        for i in adj:
            raw[i], sources = permitted_footprint(polys[i], layers)
            ledger[i] = sources
        graph = {
            i: {j for j, v in links.items() if j in adj and v["reason"] == "same group"}
            for i, links in adj.items()
        }
        for lots in f.gate.same_owner(graph, dict.fromkeys(graph, 1), [root]):
            if len(lots) > 3:
                continue
            k = b.key(lots)
            if k in rows:
                rows[k]["ranks"].append(block["rank"])
                continue
            x = rows[k] = dict(
                lots=lots,
                ranks=[block["rank"]],
                claim=False,
                promote=False,
                land="unresolved",
                recorded_class=block["recorded_class"],
            )
            union = sh.union_all([raw[i] for i in lots])
            fragments = sorted(sh.get_parts(union), key=lambda p: -p.area)
            x["parts_m2"] = [p.area for p in fragments]
            p = fragments[0] if fragments else sh.union_all([polys[i] for i in lots])
            ll = transform(edge.ll, p)
            shapes[k] = sh.geometry.mapping(ll)
            x["road_m"] = (
                transform(project, ll).distance(lines) if lines is not None else None
            )
            x["fit"] = b.prev.fit(p)
            x["max_overlap_m"] = max(
                max(z["width_m"], z["depth_m"])
                for i in lots
                for z in ledger[i].values()
            )
            if k in old:
                x["reason"] = old[k]
                continue
            if x["max_overlap_m"] > 5:
                x["reason"] = "boundary review"
                continue
            if not fragments or not all(p.intersection(raw[i]).area > 0 for i in lots):
                x["reason"] = "disconnected"
                continue
            file = folder / (k + ".trace")
            if not file.exists():
                save(file, check(p, x["fit"]["floor_m"]))
            t = x["screen"] = read(file)
            x["reason"] = (
                "below S2-P threshold"
                if not t["starts"]
                else (
                    "no qualifying upper terrain"
                    if not t.get("best")
                    else (
                        x["fit"]["status"]
                        if x["fit"]["status"] != "qualified"
                        else (
                            "road unresolved"
                            if x["road_m"] is None
                            else (
                                "road beyond 1000 m" if x["road_m"] > 1000 else "queued"
                            )
                        )
                    )
                )
            )
        print(name, block["rank"], len(rows), flush=True)
    save(folder / "shapes", shapes)
    save(folder / "layouts", rows)
    save(folder / "layers", ledger)
    save(folder / "links", neighbours)
    print(
        "batch",
        n,
        len(rows),
        sum("best" in x.get("screen", {}) for x in rows.values()),
        Counter(x["reason"] for x in rows.values()),
        flush=True,
    )


if __name__ == "__main__":
    for n in sys.argv[1:]:
        batch(int(n))
