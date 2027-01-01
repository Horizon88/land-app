"""v21.03 private edge follow-up. Public geometry, no registry records."""

from concurrent.futures import ThreadPoolExecutor
from snowrecon_nevada import WINDOWS
from snowrecon_nv_sweep import SERVICE
from snowrecon_ak_matsu_land import geometry
from pyproj import Transformer

from pathlib import Path
from collections import Counter, defaultdict
import json, gzip, hashlib
import snowrecon_wy101 as wy
from snowrecon_wy101 import old, b, nw, u, edge, gate, sp, sh, read, save, transform

W = Path("/tmp/wy103")
OUT = Path("data/snowrecon_us_wy103")
DOC = Path("docs/snowrecon_us/wy103")


def batches():
    """Preserve #667 ordering, including disjoint blocks of a single party."""
    rows = read(wy.OUT / "ranking.json")
    seen = {i for x in rows if x["shortlist"] for i in x["lots"]}
    prior = read(old.OUT / "prior.json")
    batch = []
    for x in rows:
        k = x["root"]
        if k in seen or not x["status"].startswith("outside") or prior.get(k, {}).get("native"):
            continue
        seen.update(x["lots"])
        batch.append(dict(x, status="qualified"))
        if len(batch) == 16:
            yield batch
            batch = []
    if batch:
        yield batch


def setup(batch):
    folder = W / str(batch)
    wy.W = folder
    folder.mkdir(exist_ok=True, parents=True)
    nw.guard = u.guard
    b.W = folder
    old.W = folder
    return folder


def prepare(batch):
    folder = setup(batch)
    ranked = list(batches())[batch - 1]
    ids = sorted({k for x in ranked for k in x["lots"]})
    group = defaultdict(list)
    for i in range(0, len(ids), 30):
        where = "parcelnb IN (" + ",".join("'" + k + "'" for k in ids[i : i + 30]) + ")"
        d = nw.fetch(
            folder,
            b.URL + "/query",
            dict(
                f="geojson",
                where=where,
                outFields="FID,parcelnb,jurisdicti",
                outSR=5070,
                geometryPrecision=2,
                returnZ="false",
                returnM="false",
            ),
            30000000,
        )
        for f in d["features"]:
            group[b.pid(f["properties"])].append(edge.polygon(sh.geometry.shape(f["geometry"])))
    raw = {k: sh.union_all(gs) for k, gs in group.items()}
    private = old.union()
    shapes = {k: edge.polygon(old.clip(private, g)) for k, g in raw.items()}
    records = old.fetch_attrs(folder, ids)
    names = {k: {b.identity(a)[0] for a in records[k]} for k in ids}
    graph = {}
    for k in ids:
        assert len(names[k]) == 1 and all(names[k])
        graph[k] = [
            j
            for j in ids
            if j != k
            and names[k] == names[j]
            and raw[k].boundary.intersection(raw[j].boundary).length > 0
        ]
    for x in ranked:
        assert all(names[k] == names[x["root"]] for k in x["lots"])
    save(folder / "county", {k: g.wkb_hex for k, g in raw.items()})
    save(folder / "all_shapes", {k: g.wkb_hex for k, g in shapes.items()})
    save(folder / "shapes", {x["root"]: shapes[x["root"]].wkb_hex for x in ranked})
    save(folder / "parties.json", {x["root"]: dict(block=x["block"]) for x in ranked})
    save(folder / "graph", graph)
    save(folder / "rank", ranked)
    print(batch, len(ids), flush=True)
    wy.setup_tiles()
    wy.terrain()
    wy.reduce_peaks()
    peaks = read(folder / "peaks")
    for x in ranked:
        k = x["root"]
        assert peaks[k]["elevation_m"] == x["corner"]["elevation_m"] and peaks[k]["nf_m"] <= 5, (
            k,
            peaks[k],
            x["corner"],
        )
    wy.detailed()
    wy.alternatives()
    wy.coarse()
    report(batch)


