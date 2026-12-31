"""Ravalli exact-footprint evidence. Diagnostics cannot change R0."""

import sys, time, hashlib, requests
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import snowrecon_gate2_private as b
from snowrecon_gate2_private import read, save, edge, sh, transform, np, gate, a, n, rb

W = edge.ROOT / ".west/br75"
DOC = b.DOC.parent / "ravalli75"
OUT = b.OUT.parent / "snowrecon_us_ravalli75"


def init():
    b.W = W
    b.init()
    for d in [DOC, OUT]:
        d.mkdir(exist_ok=True)


def zero():
    old = read(b.DOC / "report.json")
    key, row = next((k, v) for k, v in old["layouts"].items() if "attempt" in v)
    i = row["objects"][0]
    wy = next(i for i, v in old["rings"]["WY"].items() if "error" in v)
    for st, j in [("MT", i), ("WY", wy)]:
        _, pid, _, _, _, geom = next(a.getlots(st, [j]))
        assert pid == old["rings"][st][j]["pid"]
        q = edge.polygon(transform(edge.xy, sh.geometry.shape(geom)))
        p, pad = a.private(st, q)
        save(W / (st + ".geo"), {j: dict(original=q.wkb_hex, private=p.wkb_hex)})
        save(W / (st + "-inventory.json"), {j: dict(pad=pad)})
    with patch.object(a, "OUT", W):
        a.layer_check(("MT", i))
        time.sleep(3)
        try:
            a.layer_check(("WY", wy))
            d = a.land("WY", wy)
            retry = dict(
                status="checked", sources=d["sources"], gap_m=d["sma_forest_m"]
            )
        except requests.HTTPError as ex:
            retry = dict(
                status="pending_retry",
                host=b.urlparse(ex.response.url).hostname,
                http=ex.response.status_code,
            )
    save(W / "retry", dict(retry=retry, wy_object=wy, attempts=1))
    print(retry, flush=True)
    p = transform(edge.ll, sh.from_wkb(a.land("MT", i)["private"]))
    job = n.row(key, p)
    save(W / "jobs", {key: job})
    save(W / (key + ".json"), [v["url"] for v in row["attempt"]["windows"]])
    rb.disk()
    a.e.acquire(key)
    meta = read(W / (key + ".info"))
    assert meta["bounds"] == row["attempt"]["bounds"]
    save(
        OUT / "followup.json",
        dict(
            read(W / "retry"),
            layout=key,
            prior_missing=row["attempt"]["missing"],
            grid=meta,
            status="pending_lidar" if meta["missing"] else "complete",
        ),
    )
    print(meta["missing"], flush=True)


D = edge.ROOT / "data"
BADGE = "R2 shadow — not adopted — not a pass"


def dossier(k):
    return read(D / "snowrecon_us_r2_dossiers" / (k + ".json"))


def scope():
    cases = {k: [p["id"] for p in dossier(k)["parcels"]] for k in ["MT-2", "MT-10"]}
    cases.update(
        {
            k: k.split("-")[1:]
            for k in read(D / "snowrecon_story_facts_us.json")["plots"]
            if k.startswith("BR-")
        }
    )
    assert len(cases) == 12
    return cases


def fit(p):
    g = transform(edge.ll, p)
    return gate.site_fit(g)


def ladder(f):
    with patch.object(
        a.us.sl, "fetch", lambda name, url: (a.us.sl.CACHE / name).read_text()
    ):
        fits = a.us.station_ladder(f["lat"], f["lon"], "MT", "bitterroot")
    assert fits["R0"]["floor_m"] == f["floor_m"]
    return {
        k: dict(
            diagnostic=True,
            n=v["n"],
            r2=v["r2"],
            floor_m=v["floor_m"],
            stations=[s["id"] for s in v["stations"]],
        )
        for k, v in fits.items()
        if k != "R0"
    }


