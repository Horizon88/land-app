"""Relief-first survey. Geometry stays local, only public hashes identify lots."""

from snowrecon_r161_new import *
from snowrecon_r161_measure import ceiling
from snowrecon_r160_report import view
import snowrecon_r161_finish as finish
from unittest.mock import patch
import subprocess, json, re, itertools
from rasterio.features import geometry_mask

OUT162 = "docs/snowrecon_r162.json"
LANES = {
    12: "3841c819b0e0c40fdd52fb571b422539b59ff0b1",
    13: "bdebef54b95a83194772876f4086c7aafa99c7fd",
    14: "03d11df05456e278a302bce015145320d891be5a",
}


def lanes():
    ids = set()
    audit = {}
    for n, head in LANES.items():
        prefix = "docs/snowrecon_b71_r" + str(n)
        names = (
            subprocess.check_output(
                ["git", "ls-tree", "-r", "--name-only", head, "docs"]
            )
            .decode()
            .splitlines()
        )
        pins = {}
        pool = set()
        for name in names:
            if not name.startswith(prefix) or not name.endswith(".json"):
                continue
            raw = subprocess.check_output(["git", "show", head + ":" + name])
            pins[name] = sha(raw)
            data = json.loads(raw)
            if isinstance(data, dict):
                data.pop("run160", None)
            pool.update(re.findall("[a-f0-9]{64}", json.dumps(data)))
        ids.update(pool)
        audit[n] = dict(head=head, pins=pins, count=len(pool))
    return ids, audit


def source():
    d, s, c, gs, codes, r, base = context()
    q = read(OUT)
    a = read("docs/snowrecon_r161_screen.json")
    seed = {k for k, v in q["rows"].items() if v["reason"] == "missing road tiles"}
    proofs = {
        str(i): v["members"]
        for i, v in enumerate(r["rows"])
        if v["status"] == "corridor unproven"
    }
    gaps = {
        str(i): v["members"]
        for i, v in enumerate(r["rows"])
        if v["status"] == "unresolved (no DEM1A)"
    }
    residual = {
        k: (
            [c["ids"][j] for j in c["members"][k]]
            if k.startswith("H")
            else s["outcomes"][k]["members"]
        )
        for k, v in r["blockBounds"].items()
        if "over five" in v["status"]
    }
    ledger = itertools.chain.from_iterable(itertools.repeat(k, n) for k, n in a["runs"])
    adj = defaultdict(set)
    for i, j in q["edges"]:
        adj[i].add(j)
        adj[j].add(i)
    groups = {}
    for block in q["blocks"]:
        layer = {(i,) for i in block}
        for n in range(1, 6):
            for g in sorted(layer):
                if next(ledger) == "unresolved":
                    groups[str(len(groups))] = [q["ids"][i] for i in g]
            if n < 5:
                layer = {
                    tuple(sorted(g + (j,)))
                    for g in layer
                    for i in g
                    for j in adj[i]
                    if j not in g
                }
    assert list(map(len, (seed, proofs, residual, gaps, groups))) == [
        6948,
        169,
        48,
        11,
        55,
    ]
    target = seed.union(*proofs.values())
    ids = sorted(gs)
    geom = local(np.array([gs[k] for k in ids]))
    tree = sh.STRtree(geom)
    ring = {}
    allids = set(target)
    pool = set(pool_ids(gs))
    for k in sorted(target):
        z = local(gs[k])
        neighbours = {}
        for j in tree.query(z, predicate="dwithin", distance=5):
            y = ids[j]
            if y == k:
                continue
            b = geom[j]
            cut = z.intersection(b)
            neighbours[y] = [
                z.distance(b),
                z.boundary.intersection(b.boundary).length,
                cut.area,
                y in pool,
            ]
            if y in pool:
                allids.add(y)
        ring[k] = neighbours
    extra = set().union(*residual.values(), *gaps.values(), *groups.values())
    banned, pins = lanes()
    print(
        "scope",
        len(target),
        len(allids),
        len(extra),
        len((extra | allids) & banned),
        Counter(codes[k] for k in allids),
        flush=True,
    )
    assert not (allids | extra) & banned and all(
        codes[k].startswith("01") for k in allids | extra
    )
    save(
        "scope",
        dict(
            seed=sorted(seed),
            proofs=proofs,
            residual=residual,
            gaps=gaps,
            groups=groups,
            ring=ring,
            pool=sorted(allids),
            extra=sorted(extra),
            lanes=pins,
        ),
    )
    save("geom", {k: gs[k] for k in allids | extra})
    save("codes", codes)
    print("extent", sh.total_bounds([gs[k] for k in allids | extra]), flush=True)