def report(batch):
    folder = setup(batch)
    rows = read(folder / "options")
    for k, x in rows.items():
        path = folder / "coarse" / k
        if path.exists():
            x["coarse"] = read(path)
        if "coarse" not in x:
            x["status"] = x["fit"]["status"]
        elif x["coarse"]["upper_keep"]:
            x.update(
                status="pending lidar", reason="both coarse tests cleared, native verification required"
            )
        elif x["coarse"]["drop_m"] is None:
            x["status"] = "no connected 15–25° descent"
        elif gate.shortlist(x["coarse"]["drop_m"], old.p.cal)["keep"]:
            x["status"] = "upper test"
        else:
            x["status"] = "return test"
    n = sum(x["status"] == "pending lidar" for x in rows.values())
    print("batch", batch, len(rows), n, flush=True)
    save(
        OUT / f"batch{batch}.json",
        dict(
            blocks=read(folder / "chosen"),
            layers=read(folder / "verified"),
            graph=read(folder / "graph"),
            layouts=rows,
            clears=n,
        ),
    )
    return n


def exempt(folder, code):
    import csv, io, requests
    import snowrecon_us72 as cats

    url = cats.ut.IRS.replace("_ut.", "_" + code.lower() + ".")
    rec = dict(before=u.guard(), bytes=0, url=url)
    try:
        res = requests.get(url, timeout=60)
        rec.update(bytes=len(res.content), http=res.status_code)
        res.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(res.content.decode("latin1"))))
        return cats.exempt_index(rows, cats.operating()), dict(
            url=url, records=len(rows), sha256=hashlib.sha256(res.content).hexdigest()
        )
    finally:
        with (folder / "log").open("a") as log:
            print(json.dumps(rec), file=log)


def retry():
    import snowrecon_us72 as cats

    folder = setup("review")
    rows = [x for x in read(wy.DOC / "summary.json")["native"] if x["rule10"] == "unresolved"]
    records = old.fetch_attrs(folder, sorted({k for x in rows for k in x["lots"]}))
    result = {}
    for code in ("ID", "CO"):
        index, meta = exempt(folder, code)
        for x in rows:
            if (x["root"] if "root" in x else x["lots"][0]).startswith("30") != (code == "ID"):
                continue
            hits = {
                k: [
                    label
                    for label, z in index.items()
                    if any(cats.matches(z, *b.identity(a)) for a in records[k])
                ]
                for k in x["lots"]
            }
            result[x["id"]] = dict(
                **meta, hits=hits, status="unresolved", getting_there_km=x["getting_there_km"]
            )
    assert len(result) == 3
    save(OUT / "retry.json", result)


def regions():
    project = Transformer.from_crs(32611, 5070, always_xy=True).transform
    areas = {r: [transform(edge.xy, sh.box(*bounds))] for r, (county, bounds) in WINDOWS.items()}
    for a in json.load(gzip.open("data/gate74d/NV-queue.json.gz")):
        x, y = a["x"], a["y"]
        areas[a["area"]].append(transform(project, sh.box(x - 1000, y - 1000, x + 9000, y + 9000)))
    return {r: sh.union_all(v) for r, v in areas.items()}


