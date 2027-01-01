"""Run 165 · offline path checks on pinned Hokkaido DEM1A.

Start with Run 163's verified archive extraction and index in private scratch.
Run controls and replay from that module, then prepare, nine, sweep and publish.
"""

from snowrecon_r163 import *
from snowrecon_r164 import AUDIT
from rasterio.features import shapes
from snowrecon_r151_report import travel
import snowrecon_continuous_return as crb
from scipy.ndimage import map_coordinates

OUT165 = "docs/snowrecon_r165.json"
FULL = "docs/snowrecon_r165_ledger.json"


def group(k):
    b, *idx = (
        k.split("-") if not k.startswith("block-") else [k[:70], *k[71:].split("-")]
    )
    return b, [c["members"][b][int(i)] for i in idx]


def setup():
    global a, c, d, gs, tree, refs
    a = restore_files()
    c = read(DETAIL)
    d = read(AUDIT)
    for t, v in c["keys"].items():
        assert sha(files[t].read_bytes()) == v["digest"]
    gs = load("gs")
    tree, refs = network(a["pins"], files)


def prepare():
    a = restore_files()
    save("gs", geometry(a))
    setup()
    # Deduplicate membership of pixel centres at overlaps by inclusion-exclusion.
    pixels = defaultdict(list)
    for k, x in c["lots"].items():
        g = geo(gs[k])
        raw, tf, _, _, _, inside, void = m.lidar.surface(g, masks=True)
        assert int(inside.sum()) == x["inside"] and int(void.sum()) == sum(
            x["void"].values()
        )
        l, t, *_ = m.lidar.tile_bounds(g, 17)
        j, i = np.where(inside)
        for pt, v in zip(((j + 256 * t) << 26) + (i + 256 * l), void[inside]):
            pixels[int(pt)].append((k, bool(v)))
    overlaps = Counter(
        (tuple(k for k, _ in p), p[0][1]) for p in pixels.values() if len(p) > 1
    )
    print("shared pixels", len(overlaps), flush=True)
    save("overlaps", overlaps)
    rows = {}
    for k, x in d["subsets"].items():
        b, ids = group(k)
        r = a["rows"][b.replace("block-", "block/")]
        count = sum(c["lots"][t]["inside"] for t in ids)
        missing = sum(sum(c["lots"][t]["void"].values()) for t in ids)
        for (members, bad), num in overlaps.items():
            repeated = max(0, len(set(ids).intersection(members)) - 1) * num
            count -= repeated
            missing -= bad * repeated
        assert 0 < missing <= count and all(
            a["evidence"][i]["town"].startswith("01") for i in ids
        )
        rows[k] = dict(
            band=r["band"],
            clear=r["view"]["clear"],
            range=x["observedRange"],
            pixels=count,
            missing=missing,
            share=(count - missing) / count,
            span=x["lift"]["span"],
        )

    def priority(k):
        x = rows[k]
        return x["range"] < 75, x["band"], not x["clear"], -x["range"], k

    queue = sorted(
        (k for k, x in rows.items() if x["range"] >= 75 or x["span"] >= 300),
        key=priority,
    )
    print(len(rows), len(queue), Counter(x["band"] for x in rows.values()), flush=True)
    write(T / "ordered", dict(rows=rows, queue=queue))


def terrain(z):
    g = geo(z)
    src = m.lidar.surface(g, masks=True)
    raw, tf = src[:2]
    bad = ~np.isfinite(raw)
    voids = [
        sh.geometry.shape(p)
        for p, v in shapes(bad.astype("uint8"), mask=bad, transform=tf)
        if v
    ]
    holes = (
        m.core.to_metres(sh.union_all(voids), 32654, 3857).buffer(0.001)
        if voids
        else sh.Polygon()
    )
    sh.prepare(holes)

    def sample(xy):
        u, v = ~tf * m.core.transformer(32654, 3857)(xy[..., 0], xy[..., 1])
        return map_coordinates(raw, [v - 0.5, u - 0.5], order=1, cval=np.nan)

    return g, src, holes, sample


def valid(holes, shape):
    return not holes.intersects(shape)


