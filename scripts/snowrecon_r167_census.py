"""Compact exact sets. Graph vertices are sorted SHA-256 parcel identities."""

from snowrecon_r167 import *
from snowrecon_r166 import scope
import subprocess, gzip
from pathlib import Path


def get(tag):
    return read("docs/snowrecon_" + tag + ".json")


def groups(ids, edges):
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)

    def visit(g, todo, blocked):
        yield [ids[i] for i in g]
        if len(g) == 5:
            return
        while todo:
            j = todo.pop()
            blocked.add(j)
            yield from visit(g + [j], todo | (adj[j] - blocked), blocked.copy())

    for i in range(len(ids)):
        yield from visit([i], {v for v in adj[i] if v > i}, set(range(i + 1)))


def prior():
    guard()
    ids, arr, p, d, seeds, adj = load("graph167")
    index = {k: i + 1 for i, k in enumerate(ids)}
    source = defaultdict(set)

    def add(name, group):
        if 0 < len(group) <= 5 and all(k in index for k in group):
            source[tuple(sorted(index[k] for k in group))].add(name)

    for name, base in [("r145", "r145"), ("r146", "r145"), ("hok_b71", "hok_b71")]:
        names = sorted(
            k for k, v in get(base + "_census")["lots"].items() if not v["stop"]
        )
        for row in get(name)["ledger"]:
            add(name, [names[j] for j in (row[0] if name == "r146" else row["group"])])
    a = get("r147")
    for r in a["cases"].values():
        add("r147", [a["graph"]["ids"][i] for i in r["group"]])
    a = get("r151_census")
    for k in get("r151")["results"]:
        add("r151", a["rows"][int(k)]["members"])
    a = get("hok_b71_r4_census")
    for name in ("hok_b71_r4_ledger", "r152", "r153", "r154", "r155", "r159"):
        for k in get(name)["rows" if name.startswith("hok") else "results"]:
            if re.fullmatch("H?[0-9]+", str(k)):
                add(name, [a["ids"][i] for i in a["groups"][int(k.lstrip("H"))]])
    for r in get("hok_b71_r5_ledger")["trials"]:
        add("hok_b71_r5", [a["ids"][i] for i in r["group"]])
    for name, field in [("r156", "sets"), ("r157", "rows"), ("r159", "subsets")]:
        for r in get(name)[field].values():
            add(name, r["lots"])
    a = get("b71_r10_ledger")
    for r in get("b71_r10_census")["order"] + a["growth"]:
        if r["k"] in a["members"]:
            add("b71_r10", [a["members"][r["k"]][str(i)] for i in r["group"]])
    c = get("r160_census")
    for k in get("r160")["results"]:
        add("r160", [c["ids"][j] for j in c["members"][k]])
    for v in get("r160_slivers")["outcomes"].values():
        add("r160_slivers", v["members"])
    a = get("r161")
    for v in a["growth"]["rows"] + a["rows"]:
        add("r161", v["members"])
    a = get("r162_ledger")
    for v in a["graph"]["blocks"] + list(a["scope"]["residual"].values()):
        add("r162", v)
    for v in a["subsets"].values():
        for g in groups(v["ids"], v["edges"]):
            add("r162", g)
    a = get("r163_ledger")
    for k in a["subsets"]:
        b = next(x for x in a["members"] if k.startswith(x + "-"))
        add("r163–165", [a["members"][b][int(i)] for i in k[len(b) + 1 :].split("-")])
    a = get("r166")
    for v in a["roads"] + list(a["holds"].values()):
        add("r166", v["members"])
    print(
        "history",
        len(source),
        Counter(x for v in source.values() for x in v),
        flush=True,
    )
    save("prior", dict(source))
    out = scope(set(ids))
    head = "0526dc609a21a2688de9877dff508c74597b1339"
    blob = subprocess.check_output(
        ["git", "show", head + ":docs/snowrecon_b71_r17.json"]
    )
    lane = json.loads(blob)
    assert not set(ids).intersection(lane["site"]["land"]["lots"])
    out.update(lane17=head, pin17=sha(blob), honshu17=lane["scope"]["honshu"])
    write(T / "nonoverlap", out)


def batch():
    a = np.memmap(T / "sets.bin", "<u2", "r").reshape(-1, 5)
    for start in range(0, len(a), 250000):
        yield start, a[start : start + 250000]


