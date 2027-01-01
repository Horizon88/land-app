from terrain91 import *
from audit import cited


def parcels():
    data = {}
    for path in sorted(W.glob("parcels-*.gz")):
        for i, (c, k, h) in read(path).items():
            if not re.fullmatch("[a-zA-Z0-9./ -]+", k) or not any(
                a.isdigit() for a in k
            ):
                k = None
            data[i] = ("NV|" + c + "|" + k if k else None, sh.from_wkb(h))
    return data


def line(a):
    r = queue[a["index"]]
    return sh.LineString(
        [
            (r["x"] - 995 + 10 * (j % 1000), r["y"] + 8995 - 10 * (j // 1000))
            for j in a["cells"]
        ]
    )


def select():
    data = parcels()
    ids = list(data)
    tree = sh.STRtree([p for _, p in data.values()])
    regions = defaultdict(list)
    for f in sorted(W.glob("region-*.gz")):
        a = read(f)
        regions[a["area"]].extend(a["leaders"])
    out = {}
    old = read("data/nv78/lots.json.gz")["lots"]
    for name, rows in regions.items():
        selected = []
        seen = set()
        for r in sorted(rows, key=lambda a: (-a["rank_m"], a["index"], a["cells"][0])):
            path = line(r)
            if path.coords[-1] in seen:
                continue
            seen.add(path.coords[-1])
            if len(selected) >= 40:
                continue
            cuts = []
            for j in tree.query(path, predicate="intersects"):
                key, g = data[ids[j]]
                cuts.append(
                    dict(
                        parcel=key,
                        length_m=g.intersection(path).length,
                        prior=bool(key and (cited(key) or key in old)),
                    )
                )
            assert cuts
            selected.append(dict(r, hits=cuts))
        out[name] = dict(terminals=len(seen), selected=selected)
        print(
            name,
            len(seen),
            len(selected),
            Counter(
                a["parcel"].split("|")[1] if a["parcel"] else "?"
                for r in selected
                for a in r["hits"]
            ),
        )
    write(W / "selected", out)


def roots():
    return {
        a["parcel"]
        for v in read(W / "selected").values()
        for r in v["selected"]
        for a in r["hits"]
        if a["parcel"]
    }


if __name__ == "__main__":
    select()
