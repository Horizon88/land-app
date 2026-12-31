"""Wider Washington seams and the interior Wyoming SEARCH-GATE-2 review."""

import json, gzip, subprocess, hashlib, re
from functools import lru_cache
from affine import Affine
import snowrecon_regate74 as reg
from snowrecon_regate74 import edge, np
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch
import snowrecon_windows76 as v
from snowrecon_windows76 import a, c, cal, gate, sh, transform, read, save, ROOT, nw

W = Path("/tmp/sr80a")
OUT = ROOT / "data/snowrecon_us_interior80"
DOC = ROOT / "docs/snowrecon_us/interior80"
PIN = "0105f9648868dce15ed3caf315d675a05dd22e5d"
OLD = ROOT / "data/snowrecon_us_ranges79"


def controls():
    assert Path(gate.__file__).read_bytes() == subprocess.check_output(
        ["git", "show", PIN + ":scripts/snowrecon_search_gate2.py"]
    )
    assert gate.decision.__kwdefaults__["discretion_with_steep_review"]
    W.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    with patch.object(a, "OUT", W), patch.object(a, "PIN", PIN):
        a.controls()
    d = read(W / "controls.json")
    save(
        OUT / "controls.json",
        dict(
            module=PIN,
            sha256=hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
            ranking=d["ranking"],
            floor=d["corridor"]["fit"]["floor_m"],
            inputs=d["lidar"]["inputs"],
            hits=d["lidar"]["hits"],
        ),
    )


def seams():
    v.W = W
    assert read(OUT / "controls.json")["module"] == PIN
    jobs = {}
    for k, r in read(OLD / "seams.json").items():
        if not r["missing"]:
            continue
        x, y = map(int, k.split("_"))
        ll = transform(
            cal.edge.ll,
            sh.box(12000 * x, 12000 * y, 12000 * (x + 1), 12000 * (y + 1)).buffer(5000).envelope,
        )
        jobs[k] = dict(region="outer-halo", tiles=sorted(cal.edge.terrain_files(ll)), boxes=ll.bounds)
    assert len(jobs) == 38
    save(W / "jobs", jobs)
    v.batches()


def close():
    ledger = {}
    for key, j in read(W / "jobs").items():
        d = read(W / "windows" / key)
        old = read(Path("/tmp/sr79a/windows") / key)
        assert old == d and read(OLD / "seams.json")[key]["after"] == d["cells"]
        ledger[key] = dict(
            tiles=j["tiles"],
            cells=d["cells"],
            missing=1440000 - d["cells"],
            status="partial",
            reason="Native USGS 1/3″ mosaic has no finite elevation in these cells even with 5 km aprons. Same coverage as #587.",
            terminals=len(d["paths"]),
            new=0,
            sha256=hashlib.sha256((W / "windows" / key).read_bytes()).hexdigest(),
        )
    assert not read(W / "outer-halo0.done")["failures"]
    save(OUT / "seams.json", ledger)


WY = W / "wy"


def sources():
    import requests, zipfile, io, csv

    WY.mkdir(exist_ok=True)
    nw.W = W
    w = nw.folder("sources")
    url = reg.a.URL["WY"]
    try:
        d = nw.fetch(w, url, dict(f="json"))
        print("parcels", d["maxRecordCount"], [x["name"] for x in d["fields"]], flush=True)
        save(w / "parcels", dict(url=url, fields=[x["name"] for x in d["fields"]]))
    except Exception as e:
        print(type(e).__name__, flush=True)
    url = "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_WY_Text.zip"
    before = nw.guard()
    data = requests.get(url, timeout=60)
    data.raise_for_status()
    with (w / "log").open("a") as f:
        print(
            json.dumps(
                dict(
                    url=url,
                    before=before,
                    after=nw.guard(),
                    bytes=len(data.content),
                    http=data.status_code,
                )
            ),
            file=f,
        )
    with zipfile.ZipFile(io.BytesIO(data.content)).open("Text/DomesticNames_WY.txt") as src:
        rows = [
            {
                k: r[k]
                for k in ["feature_id", "feature_name", "prim_long_dec", "prim_lat_dec", "county_name"]
            }
            for r in csv.DictReader(io.TextIOWrapper(src, "utf-8-sig"), delimiter="|")
            if r["feature_class"] == "Range"
        ]
    save(w / "ranges", rows)
    print(
        [
            r
            for r in rows
            if re.search("Horn|horn|River|Bow|Snowy|Absaroka|Wyoming|Salt", r["feature_name"])
        ]
    )


NAMES = {
    "Bighorn": ["Bighorn Mountains", "Big Horn Mountains"],
    "Wind River": ["Wind River Range"],
    "Absaroka": ["Absaroka Range"],
    "Medicine Bow": ["Snowy Range"],
    "Wyoming and Salt River": ["Wyoming Range", "Salt River Range"],
}