def collect():
    folder = setup("nv")
    (folder / "log").touch()
    meta = read(Path("data/ut97/review.json"))["nv"]["sources"]
    layers = {"ndwr": (SERVICE, "APN", "OBJECTID"), "sma": (u.SMA, "ADMIN_AGENCY_CODE", "OBJECTID")}
    gaps = {}

    def fetch(url, params, limit=8000000):
        if (
            sum(json.loads(x)["bytes"] for x in (folder / "log").read_text().splitlines() if x)
            + 3 * (limit + 150000)
            > 2**30
        ):
            raise RuntimeError("meter")
        return nw.fetch(folder, url, dict(f="json", **params), limit)

    for k, f, oid in [
        ("5cf6e3", "APN", "OBJECTID"),
        ("001b39", "PARCEL", "OBJECTID"),
        ("b03700", "PIN", "OBJECTID"),
        ("d308d2", "PIN", "FID"),
        ("146188", "PARCELNUMB", "FID"),
    ]:
        try:
            url = fetch("https://www.arcgis.com/sharing/rest/content/items/" + meta[k]["item"], {})[
                "url"
            ]
            layers[k] = (url.rstrip("/") + "/0", f, oid)
        except Exception as e:
            gaps[k] = str(e)
    save(folder / "sources", layers)
    areas = regions()

    def query(job):
        k, r = job
        file = folder / (k + "_" + r)
        if file.exists():
            return
        try:
            result = fetch(
                layers[k][0] + "/query",
                dict(
                    where="1=1",
                    geometry=",".join(map(str, areas[r].bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=5070,
                    spatialRel="esriSpatialRelIntersects",
                    returnIdsOnly="true",
                ),
            )
            save(file, sorted(result["objectIds"] or []))
        except Exception as e:
            gaps[file.name] = str(e)

    def page(job):
        k, ids = job
        file = folder / (k + "-" + str(ids[0]) + ".page")
        if file.exists():
            return
        url, f, oid = layers[k]
        try:
            d = fetch(
                url + "/query",
                dict(
                    objectIds=",".join(map(str, ids)),
                    outFields=oid + "," + f + (",County" if k == "ndwr" else ""),
                    returnGeometry="true",
                    outSR=5070,
                ),
                120000000 if k == "sma" else 30000000,
            )
            rows = {}
            for v in d["features"]:
                a = v["attributes"]
                if not v.get("geometry"):
                    continue
                g = sh.make_valid(geometry(v["geometry"]))
                rows[int(a[oid])] = [
                    a.get("County") or meta.get(k, {}).get("county"),
                    str(a[f] or ""),
                    g.wkb_hex,
                ]
            if set(ids) != set(rows):
                gaps[file.name] = dict(missing=len(set(ids) - set(rows)))
            save(file, rows)
        except Exception as e:
            gaps[file.name] = str(e)

    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                query,
                [
                    (k, r)
                    for k in layers
                    for r in areas
                    if k not in meta or WINDOWS[r][0] == meta[k]["county"]
                ],
            )
        )
        for k in layers:
            ids = sorted({i for p in folder.glob(k + "_*") for i in read(p)})
            print(k, len(ids), gaps, flush=True)
            size = 1 if k == "sma" else 120
            list(pool.map(page, [(k, ids[i : i + size]) for i in range(0, len(ids), size)]))
            save(folder / "gaps", gaps)


def masks():
    import pyogrio

    folder = setup("nv")
    areas = regions()
    info, _, wkbs, fields = pyogrio.raw.read(
        f"/vsizip/{u.CACHE/'truckee/NV.zip'}/PADUS4_0_StateNV.gdb",
        layer="PADUS4_0Fee_State_NV",
        columns=["Own_Type", "Mang_Name"],
    )
    attrs = dict(zip(info["fields"], fields))
    pad = [
        (kind, agency, sh.make_valid(sh.from_wkb(g)))
        for kind, agency, g in zip(attrs["Own_Type"], attrs["Mang_Name"], wkbs)
        if kind != "PVT" and g
    ]
    _, _, tribal, _ = pyogrio.raw.read(
        edge.mt.CACHE / "tl_2025_us_aiannh.zip", columns=[], bbox=(-119, 38, -114, 42.5)
    )
    project = Transformer.from_crs(4269, 5070, always_xy=True).transform
    public = [g for _, _, g in pad] + [transform(project, sh.make_valid(sh.from_wkb(g))) for g in tribal]
    forest = [g for _, a, g in pad if a == "USFS"]
    print(len(forest), len(public), flush=True)
    assert forest
    for r, area in areas.items():
        box = area.envelope.buffer(2500).bounds

        def clip(gs):
            return edge.polygon(
                sh.union_all(
                    [sh.make_valid(sh.clip_by_rect(g, *box)) for g in gs if g.intersects(sh.box(*box))]
                )
            )

        nf = clip(forest)
        save(folder / (r + ".mask"), [nf.wkb_hex, clip(public).wkb_hex])
        print(r, nf.area, flush=True)


