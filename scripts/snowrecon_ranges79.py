"""Deep eastern Oregon review and seam replay using #576 and #578."""

from pathlib import Path
import json, gzip, subprocess, re
from collections import Counter, defaultdict
from functools import partial
from unittest.mock import patch
import snowrecon_windows76 as v
from snowrecon_windows76 import a, c, gate, read, save, sh, transform, ROOT, cal, nw

W = Path("/tmp/sr79a")
OUT = ROOT / "data/snowrecon_us_ranges79"
DOC = ROOT / "docs/snowrecon_us/ranges79"
PIN = "0f2389d893f123a1e45748615636cd33c1629d4e"


def controls():
    import census

    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    W.mkdir(exist_ok=True)
    assert (
        subprocess.check_output(["git", "show", PIN + ":scripts/snowrecon_search_gate2.py"])
        == Path(gate.__file__).read_bytes()
    )
    matches = []
    files = 0
    for name in subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", "69ff02e6"], text=True
    ).splitlines():
        if not re.search(r"\.(geojson|json|jsonl)(\.gz)?$", name) or not name.startswith(
            ("docs/snowrecon", "data/snowrecon", "data/gate")
        ):
            continue
        files += 1
        b = gzip.open(name).read() if name.endswith(".gz") else Path(name).read_bytes()
        if all(
            x in b for x in (b'"steep"', b'"intermediate"', b'"transport"', b'"capacity"', b'"margin"')
        ):
            for line in (b.splitlines() if ".jsonl" in name else [b]):
                matches.extend([[name, *r] for r in census.walk(json.loads(line), [])])
    prior = read(ROOT / "data/gate76d/comparison.json")["records"]
    checked = {(x["source"], tuple(x["path"]), x["gate"], x["shortfall_m"]) for x in prior}
    extra = [m for m in matches if (m[0], tuple(m[1]), *m[2:]) not in checked]
    print(files, len(matches), Counter(m[0] for m in matches), len(extra), flush=True)
    save(W / "extra", extra)
    with patch.object(a, "OUT", W), patch.object(a, "PIN", PIN), patch.object(
        gate, "decision", partial(gate.decision, discretion_with_steep_review=True)
    ):
        a.controls()
    save(
        W / "comparison",
        dict(
            files=files, matches=len(matches), sources=Counter(m[0] for m in matches), extra=len(extra)
        ),
    )


def plan():
    assert read(W / "comparison")["extra"] == 0
    jobs = {}
    before = read(v.OUT / "cores.json")
    old = read(a.OUT / "gaps.json")
    ids = [k for k, r in old.items() if r["read_core"]] + [
        k for k, r in before.items() if r["cells"] and r["cells"] < 1440000
    ]
    for key in ids:
        x, y = map(int, key.split("_"))
        box = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
        ll = transform(cal.edge.ll, box.buffer(3300).envelope)
        base = before[key] if key in before else read(a.W / "windows" / key)
        jobs[key] = dict(
            region="outer-halo",
            tiles=sorted(cal.edge.terrain_files(ll)),
            boxes=ll.bounds,
            previous=base["cells"],
            source="578" if key in before else "572",
        )
    assert len(jobs) == 406
    save(W / "jobs", jobs)


v.W = W
RANGES = ["Wallowas", "Elkhorns", "Blue", "Steens"]


