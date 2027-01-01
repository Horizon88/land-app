"""Match extracts to published hashes. Keep parcel labels out of the ledger."""

from snowrecon_r154 import *
from itertools import islice

P1 = ROOT / "preserved-pr197-scan" / "p1"


def sample154():
    source_names = [n for n in spec["pins"] if n.endswith("sources.json")]
    texts = {p: Path(p).read_text() for p in source_names}
    sources = {}
    for p in (
        "docs/snowrecon_honshu_sweep.json",
        "docs/snowrecon_honshu_belt_sweep.json",
    ):
        towns = read(p)["towns"]
        for code, x in (
            towns.items()
            if isinstance(towns, dict)
            else ((x["code"], x) for x in towns)
        ):
            sources[code] = (
                p,
                {v[0] for k in ("lots", "under_size") for v in x.get(k, [])},
            )
    cells = read(T / "belt154")["cells"]
    w = windows()
    for code, x in read(T / "inv").items():
        if x["status"] != "verified":
            continue
        target = T / ("scan" + code)
        if target.exists():
            continue
        p = next(
            root / (code + ".lots")
            for root in (C, ROOT / "closed", P1, ROOT / "honshu-belt-sweep")
            if (root / (code + ".lots")).exists()
        )
        pin = digest(p)
        src = next(k for k, v in texts.items() if pin in v)
        ids = [
            k
            for k, v in cells.items()
            if v["stop"] == "qualified" and code in v["towns"]
        ]
        meshes = np.array([hs.climate.mesh_cell(k) for k in ids], dtype=object)
        tree = sh.STRtree(meshes)
        oldsrc, oldix = sources.get(code, (None, set()))
        out = dict(
            sha=pin,
            source=src,
            count=0,
            contacts=0,
            excludedPrior=[],
            small=[],
            lots={},
        )
        with p.open() as f:
            while lines := list(islice(f, 8192)):
                offset = out["count"]
                out["count"] += len(lines)
                if not ids:
                    continue
                labels, wkbs = zip(*(json.loads(line) for line in lines))
                gs = sh.from_wkb(wkbs)
                a, b = tree.query(gs, predicate="intersects")
                hits = defaultdict(list)
                for i, j in zip(a, b):
                    hits[int(i)].append(j)
                out["contacts"] += len(hits)
                for i, js in hits.items():
                    idx = offset + i
                    if idx in oldix:
                        out["excludedPrior"].append(idx)
                        continue
                    g = gs[i]
                    v = local(g)
                    shares = [
                        v.intersection(local(meshes[j])).area / local(meshes[j]).area
                        for j in js
                    ]
                    best = max(shares)
                    if best < 0.5:
                        out["small"].append([idx, best, ids[js[shares.index(best)]]])
                        continue
                    key = few.c.digest(g)
                    item = out["lots"][key] = dict(
                        index=idx,
                        code=code,
                        area=v.area,
                        share=best,
                        cells=[ids[j] for j, y in zip(js, shares) if y >= 0.5],
                        layers={},
                    )
                    gap = v.distance(w.geometries[w.nearest(v)])
                    if gap <= 50:
                        item.update(stop="lane 7", gap=gap, source=spec["seeds"])
                        continue
                    item.update(wkb=g.wkb_hex, fp=ledger.fingerprint(code, [labels[i]]))
        out["priorSource"] = oldsrc
        dump(target, out)
        print(
            code,
            out["contacts"],
            len(out["excludedPrior"]),
            len(out["lots"]),
            flush=True,
        )


if __name__ == "__main__":
    sample154()