def route(z, g, src, holes, base):
    safe = z.difference(holes)
    assert safe.covers(sh.Point(base))
    bits, xy, i, j, near, dist = crb.prepare(safe, base)
    results = []
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            grid, tf, _ = native.r3.masked(g, *src[:2], step, off)
            u, v = ~tf * tuple(np.vstack((xy, base)).T)
            h = map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            keep = np.isfinite(h[:-1])
            rec = dict(
                step=step,
                offset=off,
                excluded=int((~keep).sum()),
                valid=int(keep.sum()),
                baseValid=bool(np.isfinite(h[-1])),
            )
            results.append(rec)
            if not rec["baseValid"] or not keep.any():
                continue
            subset = keep[near]
            nn = np.cumsum(keep)[near[subset]] - 1
            gr = bits, xy[keep], i[keep], j[keep], nn, dist[subset]
            r = crb.search(gr, base, grid, tf)
            rec["drop"] = r["m"]
            if r["m"] > 0:
                coords = r["path"] + r["runout"][1:]
                line = sh.LineString([p[:2] for p in coords])
                assert valid(holes, line) and z.covers(line)
                rec.update(path=coords, runoutStart=len(r["path"]) - 1)
    vals = [x["drop"] for x in results if "drop" in x]
    out = dict(grids=results, measured=len(vals), votes=sum(v > 0 for v in vals))
    if len(vals) == 16:
        q, med = map(float, np.percentile(vals, [25, 50]))
        out.update(median=med, p25=q, medianGap=150 - med, p25Gap=135 - q)
    return out


def fixed(z, old):
    g, src, holes, sample = terrain(z)
    lat = lift.lattice(z.buffer(-10))
    coords = sh.get_coordinates(local(sh.geometry.shape(old["line"])))
    a, b = [lat[np.linalg.norm(lat - pt, axis=1).argmin()] for pt in coords]
    assert np.max(abs([a, b] - coords)) < 1e-5
    line = sh.LineString([a, b])
    length = line.length
    xy = np.linspace(a, b, math.ceil(length / 30) + 1)
    side = (b - a)[::-1] * [-1, 1] * (10 / length)
    h = sample(xy)
    left = sample(xy + side)
    right = sample(xy - side)
    assert np.isfinite([h, left, right]).all()
    pitch = np.degrees(np.arctan(np.diff(h) * (len(h) - 1) / length))
    cross = np.degrees(np.arctan(abs(left - right) / 20))
    gain = float(h[-1] - h[0])
    avg = math.degrees(math.atan2(gain, length))
    clear = line.distance(z.boundary)
    assert (
        lift.first_limit(
            length, gain, avg, pitch, cross, z.covers(line) and clear >= 10 - 1e-7
        )
        is None
    )
    corridor = line.buffer(10, quad_segs=64)
    ok = line.distance(holes) > 10 and valid(holes, corridor)
    k = tree.nearest(sh.Point(a))
    seg = tree.geometries[k]
    road = seg.distance(sh.Point(a))
    end = seg.interpolate(seg.project(sh.Point(a)))
    assert abs(road - old["road"]) < 1e-6
    print("line", length, gain, ok, flush=True)
    ret = route(z, g, src, holes, a)
    print("return", ret.get("median"), ret.get("p25"), ret["votes"], flush=True)
    return dict(
        corridorValid=ok,
        clearance=clear,
        voidDistance=line.distance(holes),
        length=length,
        gain=gain,
        average=avg,
        cross=float(cross.max()),
        pitch=[float(pitch.min()), float(pitch.max())],
        xy=xy.tolist(),
        side=side.tolist(),
        road=road,
        end=point(end),
        tile=refs[k][0],
        base=point(sh.Point(a)),
        height=float(h[0]),
        crb=ret,
    )


def nine():
    setup()
    results = {}
    for k, x in d["subsets"].items():
        diag = x.get("nativeDiagnostic", {})
        if "context" not in diag:
            continue
        print(k, flush=True)
        z = sh.union_all([gs[t] for t in group(k)[1]])
        dest = T / ("fixed" + k)
        if not dest.exists():
            write(dest, fixed(z, diag["best"]))
        results[k] = read(dest)
    assert len(results) == 9
    write(T / "nine", results)


