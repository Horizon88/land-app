from leaders91 import *
import identity78, nv, flags78
from functools import lru_cache


def stem91(key):
    return lots.stem("NV", key[3:])


def geometry91():
    out = defaultdict(list)
    for key, p in parcels().values():
        if key:
            out[key].append(p)
    return {k: sh.union_all(v) for k, v in out.items()}


def contacts():
    geo = geometry91()
    anchors = {k: geo[k] for k in roots()}
    nv.W = flags78.W = identity78.W = edges.W = lots.WORK = W
    for f in W.glob("sma-*.gz"):
        for key, (tag, _, h) in read(f).items():
            write(W / ("object-" + key + ".gz"), [tag, h])
    trees = padtrees()
    with patch.object(nv, "inventory", lambda s: ({}, anchors)), patch.object(
        nv, "padtrees", lambda: trees
    ):
        nv.run(anchors)
        with patch.object(identity78, "inventory", lambda s: ({}, anchors)):
            identity78.run()
        ids = read(W / "identity")
        extra = {}
        for k, p in anchors.items():
            if not k.startswith("NV|Elko|"):
                continue
            for e in read(stem91(k))["neighbours"]:
                j = e["parcel"]
                if (
                    e["county"] != "Elko"
                    or not e["connected"]
                    or j not in ids.get(k.split("|")[-1], {}).get("same", [])
                ):
                    continue
                key = "NV|Elko|" + j
                if key in anchors or key in extra:
                    continue
                if key not in geo:
                    geo[key] = sh.union_all(
                        [
                            q
                            for c, i, v, q in getlots("NV", "NV", p.buffer(6).bounds)
                            if c == "Elko" and i == j
                        ]
                    )
                assert not geo[key].is_empty
                extra[key] = geo[key]
        write(W / "additions.gz", {k: p.wkb_hex for k, p in extra.items()})
        if extra:
            nv.run(extra)
        with patch.object(flags78, "inventory", lambda s: ({}, anchors.copy())):
            flags78.ski()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        contacts()
