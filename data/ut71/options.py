from rings import *
from snowrecon_owner_blocks import groups
from native import jobs, readpart
from snowrecon_ut_blocks_finish import contact


def valid(v):
    return v["uncovered_m2"] < 0.1 and (
        v["area_m2"] == 0 or (v["strip"] and v["width_m"] <= 5 and v["depth_m"] <= 5)
    )


def blocks():
    geo = full()
    prior = load(D / "prior.json.gz")
    m = mask()
    raw = load(W / "inside.gz")
    layers = {name: trees(name) for name in ("sma", "state")}
    padtree = sh.STRtree(pad()[1])
    fwd = project(32612, 5070)
    back = project(5070, 32612)
    operating = sh.STRtree([sh.from_wkb(x) for x in load(W / "ski.gz")])
    out = {}
    usable = {k: sh.set_precision(p, 1e-6) for k, p in candidates().items()}
    for i, k in targets():
        c, root = k.split("|")
        p = geo[k]
        assert p.symmetric_difference(sh.geometry.shape(raw[k])).area == 0
        ledger = {}
        seen = set()
        for index, (pid, private, h) in enumerate(read(W / f"{i}.ring")):
            key = c + "|" + (pid or "")
            linked = key in geo and private
            q = geo[key] if linked else sh.geometry.shape(h)
            if key == k or linked and key in seen:
                continue
            seen.add(key)
            info = contact(p, q)
            r = dict(contact=info, private=private)
            ledger[pid if linked else "record " + str(index)] = r
            if not linked:
                r.update(reason="public or unkeyed")
                continue
            if pid in prior:
                r.update(reason="prior", cite=prior[pid])
                continue
            if not info["connected"]:
                r.update(reason="corner, gap or conflict")
                continue
            if not m.covers(q):
                r.update(reason="mask edge", outside_m2=q.difference(m).area)
                continue
            dist = q.distance(operating.geometries[operating.nearest(q)])
            r["ski_gap_m"] = dist
            if dist <= 5:
                r.update(reason="not a lead: resort or club land")
                continue
            pg = transform(fwd, q)
            pub = clipped(padtree, pg.envelope.buffer(100))
            v, keep = boundary(pg, pub, pub)
            v.update(uncovered_m2=0)
            cuts = {"pad": v}
            piece = sh.make_valid(transform(back, keep)).intersection(q)
            for name, layer in layers.items():
                rect = q.envelope.buffer(80)
                localparts = {a: clipped(t, rect) for a, t in layer.items()}
                pub = sh.union_all(
                    [z for a, z in localparts.items() if a not in ("Private", "PVT")]
                )
                v, clip = boundary(q, pub, pub)
                v["uncovered_m2"] = q.difference(
                    sh.union_all(list(localparts.values()))
                ).area
                cuts[name] = v
                piece = piece.difference(pub)
            r["sources"] = cuts
            if not all(valid(v) for v in cuts.values()):
                r.update(reason="coverage or public conflict")
                continue
            piece = sh.set_precision(piece, 1e-6)
            if not contact(usable[k], piece)["connected"]:
                r.update(reason="separated after clip", gap_m=usable[k].distance(piece))
                continue
            usable[key] = piece
            r.update(reason="connected")
        out[k] = ledger
    dump(W / "contacts.gz", out)
    selected = {k: usable[k] for i, k in targets()}
    for k, rows in out.items():
        for pid, r in rows.items():
            if r["reason"] == "connected":
                key = k.split("|")[0] + "|" + pid
                selected[key] = usable[key]
    dump(W / "blocks.gz", {k: sh.geometry.mapping(v) for k, v in selected.items()})
    print(Counter(r["reason"] for a in out.values() for r in a.values()), flush=True)
    tasks = jobs(selected.values())
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(readpart, tasks))


if __name__ == "__main__":
    blocks()