def rank(final=True):
    from affine import Affine
    import snowrecon_return_cascades as prev

    prior, tree = prev.ledger()
    counties = a.counties()
    selected = {r["id"] for doc in [a.DOC, v.DOC] for r in read(doc / "cards.json")["rows"]}
    pool = defaultdict(list)
    replaced = set()
    if final:
        for k in read(W / "jobs"):
            d = read(W / "windows" / k)
            replaced.add(k)
            for r in d["paths"]:
                if r["state"] == "eor":
                    pool[k].append(r)
    for folder in [a.OUT, v.OUT]:
        with gzip.open(folder / "paths.jsonl.gz") as f:
            for line in f:
                r = json.loads(line)
                k = r["id"].split(".")[0]
                if k not in replaced and r["state"] == "eor":
                    pool[k].append(r)
    stats = {s: Counter() for s in RANGES}
    top = []
    ledger = []
    calibration = read(a.OUT / "controls.json")["corridor"]["calibration"]
    for r in sorted(
        (r for group in pool.values() for r in group),
        key=lambda r: (-r["drop_m"], -r["upper_m"], r["id"]),
    ):
        k = r["id"].split(".")[0]
        x, y = map(int, k.split("_"))
        t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
        trace = sh.LineString(gate.rt.coords(t, cal.np.asarray(r["line"]), (1800, 1800))).simplify(0)
        county = next(c for c, g in counties.items() if g.covers(sh.Point(trace.coords[-1])))
        s = next(group for group, codes in v.ranges().items() if county in codes)
        line = transform(cal.edge.ll, trace)
        citations = sorted(prior[j] for j in tree.query(line, predicate="covered_by"))
        counts = stats[s]
        counts["total"] += 1
        status = (
            "earlier review"
            if r["id"] in selected
            else "cited" if citations else "checked" if counts["checked"] < 40 else "lower ranked"
        )
        counts[status] += 1
        r.update(
            gate.shortlist(r["drop_m"], calibration),
            county=county,
            region=s,
            prior=citations,
            ordinal=counts["total"],
            selection=status,
        )
        ledger.append(r)
        if status == "checked":
            top.append(
                dict(
                    type="Feature",
                    geometry=sh.geometry.mapping(line),
                    properties={k: v for k, v in r.items() if k != "line"},
                )
            )
    if final:
        with gzip.GzipFile(filename=str(OUT / "ranked.jsonl.gz"), mode="wb", mtime=0) as f:
            for r in ledger:
                f.write(json.dumps(r, separators=(",", ":")).encode() + b"\n")
    save(W / "top", top)
    save(W / "stats", stats)
    print(stats, Counter(x["properties"]["county"] for x in top), flush=True)
    for code in {x["properties"]["county"] for x in top}:
        print(code, v.source(code))


def parcel_id(code, attr):
    field = v.source(code)[1]
    key = " ".join(str(attr[field] or "").split())
    if code == "41063":
        key = str(attr["OBJECTID"]) + "-" + key
    if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", key):
        return None
    return key


def fields(code):
    return ("OBJECTID," if code == "41063" else "") + v.source(code)[1]


def land():
    from urllib.parse import urlparse
    import hashlib

    w = W / "land"
    w.mkdir(exist_ok=True)
    nw.W = w
    rows = read(W / "top")
    tribal = a.tribal_coverage(rows)
    fee, _ = c.fees("OR")
    groups = defaultdict(dict)
    for r in rows:
        p = r["properties"]
        line = sh.geometry.shape(r["geometry"])
        groups[p["county"], round(line.centroid.x, 1), round(line.centroid.y, 1)][p["id"]] = line
    for (code, _, _), lines in groups.items():
        url, field = v.source(code)
        bounds = sh.union_all(list(lines.values())).envelope.buffer(0.0002).bounds
        key = hashlib.sha256(str(bounds).encode()).hexdigest()[:16]
        if all((w / uid).exists() and read(w / uid)["bounds_key"] == key for uid in lines):
            continue
        errors = {}
        try:
            parts = v.agency(w, bounds, key)
        except Exception as ex:
            errors["gis.blm.gov"] = type(ex).__name__ if not isinstance(ex, RuntimeError) else str(ex)
            parts = []
        sma = sh.union_all([g for name, g in parts])
        parcels = defaultdict(list)
        try:
            for attr, g in nw.query(w, url, fields(code), bounds=bounds):
                parcels[parcel_id(code, attr)].append(g)
        except Exception as ex:
            errors[urlparse(url).hostname] = (
                type(ex).__name__ if not isinstance(ex, RuntimeError) else str(ex)
            )
        geos = {k: sh.union_all(gs) for k, gs in parcels.items()}
        for uid, line in lines.items():
            q = transform(c.project, line)
            public = c.local(fee, q)
            hits = []
            geo = {}
            for k, g in geos.items():
                if not line.intersects(g):
                    continue
                lot = transform(c.project, g)
                share = lot.intersection(q).length / q.length
                base = lot.covers(sh.Point(q.coords[-1]))
                hits.append(dict(lot=k, share=share, base=base, eligible=base or share >= 0.5))
                if k:
                    geo[k] = sh.geometry.mapping(g)
            reason = (
                "pending_retry (" + ", ".join(errors) + ")"
                if errors
                else (
                    "tribal land"
                    if tribal[uid]
                    else (
                        "public corridor"
                        if public.covers(q) and sma.covers(line)
                        else (
                            "parcel review"
                            if any(x["eligible"] and x["lot"] for x in hits)
                            else "no identified anchor"
                        )
                    )
                )
            )
            save(w / ("geo-" + uid), geo)
            save(
                w / uid,
                dict(
                    url=url,
                    bounds_key=key,
                    errors=errors,
                    tribal=tribal[uid],
                    land=reason,
                    intersections=hits,
                    pad_uncovered_m=q.difference(public).length,
                    sma_uncovered_m=(
                        None
                        if "gis.blm.gov" in errors
                        else transform(c.project, line.difference(sma)).length
                    ),
                    sma=sorted({name for name, g in parts if g.intersects(line)}),
                ),
            )
            print(code, uid, reason, [x["lot"] for x in hits if x["eligible"]], flush=True)


