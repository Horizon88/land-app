"""Run 111. Keep protected ski terrain separate from all clearable lots."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import argparse, hashlib, json, os, shutil
import numpy as np
import shapely as sh
import snowrecon_backlog_105 as prev
from snowrecon_backlog_105 import b, c, fringe, inputs, require, view
from snowrecon_cache_complete import bst

CACHE = prev.CACHE.parent / "ski111"
SLOTS = 120


def scope():
    report = inputs.cached_payload(inputs.BACKLOG_105)
    sources = prev.pending()
    rows = {}
    held = []
    for row in report["rows"]:
        k = row["fingerprint"]
        if row["lot_hold"]:
            held.append(k)
        elif row["gate"] in ("return", "dem1a_pending"):
            rows[k] = {**sources[k], **row}
    require(len(rows) == 54 and len(held) == 2, "Run 108 scope")
    return report, rows, held


def priority(r):
    return (not r.get("view", {}).get("clear"), -r["margin_cm"], min(r["km"].values()), r["fingerprint"])


def queue(rows, cap):
    large = {k: r for k, r in rows.items() if r["missing"]}
    require(len(large) == 4, "large windows")
    return prev.ordered(large, cap)


def acquire(keys, manifest, cap, control=False):
    extra = sorted(set(keys) - manifest.keys())
    if len(manifest) + len(extra) > cap:
        return False
    CACHE.mkdir(exist_ok=True)
    with patch.object(prev, "CACHE", CACHE), ThreadPoolExecutor(4) as pool:
        tasks = [pool.submit(prev.tile, k, control) for k in extra]
        for k, f in zip(extra, tasks):
            manifest[k] = f.result()
            if control:
                print("Control", k, manifest[k]["status"], flush=True)
                require(manifest[k]["status"] == 200, "GSI unavailable")
    return all(manifest[k]["status"] == 200 for k in keys)


def preflight(rows, cap):
    keys = prev.controls(queue(rows, cap), rows)
    require(len(keys) == 3, "control count")
    manifest = {}
    acquire(keys, manifest, cap, True)
    return keys, manifest


def fetch_large(rows, manifest, cap):
    if cap == 1500:
        return
    for item in queue(rows, cap):
        r = rows[item["code"]]
        ok = acquire(r["missing"], manifest, cap)
        print("Window", r["order"], len(manifest), ok, flush=True)


def prepare(folder, paths, rows):
    """Stage complete numbered lots only. No archive extraction or extra fields."""
    for name in dict.fromkeys(r["town"] for r in sorted(rows.values(), key=priority)):
        view.space()
        path = paths[name]
        dest = folder / (path.stem + ".lots")
        if dest.exists():
            continue
        tmp = dest.with_suffix(".part")
        count = 0
        size = sum(p.stat().st_size for p in folder.iterdir())
        with tmp.open("wb") as f:
            for g, ref in b.whole_lots(fringe.stream(path)):
                line = json.dumps([ref["所在"], ref["地番"]], ensure_ascii=False).encode()
                raw = g.wkb
                require(size + f.tell() + len(raw) + len(line) + 5 <= prev.LIMIT, "scratch cap")
                f.write(line + b"\n" + len(raw).to_bytes(4, "big") + raw)
                count += 1
        tmp.replace(dest)
        print("Staged", name, count, dest.stat().st_size, flush=True)


def read_lots(folder, path):
    pin = view.digest(path)
    with (folder / (path.stem + ".lots")).open("rb") as stream:
        while line := stream.readline():
            place, number = json.loads(line)
            raw = stream.read(int.from_bytes(stream.read(4), "big"))
            yield sh.from_wkb(raw), dict(所在=place, 地番=number), pin


def known_tiles(prior, report):
    return {
        **prior["native"],
        **{k: t["sha256"] for k, t in report["manifest"].items() if t["status"] == 200},
    }


class Budget(view.LocalBudget):
    def __init__(self, prior, report, manifest, cap):
        self.manifest = manifest
        self.cap = cap
        self.start = known_tiles(prior, report)
        self.old = report["manifest"]
        self.original = view.native_path
        super().__init__(dict(self.start))
        self.tiles += cap
        self.components = SLOTS
        self.requests = []
        self.sync()

    def path(self, k):
        if k in self.old:
            return prev.cached(k)
        if k in self.manifest:
            return CACHE / (k.replace("/", "-") + ".png")
        return self.original(k)

    def sync(self):
        self.verified.update({k: t["sha256"] for k, t in self.manifest.items() if t["status"] == 200})

    def reserve(self, keys, count=1):
        extra = sorted({f"17/{x}/{y}" for x, y in keys} - self.verified.keys())
        if self.used + count > self.components:
            self.missing.update(extra)
            return False
        if extra:
            self.requests.append(extra)
            acquire(extra, self.manifest, self.cap)
            self.sync()
        return super().reserve(keys, count)


def top_return(g, source):
    z, dst, inside = b.lidar.resample(g, *source[:2], 3)
    evidence = {}
    b.lidar.diagnose(z, inside, 3, evidence=evidence)
    mask = evidence.get("return_mask")
    if mask is None or not mask.any():
        return None
    y, x = np.unravel_index(np.where(mask, z, -np.inf).argmax(), z.shape)
    return sh.Point(dst * (x + 0.5, y + 0.5)), float(z[y, x])


def variants(g, lots, tree, idx, pistes, public, boundary, best, claimed):
    """Run 66 contact and area rules. Visit nearest uphill contacts first."""
    if not best:
        return [], 0
    point, h = best
    crs = b.core.local_crs(g)
    base = b.core.to_metres(g, crs)
    cap = 3 * base.area
    memo = {}

    def adjacent(shape):
        hits = sorted(tree.query(shape.buffer(0.0005)))
        choices = [i for i in hits if i not in memo]
        if choices:
            gs = [lots[i][0] for i in choices]
            _, ski = bst.roles(gs, *idx[:2], public)
            allowed = set(ski)
            for j, i in enumerate(choices):
                memo[i] = None
                if j not in allowed:
                    continue
                a = gs[j]
                if not boundary.covers(a) or c.digest(a) in claimed:
                    continue
                if b.ski_overlap(a, pistes) or b.status(a, idx) not in ("none", "notice"):
                    continue
                local = b.core.to_metres(a, crs)
                if local.area > cap:
                    continue
                memo[i] = (local.area, local.distance(point))
        ids = [i for i in hits if memo[i] and lots[i][0] is not shape]
        if not ids:
            return []
        edges = b.graph([shape] + [lots[i][0] for i in ids], idx[-1], minimum=30)
        return [ids[j - 1] for i, j in edges if i == 0]

    contact = adjacent(g)
    heights = {}

    def uphill(ids, top, remaining):
        pool = [i for i in ids if memo[i][0] <= remaining]
        missing = sorted(set(pool) - heights.keys())
        if missing:
            sampled = b.heights_for([lots[i][0] for i in missing])
            heights.update({i: sampled.get(j) for j, i in enumerate(missing)})
        return sorted(
            [i for i in pool if heights[i] and heights[i][1] > top],
            key=lambda i: (memo[i][1], -heights[i][1], i),
        )

    initial = uphill(contact, h, cap)
    paths = []
    frontier = [(i,) for i in initial]
    while frontier and len(paths) < 20:
        path = frontier.pop(0)
        paths.append([lots[i] for i in path])
        if len(path) >= 10 or len(paths) >= 20:
            continue
        higher = uphill(
            set(adjacent(lots[path[-1]][0])) - set(path),
            heights[path[-1]][1],
            cap - sum(memo[i][0] for i in path),
        )
        frontier.extend(path + (i,) for i in higher)
    return paths, len(initial)


def unpack(folder, path, name, rows):
    lots = list(read_lots(folder, path))
    table = {c.digest(g): (g, p, h) for g, p, h in lots}
    bases = {}
    for k, r in rows.items():
        if r["town"] == name:
            bases[k] = prev.resolve(r, {name: table})
    return lots, bases


EXCLUSIONS = {
    "docs/snowrecon_backlog_106.json": {
        "commit": "ddaf8b5e145b4a576441b3a2c85326a01a4522c9",
        "sha256": "3563921860e54005cb903ebd93d93e8e7baedd24ffe61cf6928a51c8ea5b3343",
    },
    "docs/snowrecon_view_clear_dem1a.json": {
        "commit": "2152fdea18911b1d3888dca6d704a3901dd6fe43",
        "sha256": "9a42b84b276ffc4eb54676c18f028a5f0021d7b82d913c44dc8bb71a7f1c8e84",
    },
}


def previous_sites():
    """Read pending products from pinned local objects only, before the network guard."""
    import subprocess

    sites = []
    for path, pin in EXCLUSIONS.items():
        file = inputs.ROOT / path
        raw = (
            file.read_bytes()
            if file.exists()
            else subprocess.check_output(
                ["git", "show", pin["commit"] + ":" + path],
                cwd=inputs.ROOT,
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
            )
        )
        require(hashlib.sha256(raw).hexdigest() == pin["sha256"], "exclusion drift " + path)
        sites.extend(json.loads(raw)["sites"])
    return sites


def exclusions(sites):
    refs, hashes = view.claimed()
    for s in sites:
        parts = s["map"]["parcels"]
        refs.update(bst.parcel_keys(s["town"], parts))
        hashes.update(c.digest(sh.geometry.shape(p["geometry"])) for p in parts)
    return refs, hashes


def layout(lots, role):
    return [
        dict(
            geometry=sh.geometry.mapping(g),
            所在=p["所在"],
            地番=p["地番"],
            role=role,
            area_m2=b.core.to_metres(g, b.core.local_crs(g)).area,
        )
        for g, p, _ in lots
    ]


def rank(s):
    targets = set(s["base_view"]["clear"]) | set(s.get("ski_view", {}).get("clear", []))
    return (
        len(s["needs"]),
        "yotei" not in targets,
        -len(targets),
        not s["snow_robust"],
        min(s["km"].values()),
        s["cat_km_per_100m"],
        s["ski_ha"],
        s["road_m"],
        s["steep"],
        s["fingerprint"],
    )


def best_trial(trials):
    def merit(t):
        return (t["gate"] == "find", t.get("median", -1), t.get("p25", -1), -t["ski_ha"])

    return max(trials, key=merit) if trials else None


def mapdata(g):
    return sh.geometry.mapping(g.simplify(0.000015))


def collect(
    folder, rows, paths, idx, pistes, public, boundaries, budget, runner, terrain, targets, loader
):
    """Reconcile original surfaces and stage candidate chains before ordering MSR runs."""
    output = []
    variants_by_key = {}
    for name in dict.fromkeys(r["town"] for r in sorted(rows.values(), key=priority)):
        view.space()
        lots, bases = unpack(folder, paths[name], name, rows)
        tree = sh.STRtree([p[0] for p in lots])
        for k, (base, g) in bases.items():
            view.space()
            src = rows[k]
            is_b = bool(src["missing"])
            row = dict(
                fingerprint=k,
                town=name,
                order=src["order"],
                group="B" if is_b else "A",
                base_ha=src["ha"],
                outline=mapdata(g),
                trials=[],
                gate="dem1a_pending",
                eligible=0,
            )
            output.append(row)
            if is_b:
                halo = {
                    x
                    for code in src["codes"]
                    for i, (x, _) in enumerate(b.climate.neighborhood(code))
                    if 1 <= i // 5 <= 3 and 1 <= i % 5 <= 3
                }
                area = sh.union_all([b.cell(x) for x in sorted(halo)])
                require(all(area.intersects(p[0]) for p in base), "lot outside halo")
                row["missing"] = [key for key in src["keys"] if key not in budget.verified]
                # Only the Run 78 study area plus its interpolation halo enters MSR.
                # Keep outer rectangle 404s visible without filling terrain voids.
                if row["missing"]:
                    needed = {f"17/{x}/{y}" for x, y in c.study_keys(g)}
                    row["outside_study"] = [k for k in row["missing"] if k not in needed]
                    if needed.intersection(row["missing"]):
                        continue
                before = len(runner.sites)
                with prev.historical_overlay():
                    view.measure(row, base, idx, pistes, runner)
                row["base_view"] = prev.viewpoints(g, loader, terrain, targets)
                if len(runner.sites) > before:
                    site = runner.sites[-1]
                    site.update(
                        parent=k,
                        base_view=prev.viewpoints(
                            sh.geometry.shape(site["map"]["base"]), loader, terrain, targets
                        ),
                        ski_ha=0,
                    )
                    for p in site["map"]["parcels"]:
                        p["role"] = "base"
                if row["gate"] != "return":
                    continue
            else:
                row.update(base_view=src["view"], measurement=src["measurement"])
            source = b.lidar.surface(g, tile_keys=c.study_keys(g))
            require(source[4] == row["measurement"]["dem1a_sha256"], "surface drift " + k)
            start = top_return(g, source)
            del source
            paths_up, n = variants(
                g, lots, tree, idx, pistes, public, boundaries[name], start, runner.hashes
            )
            row.update(eligible=n, gate="no_eligible_skithrough" if not paths_up else "dem1a_pending")
            if paths_up:
                variants_by_key[k] = (base, paths_up)
            print("Prepared", row["order"], name, n, len(paths_up), flush=True)
        del lots, tree, bases
    return output, variants_by_key


def survey(folder, rows, report, prior, paths, cap, manifest, sites):
    terrain = view.Terrain(folder)
    budget = Budget(prior, report, manifest, cap)
    idx, pistes, rdcl = prev.layers(prior)
    boundaries = {n: g for n, _, _, g in view.archives(view.TOWNS, view.cells(view.TOWNS))}
    mask = sh.union_all([v.envelope.buffer(0.03) for v in boundaries.values()])
    public = bst.public_index(mask)
    with patch.object(fringe, "claimed", lambda: exclusions(sites)):
        runner = fringe.Search(prior["towns"], {})
    runner.budget = budget
    targets = {k: t["point"] for k, t in prior["targets"].items()}
    strict = view.offline_loader(budget.verified)

    def loader(x, y, z):
        return strict(x, y, z) if f"{z}/{x}/{y}" in budget.verified else None

    with patch.object(view, "native_path", budget.path), patch.object(
        b.lidar, "load", strict
    ), patch.object(b.scan, "gsi_road_index", lambda *a, **kw: rdcl), patch.object(
        b.scan, "mosaic", terrain.stitch
    ):
        output, chains = collect(
            folder,
            rows,
            paths,
            idx,
            pistes,
            public,
            boundaries,
            budget,
            runner,
            terrain,
            targets,
            loader,
        )
        run_trials(output, chains, runner, rows, idx, pistes, public, targets, terrain, loader)
        diagnostics(output, chains, targets, terrain, loader)
    terrain.account()
    return dict(
        rows=output,
        sites=sorted(runner.sites, key=rank),
        slots=budget.used,
        requests=budget.requests,
        coarse=terrain.pins,
        peak_bytes=terrain.peak,
    )


def trial(row, lower, upper, runner, idx, pistes, public, targets, terrain, loader):
    import snowrecon_bst_publish as publish

    name = row["town"]
    parts = [g for g, _, _ in lower + upper]
    base = sh.union_all(parts[: len(lower)])
    ski = sh.union_all(parts[len(lower) :])
    union = sh.union_all(parts)
    crs = b.core.local_crs(union)
    budget = runner.budget
    budget.missing.clear()
    t = dict(
        fingerprint=c.digest(union),
        ski_lots=[c.digest(g) for g, _, _ in upper],
        ski_ha=b.core.to_metres(ski, crs).area / 10000,
        ski_outline=mapdata(ski),
        gate="dem1a_pending",
        slot=budget.used + 1,
    )
    row["trials"].append(t)
    if not budget.reserve(c.tiles(union)):
        t.update(
            missing=sorted(budget.missing),
            reason="slots" if budget.used >= SLOTS else "tiles",
            slot=None,
        )
        return
    clear, protected = bst.roles(parts, *idx[:2], public)
    require(
        clear == list(range(len(lower))) and protected == list(range(len(lower), len(parts))),
        "land role drift",
    )
    if (
        any(c.digest(g) in runner.hashes for g in parts)
        or bst.parcel_keys(name, [p for g, p, h in lower + upper]) & runner.used
    ):
        t["gate"] = "shared_lot"
        return
    registry = runner.towns[name]["registry"]
    detail = dict(region="Shiribeshi", lane="verify-doyu" if registry else "base+skithrough")
    stats, review = Counter(), {}
    # Stop at the gate verdict. The legacy HB publisher and its coarse
    # resort diagnostic are replaced by the audited preview and native rays.
    with patch.object(publish, "make_row", return_value=None), patch.object(
        publish, "anchors", return_value={}
    ), patch.object(b.scan, "resort_view", return_value={}):
        bst.evaluate(
            name,
            lower,
            upper,
            idx,
            pistes,
            stats,
            trim=detail,
            road_tiles={},
            policy=runner.policy,
            review=review,
            reserve=lambda g: budget.reserve(c.tiles(g), 0),
        )
    t.update(detail, gate=c.reason(stats))
    if t["gate"] == "limit":
        t.update(gate="dem1a_pending", missing=sorted(budget.missing), reason="cat")
        return
    m = review.get("metrics")
    if not m or "low" not in review:
        return
    natural = c.natural(m)
    station = False
    if t["gate"] == "road" and natural and budget.reserve(set(), 2):
        import snowrecon_restation as rest

        roads = fringe.plus_roads(idx, union, {})
        failed, record = rest.screen_station(
            name,
            union,
            {"base": base},
            lower,
            roads,
            policy=runner.policy,
            region="Shiribeshi",
            reserve=lambda a, d: budget.reserve(c.tiles(a) | c.tiles(d), 0),
        )
        if failed:
            t["station_stop"] = failed[0]
            if "limit" in failed:
                t.update(gate="dem1a_pending", missing=sorted(budget.missing), reason="station")
            return
        top, cat, lift, ev = record["construction"]
        review.update(low=record["station"], top=top, cat=cat, lift=lift, evidence=ev)
        t.update(gate="passed", road_m=record["road_m"], cat=True, tbar=bool(lift), floor="pass")
        station = True
    if t["gate"] != "passed":
        return
    low = review["low"]
    lift = review["lift"]
    ev = review["evidence"]
    if not (
        base.covers(sh.Point(low))
        and ski.covers(sh.Point(review["top"]))
        and (not lift or base.covers(lift[1]))
    ):
        t["gate"] = "placement"
        return
    if not natural and not all(
        k in ev and base.covers(sh.geometry.shape(ev[k]["geometry"]))
        for k in ("return_track", "graded_5m_track")
    ):
        t["gate"] = "track"
        return
    roads = fringe.plus_roads(idx, union, {})
    access = fringe.access(low, roads)
    require(access["distance_m"] <= 1000, "road")
    result = dict(
        low=low,
        top=review["top"],
        cat=review["cat"],
        lift=lift,
        metrics=m,
        evidence=ev,
        distance=access["distance_m"],
    )
    with prev.historical_overlay():
        site = fringe.resume.card(
            name,
            lower + upper,
            union,
            result,
            runner.towns[name],
            "natural" if natural else "graded",
            None,
            low if station else access["point"],
            station,
        )
    if not site or site["tier"] == "unverified":
        t["gate"] = "audit_hold"
        return
    site["map"].update(
        base=sh.geometry.mapping(base),
        ski=sh.geometry.mapping(ski),
        parcels=layout(lower, "base") + layout(upper, "skithrough"),
    )
    site["needs"].append("allow_skithrough")
    site.update(
        parent=row["fingerprint"],
        ski_ha=t["ski_ha"],
        base_view=row["base_view"],
        ski_view=prev.viewpoints(ski, loader, terrain, targets),
        km=fringe.old.distances(base, runner.lifts, runner.areas),
        access=access,
    )
    t["gate"] = "find"
    return site


def run_trials(output, chains, runner, rows, idx, pistes, public, targets, terrain, loader):
    def key(row):
        src = rows[row["fingerprint"]]
        return priority(dict(src, view=row.get("base_view")))

    output.sort(key=key)
    for i, row in enumerate(output, 1):
        row["priority"] = i
        k = row["fingerprint"]
        if k not in chains:
            continue
        lower, options = chains[k]
        found = []
        for upper in options:
            view.space()
            site = trial(row, lower, upper, runner, idx, pistes, public, targets, terrain, loader)
            if site:
                found.append(site)
            print(
                "Trial",
                row["order"],
                len(upper),
                runner.budget.used,
                row["trials"][-1]["gate"],
                flush=True,
            )
        if found:
            winner = min(found, key=rank)
            runner.sites.append(winner)
            runner.used.update(bst.parcel_keys(winner["town"], winner["map"]["parcels"]))
            runner.hashes.update(
                c.digest(sh.geometry.shape(p["geometry"])) for p in winner["map"]["parcels"]
            )
            best = next(t for t in row["trials"] if t["fingerprint"] == winner["fingerprint"])
        else:
            best = (
                best_trial([t for t in row["trials"] if t["gate"] != "dem1a_pending"])
                or row["trials"][0]
            )
        row.update(best=best["fingerprint"], gate=best["gate"])
        if best.get("slot") and best.get("coverage_ratio") is not None:
            choice = options[row["trials"].index(best)]
            ski = sh.union_all([g for g, _, _ in choice])
            best["ski_view"] = (
                winner["ski_view"] if found else prev.viewpoints(ski, loader, terrain, targets)
            )
            # The winner is the only variant carrying full map evidence.
            if best.get("median") is not None:
                union = sh.union_all([g for g, _, _ in lower + choice])
                raw, src, *_ = b.lidar.surface(union)
                grid, dst, inside = b.lidar.resample(union, raw, src, 3)
                ev = dict(dst=dst)
                b.lidar.diagnose(grid, inside, 3, evidence=ev)
                best["return_patch"] = fringe.resume.return_outline(ev, b.core.local_crs(union), union)
                del raw, grid
    for site in runner.sites:
        site["id"] = "R111-" + site["fingerprint"][:12]
        site["map_link"] = "index.html?plot=" + site["id"] + "#snowrecon-skithrough-preview"


def diagnostics(output, chains, targets, terrain, loader):
    """Use reserved slots for the backup comparison even after a geometry veto.

    A seam conflict is terminal. The diagnostic surface can never emit a card.
    """
    for row in output:
        if not any(t["gate"] == "geometry" for t in row["trials"]):
            continue
        lower, options = chains[row["fingerprint"]]
        for t, choice in zip(row["trials"], options):
            if t["gate"] != "geometry":
                continue
            view.space()
            union = sh.union_all([g for g, _, _ in lower + choice])
            require(t["slot"] and c.digest(union) == t["fingerprint"], "geometry diagnostic")
            m = b.lidar.verify(union)
            t.update(
                diagnostic=True,
                coverage_ratio=m["coverage_ratio"],
                relief_1a=m["relief_1a"],
                dem1a_sha256=m["dem1a_sha256"],
            )
            if m["return_msr"]:
                t.update(
                    median=m["return_msr"]["median"],
                    p25=m["return_msr"]["p25"],
                    steep=m["steep_msr"]["median"],
                )
        if row["gate"] == "find":
            continue
        best = best_trial([t for t in row["trials"] if t["gate"] != "dem1a_pending"])
        if not best.get("diagnostic"):
            continue
        row.update(best=best["fingerprint"], gate=best["gate"])
        choice = options[row["trials"].index(best)]
        ski = sh.union_all([g for g, _, _ in choice])
        best["ski_view"] = prev.viewpoints(ski, loader, terrain, targets)
        if best.get("median") is not None:
            union = sh.union_all([g for g, _, _ in lower + choice])
            raw, src, *_ = b.lidar.surface(union)
            grid, dst, inside = b.lidar.resample(union, raw, src, 3)
            evidence = dict(dst=dst)
            b.lidar.diagnose(grid, inside, 3, evidence=evidence)
            best["return_patch"] = fringe.resume.return_outline(evidence, b.core.local_crs(union), union)


def packet(sites):
    import csv, io

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow("id town role 所在 地番 area_m2 map_link needs lane G02-12_cm G02-22_cm".split())
    for s in sites:
        for p in s["map"]["parcels"]:
            writer.writerow(
                [
                    s["id"],
                    s["town"],
                    p["role"],
                    p["所在"],
                    p["地番"],
                    p["area_m2"],
                    s["map_link"],
                    "+".join(s["needs"]),
                    s["lane"],
                    s["snow"]["G02-12"]["cm"],
                    s["snow"]["G02-22"]["cm"],
                ]
            )
    return out.getvalue()


def publish(result, keys, manifest, held, cap):
    result.update(
        exclusions=EXCLUSIONS,
        preflight=keys,
        manifest=manifest,
        held=held,
        cap=cap,
        cache_bytes=sum(t["bytes"] for t in manifest.values()),
    )
    require(
        len(manifest) <= cap and result["slots"] <= SLOTS and result["peak_bytes"] <= prev.LIMIT,
        "budget",
    )
    require(len(result["rows"]) == 54, "incomplete survey")
    (inputs.ROOT / inputs.SKITHROUGH_PREVIEW_PACKET).write_text(packet(result["sites"]))
    (inputs.ROOT / inputs.SKITHROUGH_PREVIEW).write_text(
        fringe.encode(inputs.stamped(inputs.SKITHROUGH_PREVIEW, result))
    )
    print(
        "Run 111",
        Counter(r["gate"] for r in result["rows"]),
        len(result["sites"]),
        "sites",
        result["slots"],
        "slots",
        len(manifest),
        "keys",
        result["cache_bytes"],
        "cache bytes",
        result["peak_bytes"],
        "scratch bytes",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-new-tiles", type=int, choices=(1500, 4000), required=True)
    cap = p.parse_args().max_new_tiles
    folder = Path(os.environ["SNOWRECON_SCRATCH"])
    require(folder == Path("/tmp/sr111"), "dedicated scratch")
    view.space()
    sites = previous_sites()
    folder.mkdir(mode=0o700)
    try:
        with prev.guarded(), patch.object(view, "LIMIT", prev.LIMIT):
            report, rows, held = scope()
            keys, manifest = preflight(rows, cap)
            prior = inputs.cached_payload(inputs.VIEW_FIRST)
            paths = prev.archives(prior)
            fetch_large(rows, manifest, cap)
            prepare(folder, paths, rows)
            result = survey(folder, rows, report, prior, paths, cap, manifest, sites + report["sites"])
    finally:
        shutil.rmtree(folder)
    publish(result, keys, manifest, held, cap)


if __name__ == "__main__":
    main()