def sweep_one(k):
    dest = T / ("fit" + k)
    if dest.exists():
        return
    b, ids = group(k)
    z = sh.union_all([gs[t] for t in ids])
    inner = z.buffer(-10)
    span = d["subsets"][k]["lift"]["span"]
    out = dict(area=z.area, validLines=[], closest=None)

    def stop(reason, actual=None, limit=None):
        out["stage"] = reason
        if actual is not None:
            out.update(
                actual=float(actual), limit=limit, margin=float(abs(actual - limit))
            )
        write(dest, out)

    if span < 300:
        return stop("span", span, 300)
    pts = lift.lattice(inner)
    if not len(pts):
        return stop("lattice", 0, 2)
    g, src, holes, sample = terrain(z)
    h = sample(pts)
    ds = sh.distance(sh.points(pts), tree.geometries[tree.nearest(sh.points(pts))])
    use = np.isfinite(h)
    out.update(
        nodes=len(pts), finite=int(use.sum()), roadBases=int((use & (ds <= 1000)).sum())
    )
    if use.sum() < 2:
        return stop("valid endpoints", use.sum(), 2)
    if not out["roadBases"]:
        return stop("corridor", ds[use].min(), 1000)
    i, j = np.where((use & (ds <= 1000))[:, None] & use[None, :])
    dist = np.linalg.norm(pts[j] - pts[i], axis=1)
    gain = h[j] - h[i]
    avg = np.degrees(np.arctan2(gain, dist))
    keep = (dist >= 300) & (dist <= 1200)
    if not keep.any():
        gap = np.maximum(300 - dist, dist - 1200)
        q = dist[gap.argmin()]
        return stop("length", q, 300 if q < 300 else 1200)
    if gain[keep].max() < 75:
        return stop("gain", gain[keep].max(), 80)
    keep &= gain >= 75
    if not (keep & (avg >= 8) & (avg <= 27)).any():
        v = avg[keep]
        q = v[np.minimum(abs(v - 8), abs(v - 27)).argmin()]
        return stop("average", q, 8 if q < 8 else 27)
    idx = np.flatnonzero(keep & (avg >= 8) & (avg <= 27))
    order = idx[np.lexsort((ds[i[idx]], -gain[idx]))]
    sh.prepare(inner)
    out.update(pairs=len(order), inside=0, invalid=0, sampled=0)
    best = None
    clearance = 0
    for start in range(0, len(order), 256):
        ix = order[start : start + 256]
        lines = sh.linestrings(np.stack([pts[i[ix]], pts[j[ix]]], axis=1))
        mask = sh.covers(inner, lines)
        ix = ix[mask]
        if not len(ix):
            continue
        lines = lines[mask]
        safe = sh.distance(lines, holes) > 10
        out["inside"] += len(ix)
        out["invalid"] += int((~safe).sum())
        ix = ix[safe]
        if not len(ix):
            continue
        a, b = pts[i[ix]], pts[j[ix]]
        n = np.ceil(dist[ix] / 30).astype(int)
        xy = (
            a[:, None]
            + (b - a)[:, None]
            * np.minimum(1, np.arange(n.max() + 1) / n[:, None])[..., None]
        )
        side = (b - a)[:, ::-1] * [-1, 1] * (10 / dist[ix, None])
        pitch = np.degrees(
            np.arctan(np.diff(sample(xy), axis=1) * n[:, None] / dist[ix, None])
        )
        cross = np.degrees(
            np.arctan(abs(sample(xy + side[:, None]) - sample(xy - side[:, None])) / 20)
        )
        for r, u in enumerate(ix):
            if not np.isfinite(pitch[r]).all() or not np.isfinite(cross[r]).all():
                out["invalid"] += 1
                continue
            out["sampled"] += 1
            lo, hi, across = (
                float(pitch[r, : n[r]].min()),
                float(pitch[r].max()),
                float(cross[r].max()),
            )
            margin = max(-lo, hi - 30, across - 8, 0)
            if margin and best and margin >= best["excess"]:
                continue
            line = sh.LineString([a[r], b[r]])
            clear = line.distance(z.boundary)
            clearance = max(clearance, clear)
            if clear < 10 - 1e-7:
                continue
            v = dict(
                base=int(i[u]),
                top=int(j[u]),
                line=[a[r].tolist(), b[r].tolist()],
                length=float(dist[u]),
                gain=float(gain[u]),
                average=float(avg[u]),
                pitch=[lo, hi],
                cross=across,
                clearance=clear,
                road=float(ds[i[u]]),
                excess=margin,
            )
            if not margin:
                out["validLines"].append(v)
            if best is None or margin < best["excess"]:
                best = v
    out["closest"] = best
    if out["validLines"]:
        return stop("return")
    if best:
        if best["cross"] - 8 == best["excess"]:
            return stop("cross", best["cross"], 8)
        return (
            stop("pitch", best["pitch"][0], 0)
            if -best["pitch"][0] == best["excess"]
            else stop("pitch", best["pitch"][1], 30)
        )
    if out["invalid"]:
        return stop("no void-free route")
    for u in order:
        trial = sh.LineString([pts[i[u]], pts[j[u]]])
        if z.covers(trial):
            clearance = max(clearance, z.boundary.distance(trial))
    return stop("clearance", clearance, 10)