def references():
    import sys, re

    sys.path.extend(["data/snowrecon_us_mask70", "data/snowrecon_us_ak64"])
    from screen70 import prior

    refs = prior("NV")
    for x in read(Path("data/snowrecon_us_mask70/NV-final.json")):
        for a in x["parcel"].split("+"):
            refs[a.strip()].add("mask70/NV-final")
    for key in read(Path("data/nv91/review.json"))["lots"]:
        refs[key.split("|")[-1]].add("nv91/review")
    for cell in json.load(gzip.open("docs/snowrecon_us/fs-edge/nv.ledger.json.gz")):
        for x in cell["parcels"]:
            refs[x["pid"]].add("fs-edge/" + str(cell["fit"]["cell"]))
    refs["6510019"].add("nv91/steep terrain review")
    result = {}
    for k, v in refs.items():
        nvrefs = sorted(a for a in v if not a.startswith("claims/") or "NV-" in a)
        if nvrefs and re.fullmatch("[0-9a-zA-Z./ -]+", k) and any(c.isdigit() for c in k):
            result[k] = nvrefs
    save(OUT / "citations.json", result)
    return result


def local_masks():
    folder = setup("nv")
    areas = regions()
    pieces = defaultdict(list)
    for p in sorted(folder.glob("sma-*.page")):
        for _, a, w in read(p).values():
            g = sh.from_wkb(w)
            for r, region in areas.items():
                pieces[r].append(
                    (a, sh.make_valid(sh.clip_by_rect(g, *region.envelope.buffer(2500).bounds)))
                )
    for r, region in areas.items():
        forest, pad = map(sh.from_wkb, read(folder / (r + ".mask")))
        priv = sh.union_all([g for a, g in pieces[r] if a == "PVT"])
        rest = sh.union_all([g for a, g in pieces[r] if a != "PVT"])
        private = edge.polygon(priv.difference(rest).difference(pad))
        band = forest.boundary.intersection(region.buffer(1000)).buffer(1000).intersection(region)
        save(folder / (r + ".private"), [private.wkb_hex, band.wkb_hex])
        print(r, private.intersection(band).area, flush=True)


def normalize(a):
    return "".join(c for c in a.upper() if c.isalnum()).lstrip("0")


def strip():
    """Use county geometry only where it adds coverage. Preserve the whole private
    footprint for the peak, never the strip-clipped fragment or a dissolved block.
    """
    import re

    folder = setup("nv")
    prior = {normalize(a) for a in references()}
    layers = read(folder / "sources")
    gaps = read(folder / "gaps")
    print(gaps, flush=True)
    assert not any(k.startswith(("ndwr", "sma")) for k in gaps)
    groups = defaultdict(list)
    for source in layers:
        if source == "sma":
            continue
        for p in sorted(folder.glob(source + "-*.page")):
            for c, a, h in read(p).values():
                if normalize(a) and re.fullmatch("[0-9A-Za-z./ -]+", a):
                    groups[(source, c, a.strip())].append(sh.from_wkb(h))
    ids = list(groups)
    tree = sh.STRtree([edge.polygon(sh.union_all(gs)) for gs in groups.values()])
    summary = {}
    rows = {}
    shapes = {}
    for r, region in regions().items():
        nf = sh.from_wkb(read(folder / (r + ".mask"))[0])
        private, band = map(sh.from_wkb, read(folder / (r + ".private")))
        remaining = private.intersection(band)
        coverage = {}
        index = wy.edges(nf.boundary)
        for source in layers:
            if source == "sma":
                continue
            found = []
            fragments = sh.STRtree(sh.get_parts(edge.polygon(remaining)))
            for i in tree.query(remaining):
                s, c, a = ids[i]
                if s != source:
                    continue
                raw = tree.geometries[i]
                if old.clip(fragments, raw).area <= 0:
                    continue
                found.append(raw)
                cut = edge.polygon(raw.intersection(private))
                distance = b.gap(index, cut)
                if distance > 1000:
                    continue
                k = "|".join([r, s, c, a])
                reason = (
                    "prior ledger"
                    if normalize(a) in prior
                    else (
                        "outside cell reach"
                        if distance > 20
                        else (
                            "edge of source envelope"
                            if not region.envelope.buffer(2400).contains(raw)
                            else None
                        )
                    )
                )
                rows[k] = dict(
                    sha256=sp.source_hash(cut), gap_m=distance, area_m2=cut.area, reason=reason
                )
                if not reason:
                    shapes[k] = cut.wkb_hex
            if found:
                before = remaining.area
                remaining = edge.polygon(remaining.difference(sh.union_all(found)))
                coverage[source] = dict(features=len(found), added_m2=before - remaining.area)
        summary[r] = dict(
            coverage=coverage,
            remaining_m2=remaining.area,
            private_sha256=sp.source_hash(private.intersection(band)),
        )
        print(r, len(rows), len(shapes), flush=True)
    save(folder / "shapes", shapes)
    save(folder / "parties.json", {k: {} for k in shapes})
    save(
        OUT / "coverage.json",
        dict(
            regions=summary,
            errors=gaps,
            sources=layers,
            residuals657={
                x["index"]: x["remaining_m2"]
                for x in read(Path("data/ut97/review.json"))["nv"]["windows"]
            },
        ),
    )
    save(OUT / "strip.json", rows)
    wy.setup_tiles()