def fingerprint():
    # Geometry hash on a finite cadastral partition: the union's coverage
    # of exclusive interior witnesses. Equality is injective on every subset
    # of lots having an exclusive witness. Resolve exceptions using GEOS.
    ids, arr, p, d, seeds, adj = load("graph167")
    tree = sh.STRtree(arr)
    q = sh.point_on_surface(arr)
    ii, jj = tree.query(q, predicate="intersects")
    for i in np.unique(ii[ii != jj]):
        z = arr[i].difference(
            sh.union_all(
                [arr[j] for j in tree.query(arr[i], predicate="intersects") if i != j]
            )
        )
        if not z.is_empty:
            q[i] = z.representative_point()
    ii, jj = tree.query(q, predicate="intersects")
    ambiguous = sorted(int(v) + 1 for v in np.unique(ii[ii != jj]))
    print("nonexclusive", ambiguous, flush=True)
    save("exclusive", (q, ambiguous))
    # Direct normalized WKB comparisons for the earlier geographic matches.
    from snowrecon_crb_belt import fingerprint as precise

    raw = load("eligible")[1]
    legacy = defaultdict(set)
    for name in ["tbar_road", "free_base", "snow_r141", "otaru_r142", "otaru_r143"]:
        for h in re.findall(
            rb'"(?:shape|fingerprint|shape_hash)":"([a-f0-9]{64})"',
            Path("docs/snowrecon_" + name + ".json").read_bytes(),
        ):
            legacy[h.decode()].add(name)
    hits = {}
    relevant = np.array([False] + [raw[k]["code"] == "01463" for k in ids])
    for start, a in batch():
        for row in a[(a[:, 3] == 0) & relevant[a].any(axis=1)]:
            idx = tuple(int(x) for x in row if x)
            z = sh.union_all(arr[np.array(idx) - 1])
            found = set().union(
                *(
                    legacy.get(h, set())
                    for h in (m.r.gid(z), precise(z), m.few.c.digest(z))
                )
            )
            if found:
                hits[idx] = found
    print("direct", len(hits), flush=True)
    save("legacy", hits)


def aliases():
    ids, arr, p, d, seeds, adj = load("graph167")
    witnesses, bad = load("exclusive")
    special = set(bad)
    test = np.zeros(len(ids) + 1, bool)
    test[bad] = True
    buckets = defaultdict(list)
    for start, a in batch():
        for row in a[test[a].any(axis=1)]:
            group = tuple(int(i) for i in row if i)
            key = tuple(i for i in group if i not in special)
            buckets[key].append(group)
    lookup = {k: i + 1 for i, k in enumerate(ids)}
    edges = [set()] + [{j + 1 for j in row} for row in adj]

    def legal(g):
        if not g or not any(i - 1 in seeds for i in g):
            return False
        todo = set(g)
        done = {todo.pop()}
        while todo:
            step = set.union(*(edges[i] for i in done)) & todo
            if not step:
                return False
            done.update(step)
            todo -= step
        return True

    same = []
    for key, rows in buckets.items():
        if legal(key):
            rows.append(key)
        if len(rows) < 2:
            continue
        known = []
        for g in sorted(rows, key=lambda g: (len(g), g)):
            shape = sh.union_all(arr[np.array(g) - 1])
            for old, variants in known:
                if old.equals(shape):
                    variants.append(g)
                    break
            else:
                known.append((shape, [g]))
        same.extend(v for _, v in known if len(v) > 1)
    print("aliases", len(same), sum(len(v) - 1 for v in same), flush=True)
    save("aliases", same)