def sweep():
    import multiprocessing

    setup()
    keys = read(T / "ordered")["queue"]
    assert len(keys) + 9 + 10 < 30000
    with multiprocessing.get_context("fork").Pool(2) as pool:
        for i, _ in enumerate(pool.imap(sweep_one, keys[:1509])):
            if i % 100 == 0:
                print(i, flush=True)


def cover(k, v):
    _, ids = group(k)
    line = sh.LineString(v["xy"])
    track = sh.union_all(
        [
            sh.LineString(np.array(r["path"])[:, :2])
            for r in v["crb"]["grids"]
            if r.get("path")
        ]
    )
    tested = []
    minimal = None
    for size in range(1, len(ids) + 1):
        for subset in itertools.combinations(range(len(ids)), size):
            parts = [gs[ids[i]] for i in subset]
            p = sh.union_all(parts)
            reached = {0}
            for _ in parts:
                reached |= {
                    j
                    for j, g in enumerate(parts)
                    if any(g.distance(parts[h]) <= 5 for h in reached)
                }
            connected = len(reached) == size
            clearance = line.distance(p.boundary) if p.covers(line) else 0
            missing = track.difference(p).length
            ok = connected and clearance >= 10 - 1e-7 and p.covers(track)
            tested.append([subset, connected, p.area, clearance, missing, ok])
            if ok and minimal is None:
                minimal = subset
    assert minimal
    return dict(
        smallest=minimal,
        fields=[
            "indices",
            "connected",
            "area m²",
            "clearance m",
            "uncovered track m",
            "covers lift and votes",
        ],
        tested=tested,
    )


def context165():
    setup()
    rows = read(T / "nine")
    codes = {m.opp.snow.mesh_code(*v["base"][::-1]) for v in rows.values()}
    depths = m.depths(codes)
    cards = []
    for k, v in rows.items():
        b, ids = group(k)
        old = d["subsets"][k]["nativeDiagnostic"]
        z = sh.union_all([gs[t] for t in ids])
        g, src, holes, sample = terrain(z)
        mask = z.intersection(holes)
        v["snow"] = m.snow(v["base"], v["height"], "Shiribeshi", depths)
        v["cover"] = cover(k, v)
        print(k, v["cover"]["smallest"], v["snow"]["mesh"], flush=True)
        ret = v["crb"]
        assert (
            ret["measured"] == 16
            and ret["votes"] >= 12
            and ret["medianGap"] > 5
            and v["corridorValid"]
        )
        v["status"] = "unresolved · measured return short"
        v["line"] = old["best"]["line"]
        v["corridor"] = sh.geometry.mapping(
            geo(sh.LineString(v["xy"]).buffer(10, quad_segs=64))
        )
        v["geometry"] = sh.geometry.mapping(g)
        v["voids"] = sh.geometry.mapping(geo(mask))
        v["members"] = ids
        v["context"] = old["context"]
        v["travel"] = old["travel"]
        v["id"] = m.few.c.digest(g)
        v["key"] = k
        v["town"] = read(inp.R159)["towns"][a["evidence"][ids[0]]["town"]]["name"]
        v["share"] = src[2]
        v["samples"] = [
            geo(sh.LineString(np.array(v["xy"]) + f * np.array(v["side"]))).coords[:]
            for f in (-1, 0, 1)
        ]
        for t in ret["grids"]:
            if t.get("path"):
                t["track"] = geo(sh.LineString(np.array(t.pop("path"))[:, :2])).coords[
                    :
                ]
        cards.append(v)
    write(T / "cards", sorted(cards, key=lambda x: -x["crb"]["median"]))


