"""Fresh 10 m screening on clipped private footprints. No regional mask or bottom test."""

import ctypes, subprocess, sys, math
from collections import Counter, defaultdict
from affine import Affine
from snowrecon_fill100 import s, source, prev, missing
from snowrecon_sweep100 import (
    native,
    f,
    field,
    a,
    r,
    edge,
    sh,
    transform,
    D,
    US,
    read,
    save,
    np,
    sp,
)

ratio = read(US / "gate74/calibration.json")["corridor"]["calibration"]


def grid(p):
    l, b, h, u = sp.upper_extent(p).bounds
    x, y = math.floor(l / 10) * 10, math.ceil(u / 10) * 10
    t = Affine(10, 0, x, 0, -10, y)
    z = np.full((math.ceil((y - b) / 10), math.ceil((h - x) / 10)), np.nan, np.float32)
    g = transform(
        edge.ll, sh.box(x, y - 10 * z.shape[0], x + 10 * z.shape[1], y)
    ).envelope.buffer(0.0004)
    l, b, h, u = g.bounds
    for lat in range(math.floor(b), math.ceil(u)):
        for lon in range(math.floor(l), math.ceil(h)):
            with edge.rio.open(source(f"n{lat+1}w{-lon}", [g])) as ds:
                win = edge.rio.features.geometry_window(ds, [g])
                arr = ds.read(1, window=win, masked=True).filled(np.nan)
                a.e.reproject(
                    arr,
                    z,
                    src_transform=ds.window_transform(win),
                    src_crs=ds.crs,
                    dst_transform=t,
                    dst_crs=5070,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                    resampling=a.e.Resampling.bilinear,
                    init_dest_nodata=False,
                )
    assert np.isfinite(z).all()
    return z, t


def check(p, floor, upper):
    z, t = grid(p)
    digest = sp.source_hash(p)
    peaks = np.empty(2)
    out = dict(
        source_sha256=digest,
        max_drop_m=0,
        eligible_starts=0,
        s3_starts=0,
        threshold_m=150 / ratio["p90"],
        transform=list(t),
        shape=z.shape,
    )
    for path in sp.paths(z, t, private=p, source_sha256=digest):
        drop = path["drop_m"]
        out["max_drop_m"] = max(out["max_drop_m"], drop)
        if drop < out["threshold_m"]:
            break
        start = int(path["cells"][0])
        upper(z.ctypes.data, z.shape[1], z.shape[0], start, peaks.ctypes.data)
        high, rise = map(float, peaks)
        out["eligible_starts"] += 1
        v = dict(
            start=start,
            end=int(path["cells"][-1]),
            drop_m=drop,
            rank_m=ratio["median"] * drop,
            high_m=high,
            upper_m=rise,
            above_m=high - floor if floor is not None else None,
        )
        out.setdefault("longest", v)
        if rise >= 50 and floor is not None and high - floor >= 150:
            out["s3_starts"] += 1
            out.setdefault("best", v)
    return out


def terrain():
    s.setup("mt")
    lib = s.W / "upper.so"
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
    upper = ctypes.CDLL(str(lib)).upper74
    upper.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 3 + [ctypes.c_void_p]
    upper.restype = None
    rows = read(s.W / "layouts")
    prior = read(prev / "layouts.json")
    excluded = f.gate.EXCLUDED
    for k, x in rows.items():
        x.pop("grid", None)
        x.pop("best", None)
        if k in prior:
            x["prior"] = sorted(set(x["prior"]) | {"corners97/layouts.json"})
            if "measurement" in prior[k] and x["land"] != excluded:
                x["reason"] = "previously measured or cited"
        if x["reason"] in (
            excluded,
            "disconnected after clip",
            "no private area",
            "pending public boundary",
            "previously measured or cited",
        ):
            continue
        p = max(
            sh.get_parts(
                sh.union_all(
                    [sh.from_wkb(a.land("MT", i)["private"]) for i in x["lots"]]
                )
            ),
            key=lambda z: z.area,
        )
        assert sp.source_hash(p) == x["source_sha256"]
        file = s.W / (k + ".trace")
        if not file.exists():
            save(file, check(p, x["fit"]["floor_m"], upper))
        v = x["screen"] = read(file)
        if x["reason"] != "boundary review":
            x["reason"] = (
                x["fit"]["status"]
                if x["fit"]["status"] != "qualified"
                else (
                    "below S2-P threshold"
                    if not v["eligible_starts"]
                    else (
                        "no qualifying upper terrain"
                        if not v["s3_starts"]
                        else (
                            "pending road data"
                            if x["road_m"] is None
                            else (
                                "road beyond 1000 m"
                                if x["road_m"] > f.gate.us.CFG["road_limit_m"]
                                else "queued"
                            )
                        )
                    )
                )
            )
        print(k, x["reason"], v["max_drop_m"], v["s3_starts"], flush=True)
    queue = sorted(
        (k for k, x in rows.items() if x["reason"] == "queued"),
        key=lambda k: (
            -rows[k]["screen"]["best"]["rank_m"],
            rows[k]["road_m"],
            len(rows[k]["lots"]),
            k,
        ),
    )
    first = {}
    for k in queue:
        first.setdefault(rows[k]["block"], k)
    queue.sort(key=lambda k: k not in first.values())
    jobs = {}
    shapes = read(s.W / "shapes")
    for k in queue:
        x = rows[k]
        if len(jobs) >= 8:
            x["reason"] = "outside native limit"
            continue
        i = x["grid"] = edge.bid("MT", x["lots"])
        jobs[i] = f.n.row(i, sh.geometry.shape(shapes[k]))
    save(s.W / "jobs", jobs)
    save(s.W / "layouts", rows)
    print("native", len(jobs), Counter(x["reason"] for x in rows.values()), flush=True)


def measure():
    s.setup("mt")
    native.run()


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