def census():
    from pyproj import Geod

    guard()
    ids, arr, p, d, seeds, adj = load("graph167")
    evidence = load("eligible")[1]
    codes = sorted({v["code"] for v in evidence.values()})
    labels = np.array([255] + [codes.index(evidence[k]["code"]) for k in ids], np.uint8)
    # Shortest geodesic band touched by the union. Use the same densified
    # geodesic rims and one metre chord guard as the parent census.
    bands = np.full(len(ids) + 1, 4, np.uint8)
    theta = np.arange(3600) / 10
    for b in (3, 2, 1, 0):
        for x, y in m.belt.lifts().values():
            ring = sh.Polygon(
                np.column_stack(
                    Geod(ellps="WGS84").fwd(
                        np.full_like(theta, x),
                        np.full_like(theta, y),
                        theta,
                        np.full_like(theta, (b + 1) * 10000 + 1),
                    )[:2]
                )
            )
            sh.prepare(ring)
            bands[1:][sh.intersects(ring, arr)] = b
    from snowrecon_hok_b71_r4 import circle

    belt = local(circle())
    tree, _, _ = load("roads")
    seed = np.zeros(len(ids) + 1, bool)
    seed[1:] = d <= 1000
    edge = {}
    for i in np.where((d <= 1000) & ~sh.covers(belt, p))[0]:
        z = p[i].intersection(belt)
        dist = (
            float(z.distance(tree.geometries[tree.nearest(z)]))
            if not z.is_empty
            else None
        )
        seed[i + 1] = dist is not None and dist <= 1000
        edge[ids[i]] = dict(insideRoad=dist, outsideM=p[i].distance(belt))
    write(T / "edges", edge)
    print("outside after trim", sum(not seed[i + 1] for i in seeds), flush=True)
    prior = load("prior")
    for group, v in load("legacy").items():
        prior.setdefault(group, set()).update(v)
    for cluster in load("aliases"):
        old = set.union(*(prior.get(g, set()) for g in cluster))
        for g in (cluster if old else cluster[1:]):
            prior[g] = old or {"same union in r167"}
    # Run 161 enumerated the entire induced connected graph, even snow stops.
    old = get("r161_land")
    lookup = {k: i + 1 for i, k in enumerate(ids)}
    inside = np.zeros(len(ids) + 1, bool)
    inside[0] = True
    inside[[lookup[k] for k in old["ids"] if k in lookup]] = True
    assert all(
        m.few.c.digest(arr[lookup[k] - 1]) == k for k in old["ids"] if k in lookup
    )
    edges = {tuple(sorted([old["ids"][i], old["ids"][j]])) for i, j in old["edges"]}
    residual = [
        (i + 1, j + 1)
        for i in range(len(ids))
        if inside[i + 1]
        for j in adj[i]
        if j > i and inside[j + 1] and (ids[i], ids[j]) not in edges
    ]
    print("edge differences", len(residual), flush=True)

    # A 16-bit dense lot index uniquely names a polygon on this frozen graph.
    # Match packed keys exactly, using the first four vertices only as a filter.
    def padded(g):
        return np.array(list(g) + [0] * (5 - len(g)), dtype="<u2")

    names = ["fresh", "r161_land", "outside after trim"] + sorted(
        set.union(*prior.values())
    )

    def label(v):
        return names.index(
            sorted(v, key=lambda k: (k != "r166", k != "r163–165", k))[0]
        )

    by = {padded(k).tobytes(): label(v) for k, v in prior.items()}
    index = np.unique(
        np.frombuffer(b"".join(by), dtype="<u2")
        .reshape(-1, 5)[:, :4]
        .copy()
        .view("<u8")
        .ravel()
    )
    names.append("separate components")
    separate = np.array(read(T / "separate"), dtype=int)
    counts = np.zeros((len(codes), 5, 5, len(names)), dtype=np.int64)
    with (T / "tags").open("wb") as f:
        for start, a in batch():
            tags = inside[a].all(axis=1).astype("u1")
            for i, j in residual:
                for pos in np.flatnonzero(
                    tags & (a == i).any(axis=1) & (a == j).any(axis=1)
                ):
                    group = {ids[t - 1] for t in a[pos] if t}
                    done = {group.pop()}
                    while group:
                        step = {
                            v
                            for v in group
                            if any(tuple(sorted((v, w))) in edges for w in done)
                        }
                        if not step:
                            tags[pos] = 0
                            break
                        group -= step
                        done.update(step)
            lead = a[:, :4].copy().view("<u8").ravel()
            matches = np.searchsorted(index, lead)
            for i in np.flatnonzero(index[np.minimum(matches, len(index) - 1)] == lead):
                tags[i] = by.get(a[i].tobytes(), tags[i])
            tags[~seed[a].any(axis=1)] = 2
            tags[
                separate[(separate >= start) & (separate < start + len(a))] - start
            ] = (len(names) - 1)
            f.write(tags.tobytes())
            which = labels[a].min(axis=1)
            size = np.count_nonzero(a, axis=1) - 1
            band = bands[a].min(axis=1)
            np.add.at(counts, (which, band, size, tags), 1)
    print("counts", dict(zip(names, counts.sum(axis=(0, 1, 2)).tolist())), flush=True)
    write(
        T / "counts",
        dict(
            codes=codes,
            names=names,
            counts=counts.tolist(),
            band=bands.tolist(),
            town=labels.tolist(),
            nonOverlap=read(T / "nonoverlap"),
        ),
    )