def roots():
    from snowrecon_dd_mt import classify

    cases = scope()
    ids = sorted({i for group in cases.values() for i in group})
    features = a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        f="geojson",
        outFields="OBJECTID,PARCELID,OwnerName",
        geometryPrecision=9,
        outSR=4326,
    )["features"]
    tokens = {}
    g = {}
    idx = {}
    for v in features:
        z = v["properties"]
        i = str(z["OBJECTID"])
        idx[z["PARCELID"]] = i
        token = edge.ob.normalize(z["OwnerName"] or "")
        p = edge.polygon(transform(edge.xy, sh.geometry.shape(v["geometry"])))
        g[i] = dict(
            original=p.wkb_hex,
            pid=z["PARCELID"],
            block=tokens.setdefault(token, len(tokens) + 1) if token else None,
            recorded_class=classify(z["OwnerName"] or ""),
        )
    assert set(idx) == set(ids), set(ids) - set(idx)
    save(W / "base", g)
    rows = {}
    for k, group in cases.items():
        members = [idx[x] for x in group]
        p = sh.union_all([sh.from_wkb(g[i]["original"]) for i in members])
        f = fit(p)
        rows[k] = dict(
            objects=members,
            lots=group,
            fit=f,
            blocks=[g[i]["block"] for i in members],
            badge=BADGE if k == "MT-10" else None,
        )
        print(k, members, rows[k]["blocks"], f["n"], f["r2"], f["floor_m"], flush=True)
    save(W / "sources", rows)
    for k, v in rows.items():
        v["diagnostics"] = ladder(v["fit"])
    save(W / "sources", rows)


def focus():
    return {
        i
        for k, v in read(W / "sources").items()
        if k.startswith("MT-") or v["fit"]["status"] != "no_R0_floor"
        for i in v["objects"]
    }


def adjacency():
    save(W / "WY.geo", {})
    g = read(W / "base")
    save(W / "MT.geo", g)
    b.rings()
    active = focus()
    for step in range(2):
        additions = set()
        for i in active:
            for j, v in read(W / "MT.work" / (i + ".ring")).items():
                if v["reason"] == "same block":
                    additions.add(j)
                    g.setdefault(
                        j,
                        dict(
                            original=v["shape"],
                            pid=v["pid"],
                            block=g[i]["block"],
                            recorded_class=g[i]["recorded_class"],
                        ),
                    )
                    assert g[j]["block"] == g[i]["block"]
        active.update(additions)
        save(W / "MT.geo", g)
        print(step, len(g), len(active), flush=True)
        b.rings()
    save(W / "active", sorted(active))


def layers():
    inv = {}
    g = read(W / "MT.geo")
    for i in read(W / "active"):
        p = sh.from_wkb(g[i]["original"])
        q, pad = a.private("MT", p)
        g[i]["private"] = q.wkb_hex
        inv[i] = dict(pad=pad)
        print(i, g[i]["pid"], pad["width_m"], flush=True)
    save(W / "MT-inventory.json", inv)
    save(W / "MT.geo", g)
    with patch.object(a, "OUT", W), ThreadPoolExecutor(3) as pool:
        list(pool.map(a.layer_check, [("MT", i) for i in inv]))


