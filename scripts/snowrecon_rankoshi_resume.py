"""Run 98. Resume only the pinned Run 96 and Run 93 limits and road stops."""

import argparse
from collections import Counter, deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np
import shapely as sh

import snowrecon_niseko_g02_22 as prior
import snowrecon_g02_22_resume as resume
from snowrecon_g02_22_resume import b, bst, c, grid, inputs, old

A, B, C = GROUPS = ("rankoshi-deferred", "belt-limits", "rankoshi-roads")
CAPS = {A: (120, 1500), B: (100, 1200), C: (40, 400)}
NAME = "蘭越町"
R96 = "154733fcb9058f5abc54481aac31b1197764b13d"
R97 = "57ee11392039d6157d057d0439abf62a4370eb6a"
PINS = {
    R96: (
        "docs/snowrecon_niseko_g02_22.json",
        "fe3588f262581696c5bf9bfc454fcd497c85653044ec0bee7bcfa829c40421e2",
    ),
    R97: (
        "docs/snowrecon_furano_roads.json",
        "bb0e84f977c17512ac3826296cab5ea27dc0dda323e4db8ae36fa721fb0bc540",
    ),
}
BOOK = "docs/snowrecon_candidate_book.json"
REPORT = inputs.ROOT / "docs/snowrecon_rankoshi_resume.json"
PACKET = inputs.ROOT / "data/snowrecon_handoff_rankoshi.csv"
MANIFEST = inputs.ROOT / "data/snowrecon_gsi_rdcl_manifest_r98.json"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


@lru_cache(None)
def pinned(commit):
    if commit == R96:
        require(hashlib.sha256(prior.REPORT.read_bytes()).hexdigest() == PINS[R96][1], "Run 96 snapshot")
        return inputs.cached_payload(inputs.NISEKO_SEARCH)
    return prior.bounds.pinned(commit, *PINS[commit])


def stamp():
    deps = (
        *resume.SOURCES,
        inputs.NISEKO_SEARCH,
        "scripts/snowrecon_niseko_g02_22.py",
        inputs.RESUME,
        inputs.CURRENT_CARDS,
        inputs.WHOLELOT,
        inputs.COVERAGE_BOUNDS,
        inputs.AUDIT,
        inputs.GRID,
        BOOK,
        "data/snowrecon_snowline.json",
        "scripts/snowrecon_rankoshi_resume.py",
        "scripts/snowrecon_g02_22_resume.py",
        "scripts/snowrecon_restation.py",
        "scripts/snowrecon_coverage_bounds.py",
    )
    return inputs.stamp(tuple(dict.fromkeys(deps)), product=inputs.RESUME)


def source_rows():
    town = pinned(R96)["towns"][NAME]
    cells = [r for r in town["cells"] if r["native"]["gate"] == "limit"]
    require([r["code"] for r in cells] == town["funnel"]["cell_limits"], "cell list")
    trims = [r for r in town["trials"] if r["stage"] == "trim"]
    a = [r for r in trims if r["gate"] == "limit"]
    roads = [r for r in trims if r["gate"] == "road"]
    belt = []
    for group in ("kiroro-side", "niseko-registry"):
        for row in inputs.cached_payload(inputs.RESUME)["groups"][group]["rows"]:
            if row["gate"] == "limit":
                belt.append((group, row, None))
            for trim in row.get("trims", []):
                if trim["gate"] == "limit":
                    belt.append((group, row, trim))
    require(
        (len(cells), len(a), len(belt), sum(t is not None for _, _, t in belt), len(roads))
        == (170, 1, 45, 3, 75),
        "scope drift",
    )
    return cells, a[0], belt, roads


def exclusions():
    groups = b.read(BOOK)["groups"]
    sites = [s for g in groups for s in [g, *g["alternatives"]]]
    for commit in PINS:
        sites.extend(pinned(commit)["sites"])
    return prior.reserved() | prior.book_hashes(sites)