def components():
    ids, arr, p, d, seeds, adj = load("graph167")
    parts = [[]] + [list(sh.get_parts(g)) for g in arr]
    tree = load("roads")[0]
    from snowrecon_hok_b71_r4 import circle

    mask = circle()
    sh.prepare(mask)
    multipart = np.array([len(g) > 1 for g in parts])
    links = defaultdict(set)
    valid = set()
    for i in np.flatnonzero(multipart):
        for u, a in enumerate(parts[i]):
            if mask.intersects(a):
                z = local(a.intersection(mask))
                if z.distance(tree.geometries[tree.nearest(z)]) <= 1000:
                    valid.add((i, u))
            for other in adj[i - 1]:
                for v, b in enumerate(parts[other + 1]):
                    if a.intersection(b).length > 0:
                        links[i, u].add((other + 1, v))
                        links[other + 1, v].add((i, u))

    def ok(group):
        members = set(group)
        todo = {(i, u) for i in members for u in range(len(parts[i]))}
        while todo:
            stack = [todo.pop()]
            live = set(stack)
            while stack:
                i, u = stack.pop()
                near = links[i, u] & todo
                if not multipart[i]:
                    near.update(
                        (j, 0)
                        for j, v in todo
                        if not multipart[j] and j - 1 in adj[i - 1]
                    )
                live.update(near)
                todo -= near
                stack.extend(near)
            if {i for i, u in live} == members and (
                live & valid
                or any(i - 1 in seeds and not multipart[i] for i in members)
            ):
                return True
        return False

    held = []
    for start, a in batch():
        for i in np.flatnonzero(multipart[a].any(axis=1)):
            if not ok([int(t) for t in a[i] if t]):
                held.append(start + int(i))
    print("separate parts", len(held), flush=True)
    write(T / "separate", held)


CENSUS = "docs/snowrecon_r167_census.json"


def freeze():
    guard()
    ids, arr, p, d, seeds, adj = load("graph167")
    q = read(T / "counts")
    tags = np.fromfile(T / "tags", np.uint8)
    assert np.array_equal(np.bincount(tags), np.array(q["counts"]).sum(axis=(0, 1, 2)))
    # Store the ordered per-set attribution compactly alongside the graph.
    import base64
    from zlib import compress

    towns = get("hok_b71_r4_census")["towns"]
    pins = get("hok_b71_census")["towns"]
    for k, x in towns.items():
        x.pop("counts", None)
        x.pop("blocks", None)
        x["pin"] = pins[k]["sha256"]
        x["status"] = (
            "outside"
            if x["whole"] == x["outside"]
            else (
                "verified"
                if (T / ("lots" + k)).exists()
                else (
                    "道有林 hold"
                    if x["town"] in {v for _, v in m.few.b.japan.LISTED}
                    else "unresolved: pinned archive unavailable locally"
                )
            )
        )
    evidence = load("eligible")[1]
    q.update(
        towns=towns,
        ids=ids,
        adj=[sorted(a) for a in adj],
        seeds=sorted(seeds),
        roadPins=load("roads")[2],
        observed=d.tolist(),
        edge=read(T / "edges"),
        overlap={k: v for k, v in evidence.items() if v["public"] or v["stops"]},
        exceptions=load("exclusive")[1],
        aliases=load("aliases"),
        tags=base64.b64encode(compress(tags.tobytes(), 9)).decode(),
        digest=sha((T / "sets.bin").read_bytes()),
        total=len(tags),
        counted=Counter(q["names"][i] for i in []),
    )
    q["counted"] = dict(zip(q["names"], np.bincount(tags).tolist()))
    write(CENSUS, q)
    print(q["counted"], Counter(v["status"] for v in towns.values()))


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
