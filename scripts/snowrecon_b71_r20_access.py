"""Fixed endpoints. A point crossing is not evidence of a right of passage."""

from snowrecon_b71_r19_queue import *
import heapq

J = T / "lane20"
J.mkdir(exist_ok=True)


def network(ways, base, gate, features, lots):
    # Take whole ways meeting the local window, join by source node only.
    xy = {}
    adj = defaultdict(list)
    edges = []
    for i, kind, direction, pts in ways:
        if not any(abs(x - base[0]) < 0.08 and abs(y - base[1]) < 0.06 for _, x, y in pts):
            continue
        for a, x, y in pts:
            xy[a] = (x, y)
        for a, b in zip(pts, pts[1:]):
            if a[0] != b[0]:
                edges.append((a[0], b[0], direction))
    nodes = list(xy)
    p = dict(zip(nodes, sh.get_coordinates(v.local(sh.points(list(xy.values()))))))
    lines = sh.linestrings([[p[a], p[b]] for a, b, _ in edges])
    tree = sh.STRtree(lines)
    markers = defaultdict(list)
    ends = []
    gaps = []
    for j, ll in enumerate([base, gate]):
        pt = v.local(sh.Point(ll))
        i = tree.nearest(pt)
        a, b, _ = edges[i]
        line = lines[i]
        u = line.project(pt)
        gaps.append(pt.distance(line))
        if u <= 1e-7:
            ends.append(a)
        elif line.length - u <= 1e-7:
            ends.append(b)
        else:
            name = ("cut", j)
            p[name] = np.array(line.interpolate(u).coords[0])
            ends.append(name)
            markers[i].append((u, name))
    flags = defaultdict(int)
    for j, g in enumerate(features + lots):
        for i in tree.query(g, predicate="intersects"):
            flags[i] |= 1 << j
    for i, (a, b, direction) in enumerate(edges):
        path = [a] + [n for u, n in sorted(markers.get(i, []))] + [b]
        for u, w in zip(path, path[1:]):
            length = math.dist(p[u], p[w])
            mask = flags[i]
            if mask and i in markers:
                part = sh.LineString([p[u], p[w]])
                mask = sum(1 << j for j, g in enumerate(features + lots) if part.intersects(g))
            if direction >= 0:
                adj[u].append((w, length, mask))
            if direction <= 0:
                adj[w].append((u, length, mask))

    # State includes the distinct ways crossed, so repeated touches count once.
    def solve(mode):
        seq = 0
        start, end = ends
        queue = [(0, 0, 0, start, 0, None)]
        seen = {}
        while queue:
            _, dist, _, u, mask, prev = heapq.heappop(queue)
            if (u, mask) in seen:
                continue
            seen[u, mask] = prev
            if u == end:
                pts = []
                cur = (u, mask)
                while cur:
                    pts.append(p[cur[0]])
                    cur = seen[cur]
                pts.reverse()
                line = sh.LineString(pts) if len(pts) > 1 else sh.Point(pts[0])
                return dict(
                    metres=dist,
                    line=sh.get_coordinates(v.geo(line)).tolist(),
                    hits=[j for j, t in enumerate(features) if line.intersects(t)],
                    parcels=sum(int(line.intersects(x)) for x in lots),
                )
            for w, m, f in adj[u]:
                if mode == "avoid" and f:
                    continue
                nxt = (mask | f) & ((1 << len(features)) - 1) if mode == "minimum" else 0
                if (w, nxt) in seen:
                    continue
                seq += 1
                heapq.heappush(queue, (bin(nxt).count("1"), dist + m, seq, w, nxt, (u, mask)))
        return None

    return dict(
        edges=len(edges),
        gaps=gaps,
        shortest=solve("normal"),
        avoid=solve("avoid"),
        minimum=solve("minimum"),
    )


def run():
    setup19()
    old = read("docs/snowrecon_b71_r19.json")
    d = old["packet"]["15225"]["drawings"][0]
    base = d["base"]["point"]
    gate = d["route"]["target"]
    raw = pickle.loads((C / "chubu/local").read_bytes())
    ski = [
        (i, t, g)
        for i, t, g in raw
        if ("piste:type" in t or "aerialway" in t) and g.distance(sh.Point(gate)) < 0.05
    ]
    assert {i for i, _, _ in ski} == {x["way"] for x in old["approach"][d["id"]]["hits"]}
    features = [v.local(g) for i, t, g in ski]
    site = all_lots("15225")
    tree = sh.STRtree(site)
    keys = sorted(set(int(j) for _, _, g in ski for j in tree.query(g, predicate="intersects")))
    lots = list(v.local(site[keys]))
    area = next(
        t
        for t in read(north15.previous.SKI)["features"]
        if t["properties"]["id"] == "6e44f38d782016a3f6e8ada0281e91bc1e41f8dc"
    )
    print("lots", len(lots), flush=True)
    data = dict(
        archive=ledger()["archives"]["15225"],
        skiPin=hashfile(north15.previous.SKI),
        osmPin=old["pins"]["osm"],
        area=area,
        features=[
            dict(
                way=i,
                kind=t.get("piste:type") or t.get("aerialway"),
                line=mapping(g)["coordinates"],
                metres=f.length,
            )
            for (i, t, g), f in zip(ski, features)
        ],
        lotCount=len(lots),
    )
    ways = pickle.loads((C / "chubu/network").read_bytes())
    data["osm"] = network(ways, base, gate, features, lots)
    ways = []
    pins = {}
    for u, pin in old["roadPins"].items():
        f = locate19(u)
        assert hashfile(f) == pin
        pins[u] = pin
        if not f.stat().st_size:
            continue
        for x in read(f)["features"]:
            if x["geometry"]["type"] == "LineString":
                seq = [(tuple(a), *a) for a in x["geometry"]["coordinates"]]
                ways.append((len(ways), x["properties"]["rdCtg"], 0, seq))
    data["roadPins"] = pins
    data["rdcl"] = network(ways, base, gate, features, lots)
    for k in ["osm", "rdcl"]:
        for key, x in data[k].items():
            print(
                k,
                key,
                {i: v for i, v in x.items() if i != "line"} if isinstance(x, dict) else x,
                flush=True,
            )
    write(J / "access", data)


if __name__ == "__main__":
    run()