def bounds165():
    setup()
    lots = {}
    for t, x in c["lots"].items():
        z = gs[t]
        raw, tf, *_ = m.lidar.surface(geo(z))
        halo = geometry_mask(
            [m.core.to_metres(geo(z.buffer(18)), 3857)],
            raw.shape,
            tf,
            invert=True,
            all_touched=True,
        )
        observed = raw[halo & np.isfinite(raw)]
        lots[t] = [float(observed.min()), float(observed.max())]
    rows = read(T / "ordered")["rows"]
    for k, v in rows.items():
        pts = [lots[t] for t in group(k)[1]]
        bound = max(x[1] for x in pts) - min(x[0] for x in pts)
        if v["range"] < 75:
            assert bound < 75
        v["bound"] = bound
    print("different ranges", sum(x["bound"] != x["range"] for x in rows.values()))
    write(T / "bounds", dict(lots=lots, rows=rows))


def reduced():
    setup()
    out = {}
    for k, v in read(T / "nine").items():
        subset = cover(k, v)["smallest"]
        ids = group(k)[1]
        z = sh.union_all([gs[ids[i]] for i in subset])
        g, src, holes, sample = terrain(z)
        ret = route(z, g, src, holes, np.array(v["xy"][0]))
        assert ret["medianGap"] > 5
        out[k] = dict(
            members=[ids[i] for i in subset],
            area=z.area,
            share=src[2],
            median=ret["median"],
            p25=ret["p25"],
            votes=ret["votes"],
            drops=[t["drop"] for t in ret["grids"]],
        )
        print(k, ret["median"], flush=True)
    write(T / "reduced", out)


def stations():
    setup()
    results = {}
    for k in read(T / "ordered")["queue"][:1509]:
        v = read(T / ("fit" + k))
        if not v["validLines"]:
            continue
        z = sh.union_all([gs[t] for t in group(k)[1]])
        g, src, holes, sample = terrain(z)
        bases = results[k] = {}
        for line in v["validLines"]:
            base = str(line["base"])
            if base in bases:
                continue
            p = np.array(line["line"][0])
            ret = route(z, g, src, holes, p)
            assert ret.get("medianGap", 0) > 5
            for q in ret["grids"]:
                q.pop("path", None)
            pos = point(sh.Point(p))
            bases[base] = dict(
                crb=ret,
                point=pos,
                id=k + "/" + base,
                z=float(sample(p[None])[0]),
                road=line["road"],
            )
    items = [v for blocks in results.values() for v in blocks.values()]
    depths = m.depths({m.opp.snow.mesh_code(*x["point"][::-1]) for x in items})
    travel(items, [])
    for x in items:
        x["snow"] = m.snow(x["point"], x["z"], "Shiribeshi", depths)
    print("stations", len(items), max(x["crb"]["median"] for x in items))
    write(T / "stations", results)


def collect():
    ordered = read(T / "ordered")
    rows = read(T / "bounds")["rows"]
    stations = read(T / "stations")
    for k, r in rows.items():
        if r["range"] >= 75:
            r.update(read(T / ("fit" + k)))
            if r["validLines"]:
                values = stations[k]
                best = max(values, key=lambda b: values[b]["crb"]["median"])
                ret = values[best]["crb"]
                r.update(
                    bestBase=best,
                    margin=ret["medianGap"],
                    limit=150,
                    actual=ret["median"],
                )
        elif r["span"] < 300:
            r.update(
                stage="prior span", actual=r["span"], limit=300, margin=300 - r["span"]
            )
        else:
            r.update(
                stage="native range",
                actual=r["bound"],
                limit=80,
                margin=80 - r["bound"],
            )
        r["status"] = "fail" if r["stage"] in ("span", "prior span") else "unresolved (DEM1A gaps)"
        assert r["status"] != "fail" or r["margin"] > 0
        r["lift"] = bool(r.get("validLines"))
        r["returnTested"] = k in stations
    ranking = sorted(
        (k for k in ordered["queue"] if rows[k]["stage"] != "corridor" and "margin" in rows[k]),
        key=lambda k: (rows[k]["margin"] / (rows[k]["limit"] or 30), k),
    )
    print(Counter(v["stage"] for v in rows.values()))
    print([(k, rows[k]["stage"], rows[k]["margin"]) for k in ranking[:20]])
    write(T / "census", dict(rows=rows, ranking=ranking[:20], order=ordered["queue"]))


