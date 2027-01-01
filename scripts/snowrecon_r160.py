"""Run 160 census. Keep local geometry and cache paths in scratch."""

from snowrecon_r160_land import *
import collections, itertools, math, os, re, json
from snowrecon_r159 import write
import snowrecon_r145_measure as m
from functools import lru_cache

m.core.transformer = lru_cache(100)(m.core.transformer)


def local(g):
    return m.core.to_metres(g, 32654)


def geo(g):
    return m.core.to_metres(g, 4326, 32654)


def save(k, d):
    (T / k).write_bytes(pickle.dumps(d))


def load(k):
    return pickle.loads((T / k).read_bytes())


def index():
    pins = {}
    for name in [
        "R145",
        "R146",
        "R147",
        "R148",
        "R149",
        "R150",
        "R151",
        "R152",
        "R153",
        "R154",
        "R155",
        "R156",
        "R157",
        "HOK_B71",
        "HOK_B71_R2",
        "HOK_B71_R3",
        "HOK_B71_R4_LEDGER",
        "HOK_B71_R5_LEDGER",
    ]:
        d = read(getattr(inp, name))
        for tag in ["roads", "pins", "dem", "newDEM", "roadPins", "nativePins", "rdcl"]:
            if not isinstance(d.get(tag), dict):
                continue
            for k, v in d[tag].get("pins", d[tag]).items():
                if k.startswith(("16/", "17/")) and isinstance(v, str) and len(v) == 64:
                    pins[k] = v
    files = {}
    root = Path.home() / ".cache/snowrecon"
    for folder in [
        *root.glob("hok-b71*"),
        *root.glob("r1*"),
        Path("/tmp/bst125/dem"),
        Path("/tmp/dem_cache"),
    ]:
        if folder.name == "r160":
            continue
        for base, _, names in os.walk(folder):
            for name in names:
                hit = re.fullmatch(r"(?:dem1a_png-)?(1[67]-\d+-\d+)(?:\.png)?", name)
                if not hit:
                    continue
                k = hit[1].replace("-", "/")
                if k in files:
                    continue
                f = Path(base) / name
                if (
                    k.startswith("16/")
                    and f.stat().st_size
                    and f.open("rb").read(1) != b"{"
                ):
                    continue
                if k in pins and sha(f.read_bytes()) != pins[k]:
                    continue
                files[k] = f
    print(collections.Counter(k[:2] for k in files), flush=True)
    save("files", files)


def stage1():
    a = read(inp.R158)
    c = read(inp.HOK_B71_R4_CENSUS)
    b = read(inp.HOK_B71_CENSUS)
    ak = read(inp.R149)
    gs = {k: sh.geometry.shape(v["geometry"]) for k, v in ak["parcels"].items()}
    shape = {k: sh.geometry.shape(v) for k, v in a["shapes"].items()}
    lookup = dict(zip(shape, hashes(np.array(list(shape.values())))))
    gs.update({lookup[k]: g for k, g in shape.items()})
    stop = {k: v["blocks"] for k, v in ak["parcels"].items() if v["blocks"]}
    for x in read(inp.HOK_B71_R4)["covers"]:
        for i, v in x["contacts"].items():
            if v["screen"] and i not in gs:
                stop[i] = [v["screen"]]
    ids = sorted(i for i, x in b["lots"].items() if not x["stop"])
    first = {
        x["id"]: [ids[j] for j in x["group"]]
        for x in read(inp.HOK_B71)["ledger"]
        if x.get("stage") == "road"
    }
    packet = {k: sorted(lookup[i] for i in x["members"]) for k, x in a["rows"].items()}
    for k, x in a["rows"].items():
        if x["town"] == "赤井川村":
            assert packet[k] == sorted(ak["configurations"][x["config"]]["group"])
    origins = collections.defaultdict(list)
    for k, group in packet.items():
        origins[tuple(group)].append("158/" + k)
    for x in read(inp.R151)["backup"]["rows"]:
        if x["gate"] != "road":
            continue
        ref = x["ref"]
        if x["source"] == "148":
            group = ak["configurations"][ref]["group"]
        elif x["source"] == "B71.1":
            group = first[ref]
        else:
            group = packet[ref]
        origins[tuple(sorted(group))].append("151/" + ref)
    print("original", len(origins), len(gs), len(stop))
    for n in (6304, 13679):
        print(n, [c["ids"][j] for j in c["groups"][n] if c["ids"][j] not in gs])
    save("one", (gs, stop, origins))


if __name__ == "__main__":
    stage1()
    index()


def roadkeys(g):
    w, s, e, n = geo(sh.box(*g.bounds).buffer(1005)).bounds
    a, b = map(int, m.core.tile_xy(n, w, 16))
    c, d = map(int, m.core.tile_xy(s, e, 16))
    return [f"16/{i}/{j}" for i in range(a, c + 1) for j in range(b, d + 1)]


