"""Run 140 lift first, then the return at that base. Roads last."""

from snowrecon_hok_b71 import *
import shutil
from concurrent.futures import ThreadPoolExecutor
import snowrecon_r146_batch as batch
import snowrecon_r145_report as report

cache = m.CACHE.parent / "hok-b71"
cache.mkdir(exist_ok=True)
old_native = m.native
old_rd = m.rdcl_file


@lru_cache(None)
def native(k):
    f = old_native(k)
    return f if f.exists() else cache / m.belt.tilefile(k).name


def rd(key):
    f = old_rd(key)
    return f if f.exists() else cache / key.replace("/", "-")


def guard():
    if shutil.disk_usage(cache).free < 5.3 * 2**30:
        raise RuntimeError("5 GiB reserve")


def get(key):
    guard()
    z, x, y = map(int, key.split("/"))
    f = native((z, x, y)) if z == 17 else rd(key)
    error = f.with_suffix(".error")
    if f.exists() or error.exists():
        return
    url = (
        m.r.dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y)
        if z == 17
        else m.few.b.scan.RDCL_URL.format(key)
    )
    try:
        try:
            raw = m.r.dem.fetch(url, tries=2)
        except m.r.HTTPError as e:
            if e.code != 404:
                raise
            raw = b""
        if raw and not (
            raw.startswith(b"\x89PNG") if z == 17 else json.loads(raw)["type"] == "FeatureCollection"
        ):
            raise ValueError("invalid payload")
        f.write_bytes(raw)
    except Exception as e:
        error.write_text(type(e).__name__ + " " + str(getattr(e, "code", "")))


def ensure(keys, z):
    guard()
    new = set()
    for key in keys:
        f = native(tuple(map(int, key.split("/")))) if z == 17 else rd(key)
        if not f.exists() and not f.with_suffix(".error").exists():
            new.add(key)
    spent = len(list(cache.glob("dem1a*" if z == 17 else "16-*")))
    if spent + len(new) > (3000 if z == 17 else 300):
        return False
    if new:
        print("request", z, len(new), spent, flush=True)
        with m.r.guard(), ThreadPoolExecutor(2) as pool:
            list(pool.map(get, sorted(new)))
    return True


def dem_keys(g):
    a, b, c, d = m.lidar.tile_bounds(g, 17)
    return [f"17/{x}/{y}" for x in range(a, c + 1) for y in range(b, d + 1)]


def init():
    global d, g, ids
    d = read(CENSUS)
    ids = eligible(d)
    assert not set(ids).intersection(ex.exclusions())
    assert ex.verify146("docs/snowrecon_r146.json") == read(ex.PATH)["run146"]
    g = pickle.loads((T / "graph").read_bytes())[1]
    m.shapes = g
    m.native = native
    m.rdcl_file = rd
    m.lidar.load = m.load


def order():
    return np.load(T / "order.npy", mmap_mode="r")


def acquire(n):
    q = order()
    active = set()
    for j in np.unique(q[:n, 2:]).astype(int):
        if j < 0:
            continue
        active.update(dem_keys(g[j]))
    print("total member keys", len(active), flush=True)
    assert ensure(active, 17)
    coverage = {}
    for i in np.unique(q[:n, 2:]).astype(int):
        if i == -1:
            continue
        value = m.lidar.surface(g[i])[2]
        coverage[str(i)] = value
        if value != 1:
            print(i, value, flush=True)
    dump(T / "coverage", coverage)
    ok = np.ones(len(g) + 1, bool)
    for k, v in coverage.items():
        ok[int(k)] = v == 1
    print("complete", ok[q[:n, 2:].astype(int)].all(axis=1).sum(), flush=True)


def shape(row):
    return sh.union_all(g[list(row)])


def label(base):
    if base["live"] != "pass":
        return "live gate " + str(base["live"])
    if base["strict"]:
        return "strict-robust"
    if base["wide"]:
        return "wide"
    if None in (base["difference"], base["lower"], base["lapse"]):
        return "methods unavailable (live gate pass)"
    return "methods disagree (live gate pass)"


def check_return(median, p25, votes):
    gaps = [150 - median, 135 - p25]
    if votes < 12 or max(gaps) > 5 or min(gaps) > 0:
        return "return"
    return "discretion" if max(gaps) > 0 else "pass"


@lru_cache(None)
def snow_values():
    return m.depths(set(d["cells"]))