class Search(resume.Resume):
    def __init__(self, towns, budget, used):
        old.Search.__init__(self, towns)
        self.used.update(resume.exclusions())
        self.budget = budget
        self.hashes = used

    def test_base(self, name, base, idx, pistes):
        before = len(self.sites)
        try:
            row = super().test_base(name, base, idx, pistes)
        except sh.errors.GEOSException as exc:
            # A transformed historical AMX proxy can be invalid. Never fix
            # cadastral geometry or skip the audit to publish a result.
            import traceback

            frames = traceback.extract_tb(exc.__traceback__)
            if not any(
                f.name == "metrics"
                and f.filename.endswith("snowrecon_handoff_audit.py")
                and "old_pct" in f.line
                for f in frames
            ):
                raise
            require(len(self.sites) == before and self.budget.reserve(set()), "audit retry budget")
            detail = dict(region=self.towns[name]["region"], lane="component")
            stats = Counter()
            bst.evaluate(
                name,
                base,
                [],
                idx,
                pistes,
                stats,
                trim=detail,
                component=dict(graded=True),
                policy=self.policy,
                reserve=lambda g: self.budget.reserve(c.tiles(g), 0),
            )
            require(c.reason(stats) == "passed", "audit replay drift")
            detail.pop("lane")
            return dict(
                detail, outline=c.digest(geom(base)), gate="audit", reason="historical AMX topology"
            )
        if len(self.sites) > before:
            site = self.sites[-1]
            keys = prior.book_hashes([site])
            if keys & self.hashes:
                self.sites.pop()
                row["gate"] = "shared_lot"
            else:
                self.hashes.update(keys)
                site["access"] = b.access(site["low"], idx[4], details=True)
        return row


def geom(base):
    return sh.union_all([p[0] for p in base])


def recover(parent, targets, base, roads, budget):
    # Rebuild one corridor from its exact MOJ members and check the trim sequence.
    g = geom(base)
    require(parent["outline"] == c.digest(g), "parent fingerprint")
    m, info = c.measure(g, budget, graded=True)
    require(m and m["dem1a_sha256"] == parent["dem1a_sha256"], "parent DEM")
    chain = c.trims([p[0] for p in base], roads, c.corridor(g, info), b.core.local_crs(g))
    found = {}
    for t, ids in zip(targets, chain):
        subset = [base[i] for i in ids]
        require(c.digest(geom(subset)) == t["outline"], "trim order")
        found[t["outline"]] = subset
    require(len(found) == len(targets), "missing trim")
    return found


def budget(group):
    slots, tiles = CAPS[group]
    return c.Budget(tiles, slots)


def outcome(rows):
    return dict(
        records=len(rows),
        measured=sum("coverage_ratio" in r for r in rows),
        full=sum(r.get("coverage_ratio") == 1 for r in rows),
        gates=dict(Counter(r["gate"] for r in rows)),
        finds=sum(r["gate"] in ("passed", "discretion") for r in rows),
        limit=sum(r["gate"] == "limit" for r in rows),
    )


def funnel(rows):
    def by(key):
        return {k: outcome([r for r in rows if r[key] == k]) for k in sorted({r[key] for r in rows})}

    return dict(total=outcome(rows), towns=by("town"), stages=by("stage"))


def finish(rows, cap, sites):
    for s in sites:
        prior.sight_lines(s, cap)
    missing = [k for k in sorted(cap.keys) if b.lidar.load(*k, 17) is None]
    summary = funnel(rows)
    print(summary["total"], "slots", cap.used, "tiles", len(cap.keys), flush=True)
    return dict(rows=rows, funnel=summary, tiles=len(cap.keys), slots=cap.used, missing_z17=missing)


def backup(row, base):
    if row["gate"] == "coverage":
        row["gaps"] = prior.gaps(geom(base), row, row["stage"] == "component")