def peaks():
    from unittest.mock import patch

    folder = setup("nv")
    forest = sh.STRtree([sh.from_wkb(read(folder / (r + ".mask"))[0]) for r in WINDOWS])
    with patch.object(b, "maps", lambda: {"USFS": forest}):
        wy.terrain()
    wy.reduce_peaks()


def distances(shapes):
    from snowrecon_inholdings70 import n

    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in shapes.items()]
    if not items:
        return {}
    access = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    return {k: n.travel(access, k) for k in shapes}


def stop(counts):
    return list(counts)[-2:] == [0, 0]


def wyoming():
    summary = []
    for i in (1, 2):
        setup(i)
        file = OUT / f"batch{i}.json"
        data = read(file)
        layouts = data["layouts"]
        travel = distances({k: wy.geometry(k) for k in layouts})
        for k, x in layouts.items():
            x["getting_there_km"] = travel[k]
            if x["coarse"]["drop_m"] is None:
                x["status"] = "no connected 15–25° descent"
        for x in data["blocks"]:
            x["status"] = data["layers"][x["root"]]["status"]
        save(file, data)
        summary.append(
            dict(
                batch=i,
                blocks=len(data["blocks"]),
                layouts=len(layouts),
                clears=data["clears"],
                best_m=max(x["coarse"]["drop_m"] or 0 for x in layouts.values()),
                outcomes=dict(Counter(x["status"] for x in layouts.values())),
            )
        )
    assert stop(x["clears"] for x in summary)
    save(
        OUT / "stop.json",
        dict(
            batches=summary,
            reason="two consecutive batches with no layout clearing both coarse tests",
            native=0,
        ),
    )


def neighbors(folder, keys):
    records = defaultdict(list)
    for f in sorted(folder.glob("*.page")):
        source = f.name.split("-")[0]
        if source == "sma":
            continue
        for c, a, w in read(f).values():
            if normalize(a):
                records[(source, c, a.strip())].append(sh.from_wkb(w))
    ids = list(records)
    positions = {k: i for i, k in enumerate(ids)}
    tree = sh.STRtree([edge.polygon(sh.union_all(gs)) for gs in records.values()])
    result = {}
    for key in keys:
        i = positions[tuple(key.split("|")[1:])]
        g = tree.geometries[i]
        result[key] = [
            dict(lot=ids[j][2], shared_m=g.boundary.intersection(tree.geometries[j].boundary).length)
            for j in sorted(tree.query(g, predicate="intersects"))
            if i != j and ids[i][0] == ids[j][0]
        ]
    return result


