"""Run 112. Search connected, unclaimed whole lots in increasing lot count."""

import argparse, csv, hashlib, io, json, os, shutil, subprocess
from pathlib import Path
from unittest.mock import patch
import shapely as sh
from snowrecon_backlog_105 import view, b, c, inputs, fringe, require, resorts
import snowrecon_backlog_105 as prev
from snowrecon_fringe_g02_22 import bst

PINS = {
    "view_clear_dem1a": (
        "07210683f671cd25b6e1cf2641c59478286c0202",
        "9a42b84b276ffc4eb54676c18f028a5f0021d7b82d913c44dc8bb71a7f1c8e84",
    ),
    "skithrough_preview": (
        "43546561bfd7aa20d1d0c16580c80b3f82d7140c",
        "54d5734454ae81236d32c67e697c0fcbe0775980adaa8ebb4ad744933c110c87",
    ),
}
CACHE = prev.CACHE.parent / "fewlot112"
SLOTS = 150
CAP = 2000


def exclusions():
    docs = []
    for name, (commit, digest) in PINS.items():
        path = f"docs/snowrecon_{name}.json"
        local = inputs.ROOT / path
        raw = (
            local.read_bytes()
            if local.exists() and view.digest(local) == digest
            else subprocess.check_output(
                ["git", "show", commit + ":" + path],
                cwd=inputs.ROOT,
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
            )
        )
        require(hashlib.sha256(raw).hexdigest() == digest, "exclusion drift")
        docs.append(json.loads(raw))
    return docs


def scope(prior, clear):
    # #244 reuses the blocked #238 parents and adds a sub-150 m band.
    source = {r["fingerprint"]: r for r in prior["rows"]}
    full = inputs.cached_payload(inputs.CACHE_COMPLETE)["rows"]
    for r in full:
        if r["relief"] >= 150:
            k = r["fingerprint"]
            require(source[k]["lots"] == r["lots"], "source lot drift")
            source[k] = r
    blocked = {r["fingerprint"] for r in inputs.cached_payload(inputs.BACKLOG_105)["rows"]}
    require(
        clear == {k for k, v in source.items() if v["gate"] == "dem1a_pending" and "group" not in v},
        "Run 110 scope",
    )
    banned = {lot for r in full if r["fingerprint"] in blocked for lot in r["lots"]}
    banned.update(lot for k in clear for lot in source[k]["lots"])
    for r in full:
        banned.update(r.get("lot_delta", {}).get("rebuilt", []))
    allowed = {
        k: r
        for k, r in source.items()
        if k not in blocked | clear and r["relief"] >= 150 and r["ha"] >= 3
    }
    return allowed, banned


def claimed(external, banned):
    refs, hashes = view.claimed()
    hashes.update(banned)
    for d in [
        *external,
        inputs.cached_payload(inputs.BACKLOG_105),
        inputs.cached_payload(inputs.BACKLOG_106),
    ]:
        for s in d["sites"]:
            lots = s["map"]["parcels"]
            refs.update(bst.parcel_keys(s["town"], lots))
            hashes.update(c.digest(sh.geometry.shape(p["geometry"])) for p in lots)
    for row in external[1]["rows"]:
        for t in row["trials"]:
            hashes.update(t["ski_lots"])
    for seed in inputs.cached_payload(inputs.LIFT_GROWTH)["seeds"]:
        hashes.update(seed["lots"])
        for v in seed["variants"]:
            hashes.update(p["fingerprint"] for p in v["added"])
    for s in inputs.cached_payload(inputs.CAPACITY_NEW_SITES)["sites"].values():
        for tier in s["tiers"]:
            hashes.update(p[0] for p in tier["lots"])
    return refs, hashes


def grow(groups, edges):
    """Attach one neighbor along any edge. Deduplicate cycles and forks."""
    return sorted(
        {
            tuple(sorted((*group, j)))
            for group in groups
            for i in group
            for j in edges[i]
            if j not in group
        }
    )


def connected(ids, edges):
    one = [(i,) for i in sorted(ids)]
    two = grow(one, edges)
    return one + two + grow(two, edges)


def targets(keys):
    return tuple(x not in keys for x in ("yotei", "niseko", "rusutsu"))


def priority(row):
    return (
        row["lot_count"],
        *targets(row["clear"]),
        -row["margin_cm"],
        min(row["km"].values()),
        row["lots"],
    )


def rank(site):
    clear = site["view"]["clear"]
    return (
        site["lot_count"],
        len(site["needs"]),
        *targets(clear),
        -len(clear),
        not site["snow_robust"],
        min(site["km"].values()),
        site["cat_km_per_100m"],
        site["road_m"],
        site["steep"],
        site["fingerprint"],
    )


