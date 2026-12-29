"""Run 96. Search listed Shiribeshi towns without publishing to the live deck."""

import argparse
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
import math
import snowrecon_resorts as resorts

import shapely as sh

import snowrecon_coverage_bounds as bounds
import snowrecon_g02_22_resume as resume
from snowrecon_g02_22_resume import b, bst, c, grid, inputs, old

TOWNS = ("ニセコ町", "蘭越町", "真狩村")
CAPS = dict(zip(TOWNS, [(120, 1500), (120, 1500), (60, 800)]))
REPORT = inputs.ROOT / "docs/snowrecon_niseko_g02_22.json"
PACKET = inputs.ROOT / "data/snowrecon_handoff_niseko.csv"
REGION = "Shiribeshi"


def priority(row):
    return (-row["margin_cm"], row["niseko_km"], -(row["relief_5a"] or 0), row["code"])


def census():
    depths = inputs.cached_payload(inputs.FLOOR_CURRENCY)["cells"]
    fit = b.read("data/snowrecon_snowline.json")[b.climate.region_key(old.SOURCE)][REGION]
    threshold = fit["mesh_cm_star"] + fit["mesh_se_cm"]
    lift = b.read(inputs.DECISION_PROOF)["lifts"]["niseko"]
    areas = b.read("data/snowrecon_floor_check.json")["regions"][REGION]["areas"]
    assert [a["base_lift"] for a in areas if a["name"] == "Niseko United"] == [lift["way"]]
    result = {
        n: dict(
            census={"doyu": Counter(), "doyu_partial": Counter()},
            cells=[],
            threshold_cm=threshold,
            lift=lift,
        )
        for n in TOWNS
    }
    for group in inputs.cached_payload(inputs.GRID)["cells"]:
        name, screen = group["town"], group["screen"]
        if name not in result or screen not in result[name]["census"]:
            continue
        assert any(n == name for _, n in b.japan.LISTED) and group["region"] == REGION
        for code in group["codes"]:
            town, region, cm12, cm22, _, verdict = depths[code][:6]
            assert town == name and region == REGION
            result[name]["census"][screen][verdict] += 1
            if verdict != "pass":
                continue
            box = b.cell(code)
            km = b.core.hav_km((box.centroid.y, box.centroid.x), lift["point"][::-1])
            result[name]["cells"].append(
                dict(
                    code=code, source=screen, cm12=cm12, cm22=cm22, margin_cm=cm22 - threshold, niseko_km=km
                )
            )
    return result


def screen(town, roads):
    for r in town["cells"]:
        code = r["code"]
        box = grid.snow.mesh_cell(code)
        heights = b.core.sample_polygon(box, 150, sample=grid.sample)
        r["screen"] = "pending"
        grid.terrain_screen(r, box, heights, roads, grid.sample)
        if r["screen"] == "unknown":
            r["screen"] = "pending"
            grid.resample_unknown(code, r, roads)
        r["stage1"] = r["screen"]
        r["relief_5a"] = c.coarse(box)[0]
    town["cells"].sort(key=priority)
    rows = {r["code"]: r for r in town["cells"]}
    town["stage2"], town["parcel_tiles"] = grid.stage_two(rows, ordered=True)


def survey(cell, budget):
    # Native cell observations are not assembly MSRs. Charge all unique tiles.
    geom = b.cell(cell["code"])
    keys = c.tiles(geom)
    if not budget.reserve(keys, 0):
        return dict(gate="limit")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda k: b.lidar.load(*k, 17) is not None, sorted(keys)))
    _, _, ratio, span, sha = b.lidar.surface(geom)
    return dict(gate="observed" if ratio else "no data", ratio=ratio, relief_m=span, sha256=sha)


def window(name, town):
    # Use Run 90 for the pinned municipality, then drop its snow halo.
    codes = sorted(r["code"] for r in town["cells"])
    group = {"codes": codes}
    (w,) = old.windows({name: group})
    if not group["registry"]:
        raise ValueError("registry lane required")
    mask = sh.union_all([b.cell(k) for k in codes]).intersection(w[3])
    return name, w[1], mask, *w[3:]