def measure(row):
    site = shape(row)
    src = batch.raw(m.lidar.tile_bounds(site, 17))
    fit = m.fit(site, src)
    if "lines" not in fit:
        if "pending" in fit:
            return dict(stage="void", **fit)
        if "limit" not in fit:
            fit["limit"] = dict(cross=8, pitch=30, land=300 if fit.get("constraint") else 10)[
                fit["reason"]
            ]
        return dict(stage="lift", **fit)
    lines = {}
    for v in fit.pop("lines"):
        lines.setdefault(tuple(v["line"][0]), v)
    results = batch.batched(site, src, list(lines))
    if results is None:
        return dict(stage="void", pending="resampling halo", **fit)
    values, _, _ = results
    trials = []
    for line, vals in zip(lines.values(), values):
        v = m.lidar.summary(vals.tolist())
        votes = m.free.s.crb_station_votes(v)
        p = line["line"][0]
        status = check_return(v["median"], v["p25"], votes)
        snow = m.snow(p, line["base_m"], "Kamikawa" if p[0] > 141.6 else "Shiribeshi", snow_values())
        trial = dict(
            median=v["median"], p25=v["p25"], votes=votes, point=p, stage=status, live=snow["live"]
        )
        if status != "return":
            if snow["live"] != "pass":
                trial.update(stage="snow", base=snow)
            else:
                keys = m.road_keys(p, 1350)
                road = reach(tuple(p))
                if not road:
                    trial.update(stage="road pending", keys=keys)
                else:
                    trial.update(road=road, stage=status if road["margin"] >= 0 else "road")
        trials.append(trial)
    i = max(
        range(len(trials)),
        key=lambda j: (
            ["return", "snow", "road pending", "road", "discretion", "pass"].index(trials[j]["stage"]),
            min(trials[j]["median"] - 150, trials[j]["p25"] - 135),
            trials[j]["votes"],
        ),
    )
    t = trials[i]
    line = list(lines.values())[i]
    p = line["line"][0]
    base = m.snow(p, line["base_m"], "Kamikawa" if p[0] > 141.6 else "Shiribeshi", snow_values())
    return dict(
        **fit, stage=t["stage"], trials=trials, selected=i, line=line, base=base, label=label(base)
    )


def job(row):
    f = T / ("out-" + ",".join(map(str, row)))
    if not f.exists():
        result = measure(row)
        dump(f, result)
    return read(f)["stage"]


def rows():
    q = order()
    n = np.searchsorted(q[:, 0], -350, side="right")
    coverage = read(T / "coverage")
    return [
        (sorted(int(i) for i in row[2:] if i >= 0), -row[0], bool(row[1]))
        for row in q[:n]
        if ",".join(map(str, sorted(int(i) for i in row[2:] if i >= 0))) not in d["aliases"]
    ]


def sweep():
    import multiprocessing

    init()
    coverage = read(T / "coverage")
    todo = [v for v, _, _ in rows() if all(coverage[str(j)] == 1 for j in v)]
    assert ensure({k for v in todo for k in dem_keys(shape(v))}, 17)
    print("complete", len(todo), flush=True)
    batch.compile_solver()
    snow_values()
    with multiprocessing.get_context("fork").Pool(4) as pool:
        for i, result in enumerate(pool.imap(job, todo)):
            print(i, result, flush=True)


def views():
    init()
    members = sorted({i for row, _, _ in rows() for i in row})
    print(len(members), flush=True)
    for j, i in enumerate(members):
        report.rays(i)
        if j % 20 == 0:
            print(j, flush=True)


@lru_cache(None)
def reach(p):
    point = core.to_metres(sh.Point(p), 32654)
    for radius in [1350, 2700, 3200, 3600, 4200, 5400]:
        keys = m.road_keys(p, radius)
        if any(not rd(k).exists() for k in keys):
            return None
        candidates = [(g.distance(point), k, i) for k in keys for i, (g, t) in enumerate(m.roads(k))]
        if candidates:
            dist, k, i = min(candidates)
            if dist <= radius - 10:
                line, kind = m.roads(k)[i]
                return dict(
                    m=dist,
                    margin=1000 - dist,
                    thin=abs(dist - 1000) <= 50,
                    kind=kind,
                    point=list(core.from_metres(line.interpolate(line.project(point)), 32654).coords[0]),
                    radius=radius,
                )