def plan():
    import math

    assert len(read(OUT / "seams.json")) == 38
    reg.a.W = W
    d = read(reg.a.OUT / "WY.json")
    area, halo = gate.search_hint(d, edge.xy)
    nodes = [
        [x * 2000, y * 2000, "WY", i] for x, y, i in d["nodes"] if d["fits"][i]["floor_m"] is not None
    ]
    region = reg.a.state("WY")
    save(WY / "nodes", nodes)
    save(WY / "WY.region", dict(region=region.wkb_hex))
    (WY / "windows").mkdir(exist_ok=True)
    if not (WY / "scan.so").exists():
        (WY / "scan.so").symlink_to(a.W / "scan.so")
    refs = [
        r
        for r in read(W / "sources/ranges")
        if any(r["feature_name"] in names for names in NAMES.values())
    ]
    points = {
        k: [
            sh.Point(*edge.xy(float(r["prim_long_dec"]), float(r["prim_lat_dec"])))
            for r in refs
            if r["feature_name"] in names
        ]
        for k, names in NAMES.items()
    }
    assert all(points.values())
    with reg.a.fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as f:
        previous = transform(
            edge.xy,
            sh.union_all(
                [
                    sh.geometry.shape(x.geometry)
                    for x in f
                    if x.properties["STATEFP"] == "56" and x.properties["NAME"] in ("Teton", "Lincoln")
                ]
            ),
        )
    save(WY / "prior", dict(region=previous.wkb_hex))
    forest, _ = reg.a.surfaces("WY")
    jobs = {}
    x, y, X, Y = region.bounds
    for i in range(math.floor(x / 12000), math.ceil(X / 12000)):
        for j in range(math.floor(y / 12000), math.ceil(Y / 12000)):
            box = sh.box(i * 12000, j * 12000, (i + 1) * 12000, (j + 1) * 12000)
            if not region.intersects(box) or previous.covers(box):
                continue
            if not len(forest.query(box, predicate="dwithin", distance=12000)):
                continue
            group = min(points, key=lambda k: min(p.distance(box.centroid) for p in points[k]))
            ll = transform(edge.ll, box.buffer(3300).envelope)
            jobs[f"{i}_{j}"] = dict(
                region=group,
                tiles=sorted(edge.terrain_files(ll)),
                boxes=ll.bounds,
                hint=halo.intersects(box),
            )
    save(WY / "jobs", jobs)
    save(
        OUT / "schedule.json",
        dict(
            refs=refs,
            hint_km2=area.area / 1e6,
            halo_km2=halo.area / 1e6,
            qualified=len(nodes),
            jobs=jobs,
        ),
    )
    print(Counter(r["region"] for r in jobs.values()), flush=True)


def initwy():
    reg.W = WY
    reg.a.STATES = {"WY": "56"}
    reg.setup()


def chunks():
    jobs = read(WY / "jobs")
    for group in NAMES:
        keys = sorted(
            (k for k, j in jobs.items() if j["region"] == group), key=lambda k: jobs[k]["tiles"][0]
        )
        for i in range(0, len(keys), 64):
            yield group.replace(" ", "") + str(i // 64), keys[i : i + 64]


def run():
    from multiprocessing import get_context

    jobs = read(WY / "jobs")
    v.W = WY
    with get_context("spawn").Pool(4, initializer=initwy) as pool:
        for label, keys in chunks():
            if (WY / (label + ".done")).exists():
                continue
            if v.guard() < 8 * 2**30:
                print("disk backup", label)
                break
            v.acquire(keys, label)
            dem = WY / "dem"
            if dem.is_symlink():
                dem.unlink()
            dem.symlink_to(WY / label)
            list(pool.imap_unordered(reg.scan, [(k, jobs[k]["tiles"]) for k in keys]))
            logs = [json.loads(x) for x in (WY / (label + ".log")).read_text().splitlines()]
            save(
                WY / (label + ".done"),
                dict(
                    keys=keys,
                    bytes=sum(r["bytes"] for r in logs),
                    minimum=min(min(r["before"], r["after"]) for r in logs),
                    failures=[r for r in logs if r.get("http") != 206],
                ),
            )
            dem.unlink()
            for p in (WY / label).glob("USGS_13_*.tif"):
                p.unlink()
            print("complete", label, len(keys), v.guard(), flush=True)


@lru_cache(None)
def maps():
    archive = edge.mt.CACHE / "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    meta, _, g, cols = edge.pyogrio.raw.read(
        f"/vsizip/{archive}/PADUS4_0_StateWY.gdb",
        layer="PADUS4_0Fee_State_WY",
        columns=["Own_Type", "Mang_Name"],
    )
    d = dict(zip(meta["fields"], cols))
    g = sh.from_wkb(g)
    return {
        k: sh.STRtree(sh.get_parts(g[sel]))
        for k, sel in [
            ("public", d["Own_Type"] != "PVT"),
            *[(x, d["Mang_Name"] == x) for x in ("USFS", "BLM", "SLB")],
        ]
    }


def gap(tree, p):
    return float(tree.geometries[tree.nearest(p)].distance(p))


def route(key, line):
    x, y = map(int, key.split("_"))
    t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
    return sh.LineString(gate.rt.coords(t, np.asarray(line), (1800, 1800))).simplify(0)


