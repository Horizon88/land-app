"""Intersect each cadastral feature separately with 1 km fee-edge strips in EPSG:5070."""

from mechanics102 import split

from source102 import *
import snowrecon_fs_edge_corners as edge
from hashlib import sha256
from collections import defaultdict
import numpy as np


def folder(k):
    return W / ("v2" + k if k in ("Custer", "Lemhi", "Clark") else k)


def rows(k):
    d = folder(k)
    assert (d / "done").exists()
    for p in sorted(d.iterdir()):
        if p.name.isdigit():
            for i, g in read(p):
                if g:
                    yield i, polygon(transform(xy, sh.geometry.shape(g)))


def tree(gs):
    return sh.STRtree(sh.get_parts(list(gs)))


def cut(t, b):
    return edge.clip(t, b)


def digest(a):
    return sha256(
        b"".join(sh.normalize(g).wkb for i, g in sorted(a.items()))
    ).hexdigest()


def run():
    fee, nf, tribe = edge.layers("id")
    for reg, cs in REGIONS.items():
        tag = reg.split()[0]
        if not all((folder(k + tag) / "done").exists() for k in ("idl", "sma")):
            continue
        idl, sma = [tree(g for i, g in rows(k + tag)) for k in ("idl", "sma")]
        for c in cs:
            path = W / (c + ".strip")
            if path.exists() or not (folder(c) / "done").exists() or c == "Lemhi":
                continue
            lots = dict(rows(c))
            keys = list(lots)
            idx = sh.STRtree(list(lots.values()))
            county = transform(xy, counties[c])
            out = defaultdict(list)
            x, y, X, Y = county.bounds
            for a in range(int(x) - 1, int(X) + 1, 12000):
                for b in range(int(y) - 1, int(Y) + 1, 12000):
                    tile = sh.box(a, b, a + 12000, b + 12000)
                    ix = idx.query(tile)
                    if not len(ix):
                        continue
                    local = tile.buffer(1050).envelope
                    forest = cut(nf, local)
                    if forest.is_empty or forest.boundary.distance(tile) > 1000:
                        continue
                    land = cut(idl, tile).intersection(tile).intersection(county)
                    if not land.area:
                        continue
                    for t in [fee, sma, tribe]:
                        land = land.difference(cut(t, tile))
                    if not land.area:
                        continue
                    near = forest.boundary.intersection(local.buffer(-10))
                    band = polygon(land.intersection(near.buffer(1000)))
                    sh.prepare(band)
                    for i, g in split(
                        {keys[j]: lots[keys[j]] for j in ix}, band
                    ).items():
                        out[i].append(g)
            polys = {i: sh.union_all(gs) for i, gs in out.items()}
            log = dict(
                county=c,
                region=reg,
                features=len(read(folder(c) / "ids")),
                geometry=len(keys),
                pieces=len(polys),
                sha256=digest(polys),
            )
            print(log, flush=True)
            write(W / (c + ".log"), log)
            write(path, {i: g.wkb_hex for i, g in polys.items()})


if __name__ == "__main__":
    run()
