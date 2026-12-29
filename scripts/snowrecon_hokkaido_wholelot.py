"""Independent whole-lot review. Does not write live verdicts or reserve identities."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path
from functools import lru_cache

import numpy as np
import shapely as sh
import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_components as c
import snowrecon_handoff_audit as audit
import snowrecon_inputs as inputs
import snowrecon_hb_discretion as hb
import snowrecon_lidar as lidar
import snowrecon_decision_deck as deck
import snowrecon_restation as station
import snowrecon_floor_currency as currency

ROOT = inputs.ROOT
MARGIN = hb.MARGIN
REPORT = ROOT / inputs.WHOLELOT
CSV = ROOT / "data/snowrecon_handoff_discretion.csv"
TOWN = "赤井川村"
# Whole-lot comparison published in the #138 PR, not its clipped study.
TRIM33 = "d0f5091a8346f98743f4318c0f98cb88e528e333afad2742e1c6f6047a4033a2"
CAPS = dict(variants=40, tiles=600, msr=80)
GATES = (
    "coverage",
    "current_snow",
    "geometry",
    "land",
    "forest",
    "ski",
    "registry",
    "audit",
    "road",
    "steep",
    "cat",
    "tbar",
)
PENDING = "pending acceptance"


def cutoffs(needs):
    return dict(
        relief=150,
        **(
            dict(graded_3m=inputs.RETURN_MIN, graded_5m=inputs.RETURN_MIN)
            if "graded" in needs or "return_graded" in needs
            else dict(median=inputs.RETURN_MIN, p25=inputs.RETURN_P25_MIN)
        ),
    )


def misses(values, needs=()):
    limits = cutoffs(needs)
    if any(values.get(k) is None or not np.isfinite(values[k]) for k in limits):
        return None
    return [
        dict(cutoff=k, minimum=t, value=values[k], shortfall=t - values[k])
        for k, t in limits.items()
        if values[k] < t
    ]


def classify(values, gates, needs=()):
    fail = misses(values, needs)
    if fail is None:
        return "re-measure needed"
    # The historical flag can describe an outright conditional candidate only.
    other = all(gates.get(k) is True for k in GATES if k not in ("current_snow", "tbar"))
    lift = gates.get("tbar")
    if not other or (lift is not True and not (not fail and lift is False and "tbar_flag" in needs)):
        return "held"
    floor = gates.get("snow")
    if floor == "pass" and gates.get("current_snow") is not True:
        # The live floor clears but the proposed normal does not. The choice
        # of source is pending, so there is no confirmed floor for lookup.
        floor = "unverified"
    metrics = {k: (values[k], t) for k, t in cutoffs(needs).items()}
    result = hb.review(metrics, floor=floor, other_gates=other)
    if result is None:
        return "conditional" if floor == "pass" else "held"
    return "held" if result["tier"] == "fail" else result["tier"]


class Budget:
    def __init__(self):
        self.pool = c.Budget(tiles=CAPS["tiles"], components=CAPS["msr"])
        self.count = Counter()
        self.overflow = Counter()

    def take(self, g, count=1, parent=None):
        if parent and self.count[parent] >= CAPS["variants"]:
            self.overflow["variants"] += 1
            return False
        keys = c.tiles(g)
        if not self.pool.reserve(keys, count):
            self.overflow["tiles" if len(self.pool.keys | keys) > self.pool.tiles else "msr"] += 1
            return False
        if parent:
            self.count[parent] += 1
        return True

    def summary(self):
        return dict(
            tiles=len(self.pool.keys),
            msr=self.pool.used,
            variants=dict(self.count),
            overflow=dict(self.overflow),
        )


def nearby():
    rows, seeds = c.load(next(c.windows([TOWN], replay=True)))
    base = seeds["33"][0]
    foot = union(base)
    mask = b.scan.zone(foot.centroid, 1000)
    ids = sorted(sh.STRtree([r[0] for r in rows]).query(mask.union(foot), predicate="intersects"))
    return base, [rows[i] for i in ids]


def union(rows):
    return sh.union_all([r[0] for r in rows])


def recover33(base, rows, indices, pistes, budget):
    # Rebuild components.compare's 1 km study and take its first connected corridor trim.
    foot = union(base)
    mask = b.scan.zone(foot.centroid, 1000)
    clean, _ = b.filter_lots([r[0] for r in rows], *indices[:2])
    clean = [
        i
        for i in clean
        if not b.ski_overlap(rows[i][0], pistes) and b.status(rows[i][0], indices) in ("none", "notice")
    ]
    keys = {audit.digest(x[0]) for x in base}
    (group,) = [
        p
        for p in c.groups(clean, b.graph([rows[i][0] for i in clean], indices[-1]))
        if keys <= {audit.digest(rows[i][0]) for i in p}
    ]
    lots = [rows[i][0] for i in group]
    study = sh.union_all(lots).intersection(mask).union(foot)
    if not budget.take(study):
        raise ValueError("study budget")
    info = {}
    lidar.prefetch(study)
    if not c.natural(lidar.verify(study, evidence=info)):
        raise ValueError("Run 78 study drift")
    crs = b.core.local_crs(study)
    ids = next(c.trims(lots, indices[-1], c.corridor(study, info), crs))
    picked = [group[i] for i in ids]
    if audit.digest(union([rows[i] for i in picked])) != TRIM33:
        raise ValueError("Run 78 trim drift")
    return set(picked), clean


def variants(rows, selected, clean, indices, low, top):
    # Rank additions at the two fall-line ends, then removable edge lots.
    lots = [r[0] for r in rows]
    links = c.trim.components(clean, lots, indices[-1])
    adjacent = set.union(*(links[i] for i in selected)) - selected
    crs = b.core.local_crs(lots[min(selected)])
    local = b.core.to_metres(np.array(lots), crs)
    ends = [b.core.to_metres(sh.Point(p), crs) for p in (top, low)]
    options = []
    for j in adjacent:
        distance, side = min((local[j].distance(p), side) for side, p in enumerate(ends))
        options.append((distance, ("uphill add", "downhill add")[side], j, selected | {j}))
    for j in selected:
        rest = selected - {j}
        if len(list(c.trim.groups(rest, links))) == 1 and local[j].boundary.intersects(
            sh.union_all(local[sorted(selected)]).boundary
        ):
            options.append((min(local[j].distance(p) for p in ends), "edge drop", j, rest))
    yield from sorted(options)


def point(ev, g, top):
    z = ev["grid"]
    pos = np.where(ev["inside"], z if top else -z, -np.inf).argmax()
    y, x = np.unravel_index(pos, z.shape)
    return list(b.core.transformer(b.core.local_crs(g), 4326)(*(ev["dst"] * (x + 0.5, y + 0.5))))


def numbers(m):
    r = m["return_msr"] or {}
    return dict(
        relief=m["relief_1a"],
        median=r.get("median"),
        p25=r.get("p25"),
        graded_3m=m["graded_3m"],
        graded_5m=m["graded_5m"],
    )


def measure(g, budget, parent=None, graded=False):
    if not budget.take(g, parent=parent):
        return None
    lidar.prefetch(g)
    src = lidar.surface(g)
    ev = {}
    m = lidar.verify(g, source=src, graded=b.graded_return if graded else None, evidence=ev)
    return m, ev, src


def check_xml(name, items, g):
    refs = [{k: p.get(k) for k in ("所在", "地番")} for _, p, _ in items]
    (sha,) = {s for _, _, s in items}
    key = audit.digest(g)
    crs = b.core.local_crs(g)
    row = dict(
        municipality=name,
        parcels=refs,
        parcel_count=len(items),
        area_ha=b.core.to_metres(g, crs).area / 10000,
        parcel_geometries=[sh.geometry.mapping(r[0]) for r in items],
        chiban_source="MOJ 2026 XML " + sha,
    )
    try:
        report = audit.audit(
            key,
            row,
            dict(geometry=sh.geometry.mapping(g)),
            {audit.key(ref): part for part, ref, _ in items},
            {},
            preview=True,
        )
    except sh.errors.GEOSException:
        # A topology failure in the legacy parcel comparison is not clearance.
        report = dict(
            status="audit incomplete",
            parcels=len(items),
            sha256=sha,
            errors=["geometry comparison failed"],
            fixes=[],
        )
    lots = [
        dict(**ref, fingerprint=audit.digest(part), area_m2=b.core.to_metres(part, crs).area)
        for ref, (part, _, _) in zip(refs, items)
    ]
    return report, lots


@lru_cache(None)
def snow(code, region, version):
    record = dict(cell=code, region=region, version=version)
    for source in currency.SOURCES:
        fit = b.read(inputs.FLOOR_CURRENCY)["regions"][region][source]
        cm = currency.grid.depths({code}, True, source=source).get(code)
        record[source] = dict(cm=cm, verdict=currency.compare(source, fit, cm)[version])
    return record


def sight(g, budget, name):
    # Same #131 highest-cell observer and rays to the stamped Kiroro and Yotei endpoints.
    import snowrecon_resorts as res

    resort = "kiroro" if name == TOWN else "rusutsu"
    targets = next(
        v["targets"] for v in b.read(inputs.TBAR_DECISION)["rows"].values() if resort in v["targets"]
    )
    used = set()
    observer = res.batch_highest(g, used)

    def sample(x, y):
        tile = tuple(map(int, b.core.tile_xy(y, x, 17)))
        if not budget.pool.reserve({tile}, 0):
            budget.overflow["view"] += 1
            return None
        return res.batch_elevation(x, y, used)

    margins = {k: res.clearance(observer, v, sample) if observer else None for k, v in targets.items()}
    return dict(
        margins=margins,
        targets=[k for k, v in margins.items() if v is not None and v >= inputs.MIN_VIEW_CLEARANCE_M],
    )


@lru_cache(None)
def municipalities():
    # Test the same unambiguous N03 containment and 50 m buffer as the audit.
    from collections import defaultdict

    pieces = defaultdict(list)
    for ft in b.scan.boundaries():
        props = ft["properties"]
        district = (props["N03_002"] or "").removesuffix("振興局").removesuffix("総合")
        pieces[district, props["N03_004"]].append(sh.geometry.shape(ft["geometry"]))
    return pieces


def town_check(g, name):
    from pyproj import Transformer
    from shapely.ops import transform

    center = g.centroid
    project = Transformer.from_crs(
        6668, f"+proj=aeqd +lat_0={center.y} +lon_0={center.x} +ellps=GRS80", always_xy=True
    ).transform
    near = g.envelope.buffer(0.002)
    candidates = []
    for key, parts in municipalities().items():
        pieces = [p.intersection(near) for p in parts if p.intersects(near)]
        if pieces:
            candidates.append((key, transform(project, sh.union_all(pieces))))
    return b.japan.contained_town(transform(project, g), candidates)


def inspect(items, measurement, indices, pistes, budget, name=TOWN):
    m, ev, src = measurement
    g = union(items)
    key = audit.digest(g)
    crs = b.core.local_crs(g)
    parts = [r[0] for r in items]
    local = b.core.to_metres(g, crs)
    values = numbers(m)
    row = dict(
        town=name,
        outline=key,
        fingerprint=b.lot_key(dict(municipality=name, parcels=[p for _, p, _ in items])),
        values=values,
        dem=m["dem1a_sha256"],
        coverage=m["coverage_ratio"],
        count=len(items),
        needs=[],
    )
    fail = misses(values)
    row.update(misses=fail, tier="re-measure needed" if fail is None else "held")
    if fail is None or len(fail) > 1 or fail and fail[0]["shortfall"] > 10:
        return row
    low, top = [point(ev, g, v) for v in (False, True)]
    steep = m["steep_msr"]["median"]
    place = town_check(g, name)
    land = b.status(g, indices)
    clear, _ = b.filter_lots(parts, *indices[:2])
    gates = dict(
        coverage=m["coverage_ratio"] == 1,
        geometry=local.area >= 30000 and not b.seam_overlap(parts, crs),
        forest=len(clear) == len(items),
        land=land in ("none", "notice"),
        ski=not b.ski_overlap(g, pistes),
        registry=bool(place and place[1] == name and place not in b.japan.LISTED),
        steep=steep < inputs.STEEP_LIMIT,
    )
    # The original component gate uses its 3 m low point. Run 79 is an
    # additional station attempt only and never inherits gates from that point.
    chosen = station.nearest(lidar.stations(g, source=src), indices[4]) if not fail else None
    row["station_votes"] = chosen[1]["votes"] if chosen else None
    report, lots = check_xml(name, items, g)
    gates["audit"] = report["status"] in inputs.PASSING and not report["fixes"]
    row.update(
        audit=report,
        land_use=land,
        steep=steep,
        lots=lots,
        km=deck.proximity(
            list(g.centroid.coords[0]), b.read(inputs.DECISION_PROOF)["lifts"], dict(deck.lift_areas())
        ),
    )
    modes = [("component", low)]
    if chosen:
        modes.append(("station", chosen[1]["point"]))
    attempts = []
    for mode, pt in modes:
        distance, road = b.access(pt, indices[4])
        normal = snow(b.climate.mesh_code(*pt[::-1]), "Shiribeshi", "v1")
        fixed = mode == "station"
        lift = (
            bst.lift_line(local, ev["grid"], ev["dst"], crs, pt if fixed else road, fixed_base=fixed)
            if road
            else None
        )
        legs = [(road, pt), (pt, top)] if fixed else [(road, top)]
        cat = []
        if road:
            for start, end in legs:
                if not budget.take(bst.cat_window(start, end, crs), 0):
                    break
                path = bst.cat_route(start, end, crs)
                cat.append(bool(path and path["feasible"]))
        verdicts = dict(
            gates,
            road=distance <= 1000,
            snow=normal["G02-12"]["verdict"],
            cat=all(cat) if len(cat) == len(legs) else None,
            tbar=bool(lift and g.covers(lift[1])),
        )
        attempts.append(
            dict(
                mode=mode,
                point=pt,
                road_m=distance if road else None,
                snow=normal,
                gates=verdicts,
            )
        )
    row["attempts"] = attempts
    decide(row)
    row["geometry"] = sh.geometry.mapping(g)
    return row


def search33(budget, base, rows, indices, pistes):
    picked, clean = recover33(base, rows, indices, pistes, budget)
    items = [rows[i] for i in sorted(picked)]
    g = union(items)
    m, ev, src = measure(g, budget)
    rec = inspect(items, (m, ev, src), indices, pistes, budget)
    if rec["outline"] != TRIM33 or rec["values"]["median"] != 149.42245049717116:
        raise ValueError("base 33 drift")
    print("Run 78 base 33", rec["values"], rec["gates"], rec["tier"], flush=True)
    return [rec] + explore(rec, rows, picked, clean, indices, pistes, budget, ev, g)


def explore(rec, rows, picked, clean, indices, pistes, budget, ev, g):
    seen = {rec["fingerprint"]}
    trials = []
    low, top = [point(ev, g, v) for v in (False, True)]
    for _, change, j, ids in variants(rows, picked, clean, indices, low, top):
        lots = [rows[i] for i in sorted(ids)]
        key = b.lot_key(dict(municipality=rec["town"], parcels=[p for _, p, _ in lots]))
        if key in seen:
            continue
        seen.add(key)
        measure_set = measure(union(lots), budget, rec["outline"])
        if not measure_set:
            continue
        row = inspect(lots, measure_set, indices, pistes, budget, rec["town"])
        row.update(parent=rec["outline"], change=change, lot=audit.digest(rows[j][0]))
        trials.append(row)
        print(change, key[:12], row["values"]["median"], row["tier"], flush=True)
    return trials


# Legacy summaries have neither the two MSR statistics nor full precision.
# Pinned whole-lot geometry hashes recovered via Run 61 island growth and Run 64
# expansion. Check the reserved identity or the old area, summit and terrain.
LEGACY = {
    2: (
        "01233",
        [
            "21b42f862b354859a4841442d2553305281c132dbd7f9dd218ef9e39b2931d1e",
            "bc9744b41326c95d52e05575a36232207b0ecaf20ab6c18a246da95626fb67fa",
        ],
    ),
    12: (
        "01575",
        [
            "bfa35d0a5557bc7c1a7ff9614192c61299280c6b6a85c8d0dd7ab060989275df",
            "e1956e5c86ff659d482fcd4c0e4900cfad8939155a83bd6f62437c6b7e4cad96",
            "3d69cbe8402fb07944cb64c548b520e005c2f028c2df044e8f207fbdcba5874d",
            "da52503ed13505bd5a8c7731ed56d4d95381f55bfa65281188d01959f19df225",
            "46afd0f0bc1d85cc5e4a61a12244361fca1b931c01558dd546b7a55b5a2e3e94",
        ],
    ),
    16: (
        "01203",
        [
            "3947a77535e0c2e66a4d911dc0fe6470e3fea7666930090130da589a42e62fd1",
            "b612ae15d65f81c8bab306ed616ac56c3703bb8166647cde34e9363361ac3415",
            "68d223d0c24df21e9bb38a28630199a4262e6afb46ba7ea647f846a9ac179864",
            "8f6d10586a11ab29ab5fff35a4ccd2001fbeaaa93c506eddc42509037ec318cf",
            "90f83893627065cc1db9fd97e1bc5b1fa7433dfd0befa877710ba1aff3532af4",
            "51514d9cd5ef7f20339f0b96819acb082d4a85392a9f0d7a369ea920876b4efb",
            "987c4956f272b48e3a3e1827cf8ee78a567e98b4aefd76762abd696dc2ec83a6",
            "351bbbd592e736d495eaed7d3e9b96158f054eaeee3c6adeb8017a783eaba729",
            "3b25e81b9b7772b91d30efb50ca9252d14c0ca1ef98fd17b9ef454c6a918853b",
            "409533b503652bc0629b6c024accf582baafe2f65e9a3848737290a2ca45dcdf",
            "64b792b7beddb887b813378c538fbc7e7b36a70e639ddc5fdd68d195cf47b353",
            "335a1f4d2a8b3ace6ead3a6e0a85377b3f0bd14423f203afff89de1fb19ac848",
            "f2e3299093d3f845070d145163964f901a2a4a7cefa67e862fd1353f162bf2e2",
            "4d933a83222cccb5fdb93f0a98e75b16503cb14b0f2edd42025d684cf34bfcfe",
            "af7a7208026068e1e702e83b278e4e484ba917ebe10dcd0e9f7c4c73bfbb5b89",
            "5a3e496b375bbea463cdac2e342c1bd734035c005d8736891eca9066e9e24138",
            "f41deff396b58716de4737fb2a45ea565ca71a4eeee5f36e7f6cfecdaad24524",
            "52e6a60570f14ea61806ad920da9a16588e572a8d05f993d92bde97724b6a195",
            "35d59ac8ddbda7d294eae3c3c0c0e745da07d2200af37a9f4142b9fd633b225d",
            "6585c7be91ff6006e7de9184772c4c32beb7d922cb6b0d0172878f92e23258a9",
            "1f32f0ff16a400a3d4b3e5e89e12653118606a4b3352d67b06f10555ebd4d140",
            "aaaf3009df8efee97a294cc80cc892f084c0e30de01f6cc4df2971a049ddd811",
        ],
    ),
    20: ("01407", ["16b22290cf905172a96bd03b88a06879e331f64e62e2dff1d9c1ba3c186d1b3e"]),
    83: (
        "01398",
        [
            "cb25d0758e9196f4eb980bb27a47928f73f605473d8998a3bb888a3b1a12cc98",
            "2a0c6443b9934b9cf136919885e2293a9c922b4533f6b2d671487efebd371bd7",
        ],
    ),
    84: (
        "01394",
        [
            "1d00d62224e3927c143f8996a3cca34817a0b14f3613ae347cd26b08cd62f08f",
            "4898608bc9645aea01aaa6e9f9bdd5414907c687c9713de36c2b536105f942ae",
        ],
    ),
    86: (
        "01395",
        [
            "c15321cc5f80a3b0ea272ce4eae53ff6a1bcd11bf31a14c1d7b51afa3fc31776",
            "6cf7a175a76febe6c30ac0bf43a45111d442c0f330c04d0fae438907640574d1",
        ],
    ),
    108: ("01575", ["116774c0b8387d5a15c4ea5920f7e43f3555c1fdd516e1fbd7c2d63a1519e57a"]),
    111: (
        "01203",
        [
            "3947a77535e0c2e66a4d911dc0fe6470e3fea7666930090130da589a42e62fd1",
            "b612ae15d65f81c8bab306ed616ac56c3703bb8166647cde34e9363361ac3415",
            "68d223d0c24df21e9bb38a28630199a4262e6afb46ba7ea647f846a9ac179864",
            "8f6d10586a11ab29ab5fff35a4ccd2001fbeaaa93c506eddc42509037ec318cf",
            "90f83893627065cc1db9fd97e1bc5b1fa7433dfd0befa877710ba1aff3532af4",
            "51514d9cd5ef7f20339f0b96819acb082d4a85392a9f0d7a369ea920876b4efb",
            "987c4956f272b48e3a3e1827cf8ee78a567e98b4aefd76762abd696dc2ec83a6",
            "351bbbd592e736d495eaed7d3e9b96158f054eaeee3c6adeb8017a783eaba729",
            "3b25e81b9b7772b91d30efb50ca9252d14c0ca1ef98fd17b9ef454c6a918853b",
            "409533b503652bc0629b6c024accf582baafe2f65e9a3848737290a2ca45dcdf",
            "64b792b7beddb887b813378c538fbc7e7b36a70e639ddc5fdd68d195cf47b353",
            "335a1f4d2a8b3ace6ead3a6e0a85377b3f0bd14423f203afff89de1fb19ac848",
            "f2e3299093d3f845070d145163964f901a2a4a7cefa67e862fd1353f162bf2e2",
            "4d933a83222cccb5fdb93f0a98e75b16503cb14b0f2edd42025d684cf34bfcfe",
            "af7a7208026068e1e702e83b278e4e484ba917ebe10dcd0e9f7c4c73bfbb5b89",
            "5a3e496b375bbea463cdac2e342c1bd734035c005d8736891eca9066e9e24138",
            "f41deff396b58716de4737fb2a45ea565ca71a4eeee5f36e7f6cfecdaad24524",
            "52e6a60570f14ea61806ad920da9a16588e572a8d05f993d92bde97724b6a195",
            "35d59ac8ddbda7d294eae3c3c0c0e745da07d2200af37a9f4142b9fd633b225d",
            "6585c7be91ff6006e7de9184772c4c32beb7d922cb6b0d0172878f92e23258a9",
            "1f32f0ff16a400a3d4b3e5e89e12653118606a4b3352d67b06f10555ebd4d140",
            "aaaf3009df8efee97a294cc80cc892f084c0e30de01f6cc4df2971a049ddd811",
            "1df03938e6dff5cfe0b516c3175194bc2bd5a10b551c0b49be53892d745493e8",
            "3633774bcf7ec22c63c2d7f5eec5186c4dc7c446ece97d0708fe30755aed1637",
            "f83b94a4d22c8a93ae6864ee0c705b34a9c1c4358d69627353a2f211597cf20f",
        ],
    ),
    113: (
        "01459",
        [
            "a37af22bf114ef6f32568e9fd1c0a9f11cf4623de3fc27d0f676ac4642c183cb",
            "dfa9d8926646dce856c56a32329f2021109b994a40074793e3d4e91a8a88f92e",
        ],
    ),
}


def legacy_window(code):
    batch = b.read(inputs.BATCH)
    entries = {i: batch["near_misses"][i] for i, (town, _) in LEGACY.items() if town == code}
    (name,) = {r["municipality"] for r in entries.values()}
    boundary = sh.union_all(
        [
            sh.make_valid(sh.geometry.shape(f["geometry"]))
            for f in b.scan.boundaries()
            if f["properties"]["N03_004"] == name
        ]
    )
    area = sh.union_all([b.scan.zone(b.cell(r["mesh"]), 3500) for r in entries.values()])
    sh.prepare(area)
    sh.prepare(boundary)
    rows = list(b.records([code], area, boundary))
    keys = {audit.digest(g): j for j, (g, _, _) in enumerate(rows)}
    # Keep only potential immediate neighbours in memory.
    groups = {i: [keys[k] for k in LEGACY[i][1]] for i in entries}
    points = set(j for group in groups.values() for j in group)
    footprint = union([rows[j] for j in points])
    hits = sorted(
        sh.STRtree([r[0] for r in rows]).query(footprint.buffer(0.001), predicate="intersects")
    )
    return [rows[j] for j in hits]


def historic(data):
    # Full precision only. A clipped study or rounded summary cannot supply
    # a missing gate. Run 82's replay carries unrounded component statistics.
    for r in data[inputs.RETURN_SCALE]["history"]:
        yield "history", r["town"], str(r["run"]) + "/" + str(r["row"]), r
    for k, r in data[inputs.BATCH]["plots"].items():
        yield "batch", r["municipality"], k, r
    for k, r in data[inputs.TRIM]["parents"].items():
        yield "trim", r.get("municipality"), k, r
    for name, t in data[inputs.COMPONENTS]["towns"].items():
        for r in t["rows"]:
            if r.get("trim"):
                yield "component trim", name, r["trim"]["outline"], r["trim"]
    for r in data[inputs.RESTATION]["rows"]:
        for n, a in enumerate(r["attempts"]):
            yield "station", r["town"], str(r["row"]) + "/" + str(n), a
    for key, r in data[inputs.TBAR_DECISION]["rows"].items():
        yield "lift", r["town"], key, r
    for r in data[inputs.DECISIONS]["cards"]:
        yield "decision", r["municipality"], r["id"], r
    for src, group in [
        ("preview", data[inputs.PREVIEW_SEARCH]),
        *data.get(CURRENT, {}).get("groups", {}).items(),
    ]:
        for name, t in group["towns"].items():
            for r in t["trials"]:
                yield src, name, r["outline"], r


CURRENT = inputs.CURRENT_SEARCH
SOURCES = [
    p
    for p in inputs.dependencies(inputs.WHOLELOT)
    if p in inputs.PRODUCTS
    and p not in (inputs.LANDUSE, inputs.PERMITS, inputs.DECISION_PROOF, inputs.SEEDS)
]


def coarse_band(row):
    # Coarse readings direct replay only. They never enter classify().
    values = [row.get(k) for k in ("vertical_m", "return_m", "lidar_return_5m", "lidar_return_10m")]
    values += [r.get("return_m") for r in row.get("lidar_grids", [])]
    return any(v is not None and inputs.RETURN_MIN - 10 <= v < inputs.RETURN_MIN for v in values)


def scan():
    data = {key: inputs.cached_payload(key) for key in SOURCES}
    counts = Counter()
    pending = []
    frontier = []
    old = data[inputs.BATCH]["near_misses"]
    coarse = [i for i, r in enumerate(old) if r.get("region") != "Honshu"]
    if {i for i in coarse if coarse_band(old[i])} != set(LEGACY):
        raise ValueError("Update the pinned MOJ replay set before publishing")
    pending.extend(["legacy", old[i]["municipality"], i, []] for i in coarse if i not in LEGACY)
    counts["legacy"] = len(coarse)
    for origin, town, key, r in historic(data):
        counts[origin] += 1
        v = numbers(
            dict(
                relief_1a=r.get("relief_1a", r.get("relief")),
                return_msr=r.get("return_msr") or r,
                graded_3m=r.get("graded_3m"),
                graded_5m=r.get("graded_5m"),
            )
        )
        pair = r.get("graded")
        if isinstance(pair, list) and len(pair) == 2:
            v.update(graded_3m=pair[0], graded_5m=pair[1])
        paths = [[]]
        needs = r.get("needs") or []
        if r.get("return_mode") == "graded" or "graded" in needs or "return_graded" in needs:
            paths.append(["graded"])
        for path in paths:
            miss = misses(v, path)
            if miss is None:
                pending.append([origin, town, key, path])
            elif len(miss) == 1 and miss[0]["shortfall"] <= 10:
                frontier.append(
                    dict(
                        source=origin,
                        town=town,
                        outline=key,
                        values=v,
                        misses=miss,
                        needs=path,
                        gate=r.get("gate", r.get("stop")),
                        tier="held",
                        km=r.get("km"),
                        snow=r.get("floor"),
                    )
                )
    return dict(
        counts=dict(counts),
        replayed=sorted(LEGACY),
        pending_status="re-measure needed",
        pending=pending,
        frontier=frontier,
        pipeline_towns=len(data[inputs.PIPELINE]["towns"]),
        snow_sites=len(data[inputs.FLOOR_CURRENCY]["sites"]),
    )


def stamps():
    return inputs.stamp(inputs.dependencies(inputs.WHOLELOT), product=inputs.WHOLELOT)


def legacy(i, rows, budget):
    r = b.read(inputs.BATCH)["near_misses"][i]
    name = r["municipality"]
    by_key = {audit.digest(g): j for j, (g, _, _) in enumerate(rows)}
    ids = [by_key[k] for k in LEGACY[i][1]]
    lots = [rows[j] for j in ids]
    g = union(lots)
    old = b.scan.island_terrain(g)
    key = b.lot_key(dict(municipality=name, parcels=[x[1] for x in lots]))
    if (
        len(ids) != r["parcel_count"]
        or round(b.core.to_metres(g, b.core.local_crs(g)).area / 10000, 4) != r["area_ha"]
        or b.climate.mesh_code(*old["run"][0][::-1]) != r["mesh"]
        or old["terrain"]["return_15_25_m"] != r["return_m"]
        or ("reserved_id" in r and key != b.read("scripts/snowrecon_batch_ids.json")[r["reserved_id"]])
    ):
        raise ValueError("legacy identity drift " + str(i))
    needs = ["graded"] if r.get("return_mode") == "graded" else []
    measured = measure(g, budget, graded=bool(needs))
    result = dict(
        source=i,
        town=name,
        outline=audit.digest(g),
        fingerprint=key,
        needs=needs,
        tier="re-measure needed",
    )
    if measured:
        m = measured[0]
        fail = misses(numbers(m), needs)
        result.update(
            values=numbers(m), coverage=m["coverage_ratio"], misses=fail, dem=m["dem1a_sha256"]
        )
        if fail is not None:
            result["tier"] = "held"
    print("Legacy", i, name, result.get("values"), flush=True)
    return result, set(ids), measured


def analyze(windows, indices, pistes, budget):
    seeds = {}
    parents = []
    # Reserve the full ten-record replay before optional cat windows.
    for i, (code, keys) in LEGACY.items():
        by_hash = {audit.digest(r[0]): r for r in windows[code]}
        budget.take(union([by_hash[k] for k in keys]), 0)
    for i, (code, _) in LEGACY.items():
        rows = windows[code]
        rec, ids, m = legacy(i, rows, budget)
        parents.append(rec)
        fail = rec.get("misses")
        if not fail or len(fail) != 1 or fail[0]["shortfall"] > 10:
            continue
        items = [rows[j] for j in sorted(ids)]
        rec.update(inspect(items, m, indices, pistes, budget, rec["town"]))
        print("Frontier", i, rec["tier"], rec["gates"], flush=True)
        if not rec["gates"]["registry"]:
            continue
        clean, _ = b.filter_lots([r[0] for r in rows], *indices[:2])
        clean = [
            j
            for j in clean
            if not b.ski_overlap(rows[j][0], pistes)
            and b.status(rows[j][0], indices) in ("none", "notice")
        ]
        if ids <= set(clean):
            seeds[i] = (rows, ids, clean, m[1], union(items))
    trials = []
    for r in sorted(parents, key=lambda r: min(r.get("km", {"missing": float("inf")}).values())):
        if r["source"] in seeds:
            rows, ids, clean, ev, g = seeds[r["source"]]
            trials.extend(explore(r, rows, ids, clean, indices, pistes, budget, ev, g))
    return parents + trials


def build():
    from concurrent.futures import ProcessPoolExecutor

    budget = Budget()
    with ProcessPoolExecutor(3) as pool:
        near = pool.submit(nearby)
        jobs = {
            code: pool.submit(legacy_window, code)
            for code in sorted({entry[0] for entry in LEGACY.values()})
        }
        base, rows = near.result()
        cells = [b.cell(b.read(inputs.BATCH)["near_misses"][i]["mesh"]) for i in LEGACY]
        mask = sh.union_all(
            [b.scan.zone(g, 5000) for g in cells]
            + [sh.box(*sh.total_bounds([r[0] for r in rows])).buffer(0.05)]
        )
        sh.prepare(mask)
        indices, pistes = b.layers(mask), b.ski_index()
        records = search33(budget, base, rows, indices, pistes)
        records[0]["source"] = "Run 78 base 33"
        for r in records:
            if "geometry" in r:
                r["view"] = sight(sh.geometry.shape(r["geometry"]), budget, r["town"])
        print("Akaigawa", budget.summary(), flush=True)
        records.extend(analyze({code: j.result() for code, j in jobs.items()}, indices, pistes, budget))
    return finish(records, budget, [*rows, *jobs[LEGACY[12][0]].result()])


def finish(records, budget, context):
    seen = set()
    unique = []
    for r in records:
        if r["fingerprint"] in seen:
            continue
        seen.add(r["fingerprint"])
        unique.append(r)
    for r in sorted(unique, key=lambda r: bool(r.get("parent"))):
        if "gates" in r and "view" not in r:
            r["view"] = sight(sh.geometry.shape(r["geometry"]), budget, r["town"])
    return review(unique, budget.summary(), context)


def decide(row):
    # Keep live gates untouched. Release lookup rows only when both normals
    # clear the floor while the snow-source decision is pending.
    needs = [k for k in row["needs"] if k != "discretion"]
    for a in row["attempts"]:
        a["gates"]["current_snow"] = a["snow"]["G02-22"]["verdict"] == "pass"
        a["tier"] = classify(row["values"], a["gates"], needs)
    winner = min(
        row["attempts"],
        key=lambda a: ("conditional", "discretion", "unverified", "held").index(a["tier"]),
    )
    row.update(winner, needs=needs)
    if winner["tier"] == "discretion":
        needs.append("discretion")


def map_lots(records, context):
    # Geometry only. Reuse shared lots across every alternative, keyed by the
    # same polygon digest as the audit. Neighbours convey no eligibility.
    shown = [r for r in records if r["tier"] in ("discretion", "conditional", "unverified")]
    by_hash = {audit.digest(g): (g, pin) for g, _, pin in context}
    shapes = {}
    for r in shown:
        selected = {lot["fingerprint"] for lot in r["lots"]}
        pin = r["audit"]["sha256"]
        if not all(by_hash[k][1] == pin for k in selected):
            raise ValueError("parcel archive mismatch")
        outline = sh.geometry.shape(r["geometry"])
        window = b.scan.zone(outline, 100)
        r["neighbors"] = sorted(
            k
            for k, (g, source) in by_hash.items()
            if k not in selected and source == pin and g.intersects(window)
        )
        for k in selected.union(r["neighbors"]):
            shapes[k] = sh.geometry.mapping(by_hash[k][0])
    return dict(sorted(shapes.items()))


def review(unique, usage, context):
    return dict(
        _inputs=stamps(),
        map_lots=map_lots(unique, context),
        status=PENDING,
        margin=MARGIN,
        inventory=scan(),
        caps=CAPS,
        usage=usage,
        records=unique,
    )


def packet(report):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "fingerprint",
            "town",
            "lot_fingerprint",
            "latitude",
            "longitude",
            "所在",
            "地番",
            "area_m2",
            "map_link",
            "cutoff",
            "measured_m",
            "shortfall_m",
            "needs",
            "snow_g02_12",
            "snow_g02_22",
            "tier",
            "status",
        ]
    )
    for r in report["records"]:
        if r["tier"] != "discretion":
            continue
        (miss,) = r["misses"]
        x, y = r["point"]
        for lot in r["lots"]:
            writer.writerow(
                [
                    r["fingerprint"],
                    r["town"],
                    lot["fingerprint"],
                    y,
                    x,
                    lot["所在"],
                    lot["地番"],
                    f'{lot["area_m2"]:.2f}',
                    f"https://maps.gsi.go.jp/#17/{y}/{x}/&base=seamlessphoto",
                    miss["cutoff"],
                    f'{miss["value"]:.2f}',
                    f'{miss["shortfall"]:.2f}',
                    "+".join(r["needs"]),
                    *[r["snow"][s]["cm"] for s in currency.SOURCES],
                    r["tier"],
                    PENDING,
                ]
            )
    return buf.getvalue()


def publish(data):
    content = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    REPORT.write_text(content)
    CSV.write_text(packet(data))
    print(data["usage"], Counter(r["tier"] for r in data["records"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", choices=["hokkaido"], required=True)
    parser.add_argument("--retest", action="store_true", required=True)
    parser.parse_args()
    publish(build())