def layouts():
    g = read(W / "MT.geo")
    active = read(W / "active")
    ledger = {}
    graph = {}
    private = {}
    for i, v in g.items():
        ring = read(W / "MT.work" / (i + ".ring"))
        for j, z in ring.items():
            z.pop("shape", None)
            c = z["boundary"] = z.pop("contact")
            if c:
                c["kind"] = (
                    "overlap"
                    if c["overlap_m2"]
                    else "shared boundary" if c["shared_m"] else "point"
                )
        ledger[i] = dict(
            pid=v["pid"],
            block=v["block"],
            recorded_class=v["recorded_class"],
            neighbours=ring,
        )
        if i not in active:
            continue
        d = a.land("MT", i)
        private[i] = sh.from_wkb(d["private"])
        ledger[i].update(
            sources=d["sources"],
            permitted=a.m.permitted(d["sources"]),
            sma_forest_m=d["sma_forest_m"],
        )
        graph[i] = {
            j for j, z in ring.items() if j in active and z["reason"] == "same block"
        }
    save(W / "ledger", ledger)
    jobs = {}
    plans = {}
    shapes = {}
    for label, src in read(W / "sources").items():
        if not set(src["objects"]) <= set(active):
            continue
        groups = gate.same_owner(
            graph, {i: v["block"] for i, v in g.items()}, set(src["objects"])
        )
        for group in groups:
            if len(group) > 3:
                continue
            lots = sorted(g[i]["pid"] for i in group)
            key = edge.bid("MT", lots)
            p = sh.union_all([private[i] for i in group])
            if p.is_empty:
                raise ValueError(group)
            parts = sorted(sh.get_parts(p), key=lambda q: -q.area)
            main = parts[0]
            continuous = all(main.intersection(private[i]).area > 0 for i in group)
            if continuous:
                p = main
            f = fit(p)
            v = plans[key] = dict(
                site=label,
                objects=group,
                lots=lots,
                block=g[group[0]]["block"],
                state="MT",
                badge=BADGE if label == "MT-10" else None,
                fit=f,
                diagnostics=ladder(f),
                fragments=[
                    dict(area_m2=x.area, gap_m=x.distance(main)) for x in parts[1:]
                ],
                boundary_ok=all(ledger[i]["permitted"] for i in group),
                claim=False,
                promote=False,
            )
            shapes[key] = sh.geometry.mapping(transform(edge.ll, p))
            if not continuous:
                v["reason"] = "disconnected after clipping"
            elif not v["boundary_ok"] and not set(group) <= set(src["objects"]):
                v["reason"] = "boundary review"
            else:
                v["reason"] = "queued"
        area = sh.union_all(
            [
                sh.geometry.shape(shapes[k])
                for k, v in plans.items()
                if v["site"] == label and v["reason"] == "queued"
            ]
        )
        jobs[label] = n.row(label, area)
        print(label, len(groups), area.bounds, flush=True)
    save(W / "jobs", jobs)
    save(W / "layouts", plans)
    save(W / "shapes", shapes)


def comparison():
    jobs = read(W / "jobs")
    plans = read(W / "layouts")
    shapes = read(W / "shapes")
    for label in list(jobs):
        if label.endswith("-comparison"):
            continue
        extra = []
        for k, v in plans.items():
            if v["site"] != label:
                continue
            v["grid"] = label
            if v["reason"] == "boundary review":
                v["grid"] = label + "-comparison"
                extra.append(sh.geometry.shape(shapes[k]))
        if extra:
            jobs[label + "-comparison"] = n.row(
                label + "-comparison", sh.union_all(extra)
            )
    save(W / "jobs", jobs)
    save(W / "layouts", plans)


def acquire():
    import os

    e = a.e
    e.setup()
    for k, job in read(W / "jobs").items():
        if (W / k / "block.info").exists():
            continue
        rb.disk()
        e.a.metadata(job)
        urls = read(W / (k + ".json"))
        save(
            W / (k + ".json"),
            sorted(
                urls, key=lambda u: "MT_RavalliGraniteCusterPowder_2019_B19" not in u
            ),
        )
        print(k, len(urls), flush=True)
        checks = []

        def capture(raw, dest, **kw):
            original(raw, dest, **kw)
            src = kw["src_transform"]
            dst = kw["dst_transform"]
            y, x = np.where(np.isfinite(dest))
            import pyproj

            convert = pyproj.Transformer.from_crs(
                kw["dst_crs"], kw["src_crs"], always_xy=True
            ).transform
            bad = 0
            for j in range(0, len(y), 100000):
                yy, xx = y[j : j + 100000], x[j : j + 100000]
                sx, sy = (~src) * convert(*(dst * (xx + 0.5, yy + 0.5)))
                bad += int(
                    np.count_nonzero(
                        raw[np.floor(sy).astype(int), np.floor(sx).astype(int)]
                        != dest[yy, xx]
                    )
                )
            checks.append(dict(valid=len(y), different=bad, resolution_m=src.a))

        original = e.reproject
        with patch.object(e, "reproject", capture):
            e.acquire(k)
        if checks:
            save(W / (k + ".identity"), checks)
        print(checks, flush=True)
        d = W / k
        d.mkdir(exist_ok=True)
        for ext in [".info", ".npy"]:
            if not (d / ("block" + ext)).exists():
                os.link(W / (k + ext), d / ("block" + ext))


