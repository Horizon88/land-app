from snowrecon_r160 import *


def available():
    files = load("files")
    dir = m.few.b.routes.CACHE / "gsi_rdcl"
    for p in (dir / "16").glob("*/*.geojson"):
        if p.is_file():
            files.setdefault(str(p.relative_to(dir).with_suffix("")), p)
    return files


def network(keys, files):
    m.rdcl_file = files.__getitem__
    m.roads.cache_clear()
    pieces = []
    refs = []
    for k in sorted(keys):
        if k not in files:
            continue
        for g, label in m.roads(k):
            pieces.append(g)
            refs.append((k, label))
    return sh.STRtree(pieces), refs


def rank(x):
    return (
        x.get("band", -1),
        not x.get("view"),
        -(x.get("bound") or 0),
        not 15 <= (x.get("grade") or 0) <= 25,
        x["count"],
    )


def census():
    a, g, ids, r, s, keys, skip, seen = load("blocks")
    for i in list(g):
        if not np.isfinite(a[i]["spanBound"]):
            del g[i]
            a[i].update(spanBound=0, stop="inset span", margin=300)
    seq = sorted(g, key=lambda i: rank(a[i]))
    files = available()
    todo = set(keys) - set(files)
    print("missing", len(todo), "available", len(keys) - len(todo), flush=True)
    queue = []
    by = {}
    for i in seq:
        ks = roadkeys(g[i])
        by[i] = ks
    save("ordered", seq)
    save("by", by)
    lookup = sorted(set(itertools.chain(*ids.values())))
    idx = {k: j for j, k in enumerate(lookup)}
    record = dict(
        rows=a,
        order=seq,
        skipped=seen,
        reserved=skip,
        ring=r,
        stops=s,
        ids=lookup,
        members={i: [idx[k] for k in group] for i, group in ids.items()},
    )
    print(len(seq), len(lookup), flush=True)
    write("docs/snowrecon_r160_census.json", record)


def bands():
    """Replace inherited parent bands with each reduced shape's own centroid band."""
    data = read("docs/snowrecon_r160_census.json")
    _, g, ids, *_ = load("blocks")
    parts = {}
    codes = {}
    for f in T.glob("01???"):
        raw = load(f.name)
        parts.update(raw)
        codes.update(dict.fromkeys(raw, f.name))
    centres = m.belt.lifts()
    geod = m.Geod(ellps="WGS84")
    for i, x in data["rows"].items():
        if i[0] == "A":
            continue
        p = (
            geo(g[i]).centroid
            if i in g
            else sh.union_all([parts[k] for k in ids[i]]).centroid
        )
        km = min(geod.inv(p.x, p.y, *pt)[2] / 1000 for pt in centres.values())
        x.update(
            band=int(km // 10) * 10, km=km, towns=sorted({codes[k] for k in ids[i]})
        )
    data["order"] = sorted(data["order"], key=lambda i: rank(data["rows"][i]))
    data["contacts"] = {x["id"]: x["contacts"] for x in read(inp.HOK_B71_R4)["covers"]}
    write("docs/snowrecon_r160_census.json", data)
