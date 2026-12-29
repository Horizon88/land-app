"""Run 90. Re-search whole Hokkaido lots under current normals, outside live gates."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_components as c
import snowrecon_decision_deck as deck
import snowrecon_inputs as inputs
import snowrecon_opportunity as grid
import snowrecon_pipeline as pipeline
import snowrecon_preview_search as preview

GROUPS = {"furano": "美瑛町 上富良野町 富良野市 中富良野町 占冠村 南富良野町".split(),
          "niseko-rusutsu": "倶知安町 京極町 喜茂別町 赤井川村 仁木町 余市町 留寿都村".split(),
          "otaru-sapporo": "小樽市 札幌市 古平町".split()}
SOURCE = "G02-22"
OPEN = {"open", "no_parcel", "parcel_unknown", "doyu_partial"}
EXTRA = {"doyu", "unknown", "limit"}


def scope(names):
    cells = inputs.cached_payload(inputs.FLOOR_CURRENCY)["cells"]
    return {k:dict(town=r["town"], region=r["region"], screen=r["screen"])
            for r in inputs.cached_payload(inputs.GRID)["cells"] if r["town"] in names
            for k in r["codes"] if grid.current_pass(cells[k])}


def windows(towns):
    features = b.scan.boundaries()
    pins = {Path(x["url"]).name[:5]: x for x in b.read(pipeline.MANIFEST)}
    for name, town in towns.items():
        codes = town["codes"]
        if not codes:
            continue
        halo = {x for code in codes for i, (x, _) in enumerate(b.climate.neighborhood(code))
                if 1 <= i//5 <= 3 and 1 <= i%5 <= 3}
        area = sh.union_all([b.cell(x) for x in sorted(halo)])
        # Sapporo has one N03_007 and XML archive per ward.
        parts = {}
        for ft in features:
            p = ft["properties"]
            if p["N03_004"] != name:
                continue
            district = p["N03_002"].removesuffix("振興局").removesuffix("総合")
            town["registry"] = (district, name) in b.japan.LISTED
            parts.setdefault(p["N03_007"], []).append(sh.make_valid(sh.geometry.shape(ft["geometry"])))
        if not parts:
            raise ValueError(name)
        for jis in sorted(parts):
            boundary = sh.union_all(parts[jis])
            if boundary.intersects(area):
                yield name, pins[jis], area.intersection(boundary), boundary, len(codes)


def load(window):
    name, pin, area, boundary, _ = window
    if name == "赤井川村":
        return c.load(window)
    sh.prepare(boundary)
    return [r for r in c.trim.archive((pin, area)) if boundary.covers(r[0])], {}


def inventory(towns):
    ws = list(windows(towns))
    with ProcessPoolExecutor(2) as pool:
        jobs = [(w[0], pool.submit(load, w)) for w in ws]
        mask = sh.union_all([w[2].envelope.buffer(.05) for w in ws])
        sh.prepare(mask)
        indices = b.layers(mask)
        public, pistes = bst.public_index(mask), b.ski_index()
        for name, town in towns.items():
            rows, seeds = [], {}
            for key, job in jobs:
                if key == name:
                    lots, found = job.result()
                    rows.extend(lots)
                    seeds.update(found)
            print(name, "lots", len(rows), flush=True)
            stats, growth, studies, paths = pipeline.current_inventory(name, rows, indices, public, pistes)
            town.update(inventory=stats, growth=growth)
            print(name, stats, growth, flush=True)
            yield name, rows, seeds, studies, paths, indices, public, pistes


def funnel(names, rows):
    towns = {}
    for name in names:
        group = {k:r for k,r in rows.items() if r["town"] == name}
        region, = {r["region"] for r in group.values()}
        towns[name] = dict(region=region, cells=len(group), screens=dict(Counter(r["screen"] for r in group.values())),
                           codes=sorted(k for k,r in group.items() if r["screen"] in OPEN), trials=[])
    return towns


def priority(km, relief, outline):
    return min(km.values()), -relief, outline


def distances(g, lifts, areas):
    return deck.proximity(list(g.centroid.coords[0]), lifts, areas)


class Search(preview.Search):
    def __init__(self, towns):
        self.policy = inputs.policy(preview=True, source=SOURCE)
        self.used = preview.claimed()
        for r in b.read(inputs.BATCH)["plots"].values():
            self.used.update(bst.parcel_keys(r["municipality"], inputs.parcel_refs(r)))
        self.tested = set()
        self.sites = []
        self.towns = towns
        self.lifts = b.read(inputs.DECISION_PROOF)["lifts"]
        self.areas = dict(deck.lift_areas())

    def log(self, name, stage, geom):
        row = super().log(name, stage, geom)
        row.update(floor_src=SOURCE, km=distances(geom, self.lifts, self.areas))
        return row

    def check_site(self, name, base, geom, result, region):
        listed = self.towns[name]["registry"]
        site = preview.audit_site(name, base, geom, result, region, source=SOURCE, registry=listed)
        if site:
            site["needs"].insert(0, "mesh_src="+SOURCE)
            site.update(km=distances(geom, self.lifts, self.areas),
                        lane="verify-doyu" if listed else "conditional",
                        cat_km=result["cat"]["cat_route_km"])
        return site

    def replay(self, name, seeds, indices, public, pistes):
        for key in ("3", "4"):
            lower, upper = seeds[key]
            parts = [g for g, _, _ in lower+upper]
            clear, ski = bst.roles(parts, *indices[:2], public)
            if clear != list(range(len(lower))) or ski != list(range(len(lower), len(parts))):
                raise ValueError("Run 76 roles changed")
            geom = sh.union_all(parts)
            row = self.log(name, "akaigawa_"+key, geom)
            if not self.budget.reserve(c.tiles(geom)):
                continue
            stats, review = Counter(), {}
            detail = dict(region=self.towns[name]["region"], lane="replay")
            bst.evaluate(name, lower, upper, indices, pistes, stats, trim=detail, policy=self.policy,
                         review=review, reserve=lambda g: self.budget.reserve(c.tiles(g), 0))
            row.update(gate=c.reason(stats), **{k:v for k,v in detail.items() if k not in ("region","lane")})
            if "low" in review:
                row["base_cell"] = b.climate.mesh_code(*review["low"][::-1])
            if row["gate"] == "passed":
                row["gate"] = "ski_through_policy"
            print(name, key, row, flush=True)

    def group(self, towns):
        self.budget = c.Budget(**c.LIMITS)
        work = []
        for name, rows, seeds, studies, paths, indices, public, pistes in inventory(towns):
            if name == "赤井川村":
                self.replay(name, seeds, indices, public, pistes)
            for item in studies:
                relief, _, g = item[:3]
                work.append((priority(distances(g, self.lifts, self.areas), relief, c.digest(g)),
                             name, "component", rows, item))
            for path in paths:
                base = [rows[i] for i in path]
                g = sh.union_all([r[0] for r in base])
                relief, _ = c.coarse(g)
                work.append((priority(distances(g, self.lifts, self.areas), relief or 0, c.digest(g)),
                             name, "bst", base, None))
        for order, name, stage, rows, item in sorted(work, key=lambda x: x[:3]):
            if stage == "component":
                self.study(name, rows, item, indices, pistes)
            else:
                self.trial(name, stage, rows, indices, pistes)
        for town in towns.values():
            town["stages"] = preview.summary(town["trials"])
        return dict(tiles=len(self.budget.keys), slots=self.budget.used, towns=towns)


def measure_group(towns):
    search = Search(towns)
    outcome = search.group(towns), search.sites
    print("Measured", next(iter(towns)), outcome[0]["slots"], outcome[0]["tiles"], flush=True)
    return outcome


def run(groups):
    names = [name for group in groups for name in GROUPS[group]]
    rows = scope(names)
    resumed = grid.resume_snow(names)
    rows.update(resumed)
    # Listed/unfinished cells need a separate registry-only screen. Do not
    # relabel these as snow resumes, or overwrite their live A13 verdicts.
    extra = {k:dict(r, screen="pending") for k,r in rows.items() if r["screen"] in EXTRA}
    if len(resumed) + len(extra) > grid.RESUME_CAP:
        raise ValueError("split the search into smaller groups")
    grid.screen_current(extra)
    rows.update(extra)
    towns = funnel(names, rows)
    results, sites = {}, []
    # Independent geographic budgets. Publish in priority order even if a
    # later group's inventory finishes first. Lot keys include municipality.
    with ProcessPoolExecutor(3) as pool:
        jobs = {g:pool.submit(measure_group, {n:towns[n] for n in GROUPS[g]}) for g in groups}
        for g, job in jobs.items():
            results[g], new = job.result()
            sites.extend(new)
            print(g, results[g]["tiles"], results[g]["slots"], len(new), flush=True)
    return dict(floor_src=SOURCE, groups=results, sites=sites,
                resumed={k:r["screen"] for k,r in resumed.items()},
                extra={k:r["screen"] for k,r in extra.items()})


def annotate(report, *, check=False):
    """Label evaluated bases only. An unmeasured trial never inherits its window's pass."""
    sites = {s["fingerprint"]:s["needs"] for s in report["sites"]}
    regions = inputs.cached_payload(inputs.FLOOR_CURRENCY)["regions"]
    towns = [v for g in report["groups"].values() for v in g["towns"].values()]
    codes = {r["base_cell"] for t in towns for r in t["trials"] if "base_cell" in r}
    cm = grid.depths(codes, True, source=SOURCE)
    for town in towns:
        region = town["region"]
        fit = b.climate.floor_fields(regions[region][SOURCE])
        for row in town["trials"]:
            labels = dict(needs=sites[row["outline"]] if row["gate"] == "passed" else None)
            if "base_cell" in row:
                value = cm.get(row["base_cell"])
                labels.update(base_cm=value, floor_v1=b.climate.verdict(value, *fit["v1"][1:]))
                if region == "Kamikawa":
                    labels["floor_v2"] = b.climate.verdict(value, *fit["v2"][1:])
                if "floor" in row and row["floor"] != labels.get("floor_v2", labels["floor_v1"]):
                    raise ValueError("inconsistent G02-22 base")
            if check:
                if any(k not in row or row[k] != v for k,v in labels.items()):
                    raise ValueError("wrong current-normal trial label")
            else:
                row.update(labels)
    return report


