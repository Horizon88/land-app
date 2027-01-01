from prepare113 import *
from first114 import D
from queue114 import jobs, load
import block112, masks113, sys


def prepare(a, keys):
    folder = W / a
    folder.mkdir(exist_ok=True)
    c = keys[0].split("|")[1]
    ids = sorted({i for k in keys for i in parts(k)})
    f = folder / "geo"
    if not f.exists():
        raw = s.get_geo(c, ids)
        write(f, {i: g.wkb_hex for i, g in raw.items()})
    raw = {i: sh.from_wkb(v) for i, v in read(f).items()}
    p = sh.union_all(list(raw.values()))
    print(a, len(ids), p.bounds, flush=True)
    if not (folder / "block.npy").exists():
        layout = load("../snowrecon_us_blocks_ut_nv_id/layouts")[keys[0].split("|")[-1]]
        (source,) = next(iter(layout["fits"].values()))["windows"]
        ref = load("../snowrecon_us_blocks_ut_nv_id/windows")["windows"][source]
        with ThreadPoolExecutor(5) as pool:
            n.mosaic.acquire(a, p, [w["url"] for w in ref["windows"]], pool, 32612)
    info = read(folder / "block.info")
    print(a, "missing", info["missing"], flush=True)
    write(D / (a + "-grid.json"), info)

    def coverage(u, box, col):
        with patch.object(masks113, "W", folder):
            rows = masks113.filtered(u, box, col)
        if p.difference(sh.union_all([h for _, h in rows])).area >= 0.1:
            return shapes(u, box, col)
        return rows

    with patch.object(block112, "shapes", coverage):
        layers = masks(p)
    kept = {}
    details = {}
    for i, g in raw.items():
        q, checks = shared.permitted_footprint(g, layers)
        kept[i] = q.wkb_hex
        details[i] = dict(checks=checks, raw_m2=g.area, retained_m2=q.area)
    write(D / (a + "-lots.json"), details)
    write(folder / "kept", kept)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for a, keys in jobs().items():
            if a in sys.argv:
                try:
                    prepare(a, keys)
                except Exception:
                    import traceback

                    traceback.print_exc()