def finish_roads():
    m.rdcl_file = rd
    sites = {
        tuple(t["point"])
        for f in T.glob("out-*")
        for t in read(f).get("trials", [])
        if t["stage"].startswith("road")
    }
    for radius in [1350, 2700, 3200, 3600, 4200, 5400]:
        points = sorted(p for p in sites if not reach(p))
        if not points:
            break
        if not ensure({k for p in points for k in m.road_keys(p, radius)}, 16):
            break
        reach.cache_clear()
    print(
        len(sites),
        sum(not reach(p) for p in sites),
        min(reach(p)["m"] for p in sites if reach(p)),
        flush=True,
    )


PROBES = [
    [3058, 36594, 40811, 61859, 69531],
    [5015, 36594, 40811, 61859, 69531],
    [9139, 28913, 36594, 69120, 69531],
    [16510, 36594, 56736, 69531, 82978],
    [6645, 28913, 36594, 38153, 69531],
    [36594, 38910, 55634, 69531, 70148],
    [2536, 36594, 44010, 69531, 71470],
    [36594, 65216, 66811, 69531, 92246],
]


def resolve():
    init()
    for f in sorted(T.glob("out-*")):
        x = read(f)
        if x["stage"].startswith("road"):
            for t in x["trials"]:
                if t["stage"].startswith("road"):
                    a = reach(tuple(t["point"]))
                    assert a and a["m"] > 1300, a
                    t.pop("keys", None)
                    t.update(road=a, stage="road")
            x["stage"] = "road"
            # Keep the best return at the selected station. Every road margin is listed.
            dump(f, x)
    for row in PROBES:
        assert all(read(T / "coverage")[str(j)] == 1 for j in row)
        assert ensure(dem_keys(shape(row)), 17)
        print(row, job(row), flush=True)
        for j in row:
            report.rays(j)


def records():
    for f in sorted(T.glob("out-*")):
        row = list(map(int, f.name[4:].split(",")))
        site = shape(row)
        yield row, dict(read(f), km=m.belt.distances(site), id=m.r.gid(site), group=row)


def card(row):
    from snowrecon_r144 import resorts

    site = shape(row)
    x = read(T / ("out-" + ",".join(map(str, row))))
    t = x["trials"][x["selected"]]
    assert x["stage"] == "road"
    q = m.belt.station_measurer(site, m.surface(site))(t["point"])
    assert (q["median"], q["p25"], m.free.s.crb_station_votes(q)) == (t["median"], t["p25"], t["votes"])
    key = m.r.gid(site)
    members = [ids[i] for i in row]
    local = core.to_metres(site, 32654)
    code = d["lots"][members[0]]["code"]
    near = sorted((local.distance(core.to_metres(h, 32654)), name) for name, h in resorts())[:3]
    contacts = report.contacts(code, site, members)
    for k, v in contacts.items():
        v["screen"] = (
            d["lots"][k]["stop"] or "eligible" if k in d["lots"] else "outside belt or below 30%"
        )
    terrain = m.free.sites.detail(site, q)
    terrain.pop("steep", None)
    item = dict(
        id=key,
        group=row,
        lots=members,
        members=[sh.geometry.mapping(g[j]) for j in row],
        area=local.area,
        town=d["towns"][code]["town"],
        station=q,
        grade=m.grade(q["reference"]),
        road=t["road"],
        base=x["base"],
        label=x["label"],
        votes=t["votes"],
        line=x["line"],
        contacts=contacts,
        resorts=near,
        terrain=terrain,
    )
    dump(T / ("card-" + key), item)
    return key


def cards():
    import multiprocessing
    from snowrecon_yubari_ring import getting_there

    init()
    ranked = sorted((min(v["km"].values()), row) for row, v in records())
    assert len({km for km, row in ranked}) == len(ranked)
    selected = [row for km, row in ranked[:20]]
    with multiprocessing.get_context("fork").Pool(3) as workers:
        keys = workers.map(card, selected, 1)
    items = [read(T / ("card-" + key)) for key in keys]
    folder = Path.home() / ".cache/snowrecon/story/access"
    report.prior.access.sources(folder)
    table = report.prior.access.build(
        folder,
        [
            (
                "p1-wholesite",
                [[x["id"], None, None, sh.geometry.mapping(shape(x["group"]))] for x in items],
            )
        ],
    )
    for x in items:
        x["travel"] = getting_there(shape(x["group"]), table, x["id"])
    dump(T / "cards", items)


