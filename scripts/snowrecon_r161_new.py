"""Full newly proven land census, independent of the previous hold list."""

from snowrecon_r161_finish import *
from snowrecon_field102 import permitted_footprint
from collections import Counter, defaultdict


def pool_ids(gs):
    b = read(inp.HOK_B71_CENSUS)
    outer = read(inp.R151_CENSUS)
    inner = read(inp.HOK_B71_R4_CENSUS)
    reserved = set(read(inp.R159)["lane"]["members"]) | excluded()
    eligible = (
        set(inner["ids"])
        | set(outer["ids"])
        | {k for k, x in b["lots"].items() if x["stop"] in PUBLIC or not x["stop"]}
        | {k for k, x in outer["lots"].items() if x.get("stop") in PUBLIC}
    ) - reserved
    return sorted(eligible & gs.keys())


def scope():
    d, s, c, gs, codes, r, base = context()
    known = {k for k in files if k.startswith("16/")}
    new = set(base["newRoad"])
    tiles = sh.STRtree([box(k) for k in sorted(new)])
    ids = pool_ids(gs)
    arr = local(np.array([gs[k] for k in ids]))
    hits = np.unique(tiles.query(arr, predicate="dwithin", distance=1000)[0])
    print(len(ids), len(hits), Counter(codes[ids[j]] for j in hits), flush=True)
    used = set(new)
    rows = {}
    for j in hits:
        k = ids[j]
        p = arr[j]
        needed = [key for key in roadkeys(p) if p.distance(box(key)) <= 1000]
        lost = set(needed) - known
        used.update(set(needed) & known)
        rows[k] = dict(
            town=codes[k],
            area=p.area,
            band=10 * int(min(m.belt.distances(gs[k]).values()) // 10),
            missing=sorted(lost),
            added=sorted(new.intersection(needed)),
        )
    print(
        "proof",
        Counter(x["town"] for x in rows.values() if not x["missing"]),
        flush=True,
    )
    tree, refs = network(used, files)
    save("wholeNetwork", (tree, refs))
    for k, x in rows.items():
        p = local(gs[k])
        j = tree.nearest(p)
        dist = p.distance(tree.geometries[j])
        x.update(observed=dist, tile=refs[j][0])
        if x["missing"]:
            x.update(reason="missing road tiles")
        elif dist > 1000:
            x.update(reason="outside corridor", margin=dist - 1000)
        else:
            x.update(reason="recheck")
    print(
        "inside",
        Counter(x["town"] for x in rows.values() if x["reason"] == "recheck"),
        flush=True,
    )
    write(
        T / "wholeScope",
        dict(rows=rows, pins={k: sha(files[k].read_bytes()) for k in sorted(used)}),
    )


PUBLIC = {"hoan", "kokuyu", "A45"}
if __name__ == "__main__":
    scope()


def public_evidence(p, zones):
    raw, details = permitted_footprint(p, zones)
    evidence = dict(sources=details, lost=p.difference(raw).area)
    if not raw.equals(p):
        evidence["remainder"] = sh.geometry.mapping(geo(raw))
    return evidence


def public_checks():
    d, s, c, gs, codes, r, base = context()
    masks = {name: sh.STRtree(load(name)) for name in PUBLIC}
    rows = read(T / "wholeScope")["rows"]
    ids = {k for k, v in rows.items() if v["reason"] == "recheck"} | set(
        r["growth"]["contacts"]
    )
    out = {}
    for k in sorted(ids):
        g = gs[k]
        p = local(g)
        zones = {}
        for name, t in masks.items():
            idx = t.query(g, predicate="intersects")
            if len(idx):
                zones[name] = local(
                    sh.union_all(
                        [
                            v.intersection(g.envelope.buffer(0.001))
                            for v in t.geometries.take(idx)
                        ]
                    )
                )
        out[k] = public_evidence(p, zones)
    print(len(out), Counter(bool(x["lost"]) for x in out.values()), flush=True)
    write(T / "public", out)


def landcheck():
    d, s, c, gs, codes, r, base = context()
    maps = load("mapdata")
    trees = {k: sh.STRtree(v) for k, v in maps.items() if k != "ski"}
    trees["resort"] = sh.STRtree([v for name, v in maps["ski"]])
    pub = read(T / "public")
    q = read(T / "wholeScope")
    rows = q["rows"]
    apply_remainders(gs, pub)
    roads, refs = load("wholeNetwork")
    for k, x in pub.items():
        p = gs[k]
        v = x["map"] = {}
        for tag, t in trees.items():
            hits = t.query(p, predicate="intersects")
            cut = sh.union_all([h.intersection(p) for h in t.geometries.take(hits)])
            if not cut.is_empty:
                w = local(cut)
                v[tag] = dict(area=w.area, length=w.length, count=len(hits))
        stops = [
            tag
            for tag in ("building", "winter", "resort", "lift", "piste")
            if tag in v and (tag != "building" or v[tag]["area"] > 0)
        ]

        x["stops"] = stops
        if k in rows and rows[k]["reason"] == "recheck":
            row = rows[k]
            row["reason"] = "eligible" if not stops else "land stop"
            if "remainder" in x:
                z = local(p)
                row["area"] = z.area
                if z.is_empty:
                    row["reason"] = "empty remainder"
                    continue
                j = roads.nearest(z)
                dist = z.distance(roads.geometries[j])
                row.update(
                    observed=dist,
                    tile=refs[j][0],
                    band=10 * int(min(m.belt.distances(p).values()) // 10),
                )
                if dist > 1000:
                    row.update(reason="outside corridor", margin=dist - 1000)
    q["overlay"] = pub
    print(Counter((x["town"], x["reason"]) for x in rows.values()), flush=True)
    write(T / "pre", q)


def graph():
    d, s, c, gs, codes, r, base = context()
    q = read(T / "pre")
    apply_remainders(gs, q["overlay"])
    ids = sorted(k for k, v in q["rows"].items() if v["reason"] == "eligible")
    arr = local(np.array([gs[k] for k in ids]))
    index = sh.STRtree(arr)
    adj = defaultdict(set)
    for i, j in index.query(arr, predicate="intersects").T:
        if i >= j:
            continue
        a, b = arr[i], arr[j]
        z = a.intersection(b)
        if a.boundary.intersection(b.boundary).length > 0 or (
            z.area and 2 * z.area / z.length <= 5
        ):
            adj[int(i)].add(int(j))
            adj[int(j)].add(int(i))
    seen = set()
    blocks = []
    for i in range(len(ids)):
        if i in seen:
            continue
        group = set()
        todo = [i]
        while todo:
            j = todo.pop()
            if j in group:
                continue
            group.add(j)
            todo.extend(adj[j] - group)
        seen.update(group)
        blocks.append(sorted(group))
    print(
        "blocks",
        len(blocks),
        Counter(map(len, blocks)).most_common(12),
        max(map(len, blocks)),
        flush=True,
    )
    levels = []
    for block in blocks:
        level = {(i,) for i in block}
        for n in range(1, 6):
            levels.extend(sorted(level))
            if n < 5:
                level = {
                    tuple(sorted((*x, v)))
                    for x in level
                    for j in x
                    for v in adj[j]
                    if v not in x
                }
        print(len(levels), len(block), flush=True) if len(block) > 50 else None
    print("total", len(levels), flush=True)
    save("graph", (ids, arr, adj, blocks, levels))


OUT = "docs/snowrecon_r161_land.json"


def history(ids, groups, gs, d, s, c, r):
    from snowrecon_crb_belt import fingerprint
    from pathlib import Path
    import re, subprocess

    lookup = {k: i for i, k in enumerate(ids) if m.few.c.digest(gs[k]) == k}
    match = defaultdict(set)
    pins = {}
    counts = Counter()

    def add(label, group):
        if not 1 <= len(group) <= 5:
            return
        counts[label] += 1
        if all(k in lookup for k in group):
            match[tuple(sorted(lookup[k] for k in group))].add(label)

    def get(name):
        return read("docs/snowrecon_" + name + ".json")

    names = (
        ["tbar_road", "free_base", "snow_r141", "otaru_r142", "otaru_r143", "hok_b71"]
        + ["r" + str(i) for i in range(144, 161)]
        + ["b71_r" + str(i) for i in range(6, 12)]
    )
    hashes = defaultdict(set)
    for name in names:
        for path in sorted(Path("docs").glob("snowrecon_" + name + "*.json")):
            blob = path.read_bytes()
            pins[path.name] = sha(blob)
            for h in re.findall(
                rb'"(?:shape|fingerprint|shape_hash)":"([a-f0-9]{64})"', blob
            ):
                hashes[h.decode()].add(name)
    for suffix in ("", "_forest", "_growth", "_ledger"):
        path = "snowrecon_b71_r12" + suffix + ".json"
        pins[path] = sha(
            subprocess.check_output(["git", "show", LANE + ":docs/" + path])
        )
    assert not excluded().intersection(ids)
    for name, source in [("r145", "r145"), ("r146", "r145"), ("hok_b71", "hok_b71")]:
        index = sorted(
            k for k, v in get(source + "_census")["lots"].items() if not v["stop"]
        )
        for row in get(name)["ledger"]:
            add(name, [index[j] for j in (row[0] if name == "r146" else row["group"])])
    a = get("r147")
    for row in a["cases"].values():
        add("r147", [a["graph"]["ids"][i] for i in row["group"]])
    a = get("r151_census")
    for i in get("r151")["results"]:
        add("r151", a["rows"][int(i)]["members"])
    a = get("hok_b71_r4_census")
    for name in ("hok_b71_r4_ledger", "r152", "r153", "r154", "r155", "r159"):
        for key in get(name)["rows" if name.startswith("hok") else "results"]:
            if str(key).isdigit() or re.fullmatch("H[0-9]+", key):
                add(name, [a["ids"][i] for i in a["groups"][int(key.lstrip("H"))]])
    for row in get("hok_b71_r5_ledger")["trials"]:
        add("hok_b71_r5", [a["ids"][i] for i in row["group"]])
    for name, field in [("r156", "sets"), ("r157", "rows"), ("r159", "subsets")]:
        for row in get(name)[field].values():
            add(name, row["lots"])
    for h in get("r158")["shapes"]:
        hashes[h].add("r158")
    a = get("b71_r10_ledger")
    for row in get("b71_r10_census")["order"] + a["growth"]:
        if row["k"] in a["members"]:
            add("b71_r10", [a["members"][row["k"]][str(i)] for i in row["group"]])
    for k, v in d["results"].items():
        if "bound" in v or k in d["trials"] or v.get("terrain") is not None:
            add("r160", [c["ids"][i] for i in c["members"][k]])
    for v in s["outcomes"].values():
        if v.get("bound") is not None:
            add("r160_slivers", v["members"])
    for v in r["growth"]["rows"] + r["rows"]:
        if "bound" in v:
            add("r161 recheck", v["members"])
    for i, k in enumerate(ids):
        for h in [m.few.c.digest(gs[k]), fingerprint(gs[k]), m.r.gid(gs[k])]:
            for name in hashes.get(h, []):
                match[(i,)].add(name)
    save("historicHashes", dict(hashes))
    valid = set(groups).intersection(match)
    print("duplicates", len(valid), counts, flush=True)
    return dict(
        sources=pins,
        indexed=dict(counts),
        shapeHashes=len(hashes),
        duplicates=[dict(group=g, prior=sorted(match[g])) for g in sorted(valid)],
        scope="Runs 139–160 and B71 published products. Lanes 2/3 are path surveys. No standalone lane 11 product found. Lane 12 excludes its Run 160 reservation. Rechecks are separate from new measurements.",
    )


def freeze_land():
    d, s, c, gs, codes, r, base = context()
    ids, arr, adj, blocks, groups = load("graph")
    q = read(T / "pre")
    apply_remainders(gs, q["overlay"])
    hist = history(ids, groups, gs, d, s, c, r)
    tree, refs = load("wholeNetwork")
    atlas = {}
    towns = read(inp.R159)["towns"]
    bands = defaultdict(list)
    cells = {}
    for i, k in enumerate(ids):
        x = q["rows"][k]
        bands[x["town"] + "/" + str(x["band"])].append(i)
        w, b, e, n = gs[k].bounds
        for u in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
            for v in range(int(b * 120), int(n * 120) + 1):
                code = m.opp.snow.mesh_code((v + 0.5) / 120, 100 + (u + 0.5) / 80)
                cells[code] = sh.box(
                    100 + u / 80, v / 120, 100 + (u + 1) / 80, (v + 1) / 120
                )
    depths = m.depths(set(cells))["G02-12"]
    mask = local(
        sh.union_all([p for k, p in cells.items() if (depths.get(k) or 0) >= 159.41])
    )
    for tag, idx in bands.items():
        z = sh.union_all(arr[idx])
        seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
        clip = z.intersection(sh.union_all(sh.buffer(seg, 1000, quad_segs=128)))
        atlas[tag] = dict(
            name=towns[tag[:5]]["name"],
            lots=len(idx),
            ha=clip.area / 1e4,
            snowHa=clip.intersection(mask).area / 1e4,
        )
    print(atlas, flush=True)
    save("snowMask", mask)
    q.update(
        history=hist,
        ids=ids,
        atlas=atlas,
        blocks=blocks,
        edges=[[i, j] for i in sorted(adj) for j in sorted(adj[i]) if i < j],
        sizes=Counter(map(len, groups)),
        pool=len(pool_ids(gs)),
    )
    write(OUT, q)


def sample():
    from snowrecon_r161_measure import ceiling

    d, s, c, gs, codes, r, base = context()
    q = read(OUT)
    apply_remainders(gs, q["overlay"])
    ids = q["ids"]
    needed = {k for i in ids for k in keys(gs[i])}
    queue = sorted(needed - files.keys())
    print("needed", len(needed), len(queue), flush=True)
    assert len(queue) + len(r["newDEM"]) <= 1200
    write(T / "addedKeys", queue)
    acquire(queue)
    samples = []
    for i, k in enumerate(ids):
        g = local(gs[k])
        v = ceiling(g)
        samples.append(v)
        if i % 100 == 0:
            print(i, flush=True)
    write(
        T / "survey",
        dict(
            samples=samples,
            keys=queue,
            pins={k: sha(files[k].read_bytes()) for k in sorted(needed)},
        ),
    )
    print(Counter("lo" in v for v in samples), flush=True)


def compare_batch(start):
    import hashlib
    from snowrecon_r159 import hashes

    digest = hashlib.sha256()
    matches = []
    cache = {}
    for offset in range(start, min(start + 10000, len(all_groups)), 250):
        batch = all_groups[offset : offset + 250]
        union = []
        for g in batch:
            if g[:-1] not in cache and len(g) > 1:
                cache[g[:-1]] = sh.union_all(original[list(g[:-1])])
            union.append(
                original[g[0]] if len(g) == 1 else cache[g[:-1]].union(original[g[-1]])
            )
        raw = sh.to_wkb(sh.normalize(union))
        for g, w, h in zip(batch, raw, hashes(union)):
            a = sha(w)
            digest.update(bytes.fromhex(h))
            if a in historical or h in historical:
                matches.append(
                    [
                        g,
                        h,
                        a,
                        sorted(set(historical.get(a, ())) | set(historical.get(h, ()))),
                    ]
                )
    return digest.hexdigest(), matches


def compare():
    global all_groups, original, historical
    import multiprocessing, re

    ids, _, _, _, all_groups = load("graph")
    gs = {}
    for f in sorted(T.glob("01???")):
        gs.update(load(f.name))
    apply_remainders(gs, read(OUT)["overlay"])
    original = np.array([gs[i] for i in ids])
    del gs
    historical = defaultdict(set, load("historicHashes"))
    for name in read(OUT)["history"]["sources"]:
        path = Path("docs") / name
        if not path.exists():
            continue
        for h in re.findall(rb'"([a-f0-9]{64})"\s*:\s*\{', path.read_bytes()):
            if name in [
                "snowrecon_r156.json",
                "snowrecon_r157.json",
                "snowrecon_r158.json",
                "snowrecon_r159.json",
                "snowrecon_b71_r10_ledger.json",
            ]:
                historical[h.decode()].add(name)
    # Restrict keyed maps to actual measured shapes, excluding parcel inventories.
    for name, field in [("r156", "parcels"), ("r157", "parcels")]:
        for k in read("docs/snowrecon_" + name + ".json")[field]:
            historical[k].discard("snowrecon_" + name + ".json")
            if not historical[k]:
                del historical[k]
    with multiprocessing.get_context("fork").Pool(4) as pool:
        batches = []
        for i, item in enumerate(
            pool.imap(compare_batch, range(0, len(all_groups), 10000))
        ):
            batches.append(item)
            if i % 10 == 0:
                print(i, flush=True)
    write(
        T / "compared",
        dict(digests=[h for h, v in batches], hits=[x for h, v in batches for x in v]),
    )


def supplemental():
    from snowrecon_r160_rules import measure

    d, s, c, gs, codes, r, base = context()
    q = read(OUT)
    apply_remainders(gs, q["overlay"])
    ids = q["ids"]
    a = read(T / "survey")
    all_ids = sorted(k for k in gs if codes[k] in {v[:5] for v in q["atlas"]})
    all_geom = local(np.array([gs[k] for k in all_ids]))
    tree = sh.STRtree(all_geom)
    land = read(inp.HOK_B71_CENSUS)["lots"]
    outer = read(inp.R151_CENSUS)["lots"]
    reserved = set(read(inp.R159)["lane"]["members"]) | excluded()
    arr = local(np.array([gs[k] for k in ids]))
    rings = []
    cells = {}
    for i, z in enumerate(arr):
        contacts = {}
        for j in tree.query(z, predicate="dwithin", distance=5):
            k = all_ids[j]
            if ids[i] == k:
                continue
            b = all_geom[j]
            cut = z.intersection(b)
            reason = (
                q["rows"][k]["reason"]
                if k in q["rows"]
                else (
                    "reserved"
                    if k in reserved
                    else land.get(k, {}).get("stop")
                    or outer.get(k, {}).get("stop")
                    or "outside added tile census"
                )
            )
            contacts[k] = [
                reason,
                z.distance(b),
                z.boundary.intersection(b.boundary).length,
                cut.area,
                measure(cut.area, cut.length, z.area)["width"],
            ]
        rings.append(contacts)
        w, b, e, n = gs[ids[i]].bounds
        for u in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
            for v in range(int(b * 120), int(n * 120) + 1):
                code = m.opp.snow.mesh_code((v + 0.5) / 120, 100 + (u + 0.5) / 80)
                cells[code] = sh.box(
                    100 + u / 80, v / 120, 100 + (u + 1) / 80, (v + 1) / 120
                )
    depths = m.depths(set(cells))["G02-12"]
    tree, refs = load("wholeNetwork")
    for i, z in enumerate(arr):
        a["samples"][i]["snow"] = {
            k: depths.get(k) for k, g in cells.items() if gs[ids[i]].intersects(g)
        }
    a["blocks"] = []
    for b in q["blocks"]:
        z = sh.union_all(arr[b])
        v = dict(area=z.area)
        if z.area < 30000:
            v.update(straight(z))
        a["blocks"].append(v)
    a["atlas"] = {}
    mask = load("snowMask")
    for tag in q["atlas"]:
        idx = [
            i
            for i, k in enumerate(ids)
            if q["rows"][k]["town"] + "/" + str(q["rows"][k]["band"]) == tag
            and "lo" in a["samples"][i]
        ]
        z = sh.union_all(arr[idx])
        seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
        a["atlas"][tag] = dict(
            measuredHa=z.intersection(mask)
            .intersection(sh.union_all(sh.buffer(seg, 1000, quad_segs=128)))
            .area
            / 10000,
            completeLots=len(idx),
        )
    print(a["atlas"], flush=True)
    a.update(
        neighbours=rings,
        fields=[
            "eligibility in added census",
            "gap m",
            "edge m",
            "overlap m²",
            "width m",
        ],
    )
    write(T / "additional", a)


def outcomes():
    from itertools import groupby
    import json

    ids, arr, adj, blocks, groups = load("graph")
    q = read(OUT)
    a = read(T / "additional")
    cmp = read(T / "compared")
    prior = {tuple(x["group"]) for x in q["history"]["duplicates"]}
    # Only measured union keys count. A parcel inventory entry is not a site.
    unionkeys = defaultdict(set)
    for source, field in [
        ("r156", "sets"),
        ("r157", "rows"),
        ("r158", "shapes"),
        ("r159", "subsets"),
        ("b71_r10_ledger", "results"),
    ]:
        for h in read("docs/snowrecon_" + source + ".json")[field]:
            unionkeys[h].add(source)
    for h, names in load("historicHashes").items():
        unionkeys[h].update(names)
    extra = []
    for g, h, raw, labels in cmp["hits"]:
        matched = unionkeys.get(h, set()) | unionkeys.get(raw, set())
        if matched and tuple(g) not in prior:
            extra.append(dict(group=g, prior=sorted(matched), hash=h, raw=raw))
            prior.add(tuple(g))
    samples = a["samples"]
    snow = [max(v["snow"].values()) for v in samples]
    full = {i for i, v in enumerate(samples) if "lo" in v}
    reasons = []
    peak = None
    totals = defaultdict(Counter)
    tags = [q["rows"][k]["town"] for k in ids]
    for g in groups:
        if g in prior:
            reason = "duplicate"
        elif max(snow[i] for i in g) < 159.41:
            reason = "snow"
        elif not full.issuperset(g):
            reason = "unresolved"
        else:
            h = max(samples[i]["hi"] for i in g) - min(samples[i]["lo"] for i in g)
            if peak is None or peak["bound"] < h:
                peak = dict(group=g, bound=h, margin=145 - h)
            assert h < 140
            reason = "relief"
        totals[tags[g[0]]][reason] += 1
        reasons.append(reason)
    a.update(
        totals=totals,
        peak=peak,
        counts=Counter(reasons),
        shapeBatches=cmp["digests"],
        extraDuplicates=extra,
        encoding="Blocks in census order, then size 1–5, then lexicographic connected tuples of sorted lot indices. Each run gives verdict and repeat count. Duplicate takes priority, then maximum G02-12 across every intersecting mesh below 159.41 cm, then incomplete DEM1A, then max hi minus min lo below 140 m. Exact inputs are indexed by lot.",
        runs=[[k, sum(1 for _ in seq)] for k, seq in groupby(reasons)],
    )
    print(a["counts"], peak, len(extra), len(a["runs"]), totals, flush=True)
    write("docs/snowrecon_r161_screen.json", a)


def publish():
    r = read(T / "publish")
    q = read(OUT)
    a = read("docs/snowrecon_r161_screen.json")
    r["added"] = dict(
        atlas={k: dict(v, **a["atlas"][k]) for k, v in q["atlas"].items()},
        counts=a["counts"],
        peak=a["peak"],
    )
    r.pop("_inputs", None)
    write(inp.R161, inp.stamped(inp.R161, r))