def shortlist():
    previous = sh.from_wkb(read(WY / "prior")["region"])
    sh.prepare(previous)
    prior = set(read(ROOT / "data/snowrecon_us_gate2_private/land.json"))
    archived = set()
    with gzip.open(reg.OUT / "paths.jsonl.gz") as f:
        for raw in f:
            p = json.loads(raw)
            if p["state"] == "WY":
                archived.add(p["id"])
    public = maps()["public"]
    folder = WY / "ranked"
    folder.mkdir(exist_ok=True)
    jobs = read(WY / "jobs")
    for k, j in jobs.items():
        path = WY / "windows" / k
        if not path.exists() or (folder / k).exists():
            continue
        paths = read(path)["paths"]
        x, y = map(int, k.split("_"))
        rows = []
        if paths:
            q = edge.clip(
                public,
                sh.box(
                    x * 12000 - 3010, y * 12000 - 3010, (x + 1) * 12000 + 3010, (y + 1) * 12000 + 3010
                ),
            )
            sh.prepare(q)
            for r in paths:
                trace = route(k, r["line"])
                bottom = sh.Point(trace.coords[-1])
                r.update(
                    gate.shortlist(r["drop_m"], reg.CAL["corridor"]["calibration"]),
                    region=j["region"],
                    earlier_terrain=r["id"] in archived,
                )
                if previous.covers(bottom):
                    reason = "Teton or Lincoln county (#591 scope)"
                elif r["id"] in prior:
                    reason = "#568 parcel review"
                elif q.covers(trace):
                    reason = "public"
                else:
                    length = trace.difference(q).length
                    r.update(outside_m=length, length_m=trace.length, public_bottom=q.covers(bottom))
                    reason = (
                        "public base and less than half outside"
                        if r["public_bottom"] and length < trace.length / 2
                        else "parcel check"
                    )
                r["reason"] = reason
                rows.append(r)
        save(folder / k, rows)
        if paths:
            print(k, j["region"], len(paths), Counter(r["reason"] for r in rows), flush=True)


def pool():
    return sorted(
        [r for f in (WY / "ranked").iterdir() for r in read(f) if r["reason"] == "parcel check"],
        key=lambda r: (-r["rank_m"], r["id"]),
    )


URL = reg.a.URL["WY"]
FIELDS = (
    "FID,parcelnb,jurisdicti,ownername1,ownername2,mailaddres,mailcity,mailstate,mailzipcod,actualvalu"
)
PUBLIC = re.compile(
    r"\b(united states|usda|forest service|bureau of land management|state of|tribes?|tribal|national forest|department of|city of|county of|public lands|state land|usfs|blm|wyoming state|u s a|state land board)\b",
    re.I,
)


def identity(attr):
    import snowrecon_us72 as cats

    names = tuple(z for k in ("ownername1", "ownername2") if (z := edge.ob.normalize(attr[k])))
    unit = cats.ut.tuple_key(
        attr["mailaddres"],
        " ".join(filter(None, [attr["mailcity"], attr["mailstate"]])),
        attr["mailzipcod"],
    )
    return names, unit


def get(w, *, bounds=None, where="1=1", fields=FIELDS):
    nw.W = W
    return list(nw.query(w, URL, fields, where=where, bounds=bounds))


@lru_cache(None)
def references():
    import csv, io, requests
    import snowrecon_us72 as cats

    nw.W = W
    w = nw.folder("reference")
    names = cats.operating()
    url = cats.ut.IRS.replace("_ut.", "_wy.")
    before = nw.guard()
    res = requests.get(url, timeout=60)
    res.raise_for_status()
    with (w / "log").open("a") as f:
        print(
            json.dumps(dict(url=url, before=before, after=nw.guard(), bytes=len(res.content), http=200)),
            file=f,
        )
    irs = cats.exempt_index(csv.DictReader(io.StringIO(res.content.decode("latin1"))), names)
    doc = dict(
        irs_sha256=hashlib.sha256(res.content).hexdigest(),
        date="2026-12-31",
        categories={k: len(v[0]) for k, v in irs.items()},
        operating={},
    )
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    features = [
        x for x in read(path)["features"] if x["geometry"] and x["properties"]["status"] == "operating"
    ]
    refs = set()
    for word in ["Meadowlark", "Antelope Butte", "Snowy Range", "White Pine", "Sleeping Giant"]:
        (shape,) = [
            sh.geometry.shape(x["geometry"])
            for x in features
            if (x["properties"].get("name") or "").startswith(word)
            and -112 < sh.geometry.shape(x["geometry"]).centroid.x < -104
            and 41 < sh.geometry.shape(x["geometry"]).centroid.y < 45
        ]
        try:
            lots = get(w, bounds=shape.buffer(0.0001).bounds)
            sampled = 0
            matches = 0
            for attr, g in lots:
                if not shape.intersects(g):
                    continue
                sampled += 1
                who, addr = identity(attr)
                if any(word.upper().split()[0] in person.upper() for person in who):
                    refs.update(x for x in (*who, addr) if x)
                    matches += 1
            doc["operating"][word] = dict(
                shape=shape.geom_type, sampled=sampled, possible_operator=matches
            )
        except Exception as ex:
            doc["operating"][word] = dict(shape=shape.geom_type, unresolved=type(ex).__name__)
    save(OUT / "references.json", doc)
    print(doc, flush=True)
    return (
        irs,
        refs,
        sh.STRtree(
            [
                transform(edge.xy, sh.make_valid(sh.geometry.shape(x["geometry"])))
                for x in features
                if -113 < sh.geometry.shape(x["geometry"]).centroid.x < -103
                and 40 < sh.geometry.shape(x["geometry"]).centroid.y < 46
            ]
        ),
    )


def pid(attr):
    k = str(attr["parcelnb"] or "").strip()
    return k if re.fullmatch(r"\d{9}|\d{14}", k) and len(set(k)) > 1 else None


