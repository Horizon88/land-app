from snowrecon_r160_native import *
from snowrecon_r160_proof import box
from scipy.spatial.distance import pdist


def straight(z):
    # A positive witness is exact. A hull diameter below 300 m proves impossibility.
    upper = 0
    for part in sh.get_parts(z.buffer(-10)):
        pts = sh.get_coordinates(part.convex_hull)[:-1]
        if len(pts) < 2:
            continue
        diameter = float(pdist(pts).max())
        upper = max(upper, diameter)
        if diameter < 300:
            continue
        sh.prepare(part)
        points = sh.get_coordinates(part.exterior)
        for i, p in enumerate(points):
            q = points[i + 1 :]
            q = q[np.linalg.norm(q - p, axis=1) >= 300]
            if len(q):
                lines = sh.linestrings(
                    np.stack((np.broadcast_to(p, q.shape), q), axis=1)
                )
                good = np.where(sh.covers(part, lines))[0]
                if len(good):
                    line = lines[good[0]]
                    return dict(
                        witness=sh.geometry.mapping(geo(line)), length=line.length
                    )
    return dict(hullBound=upper)


def screen():
    a, g, ids, *_ = load("blocks")
    seq = load("ordered")
    by = load("by")
    d = read(T / "bounds")
    values = m.depths(
        {m.opp.snow.mesh_code(*x["point"][::-1]) for x in d.values() if "point" in x}
    )
    for k, x in d.items():
        if "point" in x:
            p = x["point"]
            x["snow"] = m.snow(
                p, x["z"], "Kamikawa" if p[0] > 141.6 else "Shiribeshi", values
            )
    write(T / "samples", d)
    out = {}
    queue = []
    for i in seq:
        if i.startswith("A"):
            continue
        parts = [d[k] for k in ids[i]] if i.startswith("O") else [d[i]]
        x = out[i] = {}
        small = a[i]["area"] < 30000
        if small:
            x.update(straight(g[i]))
            if x.get("hullBound", 300) < 300:
                x.update(
                    status="inset diameter", limit=300, margin=300 - x["hullBound"]
                )
                continue
        if any("lo" not in p for p in parts):
            x.update(status="native coverage unresolved")
            continue
        relief = max(p["hi"] for p in parts) - min(p["lo"] for p in parts)
        x["bound"] = relief
        if small and relief < 145:
            x.update(status="below 3 ha · relief bound", limit=145, margin=145 - relief)
            continue
        if small and "length" not in x:
            x.update(status="below 3 ha · straight span unproven")
            continue
        if any(p["snow"]["live"] != "pass" for p in parts):
            x.update(
                status="snow hold", snow=[p["snow"]["mesh"]["G02-12"] for p in parts]
            )
            continue
        x["status"] = "candidate"
    print(collections.Counter((i[0], x["status"]) for i, x in out.items()), flush=True)
    write(T / "screen", out)


if __name__ == "__main__":
    screen()


def allocate():
    files.update(load("extraFiles"))
    data = read(T / "screen")
    by = load("by")
    a, g, *_ = load("blocks")
    ordered = [
        k for k in load("ordered") if data.get(k, {}).get("status") == "candidate"
    ]
    todo = []
    known = set(files)
    for i in ordered:
        if len(todo) == 129:
            break
        missing = [k for k in by[i] if k not in known]
        if missing:
            inner = g[i].buffer(-10)
            for dist, k in sorted((inner.distance(box(k)), k) for k in missing):
                if dist <= 1000 and len(todo) < 129:
                    todo.append(k)
                    known.add(k)
    write(T / "second", todo)
    print(len(todo), flush=True)
    acquire(todo)
    save("allfiles", files)


def corridors():
    files.update(load("allfiles"))
    data = read(T / "screen")
    by = load("by")
    a, g, *_ = load("blocks")
    ordered = [
        k for k in load("ordered") if data.get(k, {}).get("status") == "candidate"
    ]
    used = set(k for i in ordered for k in by[i] if k in files)
    unknown = sorted(set(k for i in ordered for k in by[i] if k not in files))
    missing = sh.STRtree([box(k) for k in unknown])
    tree, refs = network(used, files)
    for i in ordered:
        z = g[i].buffer(-10)
        x = data[i]
        j = tree.nearest(z)
        seg = tree.geometries[j]
        gap = seg.distance(z)
        hole = missing.nearest(z)
        border = missing.geometries[hole].distance(z) if hole is not None else 1e8
        x.update(nearestSeen=gap, tile=refs[j][0])
        if border <= 1000:
            x.update(
                status="corridor unproven",
                unknownKey=unknown[hole],
                distanceToGap=border,
            )
        elif gap > 1000:
            x.update(
                status="outside corridor", limit=1000, margin=min(gap, border) - 1000
            )
        elif x["bound"] < 145:
            x.update(status="native relief ceiling", limit=145, margin=145 - x["bound"])
        else:
            x.update(status="replay")
    print(
        collections.Counter((i[0], a[i]["parent"], data[i]["status"]) for i in ordered),
        flush=True,
    )
    write(T / "corridors", data)
    save("network", (tree, refs, used))