def rankoshi(cap):
    town = pinned(R96)["towns"][NAME]
    w = prior.window(NAME, town)
    require(w[1]["sha256"] == town["archive_sha256"], "archive")
    rows, idx, pistes, (stats, growth, studies, paths) = prior.inventory(w)
    require(
        stats == town["inventory"] and growth == town["growth"] and len(paths) == town["paths"], "inventory"
    )
    key = source_rows()[1]["parent"]
    (parent,) = [t for t in town["trials"] if t["stage"] == "component" and t["outline"] == key]
    (ids,) = [v[1] for v in studies if c.digest(v[2]) == key]
    targets = [t for t in town["trials"] if t.get("parent") == key]
    return recover(parent, targets, [rows[i] for i in ids], idx[-1], cap), idx, pistes


def survey_terrain(row):
    # Informational only. A snow cell is not a parcel assembly.
    g = b.cell(row["code"])
    if row["coverage_ratio"] < 1:
        evidence = dict(row, dem1a_sha256=row["sha256"])
        return dict(gaps=prior.gaps(g, evidence, False))
    result = b.lidar.msr(g)
    return dict(cell_msr=result)


def deferred(data, cap, used):
    bases, idx, pistes = data
    cells, trim, _, _ = source_rows()
    runner = Search({NAME: dict(registry=True, region=prior.REGION)}, cap, used)
    base = bases[trim["outline"]]
    trial = dict(
        town=NAME, stage="trim", parent=trim["parent"], **runner.test_base(NAME, base, idx, pistes)
    )
    backup(trial, base)
    rows = []
    for r in sorted(cells, key=prior.priority):
        observation = prior.survey(r, cap)
        item = dict(
            town=NAME,
            stage="survey",
            code=r["code"],
            cm22=r["cm22"],
            niseko_km=r["niseko_km"],
            relief_5a=r["relief_5a"],
            **observation
        )
        if "ratio" in item:
            item["coverage_ratio"] = item.pop("ratio")
        rows.append(item)
    require(all(r["gate"] == "observed" for r in rows[:60]), "minimum survey fallback")
    from concurrent.futures import ProcessPoolExecutor

    qualified = [
        r
        for r in rows
        if r.get("coverage_ratio", 0) >= b.lidar.MIN_COVERAGE
        and (r["coverage_ratio"] < 1 or r["relief_m"] >= inputs.RETURN_MIN)
    ]
    require(cap.reserve(set(), len(qualified)), "cell slot cap")
    with ProcessPoolExecutor(2) as pool:
        for item, diagnostic in zip(qualified, pool.map(survey_terrain, qualified)):
            item.update(diagnostic)
    return finish(rows + [trial], cap, runner.sites), runner.sites


def belt_work(cap):
    work = []
    towns = {}
    for group in ("kiroro-side", "niseko-registry"):
        scope = resume.scope(group)
        for name, rows, _, studies, paths, idx, _, pistes in old.inventory(scope):
            wanted = [(r, t) for gr, r, t in source_rows()[2] if gr == group and r["town"] == name]
            lookup = {c.digest(g): [rows[i] for i in ids] for _, ids, g, *_ in studies}
            for ids in paths:
                base = [rows[i] for i in ids]
                lookup[c.digest(geom(base))] = base
            for r, t in wanted:
                key = r["outline"]
                if r["stage"] == "component_trim":
                    base = resume.restore_trim(scope[name], r["index"], studies, rows, idx[-1], cap)
                else:
                    base = lookup[key]
                row = {
                    k: r[k]
                    for k in (
                        "town",
                        "index",
                        "stage",
                        "outline",
                        "priority_cell",
                        "priority_cm",
                        "coarse_m",
                        "km",
                    )
                }
                if t:
                    base = recover(r, r["trims"], base, idx[-1], cap)[t["outline"]]
                    row.update(stage="trim", parent=key, outline=t["outline"])
                require(c.digest(geom(base)) == row["outline"], "B outline")
                km = row["km"]
                distance = min(km["niseko"], km["rusutsu"]) if group == "kiroro-side" else km["niseko"]
                order = (-(row["priority_cm"] or -1), distance, -row["coarse_m"], row["outline"])
                work.append((order, row, base, idx, pistes))
        towns.update(scope)
    return towns, sorted(work, key=lambda x: x[0])