def parcels():
    from urllib.parse import urlparse

    nw.W = W
    w = nw.folder("intersections")
    groups = defaultdict(dict)
    for r in pool():
        uid = r["id"]
        k = uid.split(".")[0]
        if (w / uid).exists():
            continue
        p = route(k, r["line"])
        groups[k][uid] = p
    for k, lines in groups.items():
        bounds = transform(edge.ll, sh.union_all(list(lines.values())).envelope.buffer(10)).bounds
        try:
            rows = get(w, bounds=bounds, fields="FID,parcelnb,jurisdicti")
        except Exception as ex:
            if "transfer limit" in str(ex) and len(lines) > 1:
                for uid, line in lines.items():
                    single(w, uid, line)
            else:
                for uid in lines:
                    save(
                        w / uid,
                        dict(
                            reason="pending_retry (" + urlparse(URL).hostname + ")",
                            error=type(ex).__name__,
                        ),
                    )
            continue
        contacts(w, lines, rows)


def single(w, uid, line):
    try:
        rows = get(
            w, bounds=transform(edge.ll, line.buffer(10)).bounds, fields="FID,parcelnb,jurisdicti"
        )
    except Exception as e:
        save(w / uid, dict(reason="pending_retry (services3.arcgis.com)", error=type(e).__name__))
        return
    contacts(w, {uid: line}, rows)


def contacts(w, lines, rows):
    shapes = [edge.polygon(transform(edge.xy, g)) for attr, g in rows]
    tree = sh.STRtree(shapes)
    cache = {}
    for uid, line in lines.items():
        hits = []
        for j in tree.query(line, predicate="intersects"):
            attr, g = rows[j]
            p = shapes[j]
            share = p.intersection(line).length / line.length
            base = p.covers(sh.Point(line.coords[-1]))
            key = pid(attr)
            record = dict(lot=key, share=share, base=base, anchor=base or share >= 0.5)
            if not key:
                record.update(reason="no usable parcel ID")
            if key and record["anchor"]:
                if j not in cache:
                    cache[j] = {name: gap(t, p) for name, t in maps().items() if name != "public"}
                gaps = cache[j]
                record.update(
                    gaps_m=gaps,
                    reason="contact" if min(gaps.values()) <= 5 else "over 5 m from eligible land",
                )
                if not (w / ("geo-" + key)).exists():
                    save(w / ("geo-" + key), sh.geometry.mapping(g))
            hits.append(record)
        reason = (
            "parcel contact"
            if any(x.get("reason") == "contact" for x in hits)
            else "no eligible edge" if hits else "no parcel geometry"
        )
        save(w / uid, dict(reason=reason, hits=hits))
    print(len(lines), "routes", len(shapes), "parcel shapes", flush=True)


def previous_blocks():
    lots = read(reg.a.OUT / "rule10.json")["lots"]
    return {k: r["openskimap"] for k, r in lots.items() if len(k) == 14 and r["openskimap"]["within_5m"]}


@lru_cache(None)
def tribal():
    region = transform(edge.ll, sh.from_wkb(read(WY / "WY.region")["region"])).envelope
    with reg.a.fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        return [
            (f.properties["GEOID"], transform(edge.xy, sh.make_valid(sh.geometry.shape(f.geometry))))
            for f in src
            if f.geometry and sh.geometry.shape(f.geometry).intersects(region)
        ]


def lot_info(attr, g, block):
    import snowrecon_us72 as cats
    from snowrecon_dd_west import classify

    k = pid(attr)
    names, unit = identity(attr)
    irs, refs, ski = references()
    p = edge.polygon(transform(edge.xy, g))
    dist = gap(ski, p)
    linked = any(z in refs for z in (*names, unit) if z)
    match = next((name for name, index in irs.items() if cats.matches(index, names, unit)), None)
    status = gate.land_status(
        inside=dist <= 5 or k in previous_blocks(), near=dist <= 20000 or linked, irs_category=match
    )
    public = any(PUBLIC.search(z) for z in names)
    tribal_area = {key: p.intersection(t).area for key, t in tribal() if t.intersects(p)}
    value = attr.get("actualvalu")
    return dict(
        classification=classify(" ".join(names)) if names else "unknown",
        block=block,
        public=public,
        tribal_m2=tribal_area,
        area_m2=p.area,
        whole=gate.site_fit(g),
        operating_m=dist,
        linked=linked,
        irs=match or "no match",
        rule10=status,
        high_value=None if value is None else float(value) >= 1000000,
        improved="unknown",
        zoning="unknown",
        subdivision="unknown",
    )