def build():
    gs, stop, origins = load("one")
    c = read(inp.HOK_B71_R4_CENSUS)
    v = read(inp.R151_CENSUS)
    banned = set(read(inp.R159)["lane"]["members"])
    for card in read(inp.HOK_B71_R5)["cards"]:
        for i, p in card["parcels"]["currentRoute"].items():
            if i in c["ids"] and i not in gs:
                gs[i] = sh.geometry.shape(p["geometry"])
                stop.pop(i, None)
    r = read(inp.R149)
    ring = {i: dict(x) for i, x in r["ring"].items()}
    for card in read(inp.HOK_B71_R4)["covers"]:
        for i, x in card["contacts"].items():
            if x["screen"] == "eligible":
                stop.pop(i, None)
    for i in set(itertools.chain(*origins)) - set(ring):
        ring[i] = {}
        a = local(gs[i])
        for j, g in gs.items():
            if j == i or j in r["parcels"]:
                continue
            b = local(g)
            gap = a.distance(b)
            if gap <= 5:
                ring[i][j] = dict(
                    gap=gap,
                    edge=a.boundary.intersection(b.boundary).length,
                    overlap=a.intersection(b).area,
                    strip="touching" if gap == 0 else "unknown",
                )
    extras = {}
    for group in list(origins):
        contacts = sorted({i for k in group for i in ring[k]} - set(group))
        for i in contacts:
            if len(group) < 5 and i not in stop and i in gs and i not in banned:
                key = tuple(sorted((*group, i)))
                if key not in origins:
                    extras.setdefault(key, []).append(origins[group][0])
    out = {}
    shapes = {}
    members = {}
    roads = set()

    def add(key, ids, g, info):
        assert not banned.intersection(ids)
        z = local(g)
        if not z.is_valid:
            z = z.buffer(0)
        x = out[key] = dict(info, area=z.area, count=len(ids))
        members[key] = ids
        if z.area <= 0:
            x["stop"] = "empty"
            return
        inner = z.buffer(-10)
        size = max(
            [
                math.hypot(h.bounds[2] - h.bounds[0], h.bounds[3] - h.bounds[1])
                for h in sh.get_parts(inner)
                if not h.is_empty
            ]
            + [0]
        )
        x["spanBound"] = size
        if size < 300:
            x.update(stop="inset span", margin=300 - size)
            return
        shapes[key] = z
        roads.update(roadkeys(z))

    for i, group in enumerate([*origins, *sorted(extras)]):
        add(
            "A" + str(i),
            group,
            sh.union_all([gs[j] for j in group]),
            dict(original=origins.get(group, []), extensions=extras.get(group, [])),
        )
    print("stage1", len(out), len(shapes), len(roads), flush=True)
    save("first", (out, shapes, members, ring, stop, roads))
    cached = {}
    for f in sorted(T.glob("01???")):
        cached.update(load(f.name))
    prior = set(read(inp.HOK_B71_R4_LEDGER)["rows"]) | {
        k for k, x in read(inp.R152)["results"].items() if "fit" in x
    }
    seen = set()
    read151 = set(read(inp.R151)["results"])
    for n in (156, 157):
        a = read(getattr(inp, "R" + str(n)))
        seen.update(
            tuple(sorted(x["lots"])) for x in a["sets" if n == 156 else "rows"].values()
        )
    deferred = {}
    skip = set()
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse import coo_matrix

    for prefix, d in [("H", c), ("O", v)]:
        ids = d["ids"]
        avail = [k for k in ids if k in cached and k not in banned]
        skip.update(banned.intersection(ids))
        print(prefix, len(avail), flush=True)
        ix = {k: i for i, k in enumerate(avail)}
        edges = [
            (ix[ids[i]], ix[ids[j]])
            for i, j in d["edges"]
            if ids[i] in ix and ids[j] in ix
        ]
        n, labels = connected_components(
            coo_matrix((np.ones(len(edges)), np.array(edges).T), shape=(len(ix),) * 2),
            directed=False,
        )
        by = collections.defaultdict(list)
        adj = collections.defaultdict(set)
        for i, j in edges:
            adj[i].add(j)
            adj[j].add(i)
        for i, l in enumerate(labels):
            by[l].append(i)
        lookup = {}
        for k, x in (d["rows"].items() if prefix == "H" else enumerate(d["rows"])):
            group = (
                tuple(sorted(ids[j] for j in d["groups"][int(k)]))
                if prefix == "H"
                else tuple(sorted(x["members"]))
            )
            if not any(y in ix for y in group):
                continue
            for y in group:
                lookup[y] = (str(k), x, group)
            if (prefix == "H" and k in prior) or (prefix == "O" and str(k) in read151):
                seen.add(group)
        for l, block in by.items():
            parent, base, whole = lookup[avail[block[0]]]

            def include(sub, suffix):
                group = tuple(sorted(avail[i] for i in sub))
                key = prefix + str(l) + suffix
                if group in seen:
                    deferred[key] = [parent, "prior shape", len(group)]
                    return
                meta = dict(
                    parent=parent,
                    towns=base["towns"],
                    band=base.get(
                        "band",
                        int(min(base.get("km", {"none": 40}).values()) // 10) * 10,
                    ),
                    view=base.get("view", {}).get("clear", []),
                    bound=base.get("drop"),
                    grade=base.get("grade"),
                )
                add(key, group, sh.union_all([cached[i] for i in group]), meta)

            if len(avail) > 400:
                include(block, "")
            else:
                level = {(i,) for i in block}
                for size in range(1, 6):
                    for j, sub in enumerate(sorted(level)):
                        include(sub, "-" + str(size) + "-" + str(j))
                    if size < 5:
                        level = {
                            tuple(sorted((*sub, b)))
                            for sub in level
                            for a in sub
                            for b in adj[a]
                            if b not in sub
                        }
            if len(out) % 1000 == 0:
                print(len(out), len(shapes), flush=True)
    print(len(out), len(shapes), len(roads), len(skip), len(deferred), flush=True)
    save("blocks", (out, shapes, members, ring, stop, roads, sorted(skip), deferred))
