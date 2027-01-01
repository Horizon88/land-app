"""Only positive SMA private land without identified geometry. Never infer title."""

from search91 import *
from mask90 import polygons
from leaders91 import line
import fallback


def targets():
    return [
        r
        for r in queue
        if archive["windows"][r["order"]]["private_without_parcel_m2"] > 0
    ]


def rebuild():
    sources = {
        k: {
            int(i): (c, sh.from_wkb(h))
            for f in sorted(W.glob(k + "-*.gz"))
            for i, (c, a, h) in read(f).items()
        }
        for k in ["parcels", "sma"]
    }
    pad = padtrees()[0]
    for r in targets():
        i = r["order"]
        idx = read(W / f"index-{i}")
        rect = square(r)

        def clip(g):
            return sh.make_valid(sh.clip_by_rect(g, *rect.bounds))

        gross = polygons([clip(sources["parcels"][j][1]) for j in idx["parcels"]])
        sma = [sources["sma"][j] for j in idx["sma"]]
        usable = (
            polygons([clip(g) for c, g in sma if c == "PVT"])
            .difference(polygons([clip(g) for c, g in sma if c != "PVT"]))
            .difference(local(pad, rect))
        )
        gap = polygons([usable.difference(gross)])
        meta = archive["windows"][i]
        assert read(W / f"union-{i}")["source_sha256"] == meta["source_sha256"]
        assert abs(gap.area - meta["private_without_parcel_m2"]) < 1e-6 and gap.is_valid
        (W / f"gap-{i}.wkb").write_bytes(gap.wkb)


def fetchgap(r):
    if not tile(r).exists():
        win.fetch(("NV", r))


def run(r, kind="gap", mask=None, include=None):
    i = r["order"]
    p = sh.from_wkb((W / f"gap-{i}.wkb").read_bytes()) if mask is None else mask
    src = private.source_hash(p)
    summary = dict(
        index=i,
        area=region(r),
        source_sha256=src,
        origins=0,
        s2=0,
        s3=0,
        leaders=[],
        shortfalls={},
    )
    if not tile(r).exists():
        write(W / f"{kind}-{i}.gz", dict(summary, status="pending terrain"))
        return
    with rasterio.open(tile(r)) as ds:
        z = ds.read(1, masked=True).filled(np.nan)
        t = ds.transform
        assert (
            z.shape == (1000, 1000)
            and z.dtype == np.float32
            and ds.crs.to_epsg() == 32611
            and max(abs(a - b) for a, b in zip(ds.bounds, square(r).bounds)) < 0.001
            and np.isfinite(z).all()
        )
    summary.update(
        status="screened", dem_sha256=hashlib.sha256(tile(r).read_bytes()).hexdigest()
    )
    fits, tree = scan.seeds("NV")
    engine = complete.native()
    peak = np.empty(2)
    ends = set()
    for a in private.paths(z.astype(float), t, private=p, source_sha256=src):
        top = a["cells"][0]
        y, x = divmod(top, 1000)
        if not (100 <= x < 900 and 100 <= y < 900):
            continue
        summary["origins"] += 1
        score = gate.shortlist(a["drop_m"], scan.CAL)
        if not score["keep"]:
            summary["shortfalls"].setdefault("below_proxy_m", a["drop_m"])
            continue
        if include is not None and not include(dict(a, index=i)):
            continue
        summary["s2"] += 1
        _, j = tree.query(t * (x + 0.5, y + 0.5))
        fit = fits[j]
        engine.upper74(z.ctypes.data, 1000, 1000, top, peak.ctypes.data)
        if peak[1] < 50 or peak[0] - fit["floor_m"] < 150:
            summary["shortfalls"].setdefault(
                "upper",
                dict(
                    high_m=peak[0],
                    upper_m=peak[1],
                    provisional_floor_m=fit["floor_m"],
                    drop_m=a["drop_m"],
                ),
            )
            continue
        summary["s3"] += 1
        if a["cells"][-1] in ends:
            continue
        ends.add(a["cells"][-1])
        row = dict(
            **a,
            **score,
            index=i,
            high_m=peak[0],
            upper_m=peak[1],
            provisional_floor_m=fit["floor_m"],
        )
        assert p.covers(line(row))
        summary["leaders"].append(row)
    write(W / f"{kind}-{i}.gz", summary)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        if sys.argv[1] == "fetch":
            with ThreadPoolExecutor(3) as pool:
                list(pool.map(fetchgap, targets()))
            fallback.dem.W = W
            for r in targets():
                if not tile(r).exists():
                    if tile(r).with_suffix(".error").read_text() != "KeyError":
                        fetchgap(r)
                    if not tile(r).exists():
                        fallback.native("NV", r)
        else:
            rebuild()
            for r in targets():
                run(r)