def edges(g):
    from snowrecon_inholdings70 import m

    p = edge.polygon(transform(edge.xy, g))
    pad = reg.a.clip(maps()["public"], p)
    parts = v.agency(
        W / "details", g.envelope.buffer(0.001).bounds, hashlib.sha256(g.wkb).hexdigest()[:16]
    )
    sma = transform(edge.xy, sh.union_all([s for _, s in parts]))
    layers = {}
    for name, layer in [("pad", pad), ("sma", sma)]:
        cut = p.intersection(layer)
        layers[name] = dict(**c.depth(p, layer), width_m=m.width(cut) if cut.area else 0)
    rem = p.difference(pad).difference(sma)
    distances = {}
    for mgr, code in [("USFS", "USFS"), ("BLM", "BLM"), ("SLB", "ST")]:
        land = transform(edge.xy, sh.union_all([s for name, s in parts if name == code]))
        distances[mgr] = dict(
            pad_m=gap(maps()[mgr], p), sma_m=land.distance(p) if not land.is_empty else None
        )
    ok = any(d["pad_m"] <= 5 and d["sma_m"] is not None and d["sma_m"] <= 5 for d in distances.values())
    reason = (
        "boundary review"
        if not rem.area or any(max(x["depth_m"], x["width_m"]) > 5 for x in layers.values())
        else "edge unresolved" if not ok else "eligible"
    )
    return dict(layers=layers, edge=distances, remainder_m2=rem.area, reason=reason), transform(
        edge.ll, rem
    )


def details():
    nw.W = W
    w = nw.folder("details")
    roots = set()
    for r in pool():
        path = W / "intersections" / r["id"]
        if path.exists():
            roots.update(x["lot"] for x in read(path).get("hits", []) if x.get("reason") == "contact")
    print("roots", len(roots), flush=True)

    def inspect(k):
        path = w / k
        if path.exists():
            return
        g = sh.geometry.shape(read(W / "intersections" / ("geo-" + k)))
        try:
            rows = get(w, where="parcelnb='" + k + "'")
            match = [attr for attr, geom in rows if geom.equals(g)]
            if len(match) != 1:
                save(path, dict(reason="ambiguous geometry", matches=len(match), whole=gate.site_fit(g)))
                return
            attr = match[0]
            names, _ = identity(attr)
            row = lot_info(attr, g, 1 if names else None)
            if row["rule10"] == gate.EXCLUDED:
                row["reason"] = gate.EXCLUDED
            elif row["public"]:
                row["reason"] = "public record"
            elif not names:
                row["reason"] = "ownership unverified"
            elif row["tribal_m2"]:
                row["reason"] = "tribal boundary review"
            else:
                row2, rem = edges(g)
                row.update(row2)
                if rem.area:
                    row["fit"] = gate.site_fit(rem)
                if row["reason"] == "eligible":
                    save(w / ("cut-" + k), sh.geometry.mapping(rem))
            print(k, row["reason"], row["whole"]["status"], flush=True)
            save(path, row)
        except Exception as ex:
            print(k, type(ex).__name__, flush=True)
            raise

    from concurrent.futures import ThreadPoolExecutor

    if roots - set(checks()):
        references()
        maps()
        tribal()
        with ThreadPoolExecutor(3) as workers:
            list(workers.map(inspect, sorted(roots)))


def checks():
    return {p.name: read(p) for p in sorted((W / "details").glob("[0-9]*"))}


def rings():
    """A held anchor cannot lend its upper terrain to any adjoining combination."""
    nw.W = W
    w = nw.folder("rings")
    for root, r in checks().items():
        if (w / root).exists() or r["reason"] not in ("boundary review", "edge unresolved", "eligible"):
            continue
        todo = {root: sh.geometry.shape(read(W / "intersections" / ("geo-" + root)))}
        contacts = {}
        graph = {}
        blocks = {}
        cuts = {}
        held = {}
        for level in range(5):
            for key, g in list(todo.items()):
                if key in contacts:
                    continue
                p = transform(edge.xy, g)
                rows = get(w, bounds=transform(edge.ll, p.buffer(6)).bounds)
                (a0,) = [a for a, h in rows if pid(a) == key and h.equals(g)]
                token = identity(a0)[0]
                assert token
                contacts[key] = []
                graph.setdefault(key, set())
                blocks[key] = 1
                for attr, h in rows:
                    j = pid(attr)
                    if j == key and h.equals(g):
                        continue
                    q = transform(edge.xy, h)
                    distance = p.distance(q)
                    if distance > 5:
                        continue
                    shared = p.boundary.intersection(q.boundary).length
                    same = identity(attr)[0] == token
                    contacts[key].append(dict(lot=j, gap_m=distance, edge_m=shared, same=same))
                    if not (j and same and shared > 0 and level < 4 and r["reason"] == "eligible"):
                        continue
                    graph.setdefault(j, set()).add(key)
                    graph[key].add(j)
                    blocks[j] = 1
                    if j in todo:
                        continue
                    todo[j] = h
                    if r["reason"] == "eligible":
                        check, cut = edges(h)
                        check.update(lot_info(attr, h, 1))
                        held[j] = check
                        if cut.area:
                            cuts[j] = cut
        layouts = {}
        if r["reason"] == "eligible":
            cuts[root] = sh.geometry.shape(read(W / "details" / ("cut-" + root)))
            for group in gate.same_owner(graph, blocks, [root]):
                name = "+".join(group)
                if any(held[k]["reason"] == "boundary review" for k in group if k != root):
                    layouts[name] = dict(status="boundary review")
                    continue
                site = sh.union_all([cuts[k] for k in group])
                fit = gate.site_fit(site)
                layouts[name] = dict(
                    fit=fit,
                    status=fit["status"],
                    rule10=[(held[k] if k != root else r)["rule10"] for k in group],
                )
                save(w / ("site-" + name), sh.geometry.mapping(site))
        save(w / root, dict(adjoining=contacts, additional=held, layouts=layouts))
        print(root, len(contacts), len(layouts), flush=True)