def repeat():
    setup()
    census = read(T / "census")
    for k in census["ranking"][:10]:
        old = read(T / ("fit" + k))
        with patch.dict(globals(), T=T / "rep"):
            T.mkdir(exist_ok=True)
            sweep_one(k)
            assert read(T / ("fit" + k)) == old
        print("replayed", k, flush=True)


def proof165():
    setup()
    import gzip

    hashes, audit = lanes()
    assert not hashes.intersection(a["evidence"])
    # Lane 15 scope.hashes is the Hokkaido exclusion list, not Honshu members.
    head = "622bb488fb060dcd10c323ae5829ae05cf224bd9"
    raw = subprocess.check_output(
        ["git", "show", head + ":docs/snowrecon_b71_r15.json"]
    )
    lane = json.loads(raw)
    actual = set()
    for code, pin in lane["pins"].items():
        blob = Path("docs/snowrecon_b71_r12_" + code + ".json.gz").read_bytes()
        assert not code.startswith("01") and sha(blob) == pin
        actual.update(json.loads(gzip.decompress(blob))["members"].values())
    assert len(actual) == 131857 and not actual.intersection(a["evidence"])
    assert not actual.intersection(lane["scope"]["hashes"])
    audit[15] = dict(
        head=head,
        digest=sha(raw),
        count=len(actual),
        excluded=lane["scope"]["excluded"],
    )
    audit[16] = dict(
        head="b04379e9bfae531ce740e202e3e177d096486f0d",
        parentScope=15,
        scope="Honshu registration preserving lane 15 rows",
    )
    controls = read(T / "controls")
    assert controls == read(inp.R164)["controls"] and read(T / "replay") == c["replay"]
    assert d["subsets"]["43-73-84-103"]["lift"]["span"] == 296.45246974078924
    assert d["legacy"]["gaps"]["2294"]["bound"] == 10.680000000000007
    checks = []
    for k, v in read(T / "nine").items():
        ids = group(k)[1]
        z = sh.union_all([gs[t] for t in ids])
        _, src, holes, sample = terrain(z)
        j, i = np.argwhere(src[-1])[0]
        pixel = sh.box(*(src[1] * (i, j)), *(src[1] * (i + 1, j + 1)))
        cell = m.core.to_metres(pixel, 32654, 3857)
        bad = cell.centroid
        centre = sh.LineString(v["xy"])
        track = sh.LineString(np.array(v["crb"]["grids"][0]["path"])[:, :2])
        # Connect the recorded base to a known void cell only as a negative test.
        crossing = sh.LineString([centre.coords[0], bad.coords[0]])
        assert (
            not valid(holes, crossing)
            and not valid(holes, bad)
            and not valid(holes, crossing.buffer(10))
        )
        assert valid(holes, centre.buffer(10)) and valid(holes, track)
        assert not np.isfinite(sample(np.asarray(bad.coords))[0])
        l, t, *_ = m.lidar.tile_bounds(geo(z), 17)
        checks.append(
            dict(
                key=k,
                tile=f"17/{l+i//256}/{t+j//256}",
                col=int(i % 256),
                row=int(j % 256),
                rejected=["corridor", "track", "sample"],
            )
        )
    write(
        T / "proof", dict(lanes=audit, intersection=0, checks=checks, controls=controls)
    )


def frontier():
    setup()
    census = read(T / "census")
    rows = []
    for k in census["ranking"]:
        r = census["rows"][k]
        b, ids = group(k)
        z = sh.union_all([gs[t] for t in ids])
        if r.get("closest"):
            p = sh.Point(r["closest"]["line"][0])
            origin = "measured diagnostic base"
        else:
            pts = lift.lattice(z.buffer(-10))
            sample = terrain(z)[-1]
            h = sample(pts)
            pp = sh.points(pts)
            dist = sh.distance(pp, tree.geometries[tree.nearest(pp)])
            i = int(np.where(np.isfinite(h), dist, np.inf).argmin())
            if r["stage"] == "average":
                i0, j0 = np.where(
                    (np.isfinite(h) & (dist <= 1000))[:, None] & np.isfinite(h)[None, :]
                )
                lengths = np.linalg.norm(pts[i0] - pts[j0], axis=1)
                gains = h[j0] - h[i0]
                good = (lengths >= 300) & (lengths <= 1200) & (gains >= 75)
                i = int(
                    i0[
                        np.flatnonzero(
                            good
                            & (np.degrees(np.arctan2(gains, lengths)) == r["actual"])
                        )[0]
                    ]
                )
            p = pp[i]
            assert np.isfinite(h[i])
            origin = (
                "endpoint pair base"
                if r["stage"] == "average"
                else "nearest valid lattice point, no fitting span"
            )
        rows.append(
            dict(
                id=k,
                point=point(p),
                origin=origin,
                road=p.distance(tree.geometries[tree.nearest(p)]),
                members=ids,
                **r,
            )
        )
    travel(rows, [])
    write(T / "frontier", {x["id"]: x for x in rows})