def inspect_lot(g, fee, edge):
    from snowrecon_inholdings70 import m
    import hashlib

    key = hashlib.sha256(g.wkb).hexdigest()[:20]
    w = W / "land"
    path = w / ("boundary-" + key)
    if path.exists():
        return read(path)
    fwd, inv, _ = cal.n.w.projector(g.centroid.x)
    bounds = g.envelope.buffer(0.0003).bounds
    parts = v.agency(w, bounds, key)
    sma = transform(fwd, sh.union_all([s for name, s in parts]))
    fed = transform(fwd, sh.union_all([s for name, s in parts if name in ("BLM", "USFS")]))
    p = transform(fwd, g)
    q = transform(c.project, g)
    pad = transform(fwd, sh.clip_by_rect(transform(c.inverse, c.local(fee, q)), *bounds))
    layers = {}
    for name, layer in [("pad", pad), ("sma", sma)]:
        cut = p.intersection(layer)
        layers[name] = dict(**c.depth(p, layer), width_m=m.width(cut) if cut.area else 0)
    rem = p.difference(pad).difference(sma)
    fit = gate.site_fit(transform(inv, rem)) if rem.area else None
    hold = not rem.area or any(max(x["depth_m"], x["width_m"]) > 5 for x in layers.values())
    near = c.local(edge, q.buffer(20))
    r = dict(
        layers=layers,
        remainder_m2=rem.area,
        fit=fit,
        boundary_review=hold,
        whole=gate.site_fit(g),
        pad_gap_m=q.distance(near) if not near.is_empty else None,
        sma_gap_m=p.distance(fed) if not fed.is_empty else None,
        geometry=sh.geometry.mapping(transform(inv, rem)) if not hold else None,
    )
    save(path, r)
    return r


def anchors():
    w = W / "land"
    nw.W = w
    fee, edge = c.fees("OR")
    for f in read(W / "top"):
        p = f["properties"]
        uid = p["id"]
        code = p["county"]
        row = read(w / uid)
        if row["land"] != "parcel review":
            continue
        geo = read(w / ("geo-" + uid))
        for x in row["intersections"]:
            k = x["lot"]
            if not k or not x["eligible"]:
                continue
            file = w / ("anchor-" + code + "-" + k)
            if file.exists():
                continue
            g = sh.geometry.shape(geo[k])
            print(code, k, g.area, flush=True)
            r = inspect_lot(g, fee, edge)
            print(k, r["boundary_review"], r["fit"] and r["fit"]["status"], flush=True)
            save(file, r)


