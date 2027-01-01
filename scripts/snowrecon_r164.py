"""Survey-only diagnostics. Never supply evidence arrays to a native gate.

Use a private SNOWRECON_SCRATCH. Rebuild index and pinned geometry as
in Run 163. Run scan separately offline, then fetch, measure and publish.
"""

from snowrecon_r163 import *
from snowrecon_r159 import disk, decode_gsi, GSI, Image, io
import os
from urllib.request import urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor

CACHE = Path.home() / ".cache/snowrecon/r164-evidence"
OUT = "docs/snowrecon_r164.json"
AUDIT = "docs/snowrecon_r164_ledger.json"


def scan():
    assert T.resolve().is_relative_to(Path("/tmp").resolve())
    with (T / "found").open("wb") as f, (T / "errors").open("wb") as err:
        subprocess.run(
            ["find", "/", "-iname", "01???-????-20??.zip", "-print0"],
            stdout=f,
            stderr=err,
        )
    recovery()


def recovery():
    old = read(inp.R155)["archives"]
    errors = (T / "errors").read_bytes().splitlines()
    warnings = Counter()
    for line in errors:
        region = next(
            (
                v
                for k, v in [
                    (b"/.t3/", "worktrees"),
                    (b"/Caches/", "caches"),
                    (b"/private/tmp/", "temporary"),
                    (b"/Users/", "home"),
                ]
                if k in line
            ),
            "other local roots",
        )
        warnings[region] += 1
    targets = {k: v for k, v in old["towns"].items() if v["status"] != "now usable"}
    copies = defaultdict(list)
    seen = set()
    broken = Counter()
    for raw in sorted(set((T / "found").read_bytes().split(b"\0")) - {b""}):
        p = Path(os.fsdecode(raw))
        if p.name[:5] not in targets:
            continue
        try:
            st = p.stat()
            idx = p.name, st.st_dev, st.st_ino
            if idx in seen or not p.is_file():
                continue
            seen.add(idx)
            copies[p.name].append(dict(size=st.st_size, sha256=sha(p.read_bytes())))
        except FileNotFoundError:
            if p.is_symlink():
                broken[p.name] += 1
            else:
                warnings["vanished file"] += 1
        except OSError:
            warnings["file unreadable"] += 1
    blocks = old["blocks"]
    ordered = sorted(
        blocks,
        key=lambda k: (
            "01459" not in blocks[k]["missing"],
            blocks[k]["band"],
            -blocks[k]["drop"],
            k,
        ),
    )
    order = list(
        dict.fromkeys(
            [i for k in ordered for i in blocks[k]["missing"]]
            + ["01393", "01392", "01402", "01224", "01231"]
        )
    )
    assert set(order) == set(targets)
    result = {}
    for code in order:
        t = targets[code]
        names = sorted(
            set(t["files"]) | {n for n in copies if n.startswith(code + "-")}
        )
        archives = {}
        for n in names:
            pins = old["inventory"].get(n, {}).get("pins", [])
            for x in copies[n]:
                x["verified"] = any(
                    all(v[i] == x[i] for i in ("size", "sha256")) for v in pins
                )
            archives[n] = dict(pins=pins, copies=copies[n], brokenLinkEntries=broken[n])
        status = (
            "not found"
            if not any(copies[n] for n in names)
            else (
                "recovered"
                if any(x["verified"] for n in names for x in copies[n])
                else "mismatch"
            )
        )
        result[code] = dict(
            town=t["town"], archives=archives, status=status, blocks=len(t["blocks"])
        )
        print(code, status)
    assert not any(
        x["status"] == "recovered" for x in result.values()
    ), "publish census first"
    write(
        T / "recovery",
        dict(
            towns=result,
            warnings=warnings,
            denied=sum(
                b"Permission denied" in v or b"Operation not permitted" in v
                for v in errors
            ),
            scope=[
                "home and caches",
                "project and worktrees",
                "temporary storage",
                "other mounted local directories",
            ],
            order=ordered,
            blocks={
                k: dict(
                    missing=x["missing"],
                    band=x["band"],
                    relief=x["drop"],
                    reason="archive not pinned locally (G空間)",
                )
                for k, x in blocks.items()
            },
        ),
    )


