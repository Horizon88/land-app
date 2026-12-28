"""Search clear whole lots under the three pending switches. No batch writer."""
import argparse
from collections import Counter
from itertools import combinations
import json

import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_components as c
import snowrecon_handoff_audit as audit
import snowrecon_inputs as inputs
import snowrecon_restation as station

FURANO = c.TOWNS[-5:]
AREAS = {"furano": FURANO, "rusutsu-kiroro-otaru": ["留寿都村", "赤井川村", "小樽市"],
         "date-sobetsu": ["伊達市", "壮瞥町"]}
SWITCHES = ("return_graded", "tbar_flag", "Kamikawa")
SUBSETS = [keys for n in range(4) for keys in combinations(SWITCHES, n)]


def gates(row, keys):
    return (row["fixed"] and (row["natural"] or "return_graded" in keys and
            min(v or 0 for v in row["graded"]) >= inputs.RETURN_MIN)
            and inputs.lift_pass(row["fits"], {"tbar_role": "flag" if "tbar_flag" in keys else "gate"})
            and row["v2" if "Kamikawa" in keys and (row.get("region") == "Kamikawa" or row["town"] in FURANO) else "v1"])


def needs(row):
    passes = [list(keys) for keys in SUBSETS if gates(row, keys)]
    return passes[0] if passes else None


def scenarios(sites):
    previous = inputs.cached_payload(inputs.TBAR_DECISION)["scenarios"]
    for keys in SUBSETS:
        mode = "flag" if "tbar_flag" in keys else "gate"
        entry, = [s for s in previous if s["role"] == mode and s["graded"] == ("return_graded" in keys)]
        before = entry["kamikawa_v2" if "Kamikawa" in keys else "verified"]
        yield dict(switches=list(keys), replayed=before, searched=before+sum(gates(s, keys) for s in sites))


def claimed():
    policy = inputs.cached_payload(inputs.POLICY_REPORT)
    plots = b.read(inputs.BATCH)["plots"]
    keys = set()
    for pid in policy["verified_ids"] + list(policy["plots"]):
        r = plots[pid]
        keys.update(bst.parcel_keys(r["municipality"], inputs.parcel_refs(r)))
    lift = inputs.cached_payload(inputs.TBAR_DECISION)
    for pid in {k for s in lift["scenarios"] for k in s["added"]}:
        r = lift["rows"][pid]
        keys.update(bst.parcel_keys(r["town"], r["map"]["parcels"]))
    return keys


def cells():
    screens = set.union(*(b.scan.TARGET_SCREENS[k] for k in b.NORTH_KINDS))
    grid = b.read(inputs.GRID)["cells"]
    fit = b.read("data/snowrecon_snowline.json")["regions"]["Kamikawa"]["floor_v2"]
    for names in AREAS.values():
        for name in names:
            rows = [r for r in grid if r["town"] == name]
            field = "v2" if name in FURANO else "active"
            codes = sorted(k for r in rows if r[field] == "pass" and r["screen"] in screens for k in r["codes"])
            town = dict(cells=len(codes), stages={}, trials=[])
            if name in FURANO:
                old = sorted(b.resumed_cells([name]))
                if not set(old) <= set(codes):
                    raise ValueError("missing Run 76 cells")
                marginal = {k for r in rows if r["v2"] == "marginal" for k in r["codes"]}
                cm = b.climate.load_mesh(marginal, b.climate.mesh()["sha256"])
                town.update(run76=len(old), marginal=len(marginal), band=fit["band"],
                            lower_pass=sorted(k for k in marginal if
                                b.climate.verdict(cm.get(k), fit["band"][0], fit["se"]) == "pass"))
            yield name, town


