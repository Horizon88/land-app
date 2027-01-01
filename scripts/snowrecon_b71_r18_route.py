"""Run 150 edge routing. An unavailable destination must not discard other routes."""

from snowrecon_hok_b71_r5 import *


def mapped_routes(T):
    folder = Path.home() / ".cache/snowrecon/story/access"
    access = old.report.prior.access
    access.sources(folder)
    group = read(T / "short")
    table = access.build(
        folder,
        [("p1-wholesite", [[x["id"], None, None, sh.geometry.mapping(shape5(x))] for x in group])],
    )
    starts = {}
    ends = {}
    for x in group:
        key = x["id"]
        x["travel"] = getting_there(shape5(x), table, key)
        starts[key] = ends[key] = x["point"]
        for k, i in zip(x["travel"], [0, 1, 3, 5, 6, 9, 10]):
            ends[key + "/" + k] = table["points"][table["plots"][key][2 * i]][-2:]
        ends[key + "/gate"] = x["road"]["point"]
    ways = pickle.loads((T / "network").read_bytes())
    ids, hw, one, seq = zip(*ways)
    del ways
    counts = np.array(list(map(len, seq)))
    nodes = np.array([p for a in seq for p in a])
    del seq
    xy = np.column_stack(core.transformer(4326, 32654)(*nodes[:, 1:].T))
    names, idx, inv = np.unique(nodes[:, 0].astype(np.int64), return_index=True, return_inverse=True)
    del nodes
    u = np.arange(len(xy))
    keep = np.ones(len(xy), bool)
    keep[counts.cumsum() - 1] = False
    u = u[keep]
    wayidx = np.repeat(np.arange(len(ids)), counts - 1)
    a, b = xy[u], xy[u + 1]
    p = xy[idx]
    u, v = inv[u], inv[u + 1]
    delta = b - a
    length = np.linalg.norm(delta, axis=1)
    # Insert snap points into their actual edge. Shared IDs alone join ways.
    cuts = collections.defaultdict(list)
    snap = {}
    extra = []
    for k, ll in ends.items():
        q = local(sh.Point(ll))
        q = np.array(q.coords[0])
        hits = np.flatnonzero(
            (np.abs(a[:, 0] - q[0]) < 5000) & (np.abs(a[:, 1] - q[1]) < 5000) & (length > 0)
        )

        if not len(hits):
            if "/" not in k:
                raise ValueError("unmapped start")
            continue
        t = np.clip(((q - a[hits]) * delta[hits]).sum(1) / length[hits] ** 2, 0, 1)
        foot = a[hits] + t[:, None] * delta[hits]
        dist = np.linalg.norm(q - foot, axis=1)
        i = dist.argmin()
        j = hits[i]
        node = u[j] if t[i] == 0 else v[j] if t[i] == 1 else len(p) + len(extra)
        if node >= len(p):
            extra.append(foot[i])
            cuts[j].append((t[i], node))
        snap[k] = dict(node=int(node), metres=float(dist[i]), point=ll, way=ids[wayidx[j]])
    p = np.vstack([p, *extra])
    links = []
    mask = np.ones(len(u), bool)
    for j, c in cuts.items():
        mask[j] = False
        path = [u[j]] + [i for t, i in sorted(c)] + [v[j]]
        links.extend((s, t, wayidx[j]) for s, t in zip(path, path[1:]))
    a0, b0, w0 = np.array(links).T
    u = np.r_[u[mask], a0]
    v = np.r_[v[mask], b0]
    wayidx = np.r_[wayidx[mask], w0]
    direction = np.array(one)[wayidx]
    src = np.r_[u[direction >= 0], v[direction <= 0]]
    dst = np.r_[v[direction >= 0], u[direction <= 0]]
    w = np.r_[wayidx[direction >= 0], wayidx[direction <= 0]]
    keys, first = np.unique(src * len(p) + dst, return_index=True)
    src, dst, w = src[first], dst[first], w[first]
    graph = csr_matrix((np.linalg.norm(p[src] - p[dst], axis=1), (src, dst)), shape=(len(p), len(p)))
    result = {}
    for label in starts:
        start = snap[label]["node"]
        dist, prev = dijkstra(graph, indices=start, return_predecessors=True)
        result[label] = {
            k.split("/")[1]: dict(reason="no mapped edge in the 5 km search window")
            for k in ends
            if k.startswith(label + "/") and k not in snap
        }
        for k, x in snap.items():
            if not k.startswith(label + "/"):
                continue
            end = x["node"]
            if not np.isfinite(dist[end]):
                result[label][k.split("/")[-1]] = dict(reason="no directed path to closest mapped edge")
                continue
            path = [end]
            while path[-1] != start:
                path.append(int(prev[path[-1]]))
            path = path[::-1]
            ll = np.column_stack(core.transformer(32654, 4326)(*p[path].T)).tolist()
            edges = w[np.searchsorted(keys, np.array(path[:-1]) * len(p) + path[1:])]
            segments = []
            for i, j in enumerate(edges):
                if not segments or segments[-1]["way"] != ids[j]:
                    segments.append(
                        dict(
                            way=ids[j],
                            highway=hw[j],
                            start=i,
                            end=i + 1,
                            status="unknown",
                            source="Chubu OSM",
                        )
                    )
                else:
                    segments[-1]["end"] = i + 1
            result[label][k.split("/")[-1]] = dict(
                metres=float(dist[end]),
                connectors=[snap[label]["metres"], x["metres"]],
                line=ll,
                segments=segments,
            )
        print(label, [(k, x.get("metres")) for k, x in result[label].items()], flush=True)

    for x in group:
        x["route"] = result[x["id"]]
        for k, v in x["route"].items():
            v["target"] = ends[x["id"] + "/" + k]
        print(x["id"][:8], x["route"]["gate"].get("connectors"))
    dump(T / "routed", group)


def context18(group, ways, ski, T, dest="context"):
    layers = {k: [] for k in ("buildings", "development", "lifts", "pistes")}
    for i, t, line in ways:
        closed = line.is_ring
        g = sh.Polygon(line).buffer(0) if closed else line
        if closed and t.get("building") not in (None, "no"):
            layers["buildings"].append(g)
        if t.get("piste:type"):
            layers["pistes"].append(line)
        if t.get("aerialway"):
            layers["lifts"].append(line)
        if (
            t.get("landuse") in ("residential", "winter_sports", "commercial")
            or t.get("tourism") == "resort"
            or t.get("leisure") == "resort"
            or "development" in t
            or "residential" in t
        ):
            layers["development"].append(g)

    out = {}
    for x in group:
        site = local(shape5(x))
        ring = site.buffer(500).difference(site)
        result = {}
        for k, parts in layers.items():
            tree = sh.STRtree(parts)
            hits = local(tree.geometries[tree.query(geo(site.buffer(501)), predicate="intersects")])
            result[k] = [int(sh.intersects(hits, a).sum()) for a in (site, ring)]
            if k == "buildings":
                result["density"] = [
                    sh.union_all(sh.intersection(hits, a)).area / a.area for a in (site, ring)
                ]
        near = sorted((site.distance(local(g)), name) for name, g in ski)
        result["areas"] = [v for v in near if v[0] <= 15000]
        result["inside"] = any(v[0] == 0 for v in near) or any(
            result[k][0] for k in ("development", "lifts", "pistes")
        )
        out[x["id"]] = result
    dump(T / dest, out)