def catalog():
    nw.W = W / "native"
    for path in sorted((W / "land").glob("anchor-*")):
        r = read(path)
        if r["boundary_review"] or r["fit"]["status"] != "qualified":
            continue
        key = path.name[7:]
        w = nw.folder(key)
        save(w / "geo", {key: r["geometry"]})
        if not (w / "dem").exists():
            g = sh.geometry.shape(r["geometry"])
            d = nw.fetch(
                w,
                nw.TNM,
                dict(
                    bbox=",".join(map(str, g.buffer(0.003).bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                ),
            )
            save(w / "dem", d)
        print(key, [i["downloadURL"] for i in read(w / "dem")["items"]], flush=True)


def ids():
    w = W / "land"
    out = defaultdict(dict)
    for f in read(W / "top"):
        uid = f["properties"]["id"]
        code = f["properties"]["county"]
        row = read(w / uid)
        if row["land"] != "parcel review":
            continue
        for hit in row["intersections"]:
            if hit["eligible"] and hit["lot"]:
                k = hit["lot"]
                out[code][k] = sh.geometry.shape(read(w / ("geo-" + uid))[k])
    return out


def rings():
    from snowrecon_rank61 import norm, classify
    from urllib.parse import urlparse

    w = W / "land"
    nw.W = w
    fee, edge = c.fees("OR")
    for code, roots in ids().items():
        path = W / ("group-" + code)
        if path.exists() and set(read(path)["anchors"]) == set(roots):
            continue
        url, _ = v.source(code)
        owner = {"41025": "OWNER", "41023": "MNAM"}.get(code)
        query = fields(code) + ("," + owner if owner else "")
        lots = {}
        blocks = {}
        geos = dict(roots)
        checks = {}
        edges = defaultdict(dict)
        pending = {}
        frontier = list(roots)
        fwd, inv, _ = cal.n.w.projector(next(iter(roots.values())).centroid.x)
        for depth in range(5):
            new = set()
            for k in frontier:
                if k in checks:
                    continue
                g = geos[k]
                anchor = w / ("anchor-" + code + "-" + k)
                r = read(anchor) if anchor.exists() else inspect_lot(g, fee, edge)
                checks[k] = r
                if r["boundary_review"]:
                    continue
                p = transform(fwd, g)
                try:
                    rows = list(nw.query(w, url, query, bounds=transform(inv, p.buffer(6)).bounds))
                except Exception as ex:
                    pending[k] = dict(
                        land="pending_retry (" + urlparse(url).hostname + ")",
                        error=str(ex) if isinstance(ex, RuntimeError) else type(ex).__name__,
                    )
                    continue
                for attr, h in rows:
                    q = transform(fwd, h)
                    if q.distance(p) > 5:
                        continue
                    j = parcel_id(code, attr)
                    if not j:
                        raise ValueError("unidentified adjoining lot")
                    token = norm(attr.get(owner))
                    geos[j] = h
                    lots[j] = dict(
                        block=(
                            blocks.setdefault(token, len(blocks) + 1)
                            if token and token not in ("UNKNOWN", "REDACTED", "NONE")
                            else None
                        ),
                        classification=classify(token),
                        whole=gate.site_fit(h),
                    )
                    if j != k:
                        edges[k][j] = dict(
                            gap_m=q.distance(p), edge_m=q.boundary.intersection(p.boundary).length
                        )
                assert k in lots
                block = lots[k]["block"]
                if block:
                    new.update(
                        j
                        for j, e in edges[k].items()
                        if e["edge_m"] > 0 and lots[j]["block"] == block and j not in checks
                    )
                print(code, k, len(edges[k]), len(new), flush=True)
            frontier = sorted(new)
            if not frontier:
                break
        clipped = {
            k: sh.geometry.shape(r["geometry"])
            for k, r in checks.items()
            if r["geometry"] and k not in pending
        }
        adj = {
            k: {
                j
                for j, h in clipped.items()
                if j != k and h.boundary.intersection(g.boundary).length > 0
            }
            for k, g in clipped.items()
        }
        layouts = {}
        for group in gate.same_owner(
            adj, {k: r["block"] for k, r in lots.items()}, set(roots) & set(clipped)
        ):
            g = sh.union_all([clipped[k] for k in group])
            layouts["+".join(group)] = dict(geometry=sh.geometry.mapping(g), fit=gate.site_fit(g))
        save(
            path,
            dict(
                anchors=sorted(roots),
                lots=lots,
                checks=checks,
                edges=edges,
                pending=pending,
                layouts=layouts,
            ),
        )
        print(
            code,
            len(lots),
            len(layouts),
            Counter(x["fit"]["status"] for x in layouts.values()),
            flush=True,
        )


def native():
    nw.W = W / "native"
    for root in sorted(nw.W.glob("*/dem")):
        w = root.parent
        key = w.name
        g = sh.geometry.shape(read(w / "geo")[key])
        proofs = []
        for item in read(root)["items"]:
            tile = nw.tile(key, item)
            proof = read(tile.with_suffix(".proof"))
            assert proof["native"] == proof["verified"]
            proofs.append(proof)
        assert proofs
        z, t, meta = nw.grid(w, {key: g})
        roads = nw.n.roads(g, g.centroid.x)
        assert roads is not None
        result = nw.measure(w, key, g, z, t, roads)
        assert result["fit"]["floor_m"] == gate.site_fit(g)["floor_m"]
        save(w / "result", dict(tiles=proofs, grid=meta, measurement=result))
        print(
            key,
            result["status"],
            result.get("assessment"),
            result.get("return_m"),
            result["missing"],
            flush=True,
        )


def evidence():
    import snowrecon_rank66 as lane
    from snowrecon_inholdings70 import n

    roots = ids()
    areas = {}
    layouts = {}
    for code, geo in roots.items():
        d = read(W / ("group-" + code))
        for k, g in geo.items():
            areas[code + "-" + k] = g
        for k, r in d["checks"].items():
            if r["geometry"]:
                areas[code + "-cut-" + k] = sh.geometry.shape(r["geometry"])
        for k, r in d["layouts"].items():
            layouts[code + "-layout-" + k] = sh.geometry.shape(r["geometry"])
    lane.W = W / "ski"
    lane.config()
    todo = {k: g for k, g in areas.items() if not (lane.h.folder(k) / "footprint").exists()}
    if todo:
        lane.footprints(todo)
    ski = {k: read(lane.h.folder(k) / "footprint") for k in areas}
    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in {**areas, **layouts}.items()]
    travel = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    rows = {}
    for key, _, _, _ in items:
        pieces = (
            [ski[key]]
            if key in ski
            else [ski[key[:5] + "-cut-" + k] for k in key.split("-layout-")[1].split("+")]
        )
        distance = min(p["distance_m"] for p in pieces)
        rows[key] = dict(
            getting_there_km=n.travel(travel, key),
            operating_m=distance,
            rule10=gate.land_status(
                inside=any(p["inside"] for p in pieces) or distance == 0, near=distance <= 20000
            ),
        )
    save(W / "evidence", rows)
    print(len(rows), Counter(x["rule10"] for x in rows.values()))


def comparison():
    import census

    prior = read(ROOT / "data/gate76d/comparison.json")["records"]
    # The cross-state rows in #576 are the Montana MB lots and Shoshone ID lots.
    regional = [x for x in prior if re.search(r"/(?:wa|or)(?:/|-)", x["source"])]
    assert read(W / "comparison")["extra"] == 0
    replay = []
    for name in sorted({x["source"] for x in regional}):
        replay.extend([[name, *x] for x in census.walk(census.read(Path(name)), [])])
    assert len(replay) == len(regional)

    def inputs(path):
        if path == Path(".west/d76/matches"):
            return replay
        if path == Path(".west/d76/count"):
            return len({x["source"] for x in regional})
        return original(path)

    original = census.read
    with patch.object(census, "read", inputs), patch.object(census, "D", W):
        census.report()
    records = read(W / "comparison.json")["records"]
    assert all(x["hold"] for x in records)
    counts = Counter(
        x["source"].split("/")[-2] if "/west/" in x["source"] else Path(x["source"]).name[:2]
        for x in records
        if x["new"] == "discretion_with_steep_review"
    )
    d = read(W / "controls.json")
    save(
        OUT / "controls.json",
        dict(
            module=PIN,
            **read(W / "comparison"),
            wa=records,
            oregon_m1=counts["or"],
            washington_m1=counts["wa"],
            ranking=d["ranking"],
            floor_m=d["corridor"]["fit"]["floor_m"],
            inputs=d["lidar"]["inputs"]
        ),
    )


def inventory():
    jobs = read(W / "jobs")
    ledger = {}
    meters = {}
    with gzip.GzipFile(filename=str(OUT / "changes.jsonl.gz"), mode="wb", mtime=0) as archive:
        for label, keys in v.chunks():
            done = read(W / (label + ".done"))
            assert done["keys"] == keys and not done["failures"]
            logs = [json.loads(s) for s in (W / (label + ".log")).read_text().splitlines()]
            totals = Counter()
            for x in logs:
                totals[x["tile"]] += x["bytes"]
            assert sum(totals.values()) == done["bytes"]
            meters[label] = dict(
                bytes=done["bytes"],
                minimum=min(min(x["before"], x["after"]) for x in logs),
                tiles=totals,
            )
            for k in keys:
                j = jobs[k]
                base = a.W if j["source"] == "572" else Path("/tmp/sr76a")
                old = read(base / "windows" / k)
                new = read(W / "windows" / k)
                assert new["cells"] >= old["cells"] == j["previous"]
                changes = Counter()
                prev, cur = [{t["id"]: t for t in item["paths"]} for item in (old, new)]
                for uid in sorted(set(prev) | set(cur)):
                    if uid in prev and uid in cur and prev[uid] == cur[uid]:
                        continue
                    reason = (
                        "new terminal"
                        if uid not in prev
                        else (
                            "no longer a terminal after seam replay"
                            if uid not in cur
                            else "revised trace or measurements"
                        )
                    )
                    changes[reason] += 1
                    archive.write(
                        json.dumps(
                            dict(id=uid, reason=reason, before=prev.get(uid), after=cur.get(uid)),
                            separators=(",", ":"),
                        ).encode()
                        + b"\n"
                    )
                ledger[k] = dict(
                    source=j["source"],
                    batch=label,
                    tiles=j["tiles"],
                    before=j["previous"],
                    after=new["cells"],
                    missing=1440000 - new["cells"],
                    changes=changes,
                )
    save(OUT / "seams.json", ledger)
    for w in [W / "land", *sorted(p for p in (W / "native").iterdir() if p.is_dir())]:
        log = nw.logs(w)
        meters[w.name] = dict(
            bytes=log["bytes"],
            minimum=min(min(x["before"], x["after"]) for x in log["requests"]),
            requests=log["requests"],
        )
    disk = list(map(int, (W / "disk").read_text().split()))
    minimum = min(min(disk), min(x["minimum"] for x in meters.values()))
    assert minimum >= 5 * 2**30 and max(x["bytes"] for x in meters.values()) <= 2**31
    save(OUT / "meter.json", dict(minimum=minimum, checks=len(disk), runs=meters))
    print("disk", minimum, "checks", len(disk))


def candidate(*, m1, native, fit, blocks, layers, cat, descent, land, step, travel, handoff):
    return bool(
        m1 == "discretion_with_steep_review"
        and native
        and gate.floor_status(fit) == "qualified"
        and 1 <= len(blocks) <= 5
        and all(blocks)
        and len(set(blocks)) == 1
        and len(layers) == len(blocks)
        and all(
            {"pad", "sma"} <= set(x) and all(max(r["depth_m"], r["width_m"]) <= 5 for r in x.values())
            for x in layers
        )
        and cat
        and descent
        and (land == "clear" or (land == "unresolved" and step.strip()))
        and all(
            travel.get(k) is not None
            for k in ["strip", "public", "airline", "major", "town", "city50k", "city100k"]
        )
        and handoff
    )


def publish():
    travel = read(W / "evidence")
    stats = read(W / "stats")
    near = read(v.DOC / "cards.json")["near"]
    cases = {}
    handoff = {}
    native_rows = {}
    for code in ids():
        d = read(W / ("group-" + code))
        for k, r in d["lots"].items():
            if k not in d["checks"] and r["whole"]["status"] == "floor_near_miss":
                near[code + "/" + k + "/neighbour"] = dict(
                    fit=r["whole"], status="floor_near_miss", rank=None, region=c.old.NAMES[code]
                )
        for k, r in d["checks"].items():
            r.pop("geometry")
            r.update(travel[code + "-" + k] if k in d["anchors"] else travel.get(code + "-cut-" + k, {}))
            fit = r["fit"]
            if fit and fit["status"] == "floor_near_miss":
                near[code + "/" + k + "/remainder"] = dict(
                    fit=fit, status="floor_near_miss", rank=None, region=c.old.NAMES[code]
                )
        for k, r in d["layouts"].items():
            r.pop("geometry")
            r.update(travel[code + "-layout-" + k])
            r["status"] = r["fit"]["status"]
            if r["status"] != "qualified":
                continue
            item = read(W / "native" / (code + "-" + k) / "result")
            native_rows[k] = item
            raw = item["measurement"]
            g = raw["gates"]
            assert raw["status"] == "measured" and raw["missing"] == 0
            inputs = dict(
                drop=raw["relief_m"],
                steep_sustained=not g["steep"]["pass"],
                road_m=raw["road_m"],
                return_15_25_m=raw["return_m"],
                transport=bool(g["transport"]["value"]),
                vert_above_floor_m=raw["vertical_m"],
                ski_ac_above_floor=g["floor"]["ski_ac"],
                models={gate.us.CFG["active"]: dict(days_without_refill=raw["days"])},
            )
            assert gate.us.evaluate(inputs)["gates"] == g
            cat = raw["routes"]["cat"]["clear"]
            descent = raw["routes"]["return"]["clear"]
            parts = k.split("+")
            layers = [d["checks"][j]["layers"] for j in parts]
            decision = gate.decision(
                inputs,
                r["fit"],
                native_verified=True,
                lots=layers,
                cat_clear=cat,
                descent_clear=descent,
                land=r["rule10"],
                discretion_with_steep_review=True,
            )
            handoff[k] = dict(
                classification=d["lots"][k]["classification"],
                deed_limits="unknown",
                exchange="unknown",
                easement="unknown",
                winter_access="unknown",
                legal_access="unknown",
                sale="unknown",
                improvements="unknown",
                assessed_value="unknown",
                next_check="Baker taxlots lack ownership fields. Verify affiliation, subdivision and recorded access before reconsideration.",
                rule10=r["rule10"],
                operating_m=r["operating_m"],
                getting_there_km=r["getting_there_km"],
            )
            candidate_status = candidate(
                m1=decision,
                native=True,
                fit=r["fit"],
                blocks=[d["lots"][j]["block"] for j in parts],
                layers=layers,
                cat=cat,
                descent=descent,
                land=r["rule10"],
                step=handoff[k]["next_check"],
                travel=r["getting_there_km"],
                handoff=handoff[k],
            )
            assert not candidate_status and decision == "fail"
            r.update(
                status="measured",
                raw=raw["assessment"],
                m1=decision,
                candidate=candidate_status,
                lidar={
                    j: raw[j]
                    for j in [
                        "required",
                        "vertical_m",
                        "road_m",
                        "days",
                        "return_m",
                        "margin_m",
                        "steep_pct",
                        "steep_max_run_m",
                        "exposure",
                    ]
                },
                cat_clear=cat,
                descent_clear=descent,
            )
        cases[code] = d
    rows = []
    harney = {}
    for feature in read(W / "top"):
        p = feature["properties"]
        uid = p["id"]
        code = p["county"]
        data = read(W / "land" / uid)
        s = stats[p["region"]]
        s[data["land"]] = s.get(data["land"], 0) + 1
        keys = [x["lot"] for x in data["intersections"] if x["eligible"] and x["lot"]]
        if code == "41025":
            for k, g in read(W / "land" / ("geo-" + uid)).items():
                harney[k] = gate.site_fit(sh.geometry.shape(g))
        exclusions = [k for k in keys if travel.get(code + "-" + k, {}).get("rule10") == gate.EXCLUDED]
        rows.append(
            dict(
                p,
                **data,
                county_name=c.old.NAMES[code],
                path=feature["geometry"]["coordinates"],
                anchors=keys,
                excluded=exclusions
            )
        )
    rows.sort(key=lambda x: (bool(x["excluded"]), -x["rank_m"], x["id"]))
    for region, s in stats.items():
        groups = [d for code, d in cases.items() if code in v.ranges()[region]]
        s.update(
            anchors=sum(len(d["anchors"]) for d in groups),
            layouts=sum(len(d["layouts"]) for d in groups),
            measured=sum(r["status"] == "measured" for d in groups for r in d["layouts"].values()),
        )
    save(
        OUT / "harney.json",
        dict(intersected=harney, layouts={k: v["fit"] for k, v in cases["41025"]["layouts"].items()}),
    )
    save(OUT / "native.json", native_rows)
    save(OUT / "handoff.json", handoff)
    save(OUT / "summary.json", dict(stats=stats, near=len(near), candidates=[]))
    save(DOC / "cards.json", dict(rows=rows, stats=stats, near=near, cases=cases, handoff=handoff))
    print(stats, len(near), len(harney), Counter((x["n"], x["r2"]) for x in harney.values()))


if __name__ == "__main__":
    import argparse

    steps = {
        f.__name__: f
        for f in (
            controls,
            comparison,
            plan,
            v.batches,
            rank,
            land,
            anchors,
            rings,
            catalog,
            evidence,
            native,
            inventory,
            publish,
        )
    }
    parser = argparse.ArgumentParser()
    parser.add_argument("steps", nargs="+", choices=steps)
    for step in parser.parse_args().steps:
        steps[step]()