def parent(k):
    _, i, j = map(int, k.split("/"))
    return f"15/{i//4}/{j//4}"


def fetch():
    CACHE.mkdir(exist_ok=True)
    tiles = sorted(
        {
            parent(k)
            for k in set(read(DETAIL)["keys"]) | set(read(LEDGER)["holds"]["pins"])
        }
    )
    assert len(tiles) <= 400

    def one(k):
        p = CACHE / k.replace("/", "-")
        if not p.exists():
            url = GSI.format(
                layer="dem5a_png", **dict(zip(["z", "x", "y"], k.split("/")))
            )
            try:
                with urlopen(url, timeout=20) as r:
                    b = r.read()
                assert b.startswith(b"\x89PNG")
            except HTTPError as e:
                if e.code != 404:
                    raise
                b = b""
            p.write_bytes(b)
        return classify(p)

    inv = {}
    with ThreadPoolExecutor(2) as pool:
        for i in range(0, len(tiles), 20):
            disk()
            batch = tiles[i : i + 20]
            inv.update(zip(batch, pool.map(one, batch)))
    print(Counter(x["status"] for x in inv.values()))
    write(T / "pins", inv)


def evidence_arrays():
    result = {}
    for k, x in read(T / "pins").items():
        b = (CACHE / k.replace("/", "-")).read_bytes()
        assert sha(b) == x["digest"]
        result[tuple(map(int, k.split("/")[1:]))] = (
            decode_gsi(np.array(Image.open(io.BytesIO(b)).convert("RGB")))
            if b
            else np.full((256, 256), np.nan)
        )
    return result