def layers():
    gs = load("geom")
    bounds = sh.box(*sh.total_bounds(list(gs.values()))).buffer(0.01)
    # Supply the exact study extent to the pinned Run 161 layer readers.
    ctx = (
        None,
        None,
        None,
        gs,
        None,
        {"growth": {"rows": []}},
        {"newRoad": ["extent"]},
    )
    with patch.object(finish, "context", lambda: ctx), patch.object(
        finish, "box", lambda key: local(bounds)
    ):
        finish.maps()
        finish.land_masks()


def controls():
    d, s, c, gs, codes, r, base = context()
    checks = m.replay_controls()
    checks["otaruRoad"] = read(inp.OTARU_R142)["rows"][0]["road"]
    assert all(v == r["growth"]["controls"][k] for k, v in checks.items())
    tree, refs = network(
        [
            k
            for k in set(r["pins"]) | set(base["pins"]) | set(d["pins"])
            if k.startswith("16/")
        ],
        files,
    )
    for k in ["O1-4-1474"] + r["replay"]:
        members = (
            r["growth"]["origins"][k]
            if k[0] == "O"
            else r["growth"]["rows"][int(k.split("/")[1])]["members"]
        )
        z = local(sh.union_all([gs[i] for i in members]))
        b = [ceiling(local(gs[i])) for i in members]
        h = max(x["hi"] for x in b) - min(x["lo"] for x in b)
        if k[0] == "O":
            y = test(z, dict(bound=h), tree, refs)
            assert h == 135.88 and abs(y["road"] - 947.7023150044594) < 1e-6
        else:
            y = detail(z, tree, refs)
            old = r["discretion"]["cases"][k]
            assert (
                abs(h - old["relief"]) < 1e-6
                and abs(y["road"] - old["road"]) < 1e-6
                and abs(y["return"]["median"] - old["return"]["median"]) < 1e-6
            )
        checks[k] = [h, y["road"], y["status"]]
        print(k, checks[k], flush=True)
    write(T / "controls", checks)


def land_screen():
    gs = load("geom")
    codes = load("codes")
    towns = read(inp.R159)["towns"]
    national = {k: sh.STRtree(load(k)) for k in PUBLIC}
    maps = load("mapdata")
    trees = {
        k: sh.STRtree(v)
        for k, v in maps.items()
        if k in ("building", "lift", "piste", "winter")
    }
    trees["resort"] = sh.STRtree([g for name, g in maps["ski"]])
    listed = {name for _, name in m.few.b.japan.LISTED}
    out = {}
    permitted = {}
    for i, (k, p) in enumerate(sorted(gs.items())):
        masks = {}
        for name, t in national.items():
            hits = t.query(p, predicate="intersects")
            if len(hits):
                clip = p.envelope.buffer(0.001)
                masks[name] = local(
                    sh.union_all(
                        [
                            sh.make_valid(sh.clip_by_rect(g, *clip.bounds))
                            for g in t.geometries.take(hits)
                        ]
                    )
                )
        z = local(p)
        v = public_evidence(z, masks) if masks else {}
        if "remainder" in v:
            p = sh.geometry.shape(v["remainder"])
            z = local(p)
        reasons = {}
        if z.is_empty:
            reasons["empty remainder"] = 0
        if towns[codes[k]]["name"] in listed:
            reasons["道有林 hold"] = True
        for name, t in trees.items():
            hits = t.query(p, predicate="intersects")
            if len(hits):
                w = local(sh.union_all(sh.intersection(t.geometries.take(hits), p)))
                if name != "building" or w.area > 0:
                    reasons[name] = [w.area, w.length]
        if not reasons:
            permitted[k] = z
        out[k] = dict(town=codes[k], area=z.area, stops=reasons, **v)
        if i % 5000 == 0:
            print(i, len(permitted), flush=True)
    print(
        "land",
        len(out),
        len(permitted),
        Counter(y for x in out.values() for y in x["stops"]),
        flush=True,
    )
    save("permitted", permitted)
    save("evidence", out)