def distance(g, roads):
    crs = b.core.local_crs(g)
    p = b.core.to_metres(g, crs)
    near = []
    for tree in roads:
        links = tree.geometries.take(tree.query(g.envelope.buffer(0.025)))
        if len(links):
            near.append(float(sh.distance(p, b.core.to_metres(links, crs)).min()))
    return min(near, default=None)


def census(parents, parts, runner, idx, pistes):
    depths = view.cells(view.TOWNS)
    lots = {}
    edges = {}
    parent_keys = {}
    for k, r in sorted(parents.items()):
        name = r["town"]
        group = parts[name]
        require(set(r["codes"]) <= depths[name].keys(), "snow")
        area = sh.union_all([b.cell(x) for x in r["codes"]])
        ids = [
            i
            for i in sorted(r["lots"])
            if i not in runner.hashes and not bst.parcel_keys(name, [group[i][1]]) & runner.used
        ]
        gs = [group[i][0] for i in ids]
        require(len(b.filter_lots(gs, *idx[:2])[0]) == len(gs), "forest or farm drift")
        for i, g in zip(ids, gs):
            require(
                i not in lots
                and area.intersects(g)
                and not b.ski_overlap(g, pistes)
                and b.status(g, idx) in ("none", "notice"),
                "lot drift",
            )
            lots[i] = group[i]
            parent_keys[i] = k
            edges[i] = set()
        for a, z in b.graph(gs, idx[-1]):
            edges[ids[a]].add(ids[z])
            edges[ids[z]].add(ids[a])
    return lots, edges, parent_keys


def screen(group, parents, lots, parent_keys, roads):
    parent = parent_keys[group[0]]
    src = parents[parent]
    geom = sh.union_all([lots[i][0] for i in group])
    area = b.core.to_metres(geom, b.core.local_crs(geom)).area
    if area < 30000:
        return
    relief, dem = c.coarse(geom)
    road = distance(geom, roads)
    gate = "pending"
    if relief is None:
        gate = "coarse_void"
    elif relief < 150:
        gate = "coarse_relief"
    elif road is None or road > 1500:
        gate = "coarse_road"
    clear = src["view"]["clear"] if "view" in src else src["clear"]
    return dict(
        lots=list(group),
        lot_count=len(group),
        town=src["town"],
        parent=parent,
        ha=area / 10000,
        clear=clear,
        margin_cm=src["margin_cm"],
        km=src["km"],
        coarse_m=relief,
        dem=dem,
        near_m=road,
        gate=gate,
    )


class Budget(view.LocalBudget):
    def __init__(self, prior):
        self.old = {
            k: v["sha256"]
            for k, v in inputs.cached_payload(inputs.BACKLOG_105)["manifest"].items()
            if v["status"] == 200
        }
        super().__init__({**prior["native"], **self.old})
        self.tiles += CAP
        self.components = SLOTS
        self.manifest = {}
        self.original = view.native_path

    def path(self, key):
        if key in self.old:
            return prev.cached(key)
        if key in self.manifest:
            return CACHE / (key.replace("/", "-") + ".png")
        return self.original(key)

    def reserve(self, keys, count=1):
        extra = sorted({f"17/{x}/{y}" for x, y in keys} - self.verified.keys())
        if self.used + count > self.components or len(self.manifest.keys() | set(extra)) > CAP:
            self.missing.update(extra)
            return False
        if extra:
            CACHE.mkdir(exist_ok=True)
            with patch.object(prev, "CACHE", CACHE):
                for k in extra:
                    if k not in self.manifest:
                        self.manifest[k] = prev.tile(k)
                    pin = self.manifest[k]
                    if pin["status"] == 200:
                        self.verified[k] = pin["sha256"]
        return super().reserve(keys, count)


def measure(row, lots, runner, idx, pistes, terrain, peaks, loader):
    budget = runner.budget
    base = [lots[i] for i in row["lots"]]
    g = sh.union_all([p[0] for p in base])
    budget.missing.clear()
    before = budget.used
    trial = {"town": row["town"]}
    # The legacy tester writes a numeric lots field. Keep the graph keys separate.
    with prev.historical_overlay():
        runner.test(trial, base, idx, pistes)
    require(trial.pop("lots") == row["lot_count"], "lot count")
    row.update(trial)
    row["slots"] = budget.used - before

    if row["gate"] == "limit":
        row.update(gate="pending", missing=sorted(budget.missing))
        return
    if "coverage_ratio" in row:
        row["view"] = prev.viewpoints(g, loader, terrain, peaks)
    if "median" in row:
        raw, src, *_ = b.lidar.surface(g)
        grid, dst, inside = b.lidar.resample(g, raw, src, 3)
        row["masks"] = fringe.display_masks(g, grid, inside, dst)
    if row["gate"] in ("find", "discretion"):
        site = runner.sites[-1]
        code = "R112-" + site["fingerprint"][:12]
        site.update(
            id=code,
            lot_count=row["lot_count"],
            view=row["view"],
            map_link="index.html?plot=" + code + "#snowrecon-fewlot",
        )