def measure():
    shapes = read(W / "shapes")
    plans = read(W / "layouts")
    for label, job in read(W / "jobs").items():
        d = W / label
        grid = read(d / "block.info")
        z, t = a.m.raster(d)
        assert hashlib.sha256(z.tobytes()).hexdigest() == grid["sha256"]
        checks = read(W / (label + ".identity"))
        assert all(c["different"] == 0 and c["resolution_m"] == 1 for c in checks)
        area = sh.geometry.shape(job["geometry"])
        roads = n.roads(area, area.centroid.x)
        assert roads is not None
        for k, v in plans.items():
            if (
                v["grid"] != label
                or v["reason"] == "disconnected after clipping"
                or (d / k).exists()
            ):
                continue
            rb.disk()
            q = sh.geometry.shape(shapes[k])
            epsg, p, _ = gate.rt.project(n.row(k, q))
            assert epsg == grid["epsg"]
            x, y, X, Y = p.buffer(55).bounds
            i = max(0, int((t.f - Y) // 3) * 3)
            j = max(0, int((x - t.c) // 3) * 3)
            sub = z[
                i : int(np.ceil((t.f - y) / 3)) * 3, j : int(np.ceil((X - t.c) / 3)) * 3
            ]
            ts = t * a.b.a.Affine.translation(j, i)
            l = a.m.nw.measure(d, k, q, sub, ts, roads)
            assert l["fit"]["floor_m"] == v["fit"]["floor_m"]
            if l["missing"]:
                save(d / k, dict(reason="pending_lidar", lidar=l))
                continue
            row = dict(lidar=l, corners=a.corners(v, q, sub, ts, roads))
            if v["site"] == "MT-10":
                row.update(
                    badge=BADGE,
                    reason="no_R0_floor" if v["boundary_ok"] else "boundary review",
                )
                floor = v["diagnostics"]["R2"]["floor_m"]
                if floor is not None:
                    z3 = np.empty((sub.shape[0] // 3, sub.shape[1] // 3), np.float32)
                    t3 = ts * a.b.a.Affine.scale(3)
                    a.e.reproject(
                        sub,
                        z3,
                        src_transform=ts,
                        src_crs=epsg,
                        dst_transform=t3,
                        dst_crs=epsg,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        resampling=a.e.Resampling.bilinear,
                    )
                    diagnostic = n.audit.analyse(
                        dict(
                            n.row(k, q),
                            rule="R2 shadow",
                            road_m=l["road_m"],
                            floor_m=floor,
                        ),
                        (z3.astype(float), t3),
                    )
                    row["shadow"] = dict(
                        badge=BADGE,
                        **{j: diagnostic[j] for j in ("vertical_m", "return_m", "days")}
                    )
            elif not v["boundary_ok"]:
                row["reason"] = "boundary review"
            else:
                row["reason"] = l.get("assessment", v["fit"]["status"])
            print(
                label,
                k,
                row["reason"],
                l["return_m"],
                l.get("vertical_m"),
                l.get("days"),
                flush=True,
            )
            save(d / k, row)


def cos():
    ids = read(W / "screen")["lots"]
    rows = a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,CertificateOfSurvey,Subdivision",
        returnGeometry="false",
    )
    save(
        W / "cos",
        {
            v["attributes"]["PARCELID"]: dict(
                cos=bool(v["attributes"]["CertificateOfSurvey"]),
                subdivision=bool(v["attributes"]["Subdivision"]),
            )
            for v in rows["features"]
        },
    )


def group_fit(ids, g):
    parts = {i: sh.from_wkb(g[i]["original"]) for i in ids}
    q = sh.union_all(list(parts.values()))
    blocks = {g[i]["block"] for i in ids}
    contacts = []
    for j, i in enumerate(ids):
        for k in ids[:j]:
            contacts.append(dict(objects=[i, k], **a.b.contact(parts[i], parts[k])))
    return dict(
        lots=[g[i]["pid"] for i in ids],
        objects=ids,
        same_block=len(blocks) == 1 and None not in blocks,
        contacts=contacts,
        continuous=q.geom_type == "Polygon",
        fit=fit(q),
    ), sh.geometry.mapping(transform(edge.ll, q))


def clusters():
    g = read(W / "base")
    groups = {}
    shapes = {}
    for prefix in ["131177", "13156420", "13166514", "13166533"]:
        ids = sorted(i for i, v in g.items() if v["pid"].startswith(prefix))
        k = "group-" + prefix
        groups[k], shapes[k] = group_fit(ids, g)
        groups[k]["badge"] = BADGE if prefix == "131177" else None
    save(W / "clusters", groups)
    save(W / "cluster-shapes", shapes)


def travel():
    g = read(W / "MT.geo")
    items = read(W / "shapes")
    items.update(read(W / "cluster-shapes"))
    items.update(
        {k: group_fit(v["objects"], g)[1] for k, v in read(W / "sources").items()}
    )
    items.update(
        {
            i: sh.geometry.mapping(transform(edge.ll, sh.from_wkb(v["original"])))
            for i, v in g.items()
        }
    )
    data = n.access.build(
        a.Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, p] for k, p in items.items()])],
    )
    save(W / "travel", {i: n.travel(data, i) for i in items})


def forest_edge():
    # Exact high cell and nearest cell on the clipped MT-2 footprint.
    label = "MT-2"
    i = read(W / "sources")[label]["objects"][0]
    lot = sh.from_wkb(a.land("MT", i)["private"])
    job = read(W / "jobs")[label]
    epsg, p, inv = gate.rt.project(job)
    fwd = n.w.projector(job["lon"])[0]
    z, t = a.m.raster(W / label)
    valid = a.b.a.geometry_mask([p], z.shape, t, invert=True) & np.isfinite(z)
    forest = a.clip(a.surfaces("MT")[0], lot)
    sma = sh.from_wkb(a.land("MT", i)["forest"])
    top = int(np.where(valid, z, -np.inf).argmax())
    near = transform(fwd, transform(edge.ll, forest)).buffer(lot.distance(forest) + 5)
    ix = np.flatnonzero(valid & a.b.a.geometry_mask([near], z.shape, t, invert=True))

    def cell(k):
        row, col = divmod(int(k), z.shape[1])
        lon, lat = inv(*(t * (col + 0.5, row + 0.5)))
        point = sh.Point(*edge.xy(lon, lat))
        return dict(
            lat=lat,
            lon=lon,
            elevation_m=float(z.flat[k]),
            pad_m=point.distance(forest),
            sma_local_m=point.distance(sma),
        )

    closest = min((cell(j) for j in ix), key=lambda v: v["pad_m"])
    save(
        W / "edge",
        dict(
            high=cell(top),
            nearest=closest,
            pad_gap_m=lot.distance(forest),
            sma_gap_m=lot.distance(sma),
            dual_edge_cell=None,
        ),
    )
    assert lot.distance(forest) > 5


def cad():
    b.screen()
    a.cad()
    cos()


def publish():
    rb.disk()
    plans = read(W / "layouts")
    sources = read(W / "sources")
    travel_data = read(W / "travel")
    ledger = read(W / "ledger")
    checks = read(W / "screen")
    cadastre = read(W / "match")
    flags = read(W / "flags")
    cos_data = read(W / "cos")
    blocks = {v["pid"]: v["block"] for v in ledger.values()}
    shadow_block = sources["MT-10"]["blocks"][0]
    for pid, v in checks["lots"].items():
        v.update(flags[pid], cadastral=cadastre["lots"][pid], **cos_data[pid])
        v["land"] = gate.land_status(
            inside=v["cadastral"]["inside"],
            near=v["operating_name"]
            or v["mapped_gap_m"] <= 5
            or v["subdivision"]
            or v["cadastral"]["match"] != "no_match",
            irs_category=(
                "ski_or_club" if "ski_or_club" in v["irs_categories"] else None
            ),
        )
        if blocks[pid] == shadow_block:
            v["badge"] = BADGE
    for i, v in ledger.items():
        v["getting_there_km"] = travel_data[i]
        if v["block"] == shadow_block:
            v["badge"] = BADGE
        for j, z in v["neighbours"].items():
            if z["reason"] == "same block":
                z["review"] = (
                    "outside three-lot reach"
                    if j not in ledger
                    else (
                        "no R0 on reported cluster"
                        if "permitted" not in ledger[j]
                        else (
                            "boundary review"
                            if not ledger[j]["permitted"]
                            else "layout candidate"
                        )
                    )
                )
    grids = {}
    roads_by_grid = {}
    for name in read(W / "jobs"):
        m = read(W / (name + ".info"))
        windows = [v for v in m["windows"] if "window" in v]
        identity = read(W / (name + ".identity"))
        assert len(windows) == len(identity)
        for entry, proof in zip(windows, identity):
            entry["identity"] = proof
            assert proof["different"] == 0 and proof["resolution_m"] == 1
        if name.startswith("MT-10"):
            m["badge"] = BADGE
        grids[name] = m
        geo = sh.geometry.shape(read(W / "jobs")[name]["geometry"])
        roads_by_grid[name] = n.roads(geo, geo.centroid.x)
    for k, v in plans.items():
        v["getting_there_km"] = travel_data[k]
        v["rule10"] = {i: checks["lots"][i]["land"] for i in v["lots"]}
        if v["reason"] != "disconnected after clipping":
            v.update(read(W / v["grid"] / k))
        if gate.EXCLUDED in v["rule10"].values():
            v["reason"] = gate.EXCLUDED
        assert v["reason"] not in (
            "pass",
            "steep terrain review",
            "discretion",
            "queued",
        )
        v["boundary_holds"] = [
            ledger[i]["pid"] for i in v["objects"] if not ledger[i]["permitted"]
        ]
        if v["site"] == "MT-10":
            assert v["badge"] == BADGE and v["fit"]["status"] == "no_R0_floor"
        l = v.get("lidar")
        if l and not l["missing"]:
            l["base_gap_m"] = None
            ret = l["routes"]["return"]["line"]
            if ret:
                p = sh.Point(ret["polyline"][-1])
                geo = sh.geometry.shape(read(W / "shapes")[k])
                roads = roads_by_grid[v["grid"]]
                l["base_gap_m"] = transform(
                    n.w.projector(geo.centroid.x)[0], p
                ).distance(roads)
    for k, s in sources.items():
        s["getting_there_km"] = travel_data[k]
        matches = [
            key
            for key, v in plans.items()
            if v["site"] == k and sorted(v["lots"]) == sorted(s["lots"])
        ]
        s["exact_layout"] = matches[0] if matches else None
        if k.startswith("MT-"):
            dossier_return = dossier(k)["terrain"]["return_line"]["vertical_m"]
            s["earlier_diagnostic_return_m"] = dossier_return
            s["change_m"] = plans[matches[0]]["lidar"]["return_m"] - dossier_return
    clusters_data = read(W / "clusters")
    for k, v in clusters_data.items():
        v["getting_there_km"] = travel_data[k]
    meter = int((W / "bytes").read_text())
    free = list(map(int, (W / "disk").read_text().split()))
    assert meter <= 2**31 and min(free) >= 5 * 2**30
    save(
        OUT / "run.json",
        dict(
            meter=meter,
            free_bytes=free,
            grids=grids,
            agency=a.m.top.SMA,
            state=a.b.STATE,
            dnrc=a.URL["MT"],
            module="4b4a85e5bd7bef01148417313d1a97dce9e0ba1e",
        ),
    )
    save(
        OUT / "handoff.json",
        dict(
            claims=[],
            leads=[],
            promotions=[],
            rule7="No eligible R0 layout. Owner class only. Deed and exchange restrictions, conservation easements, plowing and sale status unknown.",
            diagnostics=[dict(site="MT-10", badge=BADGE)],
        ),
    )
    save(
        DOC / "report.json",
        dict(
            sources=sources,
            clusters=clusters_data,
            ledger=ledger,
            layouts=plans,
            forest=read(W / "edge"),
            checks=checks,
            followup=read(OUT / "followup.json"),
            meter=meter,
            free=min(free),
        ),
    )
    print(len(plans), meter, min(free))


if __name__ == "__mp_main__":
    rb.W = a.b.W = a.e.WORK = W
    n.LIMIT = 2**31
if __name__ == "__main__":
    init()
    actions = {
        f.__name__: f
        for f in (
            zero,
            roots,
            adjacency,
            layers,
            layouts,
            comparison,
            acquire,
            measure,
            clusters,
            forest_edge,
            travel,
            cad,
            publish,
        )
    }
    for cmd in sys.argv[1:]:
        actions[cmd]()
