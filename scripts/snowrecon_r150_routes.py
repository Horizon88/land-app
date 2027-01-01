"""Offline OSM shortest paths with explicit terminal connectors."""

from snowrecon_r150 import *
from snowrecon_yubari_ring import getting_there


def facilities(d):
    folder0 = Path.home() / ".cache/snowrecon/story/access"
    source.access.sources(folder0)
    g = sh.union_all(
        [sh.geometry.shape(d["parcels"][k]["geometry"]) for k in d["lots"]]
    )
    key = d["id"]
    table = source.access.build(
        folder0, [("p1-wholesite", [[key, None, None, sh.geometry.mapping(g)]])]
    )
    assert getting_there(g, table, key) == d["travel"]
    return {
        k: table["points"][table["plots"][key][2 * i]][-2:]
        for k, i in zip(d["travel"], [0, 1, 3, 5, 6, 9, 10])
    }


def route():
    d = data()
    ends = facilities(d)
    ends["gate"] = d["choices"]["c"]["paths"]["approach"][-1]
    ends.update({k: v["point"] for k, v in d["choices"].items()})
    ways = pickle.loads((T / "network").read_bytes())
    ids, hw, one, seq = zip(*ways)
    del ways
    counts = np.array(list(map(len, seq)))
    nodes = np.array([p for a in seq for p in a])
    del seq
    xy = np.column_stack(core.transformer(4326, 32654)(*nodes[:, 1:].T))
    names, idx, inv = np.unique(
        nodes[:, 0].astype(np.int64), return_index=True, return_inverse=True
    )
    del nodes
    u = np.arange(len(xy))
    keep = np.ones(len(xy), bool)
    keep[counts.cumsum() - 1] = False
    u = u[keep]
    owner = np.repeat(np.arange(len(ids)), counts - 1)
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
        q = project(sh.Point(ll))
        q = np.array(q.coords[0])
        hits = np.flatnonzero(
            (np.abs(a[:, 0] - q[0]) < 5000)
            & (np.abs(a[:, 1] - q[1]) < 5000)
            & (length > 0)
        )
        if k == "b":
            hits = hits[owner[hits] == ids.index(226243551)]
        t = np.clip(((q - a[hits]) * delta[hits]).sum(1) / length[hits] ** 2, 0, 1)
        foot = a[hits] + t[:, None] * delta[hits]
        dist = np.linalg.norm(q - foot, axis=1)
        i = dist.argmin()
        j = hits[i]
        node = u[j] if t[i] == 0 else v[j] if t[i] == 1 else len(p) + len(extra)
        if node >= len(p):
            extra.append(foot[i])
            cuts[j].append((t[i], node))
        snap[k] = dict(
            node=int(node), metres=float(dist[i]), point=ll, way=ids[owner[j]]
        )
    p = np.vstack([p, *extra])
    links = []
    mask = np.ones(len(u), bool)
    for j, c in cuts.items():
        mask[j] = False
        path = [u[j]] + [i for t, i in sorted(c)] + [v[j]]
        links.extend((s, t, owner[j]) for s, t in zip(path, path[1:]))
    a0, b0, w0 = np.array(links).T
    u = np.r_[u[mask], a0]
    v = np.r_[v[mask], b0]
    owner = np.r_[owner[mask], w0]
    direction = np.array(one)[owner]
    src = np.r_[u[direction >= 0], v[direction <= 0]]
    dst = np.r_[v[direction >= 0], u[direction <= 0]]
    w = np.r_[owner[direction >= 0], owner[direction <= 0]]
    keys, first = np.unique(src * len(p) + dst, return_index=True)
    src, dst, w = src[first], dst[first], w[first]
    graph = csr_matrix(
        (np.linalg.norm(p[src] - p[dst], axis=1), (src, dst)), shape=(len(p), len(p))
    )
    result = {}
    for label in ("b", "c"):
        start = snap[label]["node"]
        dist, prev = dijkstra(graph, indices=start, return_predecessors=True)
        result[label] = {}
        for k, x in snap.items():
            if k in ("b", "c"):
                continue
            end = x["node"]
            if not np.isfinite(dist[end]):
                result[label][k] = dict(
                    reason="no directed path to closest mapped edge"
                )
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
                            source="hokkaido.pbf",
                        )
                    )
                else:
                    segments[-1]["end"] = i + 1
            result[label][k] = dict(
                metres=float(dist[end]),
                connectors=[snap[label]["metres"], x["metres"]],
                line=ll,
                segments=segments,
            )
        print(
            label, [(k, x.get("metres")) for k, x in result[label].items()], flush=True
        )
    print(snap, flush=True)
    dump(T / "routes", dict(snap=snap, routes=result))


if __name__ == "__main__":
    route()