def check_packets():
    """Independently compare every parcel annotation with its published base cell."""
    import csv
    expected = inputs.snow_labels()
    expected.update({c["id"]:c["G02-22"] for c in inputs.cached_payload(inputs.CURRENT_CARDS)["cards"]
                     if c["lane"] == "conditional"})
    seen = set()
    for suffix in ("batch", "preview", "conditional"):
        path = inputs.ROOT / f"data/snowrecon_handoff_{suffix}.csv"
        with path.open(newline="") as f:
            for row in csv.DictReader(f):
                key = row["id"]
                if [row[k] for k in inputs.SNOW_COLUMNS] != list(map(str, inputs.snow_fields(expected[key]))):
                    raise ValueError("stale snow label " + key)
                if suffix == "batch" and expected[key]["verdict"] == "fail" and row["check"] != inputs.SNOW_HOLD:
                    raise ValueError("missing snow hold " + key)
                seen.add(key)
    if seen != expected.keys():
        raise ValueError("handoff does not cover Run 89 sites")


def validate(report):
    groups = report["groups"]
    if list(groups) != list(GROUPS) or report["floor_src"] != SOURCE:
        raise ValueError("current-normal search coverage")
    rows = scope(sum(GROUPS.values(), []))
    if len(report["resumed"]) + len(report["extra"]) > grid.RESUME_CAP:
        raise ValueError("cell cap")
    for key, kinds in (("resumed", {"snow"}), ("extra", EXTRA)):
        selected = report[key]
        if set(selected) != {k for k,r in rows.items() if r["screen"] in kinds}:
            raise ValueError("unexpected " + key + " cells")
    for key in ("resumed", "extra"):
        for code, screen in report[key].items():
            if screen not in OPEN | {"road", "forest", "park", "limit", "relief", "unknown"}:
                raise ValueError("unrecognised terrain screen")
            rows[code]["screen"] = screen
    annotate(report, check=True)
    passed = {}
    replayed = []
    for group, result in groups.items():
        if (list(result["towns"]) != GROUPS[group] or not 0 <= result["slots"] <= c.LIMITS["components"]
                or not 0 <= result["tiles"] <= c.LIMITS["tiles"]):
            raise ValueError("group budget or sequence")
        slots = 0
        expected = funnel(GROUPS[group], rows)
        for name, town in result["towns"].items():
            trials = town["trials"]
            if (any(town[k] != v for k,v in expected[name].items() if k != "trials")
                    or town["stages"] != preview.summary(trials)
                    or town["registry"] != any(n == name for _,n in b.japan.LISTED)
                    or town["inventory"]["lots"] != town["growth"]["parcels"]
                    or sum(r["stage"] == "component" for r in trials) != town["inventory"].get("relief", 0)
                    or sum(r["stage"] == "bst" for r in trials) != town["growth"].get("base_only", 0)):
                raise ValueError("current search funnel " + name)
            for r in trials:
                if r["floor_src"] != SOURCE or set(r["km"]) != deck.RESORTS.keys():
                    raise ValueError("missing source or distance")
                slots += int("dem1a_sha256" in r or r["gate"] in ("geometry", "blocked"))
                slots += 2 * int("station" in r)
                if r["stage"].startswith("akaigawa_"):
                    replayed.append((name, r["stage"]))
                if r["gate"] == "passed":
                    passed[r["outline"]] = (name, town["registry"], r)
        if slots != result["slots"]:
            raise ValueError("MSR count " + group)
    if replayed != [("赤井川村", "akaigawa_"+k) for k in ("3","4")]:
        raise ValueError("missing Run 76 controls")
    used = Search({}).used
    for site in report["sites"]:
        name, listed, trial = passed.pop(site["fingerprint"])
        keys = bst.parcel_keys(name, site["lots"])
        needed = preview.needs(site)
        if (not keys or keys & used or len(keys) != len(site["lots"]) or name != site["town"]
                or site["lane"] != ("verify-doyu" if listed else "conditional")
                or needed is None or site["needs"] != ["mesh_src="+SOURCE, *needed]
                or not trial["cat"] or trial["tbar"] != site["fits"] or trial["floor"] != "pass"
                or trial["coverage_ratio"] != 1 or trial["road_m"] > 1000 or trial["steep"] >= inputs.STEEP_LIMIT
                or trial["relief_1a"] < inputs.RETURN_MIN or site["audit"] not in inputs.PASSING
                or site["natural"] != inputs.natural_pass(trial)
                or site["graded"] != [trial["graded_3m"], trial["graded_5m"]]):
            raise ValueError("ineligible G02-22 result")
        # Reopen pinned XML and repeat the full trim, station, audit and floor path.
        candidates = []
        for w in windows({name: result_town(groups, name)}):
            candidates.extend(r for r in load(w)[0] if bst.parcel_keys(name, [r[1]]) & keys)
        geom = sh.union_all([r[0] for r in candidates])
        mask = geom.envelope.buffer(.05)
        sh.prepare(mask)
        indices = b.layers(mask)
        clear, _ = b.filter_lots([r[0] for r in candidates], *indices[:2])
        if len(candidates) != len(clear) or len(clear) != len(keys) or c.digest(geom) != trial["outline"]:
            raise ValueError("incomplete or blocked XML lots")
        again = Search({name:dict(region=site["region"], registry=listed, trials=[])})
        again.budget = c.Budget(**c.LIMITS)
        again.trial(name, "bst", candidates, indices, b.ski_index())
        if again.sites != [site]:
            raise ValueError("current-normal re-gate changed")
        used.update(keys)
    if passed:
        raise ValueError("unreported pass")


def result_town(groups, name):
    return next(r["towns"][name] for r in groups.values() if name in r["towns"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", default=",".join(GROUPS))
    args = parser.parse_args()
    groups = args.groups.split(",")
    if groups != [g for g in GROUPS if g in groups]:
        parser.error("use priority order, without duplicates")
    if groups != list(GROUPS):
        parser.error("publication requires the complete group set")
    report = run(groups)
    annotate(report)
    validate(report)
    path = inputs.ROOT / inputs.CURRENT_SEARCH
    path.write_text(json.dumps(inputs.stamped(inputs.CURRENT_SEARCH, report), ensure_ascii=False,
                               allow_nan=False, indent=1)+"\n")