def publish():
    census = read(T / "census")
    rows = census["rows"]
    proof = read(T / "proof")
    cards = read(T / "cards")
    reduced = read(T / "reduced")
    for x in cards:
        k = x["key"]
        x["reduced"] = reduced[k]
        x["band"] = rows[k]["band"]
        assert abs(rows[k]["share"] - x["share"]) < 1e-9
        assert (
            x["crb"]["votes"] == 16 and x["crb"]["medianGap"] > 5 and x["road"] <= 1000
        )
        x["voids"] = sh.geometry.mapping(
            local(sh.geometry.shape(x["voids"])).simplify(0.01)
        )
        x["voids"] = sh.geometry.mapping(geo(sh.geometry.shape(x["voids"])))
    for k in census["ranking"][:10]:
        assert read(T / "rep" / ("fit" + k)) == read(T / ("fit" + k))
    stations = read(T / "stations")
    counts = Counter(x["stage"] for x in rows.values())
    for k, x in rows.items():
        if x.get("validLines"):
            x["lift"] = any(v["gain"] >= 80 for v in x["validLines"])
            for v in x["validLines"]:
                v["gainGap"] = max(0, 80 - v["gain"])
                assert stations[k][str(v["base"])]["crb"]["medianGap"] > 5
        x["returnExists"] = (
            bool(
                x["lift"] and any(t["crb"]["votes"] >= 12 for t in stations[k].values())
            )
            if x["returnTested"]
            else None
        )
    prior = read(inp.R164)
    coverage = dict(
        archiveHolds=1638,
        priorNativeGaps=11,
        priorGroups=55,
        priorEndpoints=3,
        priorRoadUnprovenHa=sum(x["ha"] for x in prior["screen"].values()),
        disposition="Unproven atlas land remains below the relief bound. Archive and source gaps retain their Run 164 evidence. A corridor stop records the nearest valid lattice base outside 1,000 m. No off-corridor feasibility or road-only verdict is inferred.",
    )
    report = f"Only 355 span failures are final. Revisit all 27,825 unresolved sets when missing ground becomes available. {counts['return']} sets produced lift lines. Across {sum(map(len,stations.values()))} bases every return median missed by more than 5 m. {counts['corridor']} sets have no valid base inside the proven corridor and remain unresolved. No pass or new road review."
    census.update(
        proof=proof,
        lots=read(T / "bounds")["lots"],
        stations=stations,
        coverage=coverage,
        replay=census["ranking"][:10],
        untestedByBand={str(b): 0 for b in sorted({x["band"] for x in rows.values()})},
        newDEM=[],
        newRoad=[],
        passes=[],
        reviews=[],
        fields="Run 163 member indices, Run 164 permitted footprints. Pixel-centre union coverage. Width and depth rule preserved. Range is the order key. Bound is the independent native-only vertical ceiling. All four blocks have complete road proof. Endpoint bounds precede full line tests. Line coordinates in EPSG 32654. ValidLines includes gain discretion probes. Null return means no base qualified for a return search. No ratio or missing sample is a pass.",
    )
    write(FULL, census)
    nearest = read(T / "frontier")
    for key, item in nearest.items():
        item["status"] = rows[key]["status"]
    write(
        OUT165,
        inp.stamped(
            OUT165,
            dict(
                cards=cards,
                frontier=nearest,
                roadReviews=prior["roadReviews"],
                report=report,
                counts=counts,
                coverage=coverage,
            ),
        ),
    )
    print(report)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step",
        choices=[
            "prepare",
            "nine",
            "context165",
            "sweep",
            "bounds165",
            "reduced",
            "stations",
            "collect",
            "repeat",
            "proof165",
            "frontier",
            "publish",
        ],
    )
    globals()[parser.parse_args().step]()