def components():
    scope = load("scope")
    gs = load("permitted")
    ids = sorted(set(scope["pool"]) & gs.keys())
    arr = np.array([gs[k] for k in ids])
    tree = sh.STRtree(arr)
    adj = defaultdict(set)
    edges = []
    for i, j in tree.query(arr, predicate="intersects").T:
        if i >= j:
            continue
        a, b = arr[i], arr[j]
        cut = a.intersection(b)
        edge = a.boundary.intersection(b.boundary).length
        if edge or cut.area and 2 * cut.area / cut.length <= 5:
            adj[ids[i]].add(ids[j])
            adj[ids[j]].add(ids[i])
            edges.append([int(i), int(j)])
    seen = set()
    group = []
    membership = {}
    for k in ids:
        if k in seen:
            continue
        b = set()
        todo = [k]
        while todo:
            y = todo.pop()
            if y in b:
                continue
            b.add(y)
            todo.extend(adj[y] - b)
        seen.update(b)
        membership.update(dict.fromkeys(b, len(group)))
        group.append(sorted(b))
    print("blocks", len(group), sorted(map(len, group))[-20:], flush=True)
    save("graph", dict(ids=ids, edges=edges, blocks=group, membership=membership))


def mesh_cells(g):
    w, b, e, n = g.bounds
    for u in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
        for v in range(int(b * 120), int(n * 120) + 1):
            code = m.opp.snow.mesh_code((v + 0.5) / 120, 100 + (u + 0.5) / 80)
            yield code, sh.box(100 + u / 80, v / 120, 100 + (u + 1) / 80, (v + 1) / 120)


def climate():
    gs = load("geom")
    cells = {}
    for k, g in gs.items():
        cells.update(mesh_cells(g))
    depths = m.depths(set(cells))["G02-12"]
    print(len(cells), len(depths), flush=True)
    save("climate", (cells, depths))


def stats(g, dem, tf, cells, depths):
    halo = geo(g.buffer(18))
    w, b, e, n = halo.bounds
    i, j = ~tf * (w, n)
    u, v = ~tf * (e, b)
    i, j = int(i), int(j)
    a = dem[j : int(v) + 1, i : int(u) + 1]
    tr = tf * tf.translation(i, j)
    h = geometry_mask([halo], a.shape, tr, all_touched=True, invert=True)
    z = geo(g)
    inside = geometry_mask([z], a.shape, tr, all_touched=True, invert=True)
    if not inside.any():
        return dict(reason="unresolved coarse coverage")
    y, x = np.unravel_index(np.argmin(np.where(inside, a, np.inf)), a.shape)
    pt = tr * (x + 0.5, y + 0.5)
    code = m.opp.snow.mesh_code(*pt[::-1])
    snow = {k: depths.get(k) for k, b in mesh_cells(z) if b.intersects(z)}
    v = dict(
        lo=float(a[h].min()),
        hi=float(a[h].max()),
        bound=float(np.ptp(a[h].astype(float))),
        point=pt,
        lowSnow=depths.get(code),
        snow=snow,
        maximum=max((n for n in snow.values() if n is not None), default=None),
    )
    v.update(straight(g))
    if v["bound"] < 140:
        v.update(reason="coarse relief below 140 m", gap=145 - v["bound"])
    elif "length" not in v:
        v.update(
            reason=(
                "inset span" if v["hullBound"] < 300 else "unresolved straight witness"
            ),
            gap=300 - v["hullBound"],
        )
    elif (v["maximum"] or 0) < 159.41:
        v.update(
            reason="snow" if None not in snow.values() else "snow unresolved",
            gap=159.41 - v["maximum"] if v["maximum"] is not None else None,
        )
    else:
        v.update(reason="road proof")
    return v