def build():
    import snowrecon_hok_b71_map as maps

    init()
    groups = rows()
    coverage = read(T / "coverage")
    views_by_lot = {}
    raypins = {}
    for j in sorted({i for a, _, _ in groups for i in a} | {i for a in PROBES for i in a}):
        ray = report.rays(j)
        views_by_lot[ids[j]] = ray["result"]
        raypins.update(ray["pins"])
    ledger = []
    measured = {tuple(row): x for row, x in records()}
    road_keys = set()
    dem = {k for j in coverage for k in dem_keys(g[int(j)])}
    by_stage = collections.defaultdict(list)
    for row, drop, outside in groups + [(r, None, None) for r in PROBES]:
        view = m.r.p.best_view([ids[j] for j in row], views_by_lot)
        missing = [i for i in row if coverage[str(i)] < 1]
        if missing:
            x = dict(group=row, stage="void", missing=missing)
        else:
            x = measured.pop(tuple(row))
            site = shape(row)
            dem.update(dem_keys(site))
            stage = x["stage"]
            assert stage in ("road", "return", "lift", "snow")
            by_stage[stage if stage != "lift" else x["reason"]].append(site)
            for t in x.get("trials", []):
                if t["stage"] == "road":
                    assert t["road"]["m"] > 1300
                    road_keys.update(m.road_keys(t["point"], t["road"]["radius"]))
                else:
                    assert t["stage"] in ("return", "snow")
        x.update(view=view, drop=drop, outside=outside)
        ledger.append(x)
    assert not measured

    def rank(x):
        margins = (x["view"]["margins"] or {}).values()
        return (
            x["drop"] is None,
            -(x["drop"] or 0),
            x["outside"],
            not x["view"]["clear"],
            -max((v for v in margins if v is not None), default=-math.inf),
            len(x["group"]),
            x["group"],
        )

    ledger.sort(key=rank)
    blocks = read(T / "blocks")
    keys = list(blocks)
    tree = sh.STRtree([m.opp.snow.mesh_cell(k) for k in keys])
    for stage, gs in by_stage.items():
        maps.add(tree, blocks, keys, stage, gs)
    for f in cache.glob("dem1a*.png"):
        dem.add(f.stem.split("png-")[1].replace("-", "/"))
    dem = {k: m.digest(native(tuple(map(int, k.split("/"))))) for k in sorted(dem)}
    roads = {k: m.digest(rd(k)) for k in sorted(road_keys)}
    counts = collections.Counter(x["stage"] for x in ledger)
    print(counts, len(dem), len(roads), flush=True)
    counts["deferred"] = sum(n for k, n in d["counts"].items() if k.endswith("queue")) - len(ledger)
    counts["unresolved"] = sum(n for k, n in d["counts"].items() if k.endswith("unresolved"))
    output = dict(
        controls=d["controls"],
        counts=counts,
        ledger=ledger,
        zone=blocks,
        centres=d["centres"],
        towns=d["towns"],
        dem=dem,
        roads=roads,
        view_pins=raypins,
        coverage=coverage,
        new_dem=len(list(cache.glob("dem1a*"))),
        new_road=len(list(cache.glob("16-*"))),
        cards=read(T / "cards"),
    )
    dump(OUT, m.inp.stamped(OUT, output))


def replay():
    global d
    d = read(CENSUS)
    product = read(OUT)
    m.native = native
    m.lidar.load = m.load
    m.rdcl_file = rd
    assert controls() == product["controls"] == d["controls"]
    for key, digest in product["dem"].items():
        assert m.digest(native(tuple(map(int, key.split("/"))))) == digest
    for key, digest in product["roads"].items():
        assert m.digest(rd(key)) == digest
    for x in product["cards"][:10]:
        site = sh.union_all([sh.geometry.shape(v) for v in x["members"]])
        assert m.r.gid(site) == x["id"]
        src = m.surface(site)
        assert src[2] == 1
        fit = m.fit(site, src)
        assert x["line"] in fit["lines"]
        pt = x["line"]["line"][0]
        q = m.belt.station_measurer(site, src)(pt)
        assert q == x["station"] and reach(tuple(pt)) == x["road"]
        assert x["base"] == m.snow(pt, x["line"]["base_m"], x["base"]["region"], snow_values())
        print(x["id"][:12], q["median"], x["road"]["m"], flush=True)


if __name__ == "__main__":
    if "--native" in sys.argv:
        with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
            replay()
    elif "--measure" in sys.argv:
        init()
        # Coverage probe through the complete 332.84 m tie group.
        acquire(222483)
        sweep()
        finish_roads()
        resolve()
        views()
        cards()
        import snowrecon_hok_b71_map as maps
        maps.blockers()
    else:
        build()