def inventory(w):
    rows, _ = old.load(w)
    mask = w[2].envelope.buffer(0.05)
    sh.prepare(mask)
    idx = b.layers(mask)
    public, pistes = bst.public_index(mask), b.ski_index()
    return rows, idx, pistes, old.pipeline.current_inventory(w[0], rows, idx, public, pistes)


def book_hashes(sites):
    return {c.digest(sh.geometry.shape(p["geometry"])) for s in sites for p in s["map"]["parcels"]}


BOOK = "e7e2dee15096faebe77acfc1c84d962d58d69a21"
BOOK_SHA = "13150b7acbef70f3f41a50f260627b495ae21e901b408da34e650c1003db3cc7"


@lru_cache(maxsize=1)
def book():
    return bounds.pinned(BOOK, "docs/snowrecon_candidate_book.json", BOOK_SHA)


def reserved():
    # Include alternatives in the pinned book as well as its underlying sources.
    sites = (
        inputs.cached_payload(inputs.RESUME)["sites"]
        + inputs.cached_payload(inputs.CURRENT_CARDS)["cards"]
        + inputs.cached_payload(inputs.DECISIONS)["cards"]
    )
    lots = book_hashes(sites)
    for group in book()["groups"]:
        lots.update(book_hashes([group, *group["alternatives"]]))
    for r in inputs.cached_payload(inputs.WHOLELOT)["records"]:
        if r["tier"] == "discretion":
            lots.update(p["fingerprint"] for p in r["lots"])
    for row in inputs.cached_payload(inputs.BATCH)["plots"].values():
        lots.update(c.digest(sh.geometry.shape(g)) for g in row.get("parcel_geometries", []))
    return lots


class Search(resume.Resume):
    def __init__(self, name):
        old.Search.__init__(self, {name: dict(registry=True, region=REGION)})
        self.used.update(resume.exclusions())
        self.hashes = reserved()
        slots, tiles = CAPS[name]
        self.budget = c.Budget(tiles, slots)

    def test_base(self, name, base, indices, pistes):
        start = len(self.sites)
        row = super().test_base(name, base, indices, pistes)
        if row.get("miss"):
            # Run 93 cannot waive unresolved title. Keep the measured miss.
            if row["gate"] in ("discretion", "audit"):
                row["gate"] = "unverified"
        if len(self.sites) > start:
            site = self.sites[-1]
            keys = book_hashes([site])
            if self.hashes & keys:
                self.sites.pop()
                row["gate"] = "shared_lot"
            else:
                self.hashes.update(keys)
        return row


def gaps(geom, row, component):
    keys = c.study_keys(geom) if component else c.tiles(geom)
    src = b.lidar.surface(geom, masks=True, tile_keys=keys)
    if src[4] != row["dem1a_sha256"]:
        raise ValueError("changed surface")
    patches, _ = bounds.patches(src, b.core.local_crs(geom))
    result = dict(
        count=len(patches),
        largest_m2=max((p["area_m2"] for p in patches), default=0),
        area_m2=sum(p["area_m2"] for p in patches),
    )
    if src[2] >= b.lidar.MIN_COVERAGE:
        task = bounds.item("r96", "niseko", row["town"], row["stage"], geom, [(geom, {}, None)])
        study, _ = bounds.measure(task)
        result["bounds"] = {
            k: study[k]
            for k in (
                "terrain",
                "verdict",
                "reason",
                "relief_lb",
                "return_lb",
                "steep_lb",
                "steep_ub",
                "graded_3m",
                "graded_5m",
                "miss",
            )
            if k in study
        }
    return result


def worklist(town, rows, studies, paths):
    cells = [b.cell(r["code"]) for r in town["cells"]]
    tree = sh.STRtree(cells)
    work = []
    for stage, groups in (("bst", paths), ("component", [item[1] for item in studies])):
        for ids in groups:
            base = [rows[i] for i in ids]
            g = sh.union_all([p[0] for p in base])
            hits = sorted(tree.query(g, predicate="intersects").tolist())
            relief = c.coarse(g)[0]
            work.append((hits[0], -(relief or 0), stage, c.digest(g), base, g, hits))
    return sorted(work, key=lambda w: w[:4])


