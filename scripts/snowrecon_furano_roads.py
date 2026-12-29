"""Run 97. Read-only Kamikawa v1 road replay on the Run 90 census."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, deque

import shapely as sh

import snowrecon_g02_22_resume as resume
from snowrecon_g02_22_resume import old, b, bst, c, grid, inputs

GROUPS = {
    "furano-core": ("富良野市", "上富良野町", "美瑛町"),
    "minami": ("南富良野町",),
}
CAPS = {"furano-core": (120, 1500), "minami": (80, 1000)}
ROOT = inputs.ROOT
MANIFEST = "data/snowrecon_gsi_rdcl_manifest_r97.json"
REPORT = "docs/snowrecon_furano_roads.json"
PACKET = "data/snowrecon_handoff_furano.csv"
SOURCE = "G02-22"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scope():
    names = sum(GROUPS.values(), ())
    rows = old.scope(names)
    report = inputs.cached_payload(inputs.CURRENT_SEARCH)
    snow = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    fit = snow["regions"]["Kamikawa"][SOURCE]
    threshold = fit["mesh_cm_star"] + fit["mesh_se_cm"]
    for k, r in rows.items():
        r["screen"] = report["extra"].get(k, report["resumed"].get(k, r["screen"]))
        cell = snow["cells"][k]
        r.update(cm=cell[3], v1=cell[5], margin=cell[3] - threshold)
    for town in names:
        counts = Counter(r["screen"] for r in rows.values() if r["town"] == town)
        require(
            counts == report["groups"]["furano"]["towns"][town]["screens"],
            town + " screen drift",
        )
    return rows


def window(box):
    # Buffer in precisely the same local CRS as the distance test.
    crs = b.core.local_crs(box)
    return b.core.from_metres(b.core.to_metres(box, crs).buffer(2005), crs)


def road_gate(osm, gsi, meta):
    if osm is not None and osm <= 2000:
        return "osm"
    if gsi is not None and gsi <= 2000 and b.scan.public_rdcl(meta):
        return "gsi"
    return None


def projected(tree, crs):
    return sh.STRtree(b.core.to_metres(tree.geometries, crs))


def prefilter(rows, pins):
    # Include v2-only cells in the census for reconciliation, never in the queue.
    codes = sorted(k for k, v in rows.items() if v["screen"] == "road")
    boxes = {k: b.climate.mesh_cell(k) for k in codes}
    zones = {k: window(g) for k, g in boxes.items()}
    mask = sh.GeometryCollection(list(zones.values()))
    pbf = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    with pbf.open("rb") as f:
        h = hashlib.sha256()
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    require(
        h.hexdigest() == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"],
        "OSM drift",
    )
    osm = b.scan.road_index(mask=mask.envelope.buffer(0.4))
    gsi = b.scan.gsi_road_index(mask, manifest=pins)
    (crs,) = {b.core.local_crs(g) for g in boxes.values()}
    roads, public = projected(osm, crs), projected(gsi, crs)
    results = {}
    for k, box in boxes.items():
        local = b.core.to_metres(box, crs)
        oi = roads.nearest(local)
        od = float(local.distance(roads.geometries[oi]))
        require(2000 < od < 25000, "OSM screen drift " + k)
        ix = public.nearest(local)
        meta = gsi.rdcl[ix] if ix is not None else {}
        gd = float(local.distance(public.geometries[ix])) if ix is not None else None
        w, s, e, n = zones[k].bounds
        left, top = map(int, b.core.tile_xy(n, w, 16))
        right, bottom = map(int, b.core.tile_xy(s, e, 16))
        keys = [
            f"16/{x}/{y}"
            for x in range(left, right + 1)
            for y in range(top, bottom + 1)
        ]
        absent = sum(pins[key] == "404" for key in keys)
        gate = road_gate(od, gd, meta)
        # Sparse GSI layer: 404 means no published feature in that tile.
        # Keep wholly empty windows separate and expose every partial count.
        status = gate or ("unknown" if absent == len(keys) else "beyond")
        results[k] = dict(
            rows[k],
            osm_m=od,
            gsi_m=gd,
            **meta,
            tiles=len(keys),
            absent=absent,
            road=status,
            admitted=gate is not None and rows[k]["v1"] == "pass",
        )
        if ix is not None:
            results[k]["segment"] = sh.geometry.mapping(gsi.geometries[ix])
            link = sh.shortest_line(local, public.geometries[ix])
            results[k]["link"] = sh.geometry.mapping(b.core.from_metres(link, crs))
        results[k]["box"] = sh.geometry.mapping(box)
    return results


# Use immutable snapshots while the two sibling reviews are open.
PRIOR = (
    (
        "e7e2dee15096faebe77acfc1c84d962d58d69a21",
        "docs/snowrecon_candidate_book.json",
        "13150b7acbef70f3f41a50f260627b495ae21e901b408da34e650c1003db3cc7",
    ),
    (
        "7b91e2f41556ba5b1c4b4fa51e17aebac427b737",
        "docs/snowrecon_niseko_g02_22.json",
        "f6b469f001ccf6c1d67692f7a6aa3eb2425260bc57ab41af5ef021f23519a6ea",
    ),
)


def claimed():
    import snowrecon_coverage_bounds as bounds

    used = resume.exclusions()
    hashes = set()
    book, niseko = [bounds.pinned(*args) for args in PRIOR]
    cards = list(niseko["sites"]) + inputs.cached_payload(inputs.RESUME)["sites"]
    for group in book["groups"]:
        cards.extend([group, *group["alternatives"]])
    for s in cards:
        parts = s["map"]["parcels"]
        used.update(bst.parcel_keys(s["town"], parts))
        hashes.update(c.digest(sh.geometry.shape(p["geometry"])) for p in parts)
    for p in b.read(inputs.BATCH)["plots"].values():
        used.update(bst.parcel_keys(p["municipality"], inputs.parcel_refs(p)))
        hashes.update(
            c.digest(sh.geometry.shape(g)) for g in p.get("parcel_geometries", [])
        )
    return used, hashes


def priority(code, rows, lift):
    box = b.climate.mesh_cell(code)
    pt = box.centroid
    relief, source = c.coarse(box)
    return (
        -rows[code]["margin"],
        b.core.hav_km((pt.y, pt.x), lift[::-1]),
        -(relief or 0),
        code,
    ), source


def targets(group, rows, roads):
    names = GROUPS[group]
    chosen = {
        k: dict(town=v["town"], region=v["region"], screen="pending")
        for k, v in roads.items()
        if v["town"] in names and v["admitted"]
    }
    if chosen:
        grid.stage_two(chosen, ordered=True)
    elif group == "furano-core":
        chosen = {
            k: dict(v)
            for k, v in rows.items()
            if v["town"] in names
            and v["screen"] == "parcel_unknown"
            and v["v1"] == "pass"
        }
    node = b.read(inputs.DECISION_PROOF)["lifts"]["furano"]
    require(
        node["way"] == dict(old.deck.lift_areas())["furano"]["base_lift"],
        "Furano lift changed",
    )
    lift = node["point"]
    for k, v in chosen.items():
        order, source = priority(k, rows, lift)
        v.update(
            cm=rows[k]["cm"],
            margin=-order[0],
            furano_km=order[1],
            relief=-order[2] if source and order[2] else None,
            dem=source,
            order=order,
        )
    return dict(sorted(chosen.items(), key=lambda kv: kv[1]["order"]))


def plus_roads(indices, mask, pins):
    items = list(indices)
    extra = b.scan.gsi_road_index(mask, manifest=pins)
    items[4] = b.scan.combined_roads(indices[4], extra)
    return items


def access(low, indices):
    tree = indices[4]
    rec = b.access(low, tree, details=True)
    pt = sh.Point(rec["point"])
    rec["segment"] = sh.geometry.mapping(tree.geometries[tree.nearest(pt)])
    return rec


class Search(old.Search):
    def __init__(self, towns, group, pins):
        super().__init__(towns)
        used, self.hashes = claimed()
        self.used.update(used)
        # Only the current v1 cohort is eligible. Preview grading and lift flags
        # stay in memory and are stripped back to the minimal needs on each card.
        self.policy = dict(self.policy, regions={"Kamikawa": "v1"})
        slots, tiles = CAPS[group]
        self.budget = c.Budget(tiles=tiles, components=slots)
        self.pins = pins

    def test(self, row, base, indices, pistes):
        name = row["town"]
        geom = sh.union_all([v[0] for v in base])
        key = c.digest(geom)
        row.update(outline=key, gate="limit", lots=len(base))
        if key in self.tested:
            row["gate"] = "repeat"
            return
        if not self.budget.reserve(c.tiles(geom)):
            return
        self.tested.add(key)
        stats, review = Counter(), {}
        detail = dict(region="Kamikawa", lane="component")
        result = bst.evaluate(
            name,
            base,
            [],
            indices,
            pistes,
            stats,
            trim=detail,
            road_tiles=self.pins,
            policy=self.policy,
            component=dict(graded=True),
            review=review,
            reserve=lambda g: self.budget.reserve(c.tiles(g), 0),
        )
        row.update(
            gate=c.reason(stats),
            **{k: v for k, v in detail.items() if k not in ("lane", "region")},
        )
        m = review.get("metrics")
        if not m or "low" not in review:
            return
        row["low"] = review["low"]
        row["base_cell"] = b.climate.mesh_code(*review["low"][::-1])
        row["road_m"] = review["road"]
        mode = "natural" if c.natural(m) else "graded"
        miss = None
        station = False
        low = review["low"]
        if row["gate"] == "road" and c.natural(m):
            roads = plus_roads(indices, b.scan.zone(geom, 1005), self.pins)
            result = self.restation(name, row, base, geom, roads, "Kamikawa", m)
            if not result:
                return
            station = True
            low = result["low"]
        elif result or (row["gate"] in ("relief", "return") and resume.exception(m)):
            roads = plus_roads(
                indices,
                b.scan.zone(sh.Point(low), min(1000, review["road"]) + 5),
                self.pins,
            )
            if not result:
                mode, miss = resume.exception(m)
                row["miss"] = miss
                result, row["gate"] = resume.construction(
                    name, base, geom, roads, review, self.budget, mode
                )
        if not result:
            return
        road = access(low, roads)
        require(
            abs(result["distance"] - road["distance_m"]) < 0.006
            and road["distance_m"] <= 1000,
            "road drift",
        )
        result["distance"] = road["distance_m"]
        keys = bst.parcel_keys(name, [p for _, p, _ in base])
        hashes = {c.digest(g) for g, _, _ in base}
        if self.used & keys or self.hashes & hashes:
            row["gate"] = "shared_lot"
            return
        clear, _ = b.filter_lots([g for g, _, _ in base], *indices[:2])
        require(len(clear) == len(base), "forest veto")
        card = resume.card(
            name,
            base,
            geom,
            result,
            self.towns[name],
            mode,
            miss,
            low if station else road["point"],
            station,
        )
        if (
            not card
            or card["tier"] == "unverified"
            or card["snow"][SOURCE]["verdict"] != "pass"
        ):
            row["gate"] = "audit_hold"
            return
        ev = result["evidence"]
        _, masks = b.terrain.diagnose(ev["grid"], ev["inside"], 3, "DEM1A")
        card["map"]["steep"] = resume.return_outline(
            dict(ev, return_mask=masks["steep"]), b.core.local_crs(geom), geom
        )
        card.update(
            access=road,
            road_src=road["road_src"],
            km=old.distances(geom, self.lifts, self.areas),
            ha=b.core.to_metres(geom, b.core.local_crs(geom)).area / 10000,
        )
        row.update(
            gate="discretion" if miss else "find", cat=True, tbar=bool(result["lift"])
        )
        self.sites.append(card)
        self.used.update(keys)
        self.hashes.update(hashes)


def measure(group, queue, pins):
    towns = {
        name: dict(
            region="Kamikawa",
            codes=[
                k
                for k, v in queue.items()
                if v["town"] == name and v["screen"] in old.OPEN
            ],
        )
        for name in GROUPS[group]
    }
    if not any(t["codes"] for t in towns.values()):
        return dict(slots=0, tiles=0, towns=towns, trials=[]), []
    search = Search(towns, group, pins)
    work = []
    for name, rows, _, studies, paths, indices, _, pistes in old.inventory(towns):
        codes = towns[name]["codes"]
        areas = [(k, b.climate.mesh_cell(k)) for k in codes]
        for stage, sets in (("component", [x[1] for x in studies]), ("bst", paths)):
            for ids in sets:
                base = [rows[i] for i in ids]
                g = sh.union_all([r[0] for r in base])
                hit = [k for k, box in areas if g.intersection(box).area > 0]
                code = hit[0] if hit else min(areas, key=lambda a: a[1].distance(g))[0]
                work.append(
                    (
                        dict(
                            stage=stage,
                            town=name,
                            code=code,
                            intersects=hit,
                            outline=c.digest(g),
                        ),
                        base,
                    )
                )
    work.sort(
        key=lambda pair: (
            queue[pair[0]["code"]]["order"],
            pair[0]["stage"],
            pair[0]["outline"],
        )
    )
    trials = []
    chains = deque()
    for row, base in work:
        trials.append(row)
        if row["stage"] == "component":
            chain = resume.component(row, base, search.budget, indices[-1])
            row.pop("trims", None)
            if chain:
                chains.append((row, base, chain))
        else:
            search.test(row, base, indices, pistes)
        print(
            row["town"],
            row["code"],
            row["stage"],
            row["gate"],
            search.budget.used,
            flush=True,
        )
    while chains:
        parent, base, chain = chains.popleft()
        ids = next(chain, None)
        if ids is None:
            continue
        row = dict(
            town=parent["town"],
            code=parent["code"],
            stage="trim",
            parent=parent["outline"],
        )
        search.test(row, [base[i] for i in ids], indices, pistes)
        trials.append(row)
        if row["gate"] not in ("find", "discretion", "shared_lot", "limit"):
            chains.append((parent, base, chain))
    return dict(
        slots=search.budget.used,
        tiles=len(search.budget.keys),
        towns=towns,
        trials=trials,
    ), search.sites


def funnel(rows, roads, queue, result):
    certificates = {
        r["outline"]: r for r in inputs.cached_payload(inputs.COVERAGE_BOUNDS)["rows"]
    }
    for trial in result["trials"]:
        if trial["gate"] == "coverage":
            # Do not spend MSR slots duplicating Run 94. Require the same native surface.
            previous = certificates.get(trial["outline"])
            if previous and previous["sha"] == trial["dem1a_sha256"]:
                require(
                    previous["verdict"]
                    in ("indeterminate", "ineligible", "certified fail"),
                    "review potential coverage certificate",
                )
                trial["certificate"] = previous["verdict"]
                trial["certificate_reason"] = previous.get("reason")
    for name, town in result["towns"].items():
        cohort = [r for r in roads.values() if r["town"] == name]
        passing = [r for r in cohort if r["v1"] == "pass"]
        trials = [t for t in result["trials"] if t["town"] == name]
        town.update(
            screened=len(cohort),
            v1=len(passing),
            admitted=sum(r["admitted"] for r in passing),
            beyond=sum(r["road"] == "beyond" for r in passing),
            unknown=sum(r["road"] == "unknown" for r in passing),
            parcel_marginal=sorted(
                k
                for k, r in rows.items()
                if r["town"] == name
                and r["screen"] == "parcel_unknown"
                and r["v1"] == "marginal"
            ),
            stage_two=dict(
                Counter(v["screen"] for v in queue.values() if v["town"] == name)
            ),
            stages={
                stage: dict(Counter(t["gate"] for t in trials if t["stage"] == stage))
                for stage in ("component", "bst", "trim")
            },
            measured=sorted(
                {
                    k
                    for t in trials
                    if t.get("dem1a_sha256")
                    for k in t.get("intersects", [])
                }
            ),
            certificates=dict(
                Counter(t["certificate"] for t in trials if "certificate" in t)
            ),
        )


def packet(sites):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "town",
            "所在",
            "地番",
            "area_m2",
            "map_link",
            "needs",
            "lane",
            "G02-12_cm",
            "G02-22_cm",
            "median_m",
            "p25_m",
            "road_m",
            "road_src",
        ]
    )
    for s in sites:
        for p in s["map"]["parcels"]:
            writer.writerow(
                [
                    s["id"],
                    s["town"],
                    p["所在"],
                    p["地番"],
                    p["area_m2"],
                    "https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_furano_roads.html#"
                    + s["id"],
                    "+".join(s["needs"]),
                    s["lane"],
                    s["snow"]["G02-12"]["cm"],
                    s["snow"]["G02-22"]["cm"],
                    s["median"],
                    s["p25"],
                    s["road_m"],
                    s["road_src"],
                ]
            )
    return out.getvalue()


DEPS = (
    inputs.GRID,
    inputs.CURRENT_SEARCH,
    inputs.RESUME,
    inputs.FLOOR_CURRENCY,
    inputs.COVERAGE_BOUNDS,
    inputs.DECISION_PROOF,
    inputs.LANDUSE,
    inputs.PERMITS,
    inputs.DOYU_TABLE,
    inputs.RDCL,
    inputs.WHOLELOT,
    inputs.DECISIONS,
    inputs.POLICY_REPORT,
    inputs.TBAR_DECISION,
    "data/snowrecon_floor_check.json",
    "scripts/snowrecon_moj2026.json",
    "scripts/snowrecon_us_gates.json",
    "data/snowrecon_snowline.json",
    *(
        f"scripts/snowrecon_{k}.py"
        for k in (
            "furano_roads",
            "opportunity",
            "g02_22_search",
            "g02_22_resume",
            "bst",
            "components",
            "restation",
            "lidar",
            "handoff_audit",
            "scan",
            "hb_discretion",
        )
    ),
)


def encode(obj):
    return (
        json.dumps(
            obj,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )


def stamps(pins, csv_text):
    result = inputs.stamp(DEPS)
    for k in (inputs.POLICY, inputs.BATCH):
        result[k] = hashlib.sha256((ROOT / k).read_bytes()).hexdigest()
    result[MANIFEST] = hashlib.sha256(encode(pins).encode()).hexdigest()
    result[PACKET] = hashlib.sha256(csv_text.encode()).hexdigest()
    return result


def build():
    rows = scope()
    pins = {}
    roads = prefilter(rows, pins)
    groups = {}
    sites = []
    for group in GROUPS:
        q = targets(group, rows, roads)
        result, found = measure(group, q, pins)
        funnel(rows, roads, q, result)
        result["queue"] = q
        result["backup"] = bool(q) and not any(
            roads.get(k, {}).get("admitted") for k in q
        )
        groups[group] = result
        sites.extend(found)
        for name, r in result["towns"].items():
            print(
                name,
                "v1",
                r["v1"],
                "admitted",
                r["admitted"],
                "beyond",
                r["beyond"],
                "404 only",
                r["unknown"],
                "MOJ cells",
                len(r["codes"]),
                "stages",
                r["stages"],
                flush=True,
            )
        print(group, result["slots"], "slots", result["tiles"], "DEM tiles", flush=True)
    resume.rank(sites)
    sites.sort(
        key=lambda s: (
            *resume.rank_key(s)[:-2],
            s["access"].get("rdCtg", "osm"),
            s["steep"],
            s["fingerprint"],
        )
    )
    for i, s in enumerate(sites, 1):
        s.update(id="R97-" + s["fingerprint"][:12], rank=i)
    csv_text = packet(sites)
    report = dict(
        source_stamps=stamps(pins, csv_text),
        prior=PRIOR,
        cells=roads,
        groups=groups,
        sites=sites,
        tiles=len(pins),
        absent=list(pins.values()).count("404"),
    )
    return report, pins, csv_text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", required=True, choices=[",".join(GROUPS)])
    parser.parse_args()
    report, pins, body = build()
    path = ROOT / MANIFEST
    if path.exists():
        require(json.loads(path.read_bytes()) == pins, "Run 97 manifest changed")
    path.write_text(encode(pins))
    (ROOT / REPORT).write_text(encode(report))
    (ROOT / PACKET).write_text(body)
    print(len(pins), "pinned roads tiles,", len(report["sites"]), "sites")
