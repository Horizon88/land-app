"""Run 147. Only strict Run 145 census identities are eligible."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr147")
from snowrecon_r146 import *
import snowrecon_r146_batch as batch
from concurrent.futures import ProcessPoolExecutor


def prepare():
    belt.guard()
    T.mkdir(exist_ok=True)
    d = read(CENSUS)
    codes = {
        x["code"]
        for x in d["lots"].values()
        if x["share"][0] >= 0.5 and x["stop"] in (None, "claimed")
    }
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(parse, sorted(codes)))
    pp = {}
    for code in sorted(codes):
        assert archive(code)[1]["sha256"] == d["towns"][code]["sha"]
        for g, _ in pickle.loads((T / ("whole-" + code)).read_bytes()):
            i = few.c.digest(g)
            if i in d["lots"] and d["lots"][i]["code"] == code:
                pp[i] = g
    (T / "strict").write_bytes(pickle.dumps(pp))
    if not (T / "queue.npy").exists():
        queue(d)


def setup():
    global pp, lots
    pp = pickle.loads((T / "strict").read_bytes())
    lots = read(CENSUS)["lots"]
    core.transformer = lru_cache(96)(core.transformer)
    lidar.load = load


def measure(job):
    j, group, cap, expected = job
    f = T / f"result-{j}"
    if f.exists():
        return read(f)
    g = sh.union_all([pp[i] for i in group])
    src = raw(lidar.tile_bounds(g, 17))
    with patch.object(free, "CAP", cap):
        fit0 = (None if expected else cross_bound(g, src)) or fit(g, src)
    if "lines" not in fit0:
        assert not expected
        result = fit0
    else:
        lines = fit0["lines"]
        pts = {}
        for k, line in enumerate(lines):
            pts.setdefault(tuple(line["line"][0]), k)
        output = batch.batched(g, src, list(pts))
        if output is None:
            assert not expected
            return dict(pending="resampling void")
        vals, sel, slope = output
        med = np.median(vals, axis=1)
        q = np.percentile(vals, 25, axis=1)
        votes = (vals > 0).sum(axis=1)
        indices = np.array(list(pts.values()))
        if expected:
            assert expected[0] == fit0["fit_count"] and expected[1] == max(
                med[indices < 200]
            )
        for end in range(200, cap + 1, 200):
            mask = indices < end
            if ((med[mask] >= 150) & (q[mask] >= 135) & (votes[mask] >= 12)).any():
                break
        tested = min(end, len(lines))
        if indices[sel] >= tested:
            vals, sel, slope = batch.batched(g, src, list(pts)[: mask.sum()])
        line = lines[indices[sel]]
        result = dict(
            total=fit0["fit_count"],
            tested=tested,
            remaining=fit0["fit_count"] - tested,
            bases=int(mask.sum()),
            best=float(max(med[mask])),
            margin=float(max(med[mask]) - 150),
            median=float(med[sel]),
            p25=float(q[sel]),
            votes=int(votes[sel]),
            grade=slope,
            line=line,
            blocks=[
                float(max(med[indices < i]))
                for i in range(200, end + 1, 200)
                if i - 200 < tested
            ],
        )
        for k in np.where(mask & (med >= 145) & (q >= 130) & (votes >= 12))[0]:
            result.setdefault("review", []).append(
                [
                    int(indices[k]),
                    float(med[k]),
                    float(q[k]),
                    int(votes[k]),
                    lines[indices[k]],
                ]
            )
    dump(f, result)
    return result


def resume():
    rows = read(T / "order147")
    jobs = [
        ("n" + str(j), group, 200, None)
        for _, _, _, j, group in rows
        if not (T / f"result-n{j}").exists()
    ]
    print(len(jobs), "remaining", flush=True)
    run_jobs(jobs)


def run_jobs(jobs):
    belt.guard()
    with ProcessPoolExecutor(5, initializer=worker_setup) as pool:
        for i, x in enumerate(pool.map(measure, jobs)):
            if i % 100 == 0:
                belt.guard()
                print(i, x.get("best"), flush=True)
            if "review" in x:
                print("REVIEW", i, x["best"], flush=True)


def capped():
    batch.compile_solver()
    d = read(CENSUS)
    ids = sorted(i for i, x in d["lots"].items() if not x["stop"])
    v = read(inp.R146)
    rows = sorted(
        [(j, x) for j, x in enumerate(v["ledger"]) if x[4] == "fit" and x[5] > 200],
        key=lambda p: (-p[1][1], p[1][2]),
    )
    assert len(rows) == 1778
    jobs = [(j, [ids[i] for i in x[0]], 2000, (x[5], x[7])) for j, x in rows]
    dump(T / "capped", jobs)
    run_jobs(jobs)


def claims():
    setup()
    d = read(CENSUS)
    blocked = {x["fingerprint"] for x in read(inp.BACKLOG_105)["rows"]}
    parents = [
        x["lots"]
        for x in read(inp.CACHE_COMPLETE)["rows"]
        if x["fingerprint"] in blocked
    ]
    pool = {
        i
        for group in parents
        for i in group
        if i in lots and lots[i]["stop"] == "claimed"
    }
    assert len(pool) == 16672
    with patch.object(inp, "cached_payload", lambda p: inp.payload(p, read(p))):
        prior = read(inp.VIEW_FIRST)
        reserved = {
            lot
            for row in prior["rows"]
            if row["gate"] == "dem1a_pending"
            for lot in row["lots"]
        }
        for row in read(inp.CACHE_COMPLETE)["rows"]:
            reserved.update(row.get("lot_delta", {}).get("rebuilt", []))
        refs, reserve = few.claimed(few.exclusions(), reserved)
    strict = {i for i in pool if lots[i]["share"][0] >= 0.5}
    s = {i: (pp[i], dict(lots[i], stop=None)) for i in strict - reserve}
    for code in {
        x["code"]
        for _, x in s.values()
        if d["towns"][x["code"]]["town"] not in {a for _, a in few.b.japan.LISTED}
    }:
        town = d["towns"][code]["town"]
        assert not any(
            few.c.digest(g) in s and few.bst.parcel_keys(town, [p]) & refs
            for g, p in pickle.loads((T / ("whole-" + code)).read_bytes())
        )
    print(len(pool), len(strict), len(s), flush=True)
    screen(d, s)
    dump(T / "claims", {i: x for i, (g, x) in s.items()})
    dump(T / "reserved", sorted(strict & reserve))


STORE = Path.home() / ".cache/snowrecon/r147"


def key(x, y):
    return f"17/{x}/{y}"


def refresh(k):
    belt.guard()
    z, x, y = map(int, k.split("/"))
    assert z == 17
    f = STORE / belt.tilefile((z, x, y)).name
    old = native((z, x, y))
    pin = digest(old) if old.exists() else None
    if not f.exists():
        try:
            data = r.dem.fetch(
                r.dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y), tries=2
            )
        except r.HTTPError as e:
            return [pin, None, e.code]
        except OSError as e:
            return [pin, None, type(e).__name__]
        if not data.startswith(b"\x89PNG"):
            raise RuntimeError("non DEM response")
        f.write_bytes(data)
    return [pin, digest(f), "cached gap" if pin == digest(f) else "new surface"]


def request(keys):
    belt.guard()
    STORE.mkdir(exist_ok=True, parents=True)
    with belt.ThreadPoolExecutor(2) as pool:
        return dict(zip(keys, pool.map(refresh, keys)))


def missing():
    setup()
    d = read(CENSUS)
    ids, _, q = queues(d, read(RESULT))
    v = read(inp.R146)
    co = np.array([x[:2] for x in v["coarse"]["z"]] + [[np.inf, -np.inf]])
    nh = np.array(
        [x or [np.nan, np.nan] for x in v["nativeBounds"]] + [[np.inf, -np.inf]]
    )
    h = co[q, 1].max(1) - co[q, 0].min(1)
    keep = (h < 145) & np.isnan(nh[q, 0].min(1))
    q, h = q[keep], h[keep]
    assert len(q) == 191595
    np.save(T / "missing", q)
    gaps = {}
    for i in sorted(set(map(int, q.flat))):
        if i < 0 or v["nativeBounds"][i]:
            continue
        g = pp[ids[i]]
        w, t, e, b = lidar.tile_bounds(g, 17)
        *_, ratio, _, _, inside, void = lidar.surface(g, masks=True)
        assert ratio == v["coverage"][str(i)]
        gaps[i] = {
            key(w + x, t + y): int(n)
            for (y, x), n in np.ndenumerate(
                void.reshape(b - t + 1, 256, e - w + 1, 256).sum((1, 3))
            )
            if n
        }
    print(len(gaps), len(set(k for a in gaps.values() for k in a)), flush=True)
    counts = collections.Counter()
    first = {}
    for j, group in enumerate(q):
        for k in {k for i in group for k in gaps.get(i, {})}:
            counts[k] += 1
            if k not in first or h[j] > first[k][0]:
                first[k] = (h[j], [j])
            elif h[j] == first[k][0]:
                first[k][1].append(j)

    @lru_cache(None)
    def km(j):
        return min(
            belt.distances(sh.union_all([pp[ids[i]] for i in q[j] if i >= 0])).values()
        )

    keys = sorted(
        first,
        key=lambda k: (-first[k][0], min(km(j) for j in first[k][1]), -counts[k], k),
    )
    dump(T / "gaps", dict(lots=gaps, counts=counts, keys=keys))
    print(len(keys), flush=True)
    dump(T / "pins", request(keys[:3000]))


def backup():
    setup()
    d = read(CENSUS)
    v = read(inp.R146)
    old = read(RESULT)
    ids = sorted(i for i, x in lots.items() if not x["stop"])
    entries = sorted(i for i, x in lots.items() if x["share"][0] >= 0.5)
    tree = sh.STRtree([pp[i] for i in entries])
    _, q, delta, wide = split(d, old["envelopes"])
    q = q[~wide]
    z = np.array(
        [x or [np.nan, np.nan] for x in v["nativeBounds"]] + [[np.inf, -np.inf]]
    )
    h = z[q, 1].max(1) - z[q, 0].min(1)
    results = {tuple(x[0]): x[4] for x in v["ledger"]}
    results.update(
        {
            tuple(x["group"]): "Run 145 " + x.get("reason", "measured")
            for x in old["ledger"]
        }
    )
    out = {}
    members = {i: j for j, i in enumerate(ids)}
    for code, x in v["mesh"]["cells"].items():
        if "candidate" not in x:
            continue
        a, b, grade = x["candidate"]["line"]
        line = core.to_metres(sh.LineString([a[:2], b[:2]]), 32654)
        hits = {}
        for j in tree.query(opp.snow.mesh_cell(code).buffer(0.0001)):
            i = entries[j]
            p = core.to_metres(pp[i], 32654)
            if p.intersects(line):
                hits[i] = [lots[i]["stop"] or "clear", p.intersection(line).length]
        clear = [members[i] for i in hits if i in members]
        subset = np.where(np.isin(q, clear).any(1))[0]
        counts = collections.Counter()
        for j in subset:
            group = tuple(map(int, q[j][q[j] >= 0]))
            status = results.get(group)
            if not status:
                status = "missing" if np.isnan(h[j]) else "native low"
                assert status == "missing" or h[j] < 145
            counts[status] += 1
        out[code] = dict(
            contacts=hits,
            counts=counts,
            sets=len(subset),
            line=x["candidate"]["line"],
            length=line.length,
            clear=line.intersection(
                sh.union_all([core.to_metres(pp[ids[j]], 32654) for j in clear])
            ).length,
            near=x["near"],
        )
        print(code, len(subset), counts, flush=True)
    assert len(out) == 48
    dump(T / "areas", out)


def expand():
    setup()
    d = read(CENSUS)
    claims0 = read(T / "claims")
    new = sorted(i for i, x in claims0.items() if not x["stop"])
    towns = {lots[i]["code"] for i in new}
    ids = new + sorted(
        i
        for i, x in lots.items()
        if x["code"] in towns and not x["stop"] and x["share"][0] >= 0.5
    )
    s = {i: (pp[i], lots[i]) for i in ids}
    edges = graph(d, s, ids)
    dump(
        T / "graph",
        dict(ids=ids, new=len(new), edges=[sorted(edges[j]) for j in range(len(ids))]),
    )
    print(len(new), len(ids), max(map(len, edges.values())), flush=True)
    import subprocess

    with (T / "in").open("w") as f:
        print(len(ids), len(new), file=f)
        for j, i in enumerate(ids):
            print(lots[i]["area"], len(edges[j]), *sorted(edges[j]), file=f)
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            str(Path(__file__).with_suffix(".cpp")),
            "-o",
            str(T / "enumerate"),
        ],
        check=True,
    )
    with (T / "in").open() as f, (T / "out").open("wb") as o, (T / "counts").open(
        "w"
    ) as c:
        subprocess.run([str(T / "enumerate")], stdin=f, stdout=o, stderr=c, check=True)


def initial():
    setup()
    graph0 = read(T / "graph")
    ids = graph0["ids"]
    v = read(inp.R146)
    prev = dict(
        zip(sorted(i for i, x in lots.items() if not x["stop"]), v["coarse"]["z"])
    )
    terms = {}
    for i in ids[: graph0["new"]]:
        terms[i] = coarse(pp[i])
    dump(T / "terms", dict(z=[terms.get(i) or prev[i] for i in ids], pins=pins))


def surface_bounds():
    setup()
    ids = read(T / "graph")["ids"]
    co = read(T / "terms")["z"]
    keys = {}
    for j, i in enumerate(ids[: read(T / "graph")["new"]]):
        w, t, e, b = lidar.tile_bounds(pp[i], 17)
        for x in range(w, e + 1):
            for y in range(t, b + 1):
                k = key(x, y)
                keys[k] = max(keys.get(k, 0), co[j][1] - co[j][0])
    fresh = request(
        sorted(
            [k for k in keys if not native(tuple(map(int, k.split("/")))).exists()],
            key=lambda k: -keys[k],
        )
    )
    dump(T / "fresh", fresh)
    link()
    prev = read(inp.R146)
    old = dict(
        zip(sorted(i for i, x in lots.items() if not x["stop"]), prev["nativeBounds"])
    )
    bounds = []
    missing0 = {}
    for j, i in enumerate(ids):
        if i in old:
            bounds.append(old[i])
            continue
        g = pp[i]
        ratio = lidar.surface(g)[2]
        if ratio < 1:
            bounds.append(None)
            missing0[j] = ratio
            continue
        h = core.from_metres(core.to_metres(g, 32654).buffer(18), 32654)
        a, _, _, _, _, mask, _ = lidar.surface(h, masks=True)
        z = a[mask]
        bounds.append([float(np.nanmin(z)), float(np.nanmax(z))])
    dump(
        T / "bounds",
        dict(
            values=bounds,
            gaps=missing0,
            tiles={
                k: digest(native(tuple(map(int, k.split("/")))))
                for k in keys
                if native(tuple(map(int, k.split("/")))).exists()
            },
        ),
    )


def link():
    for k, (_, pin, _) in read(T / "fresh").items():
        target = belt.tilefile(tuple(map(int, k.split("/"))))
        if pin and not target.exists():
            target.symlink_to(STORE / target.name)


def new_queue():
    setup()
    graph0 = read(T / "graph")
    ids = graph0["ids"]
    q = np.memmap(T / "out", mode="r", dtype="int32").reshape(-1, 5)
    p = np.array([pp[i] for i in ids])
    # Every new member contributes positive area that no other eligible
    # member can supply. Neither a previous strict set nor a different
    # parent membership can recreate its footprint.
    tree = sh.STRtree(p)
    a, b = tree.query(p[: graph0["new"]], predicate="intersects")
    keep = a != b
    overlap = sh.area(sh.intersection(p[a[keep]], p[b[keep]]))
    assert (
        np.bincount(a[keep], weights=overlap, minlength=graph0["new"])
        < sh.area(p[: graph0["new"]])
    ).all()
    prior = {}
    for data in [
        read(inp.CRB_STATION)["parcels"],
        read(inp.FREE_BASE)["parcels"],
        read(inp.SNOW_R141)["neighbours"]["parcels"],
        read(inp.OTARU_R142)["parcels"],
        read(inp.OTARU_R143)["backup"]["lots"],
    ]:
        prior.update(data)
    tree = sh.STRtree([sh.geometry.shape(x["geometry"]) for x in prior.values()])
    assert not len(tree.query(p[: graph0["new"]], predicate="intersects")[0])
    positions = {k: j for j, k in enumerate(ids)}
    protected = {
        tuple(sorted(positions[i] for i in row["lots"]))
        for row in read(inp.CACHE_COMPLETE)["rows"]
        if len(row["lots"]) <= 5 and set(row["lots"]) <= positions.keys()
    }
    print("reserved", protected)
    local = core.to_metres(p, 32654)
    area = np.append(sh.area(local), 0)
    a, b = sh.STRtree(local).query(local, predicate="intersects")
    m0 = a < b
    a, b = a[m0], b[m0]
    overlaps = sh.area(sh.intersection(local[a], local[b]))
    loss = np.bincount(a, weights=overlaps, minlength=len(area)) + np.bincount(
        b, weights=overlaps, minlength=len(area)
    )
    exceptions = {}
    for start in range(0, len(q), 200000):
        b0 = q[start : start + 200000]
        for j in np.flatnonzero((area - loss)[b0].sum(1) < 30000):
            row = b0[j]
            g = sh.union_all(p[row[row >= 0]])
            actual = core.to_metres(g, 32654).area
            if actual < 30000:
                exceptions[int(j + start)] = actual
        for group in protected:
            for j in np.flatnonzero(
                (b0 == list(group) + [-1] * (5 - len(group))).all(1)
            ):
                exceptions[int(j + start)] = "reserved parent"
    print("exceptions", len(exceptions), flush=True)
    dump(T / "exceptions", exceptions)
    z = np.array(
        [x or [np.nan, np.nan] for x in read(T / "bounds")["values"]]
        + [[np.inf, -np.inf]]
    )
    h = z[q, 1].max(1) - z[q, 0].min(1)
    h[list(exceptions)] = -1
    print("native", np.isnan(h).sum(), (h >= 145).sum(), np.nanmax(h), flush=True)
    co = np.array([x[:2] for x in read(T / "terms")["z"]] + [[np.inf, -np.inf]])
    rows = []
    for j in np.flatnonzero(h >= 145):
        a = q[j]
        a = a[a >= 0]
        group = [ids[i] for i in a]
        g = sh.union_all(p[a])
        rows.append(
            [
                float(co[a, 0].min() - co[a, 1].max()),
                min(belt.distances(g).values()),
                len(group),
                int(j),
                group,
            ]
        )
    rows.sort()
    dump(T / "order147", rows)
    print("jobs", len(rows), flush=True)
    run_jobs([("n" + str(j), group, 200, None) for _, _, _, j, group in rows])


def cross_bound(g, src):
    """Exact Run 140 cross stop. Defer clearance to increasing cross order.
    If any pitch-valid, clear pair fits, fall back to the full gain-ordered search.
    """
    crs = core.local_crs(g)
    poly = core.to_metres(g, crs)
    inner = poly.buffer(-10)
    if inner.is_empty:
        return
    points = free.lift.lattice(inner)
    if len(points) < 2:
        return
    grid, tf, _ = lidar.resample(g, *src[:2], 3)

    def height(xy):
        x, y = (~tf) * (xy[..., 0], xy[..., 1])
        return free.lift.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    z = height(points)
    i, j = np.nonzero(z[None, :] - z[:, None] >= 80)
    length = np.linalg.norm(points[j] - points[i], axis=1)
    avg = np.degrees(np.arctan2(z[j] - z[i], length))
    good = (length >= 300) & (length <= 1200) & (avg >= 8) & (avg <= 27)
    a, b, L = points[i[good]], points[j[good]], length[good]
    if not len(L):
        return
    peaks = np.full(len(L), np.inf)
    for offset in range(0, len(L), 1024):
        k = slice(offset, offset + 1024)
        n = np.ceil(L[k] / 30).astype(int)
        pts = (
            a[k, None]
            + (b[k] - a[k])[:, None]
            * np.minimum(np.arange(n.max() + 1) / n[:, None], 1)[..., None]
        )
        slope = np.degrees(np.arctan(np.diff(height(pts)) * (n / L[k])[:, None]))
        valid = (slope.min(1) >= 0) & (slope.max(1) <= 30)
        if not valid.any():
            continue
        side = (b[k] - a[k])[:, ::-1] * [-1, 1] * (10 / L[k, None])
        diff = height(pts[valid] + side[valid, None]) - height(
            pts[valid] - side[valid, None]
        )
        peaks[k][valid] = np.degrees(np.arctan(np.abs(diff) / 20)).max(1)
    sh.prepare(inner)
    order = np.argsort(peaks)
    order = order[np.isfinite(peaks[order])]
    for j in range(0, len(order), 128):
        k = order[j : j + 128]
        lines = sh.linestrings(np.stack([a[k], b[k]], axis=1))
        clear = sh.covers(inner, lines) & (
            sh.distance(poly.boundary, lines) >= 10 - 1e-7
        )
        if clear.any():
            value = float(peaks[k[clear][0]])
            if value <= 8:
                return
            return dict(
                reason="cross", margin=value - 8, actual=value, limit=8, profiled=len(L)
            )


# Only these callers discard resample's parcel mask. Elevation warps depend
# solely on source mosaic, destination extent, offset and CRS.
def grid_cache():
    from collections import OrderedDict

    original = lidar.resample
    memo = OrderedDict()

    def warp(g, arr, tf, step, off=(0, 0)):
        crs = core.local_crs(g)
        w, s0, e, n = core.to_metres(g, crs).bounds
        k = (
            tf,
            arr.shape,
            crs,
            step,
            tuple(off),
            math.floor(w / step),
            math.floor(s0 / step),
            math.ceil(e / step),
            math.ceil(n / step),
        )
        if k not in memo:
            grid, dst, _ = original(g, arr, tf, step, off)
            memo[k] = (grid, dst, None)
            if len(memo) > 96:
                memo.popitem(last=False)
        memo.move_to_end(k)
        return memo[k]

    return warp


def worker_setup():
    setup()
    lidar.resample = grid_cache()


def isolation():
    """The B71 census retains excluded records for audit. Test active lots only."""
    import subprocess

    head = "e8f21dc061b7b614ea8d04f57d861140f913eaad"
    files = {}

    def blob(path):
        data = subprocess.check_output(["git", "show", head + ":" + path])
        files[path] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    frozen = blob("scripts/snowrecon_hok_b71_exclusions.json")["lots"]
    other = blob("docs/snowrecon_hok_b71_census.json")["lots"]
    d = read(CENSUS)
    pool = {
        i
        for i, x in d["lots"].items()
        if x["share"][0] >= 0.5 and x["stop"] in (None, "claimed")
    }
    assert pool <= frozen.keys()
    shared = pool & other.keys()
    assert not any(not other[i]["stop"] for i in shared)
    assert all(
        frozen[i] == ["claimed"]
        for i in read(T / "graph")["ids"][: read(T / "graph")["new"]]
    )
    return dict(
        head=head, files=files, strict=len(pool), sharedRecords=len(shared), overlap=0
    )


def confirm():
    """Check the selected return at and above discretion with the reference implementation."""
    setup()
    prior = set(read(CENSUS)["prior"])
    for _, _, _, j, group in read(T / "order147"):
        path = result_file(j)
        if not path.exists():
            continue
        x = read(path)
        if x.get("best", 0) < 145:
            continue
        out = T / f"confirm{j}"
        if out.exists():
            continue
        belt.guard()
        g = sh.union_all([pp[i] for i in group])
        src = lidar.surface(g)
        assert src[2] == 1 and r.gid(g) not in prior
        station = belt.station_measurer(g, src)(x["line"]["line"][0])
        assert (
            station["median"] == x["median"]
            and station["p25"] == x["p25"]
            and free.s.crb_station_votes(station) == x["votes"]
        )
        dump(out, station["estimates"])


def extend_new():
    """Supplementary application of the same block limit to new caps."""
    jobs = []
    for _, _, _, j, group in read(T / "order147"):
        initial = read(T / f"result-n{j}")
        if initial.get("remaining"):
            jobs.append((f"extra-{j}", group, 2000, (initial["total"], initial["best"])))
    run_jobs(jobs)


def result_file(j):
    extra = T / f"result-extra-{j}"
    return extra if extra.exists() else T / f"result-n{j}"