def sight_lines(site, budget):
    # Pinned Run 95 targets use the Run 71 maxima. Charge new native ray
    # samples against the same town budget before surveying remaining cells.
    g = sh.geometry.shape(site["map"]["base"])
    used = set()
    observer = resorts.batch_highest(g, used)
    margins = {}
    rays = {}

    def sample(lon, lat):
        key = tuple(map(math.floor, b.core.tile_xy(lat, lon, 17)))
        if not budget.reserve({key}, 0):
            return None
        return resorts.batch_elevation(lon, lat, used)

    for name in ("niseko", "rusutsu", "yotei"):
        target = book()["targets"][name]
        clearance = resorts.clearance(observer, target, sample) if observer and target else None
        margins[name] = clearance
        if clearance is not None:
            rays[name] = [observer, target]
    site["map"]["rays"] = rays
    site.update(
        view_clear_m=margins,
        observer=observer,
        dem_layers=sorted(used),
        view_targets=inputs.view_flags("niseko", site["km"]["niseko"], margins)["view_targets"],
    )


def search(name, town, rows, idx, pistes, inventory):
    stats, growth, studies, paths = inventory
    runner = Search(name)
    budget = runner.budget
    trials = []
    queue = deque()

    def run(stage, base, g, codes, parent=None):
        row = dict(stage=stage, town=name, cells=codes, outline=c.digest(g))
        if parent:
            row["parent"] = parent
        if stage == "component":
            trims = resume.component(row, base, budget, idx[-1])
            row.pop("trims", None)
            if trims:
                queue.append((row, base, trims))
        else:
            row.update(runner.test_base(name, base, idx, pistes))
        if row["gate"] == "coverage":
            row["gaps"] = gaps(g, row, stage == "component")
        trials.append(row)
        print(name, stage, row["gate"], budget.used, len(budget.keys), flush=True)
        return row

    for _, _, stage, key, base, g, hits in worklist(town, rows, studies, paths):
        run(stage, base, g, [town["cells"][i]["code"] for i in hits])
    while queue:
        row, base, trims = queue.popleft()
        ids = next(trims, None)
        if ids is None:
            continue
        subset = [base[i] for i in ids]
        g = sh.union_all([r[0] for r in subset])
        trial = run("trim", subset, g, [k for k in row["cells"] if b.cell(k).intersects(g)], row["outline"])
        if trial["gate"] not in ("passed", "shared_lot", "limit"):
            queue.append((row, base, trims))
    town["assembly_tiles"] = len(budget.keys)
    for site in runner.sites:
        sight_lines(site, budget)
    town["view_tiles"] = len(budget.keys) - town["assembly_tiles"]
    for cell in town["cells"]:
        cell["native"] = survey(cell, budget)
    missing = [k for k in sorted(budget.keys) if b.lidar.load(*k, 17) is None]
    town.update(
        inventory=stats,
        growth=growth,
        paths=len(paths),
        trials=trials,
        slots=budget.used,
        tiles=len(budget.keys),
        missing_z17=missing,
    )
    return runner.sites


def summarize(town):
    rows = town["trials"]
    cells = town["cells"]
    return dict(
        cells=len(cells),
        windows=1,
        stage1=dict(Counter(r["stage1"] for r in cells)),
        stage2=dict(Counter(r["screen"] for r in cells if r["stage1"] == "pending")),
        native_cells=sum("sha256" in r["native"] for r in cells),
        native_full=sum(r["native"].get("ratio") == 1 for r in cells),
        cell_limits=[r["code"] for r in cells if r["native"]["gate"] == "limit"],
        stages={
            stage: resume.funnel([r for r in rows if r["stage"] == stage])
            for stage in ("bst", "component", "trim")
        },
        all=resume.funnel(rows),
    )