def belt(used, cap, prepared):
    towns, work = prepared
    runner = Search(towns, cap, used)
    queue = deque()
    rows = []

    def test(row, base, idx, pistes):
        name = row["town"]
        if row["stage"] == "component":
            chain = resume.component(row, base, cap, idx[-1])
            row.pop("trims", None)
            if chain:
                queue.append((row, base, idx, pistes, chain))
        else:
            row.update(runner.test_base(name, base, idx, pistes))
        if row["gate"] == "coverage" and row["coverage_ratio"] >= b.lidar.MIN_COVERAGE:
            require(cap.reserve(set()), "bounds cap")
        backup(row, base)
        print(name, row["stage"], row["gate"], cap.used, len(cap.keys), flush=True)
        rows.append(row)

    for _, row, base, idx, pistes in work:
        test(row, base, idx, pistes)
    # Round-robin only over newly opened corridors. No extra seed cells.
    while queue:
        parent, base, idx, pistes, chain = queue.popleft()
        ids = next(chain, None)
        if ids is None:
            continue
        row = dict(town=parent["town"], stage="expansion", parent=parent["outline"])
        test(row, [base[i] for i in ids], idx, pistes)
        if row["gate"] not in ("passed", "discretion", "shared_lot", "limit"):
            queue.append((parent, base, idx, pistes, chain))
    return finish(rows, cap, runner.sites), runner.sites


def low_point(g, record, cap):
    # The Run 96 grade domain is the entire whole-lot base. Rebuild its exact
    # zero-offset 3 m station, without consuming a fresh 16-grid MSR slot.
    require(cap.reserve(c.tiles(g), 0), "road tile cap")
    source = b.lidar.surface(g)
    require(source[2:] == (1, record["relief_1a"], record["dem1a_sha256"]), "road DEM drift")
    z, dst, inside = b.lidar.resample(g, *source[:2], 3)
    y, x = np.unravel_index(np.where(inside, z, np.inf).argmin(), z.shape)
    low = list(b.core.transformer(b.core.local_crs(g), 4326)(*(dst * (x + 0.5, y + 0.5))))
    require(b.climate.mesh_code(*low[::-1]) == record["base_cell"], "changed base")
    return low


def road_pass(distance):
    return distance is not None and distance <= 1000


def road_order(data):
    bases, idx, pistes = data
    roads = source_rows()[3]
    cm = grid.depths({r["base_cell"] for r in roads}, True, source=old.SOURCE)
    lift = b.read(inputs.DECISION_PROOF)["lifts"]["niseko"]["point"]
    work = []
    for prev in roads:
        base = bases[prev["outline"]]
        g = geom(base)
        dist = b.core.hav_km((g.centroid.y, g.centroid.x), lift[::-1])
        relief = c.coarse(g)[0]
        order = (-cm[prev["base_cell"]], dist, -(relief or 0), prev["outline"])
        work.append((order, prev, base, g))
    return sorted(work, key=lambda x: x[0])