def audit_site(name, base, geom, result, region, *, source=None, registry=False):
    refs = [{k: r[1][k] for k in ("所在", "地番")} for r in base]
    sha, = {r[2] for r in base}
    key = audit.digest(geom)
    local = b.core.to_metres(geom, b.core.local_crs(geom))
    row = dict(municipality=name, parcels=refs, parcel_count=len(base), area_ha=local.area/10000,
               parcel_geometries=[sh.geometry.mapping(r[0]) for r in base], chiban_source="MOJ 2026 XML "+sha)
    report = audit.audit(key, row, dict(geometry=sh.geometry.mapping(geom)),
                         {audit.key(ref): g for g, ref, _ in base}, {}, preview=True)
    m, ev = result["metrics"], result["evidence"]
    natural = c.natural(m)
    if not natural and not all(geom.covers(sh.geometry.shape(ev[k]["geometry"]))
                               for k in ("return_track", "graded_5m_track")):
        return None
    location, _ = b.japan.screen_towns({key: (geom, False)})[key]
    if not location or location[1] != name or (location in b.japan.LISTED) != registry:
        return None
    plans = [p for p, _ in b.permits.features(b.japan.CACHE / "A13-15_01_GML.zip", geom.envelope.buffer(.001))]
    area = local.intersection(b.core.to_metres(sh.union_all(plans), b.core.local_crs(geom))).area
    permit = b.permits.permit_level(0, area/10000)
    if permit not in ("light", "standard") or report["status"] not in inputs.PASSING or report["fixes"]:
        return None
    options = {"source": source} if source else {}
    v1 = b.floor(name, result["low"], region=region, version="v1", **options) == "pass"
    v2 = b.floor(name, result["low"], region=region, version="v2", **options) == "pass" if region == "Kamikawa" else v1
    site = dict(town=name, fingerprint=key, lots=refs, audit=report["status"], fixed=True,
                low=result["low"], road_m=result["distance"], cat=result["cat"]["feasible"],
                fits=bool(result["lift"]), natural=natural, graded=[m["graded_3m"], m["graded_5m"]],
                v1=v1, v2=v2)
    if source:
        site.update(floor_src=source, region=region)
    site["needs"] = needs(site)
    if site["needs"] is None:
        raise ValueError("preview re-gate")
    site["lane"] = "conditional" if site["needs"] else "default"
    return site