def coarse():
    graph = load("graph")
    scope = load("scope")
    gs = load("permitted")
    cells, depths = load("climate")
    dem = np.block([[view.dsm(i, j)[0] for i in (140, 141, 142)] for j in (43, 42)])
    tf = view.dsm(140, 43)[1]
    blocks = {str(i): b for i, b in enumerate(graph["blocks"])}
    blocks.update(scope["residual"])
    rows = {}
    shapes = {}
    for k, b in blocks.items():
        kept = [i for i in b if i in gs]
        if not kept:
            rows[k] = dict(reason="no permitted land", area=0)
            continue
        z = sh.union_all([gs[i] for i in kept])
        shapes[k] = z
        v = stats(z, dem, tf, cells, depths)
        v.update(lots=len(kept), area=z.area, km=min(m.belt.distances(geo(z)).values()))
        v["band"] = 10 * int(v["km"] // 10)
        rows[k] = v
        if not k.isdigit() or v["reason"] == "road proof":
            print(
                k[:14],
                len(kept),
                v["reason"],
                v.get("bound"),
                v.get("maximum"),
                flush=True,
            )
    print(Counter(x["reason"] for x in rows.values()), flush=True)
    save("shapes", shapes)
    write(T / "coarse", rows)


def inventory():
    d, s, c, gs, codes, r, base = context()
    for name in ("land", "screen"):
        for k, h in read("docs/snowrecon_r161_" + name + ".json")["pins"].items():
            assert k in files and sha(files[k].read_bytes()) == h, k
    save("inventory", files)
    scope = load("scope")
    for tag in ["residual", "gaps", "groups"]:
        need = {k for b in scope[tag].values() for i in b for k in keys(gs[i])}
        print(
            tag,
            len(need),
            len(need - files.keys()),
            sum(not files[k].stat().st_size for k in need & files.keys()),
            flush=True,
        )


def greedy(rows, needed, limit=600):
    remaining = {k: set(v) for k, v in needed.items() if v}
    log = []
    while remaining:
        candidates = []
        for k, v in remaining.items():
            if len(log) + len(v) > limit:
                continue
            count = sum(p <= v for p in remaining.values())
            x = rows[k]
            candidates.append(
                (x["band"], -count / len(v), not x["view"]["clear"], -x["bound"], k)
            )
        if not candidates:
            break
        k = min(candidates)[-1]
        for tile in sorted(
            remaining[k], key=lambda t: (-sum(t in p for p in remaining.values()), t)
        ):
            done = []
            for i, p in remaining.items():
                p.discard(tile)
                if not p:
                    done.append(i)
            for i in done:
                del remaining[i]
            log.append(dict(key=tile, forBlock=k, complete=sorted(done)))
    return log


def views(rows):
    if not rows:
        return
    write(
        T / "triples",
        [dict(base=local(sh.Point(x["point"])).coords[0], z=x["lo"]) for x in rows],
    )
    view.views()
    for x, y in zip(rows, read(T / "ranked")):
        x["view"] = y["view"]


def road_stage():
    files.update(load("inventory"))
    rows = read(T / "coarse")
    shapes = load("shapes")
    surviving = {k: v for k, v in rows.items() if v["reason"] == "road proof"}
    views(list(surviving.values()))
    required = {}
    for k, z in shapes.items():
        sh.prepare(z)
        required[k] = {t for t in roadkeys(z) if z.distance(box(t)) <= 1000}
    log = greedy(rows, {k: required[k] - files.keys() for k in surviving})
    write(T / "roadPlan", log)
    print("survivors", len(surviving), "new", len(log), flush=True)
    for j in range(0, len(log), 150):
        acquire([x["key"] for x in log[j : j + 150]])
    used = set.union(*required.values()) & files.keys()
    tree, refs = network(used, files)
    save("roads", (tree, refs))
    for k, z in shapes.items():
        v = rows[k]
        missing = sorted(required[k] - files.keys())
        i = tree.nearest(z)
        dist = z.distance(tree.geometries[i])
        v.update(missing=missing, observed=dist, tile=refs[i][0])
        if missing:
            v["roadStatus"] = (
                "unproven at budget"
                if k in surviving
                else "unproven · screened offline"
            )
        elif dist > 1000:
            v.update(roadStatus="outside", lower=1000)
        else:
            seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
            v.update(
                roadStatus="inside",
                inside=z.intersection(
                    sh.union_all(sh.buffer(seg, 1000, quad_segs=64))
                ).area,
            )
    print(Counter(x["roadStatus"] for x in surviving.values()), flush=True)
    write(
        T / "proven",
        dict(
            rows=rows,
            log=log,
            pins={k: sha(files[k].read_bytes()) for k in sorted(used)},
        ),
    )


def terrain():
    import snowrecon_r160_native as manager

    files.update(load("inventory"))
    scope = load("scope")
    gs = load("permitted")
    graph = load("graph")
    shapes = load("shapes")
    proof = read(T / "proven")
    fresh = read(inp.R159)["tiles"]
    revisited = set().union(*scope["gaps"].values(), *scope["groups"].values())
    needed = set(t for k in revisited for t in keys(geo(gs[k])))
    for k, x in proof["rows"].items():
        if x["reason"] == "road proof" and x["roadStatus"] == "inside":
            needed.update(keys(geo(shapes[k])))
    missing = sorted(needed - files.keys())
    old = sorted(
        k
        for k in needed & files.keys()
        if not files[k].stat().st_size
        and files[k].stat().st_mtime < 1798781722
        and k not in fresh
    )
    queue = missing + old
    print("native", len(needed), len(missing), len(old), flush=True)
    assert len(queue) <= 1000
    write(T / "demPlan", dict(uncached=missing, retry=old))
    directory = Path.home() / ".cache/snowrecon/r162"
    directory.mkdir(exist_ok=True)
    with patch.object(manager, "D", directory):
        acquire(queue)
    save("native", files)
    out = {}
    for tag in ("gaps", "groups"):
        rows = out[tag] = {}
        for k, b in scope[tag].items():
            z = sh.union_all([gs[i] for i in b])
            v = ceiling(z)
            v.update(
                members=b,
                area=z.area,
                empty=[
                    t
                    for t in keys(geo(z))
                    if t in files and not files[t].stat().st_size
                ],
            )
            if "lo" not in v:
                v["status"] = "unresolved (no DEM1A)"
            else:
                v.update(bound=v["hi"] - v["lo"], status="native relief ceiling")
                assert v["bound"] < 140
                v["gap"] = 145 - v["bound"]
            rows[k] = v
        print(tag, Counter(x["status"] for x in rows.values()), flush=True)
    out.update(
        pins={k: sha(files[k].read_bytes()) for k in sorted(needed)},
        plan=read(T / "demPlan"),
    )
    write(T / "holds", out)


def connected(arr):
    tree = sh.STRtree(arr)
    adj = defaultdict(set)
    for i, j in tree.query(arr, predicate="intersects").T:
        if i >= j:
            continue
        a, b = arr[i], arr[j]
        q = a.intersection(b)
        if a.boundary.intersection(b.boundary).length or (
            q.area and 2 * q.area / q.length <= 5
        ):
            adj[int(i)].add(int(j))
            adj[int(j)].add(int(i))
    layer = {(i,) for i in range(len(arr))}
    for n in range(1, 6):
        yield from sorted(layer)
        if n < 5:
            layer = {
                tuple(sorted(g + (j,)))
                for g in layer
                for i in g
                for j in adj[i]
                if j not in g
            }


def trial_blocks():
    graph = load("graph")
    scope = load("scope")
    gs = load("permitted")
    d = read(T / "proven")
    files.update(load("native"))
    for k, x in d["rows"].items():
        if x["reason"] != "road proof" or x["roadStatus"] != "inside":
            continue
        b = graph["blocks"][int(k)] if k.isdigit() else scope["residual"][k]
        b = [i for i in b if i in gs]
        yield k, b, np.array([gs[i] for i in b])


def screen():
    for k, b, arr in trial_blocks():
        if len(b) > 400:
            continue
        samples = [ceiling(g) for g in arr]
        counts = Counter()
        todo = []
        low = []
        for group in connected(arr):
            values = [samples[j] for j in group]
            if any("lo" not in x for x in values):
                reason = "unresolved DEM1A"
            else:
                h = max(t["hi"] for t in values) - min(t["lo"] for t in values)
                if h < 140:
                    reason = "relief"
                    low.append((h, group))
                else:
                    reason = "profile"
                    todo.append((group, h))
            counts[reason] += 1
        print(k[:14], counts, sorted(low, reverse=True)[:1], flush=True)
        write(
            T / ("sub" + k.replace("/", "-")),
            dict(
                ids=b,
                samples=samples,
                counts=counts,
                todo=todo,
                best=sorted(low, reverse=True)[:20],
            ),
        )
