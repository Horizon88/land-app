"""Rebuild native footprints and isolate optional DEM5A evidence."""

from snowrecon_r154 import *
from snowrecon_r153_report import control


def footprints():
    groups = north153["groups"]
    ids = north153["ids"]
    pool = {
        k: sh.from_wkb(x["wkb"])
        for f in T.glob("sample0*")
        for k, x in read(f).items()
        if k in set_ids
    }
    out = {"H" + k: g for k, g in load("hok").items()}
    for i in north153["queue"]:
        out["T" + i] = sh.union_all([pool[ids[j]] for j in groups[int(i)]])
    assert all(r.gid(out[x["block"]]) == x["id"] for x in baseline["cards"])
    return out


set_ids = set(north153["ids"])


@lru_cache(40)
def load5(name):
    p = cache154 / name
    return core.read_tile(p, True) if p.stat().st_size else np.full((256, 256), np.nan)


def evidence(g, keys):
    tiles = sorted({parent(k) for k in keys})
    lo = math.inf
    hi = -math.inf
    covered = 0
    for name in tiles:
        _, x, y = map(int, name[:-4].split("-"))
        size = 2 * math.pi * 6378137 / 32768
        tf = bounds.from_origin(
            (x - 16384) * size, (16384 - y) * size, size / 256, size / 256
        )
        mask = r3.geometry_mask([core.to_metres(g, 3857)], (256, 256), tf, invert=True)
        v = load5(name)[mask]
        v = v[np.isfinite(v)]
        if len(v):
            covered += len(v)
            lo = min(lo, float(v.min()))
            hi = max(hi, float(v.max()))
    return dict(
        keys=tiles,
        pixels=covered,
        relief=hi - lo if covered else None,
        label="held: DEM1A required / accept_bounded_voids off",
    )


def audit():
    gs = footprints()
    out = {}
    assert control() == baseline["tsukioka"]
    assert (
        read(T / "controls") == baseline["controls"]
        and read(T / "bounds") == baseline["bounds"]
    )
    for i in ["T145"] + list(pending):
        x = baseline["results"][i]
        keys = x["keys"]
        for k in keys:
            assert path(k).exists() and digest(path(k)) == baseline["pins"][k], k
        z = measure(gs[i], keys)
        assert z["fit"] == x["fit"], i
        if i == "T145":
            assert z["trials"] == x["trials"]
            assert max(t["median"] for t in z["trials"]) == 137.1378731895062
            print("control", i, flush=True)
            continue
        assert not z["trials"]
        samples = x.get("samples", [])
        if x.get("line"):
            test = attempt_void(x["line"], keys)
            assert samples == [test], (i, samples, test)
        void = any(
            any(t[n] for n in ("baseVoid", "lineVoid", "corridorVoid")) for t in samples
        )
        missing = [k for k in keys if not path(k).stat().st_size]
        assert missing == x["empty"]
        coverage = x["fit"]["coverage"]
        reason = (
            "void on route"
            if void
            else (
                "no DEM1A"
                if not coverage
                else "partial DEM1A" if coverage < 1 else "profile void"
            )
        )
        out[i] = dict(
            status="unresolved",
            cause=reason,
            prior=x["reason"],
            coverage=coverage,
            towns=x["towns"],
            empty=missing,
            keys=keys,
            samples=samples,
            trackStatus="no qualifying lift, CR-B and 16 votes untested",
            evidence=evidence(gs[i], keys),
        )
        print(i, reason, flush=True)
    dump(T / "audit154", out)
    save("gs154", gs)


if __name__ == "__main__":
    coarse154()
    audit()


def endpoint_bound(g, x):
    # A failed diagnostic can be off-lot. Check *every* endpoint of the
    # unchanged lattice before deciding whether any lift pair was possible.
    src = source(g, x["keys"])
    grid, tf, _ = r3.masked(g, *src[:2], 3)
    crs = core.local_crs(g)
    p = m.free.lift.lattice(core.to_metres(g, crs).buffer(-m.free.lift.CLEARANCE))
    u, v = (~tf) * (p[:, 0], p[:, 1])
    heights = m.free.lift.map_coordinates(
        grid, [v - 0.5, u - 0.5], order=1, cval=np.nan
    )
    assert len(p) > 1 and np.isfinite(heights).all()
    low, high = np.argmin(heights), np.argmax(heights)
    points = np.column_stack(core.transformer(crs, 4326)(*p[[low, high]].T)).tolist()
    gain = float(np.ptp(heights))
    assert gain < m.free.lift.TBAR_MIN_GAIN == 80
    return dict(
        lattice=len(p),
        missing=0,
        low=float(heights[low]),
        high=float(heights[high]),
        extrema=points,
        limit=80,
        actual=gain,
        margin=80 - gain,
    )


def resolve():
    gs = load("gs154")
    d = read(T / "audit154")
    for i, x in d.items():
        if x["cause"] == "profile void":
            bound = endpoint_bound(gs[i], x)
            print(i, bound)
            x.update(status="fail", cause="native gain ceiling", bound=bound)
        if x["cause"] == "partial DEM1A":
            x["cause"] = "incomplete coverage"
        if not x["samples"]:
            x["route"] = "No eligible line. Base, lift and corridor untested."
        else:
            x["route"] = "Diagnostic only. Corridor counts include all touched pixels."
    dump(T / "resolved", d)