def nevada():
    folder = setup("nv")
    refs = {normalize(a) for a in read(OUT / "citations.json")}
    rows = read(OUT / "strip.json")
    high = read(folder / "peaks")
    shapes = read(folder / "shapes")
    corners = {}
    footprints = {}
    for k, row in rows.items():
        if normalize(k.split("|")[-1]) in refs:
            row["reason"] = "prior ledger"
        if row["reason"]:
            continue
        z = high[k]
        row["peak"] = {a: v for a, v in z.items() if a not in ("point", "cell", "fit")}
        if "fit" not in z:
            row["reason"] = z.get("reason", "high cell beyond 5 m")
            continue
        fit = z["fit"]
        row["reason"] = "floor_triage"
        g = sh.from_wkb(shapes[k])
        footprints[k] = transform(edge.ll, g)
        corners[k] = dict(
            floor_triage=fit,
            retain=fit["n"] >= 5,
            fit=gate.site_fit(footprints[k]),
            candidate=False,
            ownership="ownership_unverified",
            built_on="unknown",
            high_value="unknown",
            rule10="unresolved",
        )
    save(OUT / "strip.json", rows)
    held = [k for k, v in corners.items() if v["retain"]]
    print(len(corners), len(held), Counter(k.split("|")[2] for k in held), flush=True)
    adj = neighbors(folder, held)
    trips = distances(footprints)
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    operating = sh.STRtree(
        [
            transform(edge.xy, sh.geometry.shape(x["geometry"]))
            for x in read(path)["features"]
            if x["properties"]["status"] == "operating"
            and x.get("geometry")
            and -121 < sh.geometry.shape(x["geometry"]).centroid.x < -110
            and 36 < sh.geometry.shape(x["geometry"]).centroid.y < 44
        ]
    )
    _, meta = exempt(folder, "NV")
    for k, x in corners.items():
        x.update(getting_there_km=trips[k], operating_gap_m=b.gap(operating, sh.from_wkb(shapes[k])))
        if k in adj:
            x["neighbors"] = adj[k]
    save(OUT / "corners.json", corners)
    save(
        OUT / "blocks.json",
        dict(
            held=held,
            verified=[],
            native=[],
            irs=meta,
            operating_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            status="unresolved",
            reason="No recorded identity from parcel geometry. Elko assessor HTTP 403. No inferred matches.",
        ),
    )


def publish():
    from unittest.mock import patch

    previous = read(wy.DOC / "summary.json")
    batches = [read(OUT / f"batch{i}.json") for i in [1, 2]]
    nv = read(OUT / "corners.json")
    strip = read(OUT / "strip.json")
    assert json.loads((W / "cal").read_text().splitlines()[-1]) == read(Path("data/s2p90/control.json"))
    assert read(W / "benchmark.json")["40111707101010000"]["nf_m"] == 0.9009776540697114
    save(OUT / "control.json", {k: v["nf_m"] for k, v in read(W / "benchmark.json").items()})
    with patch.object(wy, "W", W), patch.object(wy, "OUT", OUT):
        wy.meter()
    cards = []
    for i, data in enumerate(batches, 1):
        for k, x in data["layouts"].items():
            cards.append(
                dict(
                    id=k,
                    group="Wyoming · batch " + str(i),
                    status=x["status"],
                    drop_m=x["coarse"]["drop_m"],
                    floor=x["fit"]["floor_m"],
                    n=x["fit"]["n"],
                    getting_there_km=x["getting_there_km"],
                )
            )
    for k, x in nv.items():
        if not x["retain"]:
            continue
        cards.append(
            dict(
                id=k.split("|")[-1],
                group=k.split("|")[0] + " · Elko",
                status="Ownership unverified",
                high_m=strip[k]["peak"]["elevation_m"],
                gap_m=strip[k]["peak"]["nf_m"],
                floor=x["fit"]["floor_m"],
                n=x["fit"]["n"],
                fit=x["fit"]["status"],
                operating_gap_m=x["operating_gap_m"],
                getting_there_km=x["getting_there_km"],
            )
        )
    save(
        DOC / "summary.json",
        dict(
            stop=read(OUT / "stop.json"),
            retries=read(OUT / "retry.json"),
            strip=dict(Counter(x["reason"] for x in strip.values())),
            cards=cards,
            excluded=previous["excluded"],
        ),
    )


if __name__ == "__main__":
    import sys

    for directory in (OUT, W, DOC):
        directory.mkdir(exist_ok=True, parents=True)
    if sys.argv[1] == "wy":
        prepare(1)
        prepare(2)
        retry()
        wyoming()
    elif sys.argv[1] == "nv":
        collect()
        masks()
        local_masks()
        strip()
        peaks()
        nevada()
    elif sys.argv[1] == "publish":
        old.W = W
        old.bench()
        publish()
    else:
        raise SystemExit("wy | nv | publish")