class Search:
    def __init__(self):
        self.policy = inputs.policy(preview=True)
        self.budget = c.Budget(**c.LIMITS)
        self.used = claimed()
        self.tested = set()
        self.sites = []
        self.towns = dict(cells())

    def log(self, name, stage, geom):
        row = dict(stage=stage, outline=audit.digest(geom), gate="limit")
        self.towns[name]["trials"].append(row)
        return row

    def check_site(self, name, base, geom, result, region):
        return audit_site(name, base, geom, result, region)

    def trial(self, name, stage, base, indices, pistes):
        geom = sh.union_all([r[0] for r in base])
        row = self.log(name, stage, geom)
        if row["outline"] in self.tested:
            row["gate"] = "repeat"
            return row
        if not self.budget.reserve(c.tiles(geom)):
            return row
        region = self.towns[name].get("region") or ("Kamikawa" if name in FURANO else "Shiribeshi")
        details = dict(region=region, lane="component")
        stats, review = Counter(), {}
        result = bst.evaluate(name, base, [], indices, pistes, stats, trim=details, policy=self.policy,
                              component=dict(graded=self.policy["return_graded"]), review=review,
                              reserve=lambda g: self.budget.reserve(c.tiles(g), 0))
        row.update(gate=c.reason(stats), **{k:v for k,v in details.items() if k not in ("region","lane")})
        if "low" in review and self.policy.get("mesh_src") == "G02-22":
            row["base_cell"] = b.climate.mesh_code(*review["low"][::-1])
        if row["gate"] == "road" and c.natural(review["metrics"]):
            result = self.restation(name, row, base, geom, indices, region, review["metrics"])
        if result:
            keys = bst.parcel_keys(name, [r[1] for r in base])
            if self.used & keys:
                row["gate"] = "shared_lot"
            else:
                site = self.check_site(name, base, geom, result, region)
                if site:
                    self.sites.append(site)
                    self.used.update(keys)
                else:
                    row["gate"] = "audit"
        # A cat approach or re-station can exhaust the budget after the DEM pass.
        if row["gate"] != "limit":
            self.tested.add(row["outline"])
        print(name, stage, row["outline"][:12], row["gate"], self.budget.used, len(self.budget.keys), flush=True)
        return row

    def restation(self, name, row, base, geom, indices, region, metrics):
        # Run 79 repeats MSR and votes on sixteen station grids. Both cat legs
        # use the same tile budget, including approach from the public road.
        if not self.budget.reserve(set(), 2):
            row["gate"] = "limit"
            return
        failed, record = station.screen_station(
            name, geom, {"base": geom}, base, indices, policy=self.policy, region=region,
            reserve=lambda a, b: self.budget.reserve(c.tiles(a) | c.tiles(b), 0))
        row["station"] = failed[0] if failed else "passed"
        if failed:
            if "limit" in failed:
                row["gate"] = "limit"
            return
        top, cat, lift, evidence = record["construction"]
        if self.policy.get("mesh_src") == "G02-22":
            row["base_cell"] = b.climate.mesh_code(*record["station"][::-1])
        row.update(gate="passed", cat=True, tbar=bool(lift), floor="pass", road_m=record["road_m"])
        return dict(low=record["station"], top=top, distance=record["road_m"],
                    cat=cat, lift=lift, metrics=metrics, evidence=evidence)

    def study(self, name, rows, item, indices, pistes, prior=None):
        _, group, geom = item[:3]
        stage = "resume" if prior else "component"
        row = self.log(name, stage, geom)
        if prior:
            row["skip"] = prior["trials"]
        metrics, info = c.measure(geom, self.budget, graded=True)
        if metrics is None:
            return
        row.update(coverage_ratio=metrics["coverage_ratio"], msr=c.spans(metrics),
                   graded=[metrics["graded_3m"],metrics["graded_5m"]], dem1a_sha256=metrics["dem1a_sha256"])
        if prior and prior["dem"] != row["dem1a_sha256"]:
            raise ValueError("changed historic DEM")
        if not metrics["return_msr"]:
            row["gate"] = "coverage"
        elif not c.natural(metrics) and (metrics["graded_1a"] or 0) < inputs.RETURN_MIN:
            row["gate"] = "return"
        else:
            row["gate"] = "corridor"
            lots = [rows[i][0] for i in group]
            chain = c.trims(lots, indices[-1], c.corridor(geom, info), b.core.local_crs(geom))
            for n, ids in enumerate(chain, 1):
                if n <= row.get("skip", 0):
                    continue
                base = [rows[group[i]] for i in ids]
                trial = self.trial(name, stage+"_trim", base, indices, pistes)
                if trial["gate"] in ("limit", "passed", "shared_lot"):
                    break
        print(name, stage, row["outline"][:12], row["gate"], self.budget.used, len(self.budget.keys), flush=True)

    def resume(self, name, indices, public, pistes):
        history = {r["row"]: r for r in b.read(inputs.RETURN_SCALE)["history"]
                   if r["town"] == name and r.get("kind") == "study" and r["run"] == 80
                   and r["stop"] in ("tbar","limit")}
        if not history:
            return
        window, = b.windows(b.TARGET, b.NORTH_KINDS, resumed=[name])
        rows, seeds = c.resumed_studies(name, b.load_window(window), indices, public)
        _, candidates, _ = c.inventory(rows, indices, public, pistes)
        for item in c.search_area(rows, candidates, indices[-1], c.neighbourhood(name, seeds)):
            prior = history.pop(audit.digest(item[2]), None)
            if prior:
                self.study(name, rows, item, indices, pistes, prior)
        if history:
            raise ValueError("unresolved Run 82 studies")

    def town(self, name, rows, indices, public, pistes):
        town = self.towns[name]
        stats, work, _ = c.inventory(rows, indices, public, pistes)
        town["inventory"] = dict(stats)
        for item in work:
            self.study(name, rows, item, indices, pistes)
        growth = Counter()
        for path, upper in bst.assemblies(rows, indices, public, growth, name=name, preview=True):
            if upper:
                raise ValueError("ski-through disabled")
            self.trial(name, "bst", [rows[i] for i in path], indices, pistes)
        town["growth"] = dict(growth)
        print(name, stats, growth, flush=True)

    def build(self):
        windows = list(c.windows(self.towns, floors=dict.fromkeys(FURANO,"v2")))
        resumed = set()
        for name, rows, _, indices, public, pistes in c.source_data(windows):
            for area, names in AREAS.items():
                if name in names and area not in resumed:
                    for target in names:
                        self.resume(target, indices, public, pistes)
                    resumed.add(area)
            self.town(name, rows, indices, public, pistes)
        for town in self.towns.values():
            town["stages"] = summary(town["trials"])
        return dict(towns=self.towns, sites=self.sites, scenarios=list(scenarios(self.sites)),
                    tiles=len(self.budget.keys), slots=self.budget.used)