def roads(data):
    cap = budget(C)
    manifest = {}
    rows = []
    _, idx, pistes = data
    points = {}
    policy = inputs.policy(preview=True, source=old.SOURCE)
    for order, prev, base, g in road_order(data):
        low = low_point(g, prev, cap)
        if tuple(low) not in points:
            osm = b.access(low, idx[4], details=True)
            # Include the full access() query box for distance reporting even beyond
            # the gate. evaluate() independently queries its usual 1005 m window.
            tree = b.scan.gsi_road_index(sh.Point(low).buffer(0.025), manifest=manifest)
            gsi = b.access(low, tree, details=True)
            points[tuple(low)] = (osm, gsi)
        osm, gsi = points[tuple(low)]
        require(round(osm["distance_m"], 2) == prev["road_m"], "changed OSM road")
        # Run 79 screen_station exits before voting if natural return fails.
        # Never treat a graded endpoint as a natural station or invent a vote.
        require(not inputs.natural_pass(prev), "natural station candidate requires review")
        row = {
            k: prev[k]
            for k in (
                "town",
                "outline",
                "parent",
                "base_cell",
                "coverage_ratio",
                "relief_1a",
                "dem1a_sha256",
                "median",
                "p25",
                "graded_3m",
                "graded_5m",
                "steep",
            )
        }
        row.update(
            stage="road",
            low=low,
            osm=osm,
            gsi=gsi,
            station="ineligible: natural return",
            votes=None,
            cm22=-order[0],
            niseko_km=order[1],
            relief_5a=-order[2],
        )
        selected = min(filter(None, [osm, gsi]), key=lambda p: p["distance_m"])
        row.update(road_src=selected["road_src"], road_m=selected["distance_m"])
        if cap.reserve(set()):
            stats = Counter()
            review = {}
            bst.evaluate(
                NAME,
                base,
                [],
                idx,
                pistes,
                stats,
                trim=dict(region=prior.REGION, lane="component"),
                road_tiles=manifest,
                component=dict(graded=True),
                policy=policy,
                review=review,
                reserve=lambda geom: cap.reserve(c.tiles(geom), 0),
            )
            require(
                review["low"] == low and review["metrics"]["return_msr"]["median"] == prev["median"],
                "changed MSR",
            )
            row.update(replay="bst", gate=c.reason(stats))
        else:
            row.update(replay="pinned MSR", gate="limit" if road_pass(row["road_m"]) else "road")
        require((row["gate"] == "road") == (not road_pass(row["road_m"])), "access mismatch")
        require(row["gate"] != "passed", "unexpected road lead needs full publication review")
        rows.append(row)
    print("Road bases", points, flush=True)
    return finish(rows, cap, []), manifest


def rank(site):
    key = resume.rank_key(site)
    return (*key[:5], site["road_src"], *key[5:])


def packet(sites):
    return resume.packet(sites).replace("snowrecon_g02_22_resume.html#", "snowrecon_rankoshi_resume.html#")


def publish(groups, sites, manifest, before):
    prior.enrich(sites)
    for site in sites:
        site["id"] = "R98-" + site["fingerprint"][:12]
        site["road_src"] = site["access"]["road_src"]
        if site["lane"] != "verify-doyu":
            site.pop("alternative_needs", None)
    sites.sort(key=rank)
    require(before == stamp(), "inputs changed")
    require(len(sites) == sum(g["funnel"]["total"]["finds"] for g in groups.values()), "incomplete audit")
    tiles = json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
    csv = packet(sites)
    report = dict(
        provenance=before,
        pins=PINS,
        manifest_sha256=hashlib.sha256(tiles.encode()).hexdigest(),
        packet_sha256=hashlib.sha256(csv.encode()).hexdigest(),
        groups=groups,
        sites=sites,
    )
    text = prior.bounds.serialize(report) + "\n"
    # Stage all products only after the entire search succeeded. Install the
    # hash-bearing report last so interrupted installs cannot validate.
    with tempfile.TemporaryDirectory(dir=inputs.ROOT) as folder:
        outputs = {MANIFEST: tiles, PACKET: csv, REPORT: text}
        for path, content in outputs.items():
            (Path(folder) / path.name).write_text(content)
        for path in outputs:
            (Path(folder) / path.name).replace(path)
    print("Run 98 complete", len(sites), "leads", len(manifest), "GSI keys")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", choices=[",".join(GROUPS)], default=",".join(GROUPS))
    parser.parse_args()
    before = stamp()
    used = exclusions()
    groups = {}
    cap = budget(A)
    # Rebuild the independent belt inventory while A surveys its own cells.
    from concurrent.futures import ThreadPoolExecutor

    belt_cap = budget(B)
    with ThreadPoolExecutor(1) as executor:
        prepared = executor.submit(belt_work, belt_cap)
        data = rankoshi(cap)
        groups[A], sites = deferred(data, cap, used)
        groups[B], other = belt(used, belt_cap, prepared.result())
    groups[C], manifest = roads(data)
    publish(groups, sites + other, manifest, before)


if __name__ == "__main__":
    main()