def envelope(z, tiles):
    g = geo(z)
    raw, tf, _, _, _, inside, void = m.lidar.surface(g, masks=True)
    halo = geometry_mask(
        [m.core.to_metres(geo(z.buffer(18)), 3857)],
        raw.shape,
        tf,
        invert=True,
        all_touched=True,
    )
    left, top, *_ = m.lidar.tile_bounds(g, 17)
    # Aggregate extrema in separate streams. No elevation is written into raw.
    finite = raw[halo & np.isfinite(raw)]
    y, x = np.nonzero(halo & ~np.isfinite(raw))
    refs = []
    parts = []
    for i, j in sorted(set(zip((x // 256 + left) // 4, (y // 256 + top) // 4))):
        i, j = int(i), int(j)
        mask = ((x // 256 + left) // 4 == i) & ((y // 256 + top) // 4 == j)
        cells = tiles[i, j][
            (y[mask] // 4 + 64 * top) % 256, (x[mask] // 4 + 64 * left) % 256
        ]
        refs.append(f"15/{i}/{j}")
        parts.append(cells)
    alt = np.concatenate(parts) if parts else np.array([])
    vals = np.concatenate([finite, alt[np.isfinite(alt)]])
    return dict(
        lo=float(vals.min()) if len(vals) else None,
        hi=float(vals.max()) if len(vals) else None,
        unobserved=int(np.isnan(alt).sum()),
        void=int(void.sum()),
        haloMissing=len(y),
        parents=refs,
    )


def limits(parts):
    valid = [p for p in parts if p["lo"] is not None]
    if not valid:
        return dict(bound=None, unobserved=sum(x["unobserved"] for x in parts))
    lo = min(p["lo"] for p in valid)
    hi = max(p["hi"] for p in valid)
    return dict(
        bound=hi - lo, unobserved=sum(x["unobserved"] for x in parts), lo=lo, hi=hi
    )


def measure():
    a = restore_files()
    c = read(DETAIL)
    tiles = evidence_arrays()
    for k, x in c["keys"].items():
        assert sha(files[k].read_bytes()) == x["digest"]
    gs = geometry(a)
    save("gs", gs)
    lots = {}
    for i, (k, x) in enumerate(c["lots"].items()):
        lots[k] = envelope(gs[k], tiles)
        assert lots[k]["void"] == sum(x["void"].values())
        if i % 20 == 0:
            print("lots", i, flush=True)
    write(T / "lots", lots)
    rows = {}
    for k in c["subsets"]:
        b, *indices = (
            k.split("-") if not k.startswith("block-") else [k[:70], *k[71:].split("-")]
        )
        members = [c["members"][b][int(j)] for j in indices]
        rows[k] = limits([lots[t] for t in members])
    print(
        Counter(
            ("unknown" if v["unobserved"] else "low" if v["bound"] < 145 else "high")
            for v in rows.values()
        ),
        flush=True,
    )
    write(T / "rows", rows)
    for tag in ("gaps", "groups"):
        older = {}
        for k, x in c[tag].items():
            v = envelope(sh.union_all([gs[t] for t in x["members"]]), tiles)
            assert v["void"] == sum(x["void"].values())
            older[k] = dict(v, **{i: j for i, j in limits([v]).items() if i == "bound"})
        write(T / tag, older)


CLOSED = "final: cannot pass even on DEM5A evidence"
OPEN = "unresolved: DEM1A void on route, DEM5A evidence within reach"
UNKNOWN = "unresolved: DEM1A void and incomplete DEM5A evidence"


def diagnose(z, endpoint=None, zoom=15):
    # Independent diagnostic profiles. Never combine sources.
    inner = z.buffer(-10)
    if inner.is_empty:
        return dict(span=0, reason="empty inset")
    from scipy.spatial.distance import pdist

    span = float(max(pdist(sh.get_coordinates(inner.convex_hull)), default=0))
    if span < 300:
        return dict(span=span, reason="span")
    pts = lift.lattice(inner)
    if not len(pts):
        return dict(span=span, reason="empty lattice")
    if endpoint is not None:
        assert (
            sh.distance(
                sh.Point(pts[endpoint]), local(sh.Point(legacy[str(endpoint)]["point"]))
            )
            < 1e-5
        )
    left, top, right, bottom = m.lidar.tile_bounds(geo(z), zoom)
    arr = np.block(
        [
            [source.get((i, j), blank) for i in range(left, right + 1)]
            for j in range(top, bottom + 1)
        ]
    )
    half = 2 ** (zoom + 7)
    scale = math.pi * 6378137 / half

    def sample(xy):
        x, y = m.core.transformer(32654, 3857)(xy[..., 0], xy[..., 1])
        return map_coordinates(
            arr,
            [half - y / scale - top * 256 - 0.5, half + x / scale - left * 256 - 0.5],
            order=1,
            cval=np.nan,
        )

    h = sample(pts)
    result = dict(span=span, points=len(pts), missing=int(np.isnan(h).sum()))
    if endpoint is not None:
        result["endpointZ"] = float(h[endpoint]) if np.isfinite(h[endpoint]) else None
    pp = sh.points(pts)
    ds = sh.distance(pp, tree.geometries[tree.nearest(pp)])
    i, j = np.where((ds[:, None] <= 1000) & (h[None, :] - h[:, None] >= 75))
    if endpoint is not None:
        use = (i == endpoint) | (j == endpoint)
        i, j = i[use], j[use]
    length = np.linalg.norm(pts[j] - pts[i], axis=1)
    gain = h[j] - h[i]
    avg = np.degrees(np.arctan2(gain, length))
    use = np.flatnonzero((length >= 300) & (length <= 1200) & (avg >= 8) & (avg <= 27))
    order = use[np.lexsort((ds[i[use]], -gain[use]))]
    result.update(pairs=len(order), nearestRoad=float(ds.min()))
    sh.prepare(inner)
    best = None
    for start in range(0, len(order), 256):
        ix = order[start : start + 256]
        a, b = pts[i[ix]], pts[j[ix]]
        clear = sh.covers(inner, sh.linestrings(np.stack([a, b], axis=1)))
        ix = ix[clear]
        if not len(ix):
            continue
        a, b = pts[i[ix]], pts[j[ix]]
        n = np.ceil(length[ix] / 30).astype(int)
        steps = np.arange(n.max() + 1)
        xy = (
            a[:, None] + (b - a)[:, None] * np.minimum(1, steps / n[:, None])[..., None]
        )
        side = (b - a)[:, ::-1] * [-1, 1] * (10 / length[ix, None])
        pitch = np.degrees(
            np.arctan(np.diff(sample(xy), axis=1) * n[:, None] / length[ix, None])
        )
        cross = np.degrees(
            np.arctan(abs(sample(xy + side[:, None]) - sample(xy - side[:, None])) / 20)
        )
        for r, u in enumerate(ix):
            if not np.isfinite(pitch[r]).all() or not np.isfinite(cross[r]).all():
                continue
            low, high, across = (
                float(pitch[r, : n[r]].min()),
                float(pitch[r].max()),
                float(cross[r].max()),
            )
            margin = max(-low, high - 30, across - 8, 0)
            if best and margin >= best["excessDegrees"]:
                continue
            line = sh.LineString([a[r], b[r]])
            clearance = float(z.boundary.distance(line))
            if clearance < 10 - 1e-7:
                continue
            best = dict(
                line=sh.geometry.mapping(geo(line)),
                length=float(length[u]),
                gain=float(gain[u]),
                average=float(avg[u]),
                pitch=[low, high],
                cross=across,
                clearance=clearance,
                road=float(ds[i[u]]),
                excessDegrees=margin,
            )
            if not margin:
                return dict(result, best=best)
    return dict(result, best=best, reason="no qualifying diagnostic line")


def assess(x, z, endpoint=None):
    h = x["bound"]
    x["native"] = "unresolved (no DEM1A)"
    if h is not None:
        x.update(reliefGap=145 - h, returnGap=150 - h, p25Gap=135 - h, gainGap=80 - h)
    if not x["unobserved"] and h is not None and h < 145:
        x.update(label=CLOSED, reason="relief" if h < 140 else "return median")
        return
    x["lift"] = diagnose(z, endpoint)
    if x["lift"]["span"] < 300:
        x.update(label=CLOSED, reason="inset span", spanGap=300 - x["lift"]["span"])
    else:
        x.update(label=UNKNOWN if x["unobserved"] else OPEN, reason="native void")


def diagnostics():
    global source, blank, tree, legacy
    a = restore_files()
    gs = load("gs")
    source = evidence_arrays()
    blank = np.full((256, 256), np.nan)
    tree, _ = network(a["pins"], files)
    c = read(DETAIL)
    legacy = c["endpoints"]
    rows = read(T / "rows")
    for idx, (k, x) in enumerate(rows.items()):
        b, *indices = (
            k.split("-") if not k.startswith("block-") else [k[:70], *k[71:].split("-")]
        )
        ids = [c["members"][b][int(i)] for i in indices]
        z = (
            sh.union_all([gs[t] for t in ids])
            if x["unobserved"] or x["bound"] is None or x["bound"] >= 145
            else None
        )
        assess(x, z)
        if idx % 2000 == 0:
            print(idx, flush=True)
    write(T / "results", rows)
    for tag in ("groups", "gaps"):
        rows = read(T / tag)
        for k, x in rows.items():
            assess(x, sh.union_all([gs[i] for i in c[tag][k]["members"]]))
        write(T / (tag + "Done"), rows)
    z = sh.union_all([gs[t] for t in a["continued"]["1"]["members"]])
    v = envelope(z, source)
    ends = {}
    for k, t in legacy.items():
        x = ends[k] = dict(v, point=t["point"], bound=limits([v])["bound"])
        assess(x, z, int(k))
    write(T / "endpointsDone", ends)


def observed_lines():
    # Additional diagnostics using only observed, unfilled DEM1A where the
    # known range could already support a lift. No native gate replay here.
    global source, blank, tree
    a = restore_files()
    gs = load("gs")
    blank = np.full((256, 256), np.nan)
    tree, _ = network(a["pins"], files)
    c = read(DETAIL)
    source = {}
    for k, x in c["keys"].items():
        assert sha(files[k].read_bytes()) == x["digest"]
        _, i, j = map(int, k.split("/"))
        if x["pixels"]:
            source[i, j] = m.load(i, j, 17)
    out = {}
    for k, x in read(T / "rows").items():
        if (x["bound"] or 0) < 75:
            continue
        b, *indices = (
            k.split("-") if not k.startswith("block-") else [k[:70], *k[71:].split("-")]
        )
        z = sh.union_all([gs[c["members"][b][int(j)]] for j in indices])
        out[k] = diagnose(z, zoom=17)
        if len(out) % 100 == 0:
            print(len(out), flush=True)
    write(T / "observed", out)


def disclose(x):
    # A range across only observed cells is a lower bound on total relief.
    # Never display it as a ceiling or as a shortfall when coverage is incomplete.
    x["observedRange"] = x.pop("bound")
    x["bound"] = None if x["unobserved"] else x["observedRange"]
    if x["bound"] is None:
        for k in ("reliefGap", "returnGap", "p25Gap", "gainGap"):
            x.pop(k, None)
    x["returnCeiling"] = x["bound"]
    if "lift" in x:
        x["lift"]["gainCeiling"] = math.tan(math.radians(27)) * min(
            1200, x["lift"]["span"]
        )
    return x


def line_context():
    from snowrecon_r162 import finish
    from snowrecon_r151_report import travel

    gs = load("gs")
    c = read(DETAIL)
    rows = [
        dict(id=k, point=x["best"]["line"]["coordinates"][0])
        for k, x in read(T / "observed").items()
        if x.get("best")
    ]
    travel(rows, [])
    write(T / "distances", {x["id"]: x["travel"] for x in rows})
    cases = {}
    for k, x in read(T / "observed").items():
        if not x.get("best") or x["best"]["excessDegrees"]:
            continue
        b, *indices = k.split("-")
        members = [c["members"][b][int(i)] for i in indices]
        cases[k] = (members, sh.union_all([gs[t] for t in members]))
    bounds = sh.box(*sh.total_bounds([z for _, z in cases.values()]))
    ctx = (
        None,
        None,
        None,
        {},
        None,
        {"growth": {"rows": []}},
        {"newRoad": ["extent"]},
    )
    if not (T / "mapdata").exists():
        with patch.object(finish, "context", lambda: ctx), patch.object(
            finish, "box", lambda k: bounds
        ):
            finish.maps()
    layers = load("mapdata")
    parcels = {}
    for f in T.glob("01???"):
        parcels.update(load(f.name))
    ids = sorted(parcels)
    index = sh.STRtree([parcels[i] for i in ids])
    out = {}
    restore_files()
    for k, (members, z) in cases.items():
        near = {}
        for i in index.query(geo(z.buffer(6)), predicate="intersects"):
            j = ids[i]
            p = local(parcels[j])
            if j not in members and p.distance(z) <= 5:
                near[j] = dict(
                    gap=p.distance(z),
                    overlap=p.intersection(z).area,
                    edge=p.boundary.intersection(z.boundary).length,
                )
        mapped = {}
        for tag in ("building", "winter", "piste", "lift", "development"):
            dist = [local(g).distance(z) for g in layers.get(tag, [])]
            mapped[tag] = dict(on=dist.count(0), ring=sum(0 < v <= 500 for v in dist))
        ski = [
            [n, local(g).distance(z)]
            for n, g in layers["ski"]
            if local(g).distance(z) <= 15000
        ]
        grid, tf, _, _ = raster(z)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, 3))))
        inside = geometry_mask([z], grid.shape, tf, invert=True)
        steep = inside & (slope > 35)
        out[k] = dict(
            neighbours=near,
            mapped=mapped,
            ski=ski,
            area=z.area,
            steepShare=float(steep.sum() / (inside & np.isfinite(slope)).sum()),
            longestM=float(m.lidar.terrain.steep_runs(grid, steep, 3)[0]),
        )
    write(T / "lineContext", out)


def release():
    previous = read(inp.R163)
    c = read(DETAIL)
    assert (
        read(T / "replay") == c["replay"]
        and read(T / "controls") == previous["controls"]
    )
    assert (
        max(v["relief"] for v in previous["screen"].values() if v["ha"])
        == 124.4853515625
    )
    pins = read(T / "pins")
    assert len(pins) <= 400
    void = {k: parent(k) for k in c["sourceVoidKeys"]}
    assert len(void) == 22 and all(pins[v]["status"] == "empty" for v in void.values())
    with patch.dict(LANES, {15: c["lanes"]["15"]["head"]}):
        pool, checks = lanes()
    evidence = read(LEDGER)["evidence"]
    assert all(x["town"].startswith("01") for x in evidence.values())
    assert not pool.intersection(evidence)
    for n, v in checks.items():
        assert v["pins"] == c["lanes"][str(n)]["pins"]
    recovery = read(T / "recovery")
    assert len(recovery["blocks"]) == 1638
    rows = read(T / "results")
    assert rows.keys() == c["subsets"].keys()
    observed = read(T / "observed")
    for k, travel in read(T / "distances").items():
        observed[k]["travel"] = travel
    for k, context in read(T / "lineContext").items():
        observed[k]["context"] = context
    examples = {}
    for k, x in rows.items():
        disclose(x)
        assert x["bound"] is None
        if k in observed:
            x["nativeDiagnostic"] = observed[k]
        label = x["reason"]
        e = examples.setdefault(label, dict(count=0, rows={}))
        e["count"] += 1
        if len(e["rows"]) < 5 or "context" in observed.get(k, {}):
            e["rows"][k] = x
    closest = min(
        (k for k, v in rows.items() if "spanGap" in v), key=lambda k: rows[k]["spanGap"]
    )
    examples["inset span"]["rows"][closest] = rows[closest]
    legacy = {
        t: {k: disclose(v) for k, v in read(T / (t + "Done")).items()}
        for t in ("gaps", "groups", "endpoints")
    }
    summary = {
        tag: Counter(v["label"] for v in g.values())
        for tag, g in dict(legacy, subsets=rows).items()
    }
    audit = dict(
        pins=pins,
        voidParents=void,
        legacy=legacy,
        subsets=rows,
        lots=read(T / "lots"),
        recovery=recovery,
        counts=summary,
        method="Subset keys use Run 163 member indices on permitted remainders. lo and hi are extrema over the 18 m halo. Missing counts include overlapping lot halos. A null bound means incomplete coverage. Span is the diameter of the convex hull of the 10 m inset. A lift gain ceiling assumes 27 degrees over at most 1200 m. Diagnostic profiles use one source at a time, in EPSG 32654, every 30 m or closer. Best ranks the least pitch or cross excess then greatest gain from corridor bases. No profile changes a gate.",
        lanes=c["lanes"],
        intersection=c["intersection"],
        replay=c["replay"],
        nativeRequests=[],
        roadRequests=[],
        passes=[],
    )
    write(AUDIT, audit)
    data = {
        k: previous[k]
        for k in (
            "atlas",
            "log",
            "blocks",
            "cards",
            "vertical",
            "trialCounts",
            "controls",
            "roadReviews",
            "screen",
        )
    }
    data.update(
        pins=pins,
        legacy=legacy,
        counts=summary,
        closed=summary["subsets"][CLOSED],
        examples=examples,
        recovery={k: recovery[k] for k in ("towns", "warnings", "scope", "denied")},
        summary=f"{len(observed):,} sets with at least 75 m of observed range also received a separate diagnostic using only native measurements. No source supplied the missing terrain for these sets.",
    )
    write(OUT, inp.stamped(OUT, data))
    print(summary)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step",
        choices=[
            "scan",
            "recovery",
            "fetch",
            "measure",
            "diagnostics",
            "observed_lines",
            "line_context",
            "release",
        ],
    )
    globals()[parser.parse_args().step]()
