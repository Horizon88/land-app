"""Continue the frozen Kuroishi fits on the original DEM1A tiles."""

import snowrecon_inputs as inp
import snowrecon_b71_r10_native as parent_native
from snowrecon_b71_r10_native import *
from snowrecon_b71_r10_archive import extract


def continued(q):
    h = q["shape"]
    g = sh.union_all([byid[old["members"]["02204"][str(i)]] for i in q["group"]])
    assert ids([g])[0] == h
    baseline = old["results"][h]
    trial = n.native.trial
    orig = v.m.fit

    def fit(*args):
        with patch.object(v.m.free, "CAP", 3000):
            out = orig(*args)
        assert out["fit_count"] == baseline["cap"]["available"]
        return out

    def batches(g, src, lines, hk, crs):
        # CR-B depends on the actual base. A complete 18 m halo proves the
        # void checks identical for every inset lift sharing that base.
        raw, tf = src[:2]
        halo = core.from_metres(core.to_metres(g, crs).buffer(18), crs)
        inside = v.r3.geometry_mask(
            [core.to_metres(halo, 3857)], raw.shape, tf, invert=True, all_touched=True
        )
        assert np.isfinite(raw[inside]).all() and min(l["clearance_m"] for l in lines) >= 10 - 1e-7

        def key(l):
            return tuple(l["line"][0]), l["base_m"]

        cache = {}
        votes = []
        for start in range(0, len(lines), 200):
            batch = lines[start : start + 200]
            todo = {key(l): l for l in batch if key(l) not in cache}
            if todo:
                cache.update(zip(todo, trial(g, src, list(todo.values()), hk, crs)))
            part = [dict(cache[key(l)], index=i) for i, l in enumerate(batch)]
            for t in part:
                t["index"] += start
                if start < 1000:
                    before = baseline["votes"][t["index"]]
                    assert before == {k: t[k] for k in before}
            votes.extend(part)
            if any(t["status"] == "road pending" for t in part):
                break
        return votes

    with patch.object(parent_native, "site", lambda q: g), patch.object(v.m, "fit", fit), patch.object(
        n.native, "trial", batches
    ):
        return measure(q)


def one_cap(q):
    out = T / ("cap" + q["shape"])
    if not out.exists():
        d = continued(q)
        write(out, d)
    d = read(out)
    return q["shape"][:10], len(d["votes"]), d["verdict"], d.get("reason")


def init():
    global old, byid
    setup()
    old = read(inp.B71_R10_LEDGER)
    rows = [q for q in read(CENSUS)["order"] + old["growth"] if "cap" in old["results"][q["shape"]]]
    assert len(rows) == 103 and all(q["k"] == "02204" for q in rows)
    for key in {k for q in rows for k in q["keys"]}:
        assert hashfile(locate(key)) == old["pins"][key]
    gs = whole("02204")
    byid = dict(zip(ids(gs), gs))
    return rows


if __name__ == "__main__":
    rows = init()
    with mp.get_context("fork").Pool(3) as pool:
        for x in pool.imap_unordered(one_cap, rows):
            print(x, flush=True)