def run(folder, external):
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    parents, banned = scope(prior, {r["fingerprint"] for r in external[0]["rows"]})
    paths = prev.archives(prior)
    print("Verified", len(paths), "archives", len(parents), "parents", flush=True)
    parts = prev.restore(paths, parents)
    idx, pistes, rdcl = prev.layers(prior)
    with patch.object(fringe, "claimed", lambda: claimed(external, banned)):
        runner = fringe.Search(prior["towns"], {})
    budget = runner.budget = Budget(prior)
    terrain = view.Terrain(folder)
    roads = (idx[4], rdcl)
    lots, edges, parent_keys = census(parents, parts, runner, idx, pistes)
    print("Unclaimed lots", len(lots), flush=True)
    peaks = {k: t["point"] for k, t in prior["targets"].items()}
    strict = view.offline_loader(budget.verified)

    def loader(x, y, z):
        return strict(x, y, z) if f"{z}/{x}/{y}" in budget.verified else None

    rows = []
    with patch.object(view, "native_path", budget.path), patch.object(
        b.lidar, "load", strict
    ), patch.object(b.scan, "gsi_road_index", lambda *a, **kw: rdcl), patch.object(
        b.scan, "mosaic", terrain.stitch
    ), patch.object(
        resorts, "tile", terrain.tile
    ):
        groups = connected(lots, edges)
        for stage in (3, 4, 5):
            batch = []
            for group in groups:
                view.space()
                r = screen(group, parents, lots, parent_keys, roads)
                if r:
                    batch.append(r)
            for r in sorted(batch, key=priority):
                if r["gate"] == "pending":
                    print("Testing", r["town"], r["lot_count"], budget.used, flush=True)
                    measure(r, lots, runner, idx, pistes, terrain, peaks, loader)
                rows.append(r)
            if stage == 3:
                if runner.sites:
                    break
                groups = [tuple(r["lots"]) for r in rows if r["lot_count"] == 3 and best(r) >= 130]
            groups = grow(groups, edges)
            if not groups:
                break
    terrain.account()
    return dict(
        rows=rows,
        census=counts(rows),
        parents=sorted(parents),
        parcels={
            k: dict(
                parent=parent_keys[k], geometry=sh.geometry.mapping(g), 所在=p["所在"], 地番=p["地番"]
            )
            for k, (g, p, _) in lots.items()
        },
        edges={k: sorted(v) for k, v in edges.items()},
        sources=PINS,
        archives={n: v["sha256"] for n, v in prior["towns"].items()},
        manifest=budget.manifest,
        coarse=terrain.pins,
        slots=budget.used,
        peak_bytes=terrain.peak,
        sites=sorted(runner.sites, key=rank),
    )


def best(row):
    return max(row.get("median") or 0, min(row.get("graded_3m") or 0, row.get("graded_5m") or 0))


def counts(rows):
    result = []
    for k in range(1, max([3] + [r["lot_count"] for r in rows]) + 1):
        sets = [r for r in rows if r["lot_count"] == k]
        result.append(
            dict(
                lot_count=k,
                enumerated=len(sets),
                prefiltered=sum("slots" in r for r in sets),
                measured=sum("coverage_ratio" in r for r in sets),
                passed=sum(r["gate"] in ("find", "discretion") for r in sets),
                pending=sum(r["gate"] == "pending" for r in sets),
            )
        )
    return result


def packet(sites):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    old = list(csv.reader(io.StringIO(fringe.packet(sites))))
    writer.writerow(["lot_count"] + old[0])
    lookup = {s["id"]: s for s in sites}
    for row in old[1:]:
        s = lookup[row[0]]
        row[old[0].index("map_link")] = s["map_link"]
        writer.writerow([s["lot_count"]] + row)
    return stream.getvalue()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-lots", required=True, type=int, choices=[3])
    p.add_argument("--max-new-tiles", required=True, type=int, choices=[CAP])
    p.parse_args()
    folder = Path(os.environ["SNOWRECON_SCRATCH"])
    require(folder == Path("/tmp/sr112"), "dedicated scratch")
    external = exclusions()
    view.space()
    folder.mkdir(mode=0o700)
    try:
        with prev.guarded():
            data = run(folder, external)
    finally:
        shutil.rmtree(folder)
    (inputs.ROOT / inputs.FEWLOT_PACKET).write_text(packet(data["sites"]))
    (inputs.ROOT / inputs.FEWLOT).write_text(fringe.encode(inputs.stamped(inputs.FEWLOT, data)))
    print(
        data["census"],
        len(data["manifest"]),
        "keys",
        data["slots"],
        "slots",
        data["peak_bytes"],
        "scratch bytes",
    )


if __name__ == "__main__":
    main()