def evidence():
    import snowrecon_rank66 as lane
    from snowrecon_inholdings70 import n

    geo = {f.name[4:]: sh.geometry.shape(read(f)) for f in (W / "intersections").glob("geo-*")}
    geo.update({f.name[5:]: sh.geometry.shape(read(f)) for f in (W / "rings").glob("site-*")})
    lane.W = W / "ski"
    lane.config()
    todo = {k: g for k, g in geo.items() if not (lane.h.folder(k) / "footprint").exists()}
    if todo:
        lane.footprints(todo)
    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in geo.items()]
    travel = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    save(
        W / "evidence",
        {
            k: dict(getting_there_km=n.travel(travel, k), terrain=read(lane.h.folder(k) / "footprint"))
            for k in geo
        },
    )


def catalog():
    nw.W = W / "native"
    for k, r in checks().items():
        if r["reason"] != "eligible":
            continue
        for name, d in read(W / "rings" / k)["layouts"].items():
            if d["status"] == "qualified" and not (nw.W / name / "dem").exists():
                catalog_one(name, read(W / "rings" / ("site-" + name)))


def catalog_one(k, geo):
    w = nw.folder(k)
    save(w / "geo", {k: geo})
    if not (w / "dem").exists():
        g = sh.geometry.shape(geo)
        data = nw.fetch(
            w,
            nw.TNM,
            dict(
                bbox=",".join(map(str, g.buffer(0.003).bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
        assert data["total"] == len(data["items"])
        save(w / "catalog", data)
        data["items"] = [x for x in data["items"] if "WY_SouthCentral_2020_D20" in x["downloadURL"]]
        assert data["items"]
        save(w / "dem", data)
    print(k, [x["downloadURL"].split("/")[-1] for x in read(w / "dem")["items"]], flush=True)


def native():
    nw.W = W / "native"
    paths = sorted(nw.W.glob("*/dem"))
    assert len(paths) <= 15
    for p in paths:
        w = p.parent
        k = w.name
        if (w / "result").exists():
            continue
        g = nw.geometry(w)[k]
        proofs = []
        for item in read(p)["items"]:
            path = nw.tile(k, item)
            proof = read(path.with_suffix(".proof"))
            assert proof["native"] == proof["verified"]
            proofs.append(proof)
        assert proofs
        z, t, meta = nw.grid(w, {k: g})
        roads = nw.n.roads(g, g.centroid.x)
        if roads is None:
            print(k, "missing roads", flush=True)
            continue
        result = nw.measure(w, k, g, z, t, roads)
        assert result["fit"]["floor_m"] == gate.site_fit(g)["floor_m"]
        save(w / "result", dict(tiles=proofs, grid=meta, measurement=result))
        print(
            k,
            result["status"],
            result.get("assessment"),
            result.get("return_m"),
            result["missing"],
            flush=True,
        )


def zoning():
    nw.W = W
    w = nw.folder("zoning")
    for county in ["Albany", "Carbon"]:
        d = nw.fetch(
            w,
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=f'"{county} County" Wyoming zoning type:"Feature Service"', num=100, f="json"),
        )
        print(
            county,
            d["total"],
            [(r["title"], r.get("url")) for r in d["results"] if "zon" in r["title"].lower()][:10],
        )
        save(
            w / county,
            [
                dict(title=r["title"], url=r.get("url"))
                for r in d["results"]
                if "zon" in r["title"].lower()
            ],
        )


def zone_checks():
    nw.W = W
    w = nw.folder("zoning")
    url = read(w / "Carbon")[0]["url"] + "/0"
    doc = dict(
        source=url,
        Albany="unknown • no zoning service found by county and state in ArcGIS search",
        Carbon={},
    )
    for f in sorted((W / "rings").glob("site-*")):
        k = f.name[5:]
        if not k.startswith(("19", "20")):
            continue
        g = sh.geometry.shape(read(f))
        result = nw.fetch(
            w,
            url + "/query",
            dict(
                f="json",
                geometry=",".join(map(str, g.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields="ZONE",
                where="1=1",
            ),
        )
        assert not result.get("exceededTransferLimit")
        doc["Carbon"][k] = sorted(
            set(x["attributes"]["ZONE"] for x in result["features"] if x["attributes"]["ZONE"])
        )
        print(k, doc["Carbon"][k], flush=True)
    save(W / "zones", doc)


def handoff():
    import snowrecon_sale_title as sales
    from snowrecon_easement_wa import NCED

    nw.W = W
    w = nw.folder("handoff")
    sites = [
        dict(id=p.name[5:], geometry=read(p), state="WY", lots=p.name[5:].split("+"))
        for p in sorted((W / "rings").glob("site-*"))
    ]
    archive = edge.mt.CACHE / "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    _, _, raw, _ = edge.pyogrio.raw.read(
        f"/vsizip/{archive}/PADUS4_0_StateWY.gdb", layer="PADUS4_0Easement_State_WY", columns=[]
    )
    tree = sh.STRtree(sh.make_valid(sh.from_wkb(raw)))
    _, matched = sales.sales(sites)
    out = {}
    for s in sites:
        k = s["id"]
        g = sh.geometry.shape(s["geometry"])
        p = transform(edge.xy, g)
        listing = matched[k]
        pad = p.intersection(reg.a.clip(tree, p))
        row = dict(
            pad_easement_m2=pad.area,
            listing_points_inside=listing["listed_count"],
            listing_points_250m=len(listing["matches"]),
            date=listing["checked_on"],
        )
        if (W / "native" / k / "result").exists() and read(W / "native" / k / "result")["measurement"][
            "assessment"
        ] == "pass":
            for layer, url, fields in [
                ("nced", NCED, "eholdtype"),
                ("acquisition", sales.MLRS, "OBJECTID"),
            ]:
                try:
                    rows = list(nw.query(w, url, fields, bounds=g.bounds))
                    q = transform(edge.xy, sh.union_all([h for _, h in rows]))
                    row[layer] = dict(url=url, features=len(rows), overlap_m2=q.intersection(p).area)
                    if layer == "nced":
                        routes = read(W / "native" / k / "result")["measurement"]["routes"]
                        row["route_easement_m"] = {}
                        for name, vv in routes.items():
                            line = transform(edge.xy, sh.LineString(vv["line"]["polyline"]))
                            row["route_easement_m"][name] = dict(
                                total=line.length,
                                pad=line.intersection(pad).length,
                                nced=line.intersection(q).length,
                            )
                        row["map"] = {
                            name: sh.geometry.mapping(geom.simplify(3))
                            for name, geom in [("site", p), ("pad", pad), ("nced", p.intersection(q))]
                        }
                except Exception as ex:
                    row[layer] = dict(url=url, error=type(ex).__name__, status="unknown")
        out[k] = row
        print(k, row["pad_easement_m2"], flush=True)
    save(W / "handoff.json", out)


def meter():
    runs = {}
    for p in [W / "outer-halo0.log", *sorted(WY.glob("*.log"))]:
        entries = list(map(json.loads, p.read_text().splitlines()))
        runs[p.stem] = dict(bytes=sum(x["bytes"] for x in entries), requests=entries)
    for p in sorted([*W.glob("*/log"), *W.glob("native/*/log")]):
        runs[str(p.parent.relative_to(W))] = nw.logs(p.parent)
    for r in runs.values():
        r["minimum"] = min(min(x["before"], x["after"]) for x in r["requests"])
        assert r["minimum"] >= 5 * 2**30 and r["bytes"] <= 2**31
    samples = {
        k: list(map(int, (p / "disk").read_text().splitlines())) for k, p in [("seams", W), ("wy", WY)]
    }
    assert all(min(values) >= 5 * 2**30 for values in samples.values())
    save(OUT / "meter.json", dict(runs=runs, disk=samples))
    print(
        "bytes",
        sum(r["bytes"] for r in runs.values()),
        "min",
        min(r["minimum"] for r in runs.values()),
        "max",
        max(r["bytes"] for r in runs.values()),
    )


def result(k, fit, land, lots):
    item = read(W / "native" / k / "result")
    r = item["measurement"]
    assert r["missing"] == 0 and r["status"] == "measured"
    g = r["gates"]
    inputs = dict(
        drop=r["relief_m"],
        steep_sustained=not g["steep"]["pass"],
        road_m=r["road_m"],
        return_15_25_m=r["return_m"],
        transport=bool(g["transport"]["value"]),
        vert_above_floor_m=r["vertical_m"],
        ski_ac_above_floor=g["floor"]["ski_ac"],
        models={gate.us.CFG["active"]: dict(days_without_refill=r["days"])},
    )
    assert gate.us.evaluate(inputs)["gates"] == g
    item["decision"] = gate.decision(
        inputs,
        fit,
        native_verified=True,
        lots=lots,
        cat_clear=r["routes"]["cat"]["clear"],
        descent_clear=r["routes"]["return"]["clear"],
        land=land,
    )
    return item


def cases():
    lots = checks()
    zones = read(W / "zones")
    evidence = read(W / "evidence")
    layouts = {}
    rings = {}
    native_rows = {}
    near = read(DOC.parent / "ranges79/cards.json")["near"]
    for k, r in lots.items():
        r.pop("block", None)
        r.update(evidence[k])
        if r["terrain"]["inside"] or r["terrain"]["distance_m"] <= 5:
            r["rule10"] = gate.EXCLUDED
        elif r["terrain"]["distance_m"] <= 20000:
            r["rule10"] = "operating land review"
        for field in ["whole", "fit"]:
            fit = r.get(field)
            if (
                fit
                and fit["status"] == "floor_near_miss"
                and not (r.get("fit") and field == "whole" and fit == r["fit"])
            ):
                near["WY/" + k + "/" + field] = dict(fit=fit, status=fit["status"], rank=None)
        if r["reason"] in ("eligible", "boundary review", "edge unresolved"):
            ring = read(W / "rings" / k)
            layouts.update(ring.pop("layouts"))
            rings[k] = ring
    for key, d in sorted(layouts.items()):
        if "fit" not in d:
            continue
        d.update(evidence[key], public_checks=read(W / "handoff.json")[key])
        ids = key.split("+")
        root = next(k for k in ids if k in rings)
        members = [lots[k] if k in lots else rings[root]["additional"][k] for k in ids]
        statuses = [x["rule10"] for x in members]
        land = gate.land_status(
            inside=gate.EXCLUDED in statuses or d["terrain"]["distance_m"] <= 5,
            near="operating land review" in statuses or d["terrain"]["distance_m"] <= 20000,
        )
        d.update(
            rule10=land,
            classification=members[0]["classification"],
            high_value=any(x["high_value"] for x in members),
            improvements="unknown",
            deed_limits="unknown",
            exchange="unknown",
            easement=(
                "mapped overlap • terms unknown" if d["public_checks"]["pad_easement_m2"] else "unknown"
            ),
            winter_access="unknown",
            legal_access="unknown",
            sale="unknown",
            zoning_envelope=zones["Carbon"].get(key) or "unknown",
        )
        if d["status"] == "floor_near_miss":
            near.pop("WY/" + key + "/fit", None)
            near["WY/" + key + "/layout"] = dict(fit=d["fit"], rank=None, status=d["status"])
        else:
            assert d["status"] == "qualified"
            item = result(key, d["fit"], land, [x["layers"] for x in members])
            native_rows[key] = item
            d.update(status=item["decision"], lidar=item["measurement"])
            if d["status"] == "review":
                d["survey_lines"] = {
                    name: list(transform(edge.xy, sh.LineString(vv["line"]["polyline"])).coords)
                    for name, vv in d["lidar"]["routes"].items()
                }
                d["hold"] = (
                    "Mapped easement covers the return. Recorded terms, resort affiliation and winter access unresolved."
                )
            assert d["status"] != "pass"
    save(OUT / "native.json", native_rows)
    save(
        OUT / "land.json",
        dict(
            source=URL, zoning=zones, lots=lots, rings=rings, layouts=layouts, blocked=previous_blocks()
        ),
    )
    return lots, layouts, near


def corridors():
    windows = {}
    ranked = defaultdict(list)
    for k, j in read(WY / "jobs").items():
        p = WY / "windows" / k
        if not p.exists():
            windows[k] = dict(status="pending • disk backup", terminals=0)
            continue
        d = read(p)
        windows[k] = dict(cells=d["cells"], missing=1440000 - d["cells"], terminals=len(d["paths"]))
        ranked[j["region"]].extend(read(WY / "ranked" / k))
    save(OUT / "coverage.json", windows)
    t = dict(tribal())["4610R"]
    sh.prepare(t)
    for region in NAMES:
        rows = sorted(ranked[region], key=lambda r: (-r["rank_m"], r["id"]))
        for i, r in enumerate(rows, 1):
            r["ordinal"] = i
            if r["reason"] == "parcel check":
                x = read(W / "intersections" / r["id"])
                r["land"] = x["reason"]
                r["intersections"] = x.get("hits", [])
                r["anchors"] = sorted(
                    {a["lot"] for a in r["intersections"] if a.get("reason") == "contact"}
                )
                line = route(r["id"].split(".")[0], r["line"])
                r["reservation_m"] = (
                    line.length
                    if t.covers(line)
                    else t.intersection(line).length if t.intersects(line) else 0
                )
            else:
                r["land"] = r["reason"]
        yield region, rows


def publish():
    lots, layouts, near = cases()
    stats = {}
    sample = []
    all_paths = []
    for region, rows in corridors():
        all_paths.extend(rows)
        anchors = set()
        shown = 0
        for r in rows:
            ids = set(r.get("anchors", []))
            if ids - anchors or shown < 5 and not r["land"].startswith(("Teton", "#568")):
                selected = dict(r)
                selected["path"] = list(
                    transform(edge.ll, route(r["id"].split(".")[0], selected.pop("line"))).coords
                )
                sample.append(selected)
                shown += 1
            anchors.update(ids)
        eligible = {k for k in anchors if lots[k]["reason"] == "eligible"}
        groups = {k: x for k, x in layouts.items() if set(k.split("+")) & eligible}
        stats[region] = dict(
            kept=len(rows),
            counts=Counter(r["land"] for r in rows),
            checked=sum(r["reason"] == "parcel check" for r in rows),
            parcels=len(anchors),
            private=len(eligible),
            blocks=sum("fit" in x for x in groups.values()),
            measured=sum("lidar" in x for x in groups.values()),
        )
    assert set(lots) == {k for r in sample for k in r.get("anchors", [])}
    focus = {k for k, x in layouts.items() if x["status"] == "review"}
    sample.sort(
        key=lambda r: (
            any(lots[k]["rule10"] == gate.EXCLUDED for k in r.get("anchors", [])),
            not bool(set(r.get("anchors", [])) & focus),
        )
    )
    with (OUT / "paths.jsonl.gz").open("wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as out:
        for r in all_paths:
            out.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
    save(
        DOC / "cards.json",
        dict(
            rows=sample,
            stats=stats,
            near=near,
            lots=lots,
            layouts=layouts,
            seams=read(OUT / "seams.json"),
            blocked=previous_blocks(),
        ),
    )
    save(OUT / "summary.json", dict(stats=stats, near=near, candidates=[]))
    print(stats, len(near), len(sample), Counter(r["status"] for r in layouts.values()))
    meter()


if __name__ == "__main__":
    import argparse

    actions = [
        controls,
        seams,
        close,
        sources,
        plan,
        run,
        shortlist,
        parcels,
        details,
        rings,
        evidence,
        zoning,
        zone_checks,
        catalog,
        native,
        handoff,
        publish,
    ]
    steps = {fn.__name__: fn for fn in actions}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", nargs="+", choices=steps)
    for name in parser.parse_args().steps:
        steps[name]()