def summary(trials):
    return {stage: dict(Counter(r["gate"] for r in trials if r["stage"] == stage))
            for stage in sorted({r["stage"] for r in trials})}


def validate(data):
    expected = dict(cells())
    if list(data["towns"]) != list(expected) or not 0 <= data["tiles"] <= c.LIMITS["tiles"]:
        raise ValueError("preview scope or tile cap")
    history = {(r["town"], r["row"]): r["trials"] for r in b.read(inputs.RETURN_SCALE)["history"]
               if r["run"] == 80 and r.get("kind") == "study" and r["stop"] in ("limit", "tbar")}
    pinned = {p["study"] for p in b.read("scripts/snowrecon_tbar_seeds.json").values()}
    resumed = {(n, r["outline"]): r["skip"] for n, t in data["towns"].items()
               for r in t["trials"] if r["stage"] == "resume"}
    if resumed != history or any(sha not in pinned for _, sha in resumed):
        raise ValueError("wrong continuation points")
    slots, passed = 0, {}
    for name, town in data["towns"].items():
        trials = town["trials"]
        if (town["stages"] != summary(trials) or
                any(town[k] != v for k,v in expected[name].items() if k not in ("stages", "trials"))):
            raise ValueError("preview cells or stages " + name)
        counts = Counter(r["stage"] for r in trials)
        if counts["component"] != town.get("inventory", {}).get("relief", 0) or (
                counts["bst"] != town.get("growth", {}).get("base_only", 0)):
            raise ValueError("preview inventory " + name)
        for r in trials:
            slots += int("dem1a_sha256" in r or r["gate"] in ("geometry","blocked"))
            slots += 2 * int("station" in r)
            if r["gate"] == "passed":
                passed[r["outline"]] = name, r
    if not slots == data["slots"] <= c.LIMITS["components"]:
        raise ValueError("preview measurement count")
    occupied = claimed()
    for site in data["sites"]:
        name, trial = passed.pop(site["fingerprint"])
        keys = bst.parcel_keys(name, site["lots"])
        if (not keys or occupied & keys or name != site["town"] or len(keys) != len(site["lots"])
                or site["needs"] != needs(site) or site["needs"] is None
                or site["lane"] != ("conditional" if site["needs"] else "default")
                or not site["cat"] or not trial["cat"] or trial["tbar"] != site["fits"]
                or trial["coverage_ratio"] != 1 or trial["road_m"] > 1000
                or trial["steep"] >= inputs.STEEP_LIMIT or trial["relief_1a"] < inputs.RETURN_MIN
                or trial["floor"] != "pass" or site["audit"] not in inputs.PASSING
                or site["natural"] != inputs.natural_pass(trial)
                or site["graded"] != [trial["graded_3m"], trial["graded_5m"]]):
            raise ValueError("unverified search result")
        # Reconcile the reported references against pinned whole XML lots.
        # Only nonempty publications require source access.
        window, = c.windows([name], floors=dict.fromkeys(FURANO, "v2"))
        rows = [r for r in c.trim.archive((window[1], window[3]))
                if (name, *audit.key(r[1])) in keys]
        geom = sh.union_all([r[0] for r in rows])
        mask = geom.envelope.buffer(.05)
        sh.prepare(mask)
        indices = b.layers(mask)
        clear, _ = b.filter_lots([r[0] for r in rows], *indices[:2])
        if (len(clear) != len(keys) or len(rows) != len(keys) or audit.digest(geom) != site["fingerprint"]
                or not window[3].covers(geom) or b.ski_overlap(geom, b.ski_index())
                or b.status(geom, indices) not in ("none", "notice")):
            raise ValueError("preview whole-lot clearance")
        occupied.update(keys)
    if passed or list(scenarios(data["sites"])) != data["scenarios"]:
        raise ValueError("missing result or incorrect scenario totals")


def run():
    data = Search().build()
    validate(data)
    product = inputs.PREVIEW_SEARCH
    (inputs.ROOT / product).write_text(json.dumps(inputs.stamped(product,data), ensure_ascii=False,
                                                allow_nan=False, indent=1)+"\n")
    print(data["scenarios"], data["tiles"], data["slots"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    run()
