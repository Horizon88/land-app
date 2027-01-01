"""Run 143 D8. Expand on edge contact and retain raw metrics on WorldCover gaps."""

from snowrecon_b71_r13_native import *

a = north.a4


def raw_only(ll):
    return np.zeros(len(ll)), None


def audit(x):
    end = T / ("flow" + x["id"])
    if end.exists():
        return
    for radius in (500, 1000, 1600, 2200):
        window = v.box5(x, radius)
        keys = v.tilekeys(window)
        acquire13(keys)
        used = [k for k in keys if path(k).exists() and path(k).stat().st_size]
        src = v.source(window, used)
        z, tf, _ = v.r3.masked(window, *src[:2], 3)
        del src
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        dest, rev = a.a4.flow(z)
        _, sus = a.terrain.steep_runs(z, slope > 35, 3)
        paths = v.paths5(x)
        if radius == 500:
            with patch.object(north, "tilepath", path):
                out = north.exposure(x)
        if out["cat"]["feasible"]:
            paths["cat"] = v.local(sh.LineString(out["cat"]["path"]))
        seg = {}
        for k, line in paths.items():
            try:
                with patch.object(a, "cover", previous.cover), patch.object(a, "window", offline):
                    d = a.exposure(line, z, tf, slope, dest, rev)
            except ValueError as err:
                print("WorldCover", err, flush=True)
                with patch.object(a, "cover", raw_only):
                    d = a.exposure(line, z, tf, slope, dest, rev)
                d["open"] = d["trees"] = None
            hit = a.rasterize([line], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
            d.update(sustained=int((hit & sus).sum()), missing=int((hit & ~np.isfinite(z)).sum()))
            if k != "base":
                d["profile"] = a.profile(line, z, tf)
            seg[k] = d
        out.update(
            radius=radius,
            segments=seg,
            pins={k: hashfile(path(k)) for k in used},
            missingKeys=sorted(set(keys) - set(used)),
        )
        del z, rev, dest, slope
        print(x["id"][:8], radius, len(out["missingKeys"]), flush=True)
        if not any(d["edge"] for d in seg.values()):
            break
    write(end, out)


original = a.window


def offline(asset, start, size, live):
    return original(asset, start, size, False)


if __name__ == "__main__":
    init()
    sites = [read(T / ("route" + q["shape"])) for q in select()]
    acquire13([key for x in sites for key in v.tilekeys(v.box5(x, 500))])
    for x in sites:
        audit(x)