def surrounding(site, g):
    from tempfile import TemporaryDirectory
    from pathlib import Path

    (pin,) = [p for p in b.read(old.pipeline.MANIFEST) if p["sha256"] == site["audit"]["sha256"]]
    lots = [x for x, _, _ in c.trim.archive((pin, g.envelope.buffer(0.002)))]
    with TemporaryDirectory() as folder:
        path = Path(folder) / "near.geojson"
        b.write_neighbors(
            path,
            dict(parcel_geometries=[p["geometry"] for p in site["map"]["parcels"]]),
            g,
            surrounding=lots,
        )
        return json.loads(path.read_bytes())["features"][0]["geometry"]


def enrich(sites):
    if not sites:
        return
    classes = []
    roads = b.scan.road_index(classes=classes)
    sites.sort(key=resume.rank_key)
    for site in sites:
        site["id"] = "R96-" + site["fingerprint"][:12]
        g = sh.geometry.shape(site["map"]["base"])
        crs = b.core.local_crs(g)
        site["audit"]["lane"] = site["lane"]
        site["road_class"] = b.access(site["low"], roads, classes)["road_class"]
        path = b.japan.CACHE / bst.forest.ZIPS["Hokkaido"]
        mask = g.envelope.buffer(0.002)
        layer = bst.forest.load_envelope(path, mask)
        if bst.outside_indices([g], layer):
            site["alternative_needs"] = [
                "accept_a13_outside" if k == "verify-doyu" else k for k in site["needs"]
            ]
        for kind in ("kokuyu", "hoan"):
            shapes = bst.forest.load_kind(path, kind, mask, simplify=False)
            site["map"][kind] = sh.geometry.mapping(sh.union_all(shapes).intersection(mask))
        evidence = {}
        if not b.lidar.msr(g, evidence=evidence):
            raise ValueError("incomplete terrain")
        z, dst, inside = (evidence[k] for k in ("grid", "dst", "inside"))
        _, masks = b.terrain.diagnose(z, inside, 3, "DEM1A")
        site["map"]["steep"] = sh.geometry.mapping(
            b.core.from_metres(bounds.polygons(masks["steep"], dst), crs)
        )
        site["map"]["band"] = resume.return_outline(evidence, crs, g)
        site["map"]["outlines"] = surrounding(site, g)


def packet(sites):
    return resume.packet(sites).replace("snowrecon_g02_22_resume.html#", "snowrecon_niseko_g02_22.html#")


def stamp():
    paths = (
        *resume.SOURCES,
        inputs.GRID,
        inputs.RESUME,
        inputs.CURRENT_CARDS,
        inputs.WHOLELOT,
        inputs.COVERAGE_BOUNDS,
        inputs.AUDIT,
        "data/snowrecon_snowline.json",
        "scripts/snowrecon_niseko_g02_22.py",
        "scripts/snowrecon_coverage_bounds.py",
        "scripts/snowrecon_g02_22_resume.py",
    )
    return inputs.stamp(tuple(dict.fromkeys(paths)), product=inputs.RESUME)


def run_town(args):
    name, town = args
    w = window(name, town)
    town["archive_sha256"] = w[1]["sha256"]
    sites = search(name, town, *inventory(w))
    town["funnel"] = summarize(town)
    print(name, town["funnel"]["all"], flush=True)
    return town, sites


def main():
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--towns", choices=[",".join(TOWNS)], default=",".join(TOWNS))
    parser.parse_args()
    before = stamp()
    towns = census()
    roads = b.scan.road_index()
    for town in towns.values():
        screen(town, roads)
    sites = []
    with ProcessPoolExecutor(2) as pool:
        order = (TOWNS[0], TOWNS[2], TOWNS[1])
        for n, (town, found) in zip(order, pool.map(run_town, [(n, towns[n]) for n in order])):
            towns[n] = town
            sites.extend(found)
    enrich(sites)
    if stamp() != before:
        raise ValueError("inputs changed during search")
    report = dict(provenance=before, book_commit=BOOK, book_sha256=BOOK_SHA, towns=towns, sites=sites)
    text = bounds.serialize(report)
    REPORT.write_text(text + "\n")
    PACKET.write_text(packet(sites))
    print("Registry previews", len(sites), "verified 0")


if __name__ == "__main__":
    main()
