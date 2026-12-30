"""Run 118. Review pinned AMX discovery leads without changing any admission."""

import argparse, csv, hashlib, io, json, math, os, re, shutil, subprocess, types
from collections import Counter
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import numpy as np
import shapely as sh
import rasterio
import snowrecon_hb_discretion as rule
import snowrecon_sapporo_fewlot_ops as prior
import snowrecon_tbar as lift
from snowrecon_sapporo_fewlot_ops import (
    book,
    ops,
    b,
    c,
    core,
    inputs,
    lidar,
    bst,
    native,
    view,
    fringe,
    require,
    resorts,
)

ROOT = inputs.ROOT
EXCLUSION = "02f4d134d9370866244771d71f19a86cab8f3241"
EXCLUSION_HASH = "9fdb720d09a4e8616bd15dd2d5476b90a44ddbcbf4081ebaf3fab685edbe3ac7"
COMMIT = "5bd9bd6261b748570d7c0f99e2cc17b07dc3ba3c"
PINS = {
    "docs/snowrecon_fewlot_furano.json": "c203ce3cf33f14388bfe1034193400b362b768f048b6732750c2a44f5648a947",
    "scripts/snowrecon_fewlot_furano.py": "99b5307b4c52efee4928762f29a3f70f082c889fb2e4d3c397cd46cf97c6eec4",
}
LIMIT = 500_000_000
SCRATCH = Path("/tmp/sr118")
AMX = inputs.PARCEL_SOURCES["amx2024"]["url"]
GSI = re.compile(r"https://cyberjapandata\.gsi\.go\.jp/xyz/(?:dem1a_png/17|dem5a_png/15)/\d+/\d+\.png")
URLS = {n: f"https://{book.HOST}/{n}/{n}.tif" for n in book.PIN}
TOWN = "美瑛町"


def require_space():
    require(shutil.disk_usage("/").free >= 4 * 2**30, "under 4 GiB free")


def allowed(url):
    require_space()
    require(url == AMX or url in URLS.values() or GSI.fullmatch(url), "network denied")


def source():
    raw = subprocess.check_output(
        ["git", "show", EXCLUSION + ":docs/snowrecon_discretion_sweep.json"],
        cwd=ROOT,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
    )
    require(
        hashlib.sha256(raw).hexdigest() == EXCLUSION_HASH
        and "fewlot_furano" not in json.loads(raw)["counts"],
        "Run 117 overlap",
    )
    data = []
    for path, pin in PINS.items():
        local = ROOT / path
        raw = (
            local.read_bytes()
            if local.exists() and view.digest(local) == pin
            else subprocess.check_output(
                ["git", "show", COMMIT + ":" + path],
                cwd=ROOT,
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
            )
        )
        require(hashlib.sha256(raw).hexdigest() == pin, "Run 114 drift")
        data.append(raw)
    mod = types.ModuleType("run114")
    exec(compile(data[1], list(PINS)[1], "exec"), mod.__dict__)
    return mod, json.loads(data[0])


def classify(r, mode):
    fields = rule.terrain(dict(r, return_mode=mode))
    if any(v is None for v, _ in fields.values()):
        return {"status": "incomplete"}
    verdict = rule.review(fields, floor=r.get("floor"), other_gates=None)
    if not verdict:
        return {"status": "terrain_met"}
    misses = verdict["misses"]
    result = dict(status="miss", misses=misses)
    if len(misses) == 1 and Decimal(misses[0]["shortfall_m"]) <= 10:
        result["frontier"] = True
        result["within_margin"] = Decimal(misses[0]["shortfall_m"]) <= rule.MARGIN
    return result


def sweep(d):
    rows = []
    for r in d["rows"]:
        if "median" not in r:
            continue
        row = {
            k: r.get(k)
            for k in (
                "lot_count",
                "town",
                "fingerprint",
                "lots",
                "relief_1a",
                "median",
                "p25",
                "graded_3m",
                "graded_5m",
                "steep",
                "gate",
                "floor",
                "road_m",
                "cat",
                "tbar",
            )
        }
        row.update(lane="pending_moj", natural=classify(r, "natural"), graded=classify(r, "graded"))
        rows.append(row)
    frontier = [
        r["fingerprint"] for r in rows if any(r[m].get("frontier") for m in ("natural", "graded"))
    ]
    within = [
        r["fingerprint"] for r in rows if any(r[m].get("within_margin") for m in ("natural", "graded"))
    ]
    # This is a fixed source. A newly eligible outline must be re-gated from cache before publication.
    require(len(rows) == 1225 and not frontier, "unexpected frontier requires downstream replay")
    return dict(
        rows=rows,
        frontier=frontier,
        within_margin=within,
        discretion=[],
        counts=Counter(r["town"] for r in rows),
    )


def limits():
    vals = {k: v for k, v in vars(lift).items() if k.startswith("TBAR_")}
    require(
        vals
        == dict(
            TBAR_MIN_LEN=300,
            TBAR_MAX_LEN=1200,
            TBAR_MIN_GAIN=80,
            TBAR_MIN_AVG=8,
            TBAR_MAX_AVG=27,
            TBAR_MAX_PITCH=30,
            TBAR_MAX_CROSS=8,
        ),
        "lift limits",
    )
    require(
        rule.MARGIN == 5 and b.read("scripts/snowrecon_lot_policy.json")["pitch_max_lots"] == 9, "policy"
    )
    return vals


def native_cache(d, folder):
    budget = native.Budget({}, 800, folder)
    budget.voids = {}
    budget.components = budget.tiles = math.inf
    for k, h in {**d["native"], **d["cached"]}.items():
        path = native.previous.cached(k) if k in d["controls"] else view.native_path(k)
        if not path.is_file() or view.digest(path) != h:
            path = native.CACHE / "furano114" / ("dem1a_png-" + k.replace("/", "-") + ".png")
        require(path.is_file() and view.digest(path) == h, "missing " + k)
        budget.paths[k] = path
        budget.verified[k] = h
    return budget


def access_and_targets(d, mask):
    import osmium

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    require(
        view.digest(path) == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"], "OSM drift"
    )
    targets = {
        k: v["point"]
        for k, v in b.read(inputs.VIEW_FIRST)["targets"].items()
        if k in ("furano", "niseko", "rusutsu")
    }
    names = {"十勝岳": "tokachidake", "旭岳": "asahidake"}
    nodes = {}
    for node in osmium.FileProcessor(path, osmium.osm.NODE).with_filter(
        osmium.filter.TagFilter(("natural", "peak"), ("natural", "volcano"))
    ):
        key = names.get(node.tags.get("name"))
        if key and node.tags.get("ele") and re.fullmatch(r"[0-9.]+", node.tags["ele"]):
            point = [node.location.lon, node.location.lat, float(node.tags["ele"])]
            if key not in targets or point[2] > targets[key][2]:
                targets[key] = point
                nodes[key] = node.id
    require(len(targets) == 5, "missing OSM summit")
    lines = []
    tags = []
    for way in (
        osmium.FileProcessor(path)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in b.routes.ROADS]))
    ):
        if not b.routes.eligible(way.tags) or len(way.nodes) < 2:
            continue
        line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
        if not mask.intersects(line):
            continue
        lines.append(line)
        tags.append(
            dict(
                way=way.id,
                **{k: way.tags.get(k) for k in ("highway", "access", "winter_service", "seasonal")},
            )
        )
    return targets, nodes, sh.STRtree(lines), tags


def checked_dsm(name, folder):
    path = folder / (name + ".tif")
    book.download(name, path, 60_000_000)
    require(view.digest(path) == book.PIN[name], "DSM drift")
    return path


def rays(cards, targets, terrain, budget, folder, manifest):
    names = set()

    def tile(x, y):
        return f"Copernicus_DSM_COG_10_N{y:02}_00_E{x:03}_00_DEM"

    samples = {}
    for card in cards:
        for k, pt in targets.items():

            def locations(x, y):
                cols = np.rint(x * 3600).astype(int)
                rows = np.rint(y * 3600).astype(int)
                names.update(tile(i, j) for i, j in set(zip(cols // 3600, (rows - 1) // 3600)))
                return np.zeros(len(x))

            book.ray(card["observer"], pt, locations)
    print("DSM keys", sorted(names), flush=True)
    require(len(names) <= 4 and names <= book.PIN.keys(), "DSM cap")
    total = 0
    for name in sorted(names):
        path = folder / (name + ".tif")
        if not path.exists():
            path = checked_dsm(name, folder)
        total += path.stat().st_size
        terrain.account()
        require(terrain.peak <= LIMIT, "DSM scratch")
        manifest[name] = book.PIN[name]
        with rasterio.open(path) as ds:
            require(ds.crs.to_epsg() == 4326 and ds.shape == (3600, 3600), "DSM alignment")
            samples[name] = ds.read(1, masked=True).filled(np.nan)
        path.unlink()

    def dsm(x, y):
        a = np.rint(x * 3600).astype(int)
        t = np.rint(y * 3600).astype(int)
        return np.array(
            [samples[tile(i // 3600, (j - 1) // 3600)][(-j) % 3600, i % 3600] for i, j in zip(a, t)]
        )

    def ground(x, y):
        z = core.elev_at(
            x,
            y,
            zoom=17,
            loader=lambda z, i, j: budget.load(i, j, z) if f"{z}/{i}/{j}" in budget.verified else None,
        )
        return z if z is not None else core.elev_at(x, y, zoom=15, loader=terrain.tile)

    for card in cards:
        observer = card["observer"]
        card["rays"] = {
            k: dict(bare_m=resorts.clearance(observer, pt, ground), dsm=book.ray(observer, pt, dsm))
            for k, pt in targets.items()
        }

    return total


def inventory(m, d, seeds, archive, prior_data):
    parts = {k: sh.geometry.shape(d["parcels"][k]) for r in seeds for k in r["lots"]}
    area = sh.union_all(list(parts.values())).buffer(0.01)
    keys = [tuple(map(int, k.split("-")[1:])) for k, v in d["amx"].items() if v]

    # All AMX fragments must be byte-identical cache hits. No inference across gaps.
    def tile(xy):
        name = f"14-{xy[0]}-{xy[1]}"
        p = archive.root / name
        require(
            p.is_file() and (view.digest(p) if p.stat().st_size else None) == d["amx"][name], "AMX drift"
        )
        return p

    with patch.object(archive, "tile", tile):
        lots, _ = m.assemble(archive, keys, area)
    require(all(k in lots and lots[k].equals(p) for k, p in parts.items()), "AMX base drift")
    mask = area.envelope.buffer(0.05)
    idx, pistes, rdcl, pins = m.layers(mask)
    require(pins == d["roads"], "road inventory drift")
    towns, _ = m.inventory(d["cells"], lots, idx, pistes, m.excluded(prior_data))
    require(parts.keys() <= towns[TOWN].keys(), "eligibility drift")
    neighbors = {
        k: lots[k]
        for k in sorted(towns[TOWN])
        if k not in parts and not any(lots[k].relate_pattern(p, "T********") for p in parts.values())
    }
    return parts, neighbors, idx, pistes, rdcl, mask


def geometry(base):
    return sh.union_all(base)


def grow(m, r, base, neighbors, idx, pistes, rdcl, budget):
    g = geometry(base)
    combined = list(idx)
    combined[4] = b.scan.combined_roads(idx[4], rdcl)
    dist, point = b.access(r["low"], combined[4])
    require(abs(dist - r["road_m"]) < 0.01, "road mismatch")
    diag = prior.screen(g, point, budget)
    require((not diag["reason"]) == r["tbar"], "lift mismatch")
    choices = prior.options(g, base, neighbors, idx, diag["line"])[:20]
    trials = []
    wins = []
    if not r["tbar"]:
        for trial in choices:
            require_space()
            expanded = base + [neighbors[i] for i in trial["added"]]
            union = geometry(expanded)
            require(len(expanded) <= 5, "lot limit")
            check = prior.screen(union, point, budget)
            trial["reason"] = check["reason"]
            trials.append(trial)
            if check["reason"]:
                continue
            probe = dict(
                town=TOWN,
                lots=r["lots"] + trial["added"],
                version=r["version"],
                lot_count=len(expanded),
                ha=trial["ha"],
                fingerprint=c.digest(union),
            )
            m.study(probe, dict(zip(probe["lots"], expanded)), idx, pistes, combined, budget)
            trial["gate"] = probe["gate"]
            if probe["gate"] == "pending_moj":
                trial["needs"] = probe["needs"]
                if prior.improves(r, probe["needs"]):
                    wins.append((probe, expanded))
    wins.sort(key=lambda w: (w[0]["lot_count"], len(w[0]["needs"]), w[0]["ha"], w[0]["fingerprint"]))
    t1 = geometry(
        base
        + [neighbors[i] for i in max(choices, key=lambda v: v["ha"], default={"added": []})["added"]]
    )
    return diag, trials, wins[:1], t1


def dossier(r, base, diag, roads, meta, rdcl, features):
    g = geometry(base)
    crs = core.local_crs(g)
    src = lidar.surface(g)
    require(src[4] == r["dem1a_sha256"] and src[2] == 1, "DEM drift")
    rec = dict(r, natural=r["natural"], map=r["paths"], graded=[r["graded_3m"], r["graded_5m"]])
    pitch, grid, dst = ops.pitch(rec, g, src, crs, features, True)
    for key in ("natural", "graded"):
        if pitch[key]:
            lines = [
                sh.geometry.shape(f["geometry"]) for f in features if f["properties"].get("route") == key
            ]
            xy = np.array(
                [core.to_metres(line, crs).coords[0] for line in lines]
                + [core.to_metres(lines[-1], crs).coords[-1]]
            )
            direction = np.diff(xy, axis=0)
            direction /= np.linalg.norm(direction, axis=1)[:, None]
            pitch[key]["switchbacks"] = int(
                np.sum(np.sum(direction[1:] * direction[:-1], axis=1) < -0.5)
            )
            pitch[key]["km"] = pitch[key]["length"] / 1000
    inside = lidar.resample(g, *src[:2], 3)[2]
    y, x = np.unravel_index(np.where(inside, grid, -np.inf).argmax(), grid.shape)
    top = list(core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))
    osm = b.access(r["low"], roads, details=True)
    tag = meta[roads.nearest(sh.Point(osm["point"]))]
    gsi = b.access(r["low"], rdcl, details=True)
    road = min((v for v in (osm, gsi) if v), key=lambda v: v["distance_m"])
    require(abs(road["distance_m"] - r["road_m"]) < 0.01, "access")
    window = bst.cat_window(road["point"], top, crs)
    cat, lap = ops.cat_trace(rec, window, crs, features, True, None)
    cat.update(
        km_per_100m=r["cat_km_per_100m"], verdict="route review needed" if cat["review"] else "feasible"
    )
    row = {
        k: r[k]
        for k in (
            "lot_count",
            "lots",
            "ha",
            "fingerprint",
            "town",
            "low",
            "needs",
            "lane",
            "median",
            "p25",
            "graded_3m",
            "graded_5m",
            "relief_1a",
            "road_m",
            "steep",
            "tbar",
            "forest_clear",
            "land_clear",
            "ski_clear",
            "floor",
            "snow_robust",
            "snow_version",
            "dem1a_sha256",
        )
    }
    row.update(
        hash=r["fingerprint"][:16],
        observer=r["view"]["point"],
        pitch=pitch,
        cat=cat,
        lap=lap,
        access=dict(osm=tag, osm_distance_m=osm["distance_m"], gsi=gsi, winter=book.winter(tag)),
        lift=diag,
        variant=None,
        features=features,
        base=[sh.geometry.mapping(p) for p in base],
    )
    return row


# The repository pins Shapely 2.0. The external V2 model uses the 2.1
# separate-coordinate calling convention. Preserve its transformer and benchmark.
def model_transform(transform):
    def apply(geom, fn, *args, interleaved=True, **kwargs):
        if interleaved:
            return transform(geom, fn, *args, **kwargs)
        return transform(geom, lambda xy: np.column_stack(fn(*xy.T)), *args, **kwargs)

    return apply


def build(m, d, prior_data, folder):
    report = dict(
        exclusion=EXCLUSION,
        exclusion_sha256=EXCLUSION_HASH,
        clearance_m=inputs.MIN_VIEW_CLEARANCE_M,
        source=COMMIT,
        pins=PINS,
        tbar=limits(),
        sweep=sweep(d),
        lane="pending_moj",
        identity=d["identity"],
        post_shutdown="富良野市 has no eligible AMX lots in this screen. Obtain pinned MOJ 2026 XML for the city and require at least 95% area agreement per lot and the #128 audit for all leads before lookup.",
    )
    seeds = [next(r for r in d["rows"] if r["fingerprint"] == key) for key in d["sites"]]
    budget = native_cache(d, folder)
    budget.limit = 797
    terrain = view.Terrain(folder)
    report["controls"] = m.preflight()
    archive = m.Archive()
    require(
        archive.size <= 80_000_000
        and m.sha(archive.header) == d["header"]
        and report["controls"] == d["controls"],
        "preflight",
    )
    name = next(n for n in book.PIN if "N43_00_E142" in n)
    checked_dsm(name, folder)
    print("preflight passed", flush=True)
    parts, neighbors, idx, pistes, rdcl, mask = inventory(m, d, seeds, archive, prior_data)
    targets, nodes, osm, tags = access_and_targets(d, mask)
    cards = []
    cases = []
    with patch.object(lidar, "load", budget.load), patch.object(
        b.scan, "gsi_road_index", lambda *a, **kw: rdcl
    ), patch.object(native, "CACHE", folder):
        for seed in seeds:
            require_space()
            base = [parts[k] for k in seed["lots"]]
            diag, trials, win, t1 = grow(m, seed, base, neighbors, idx, pistes, rdcl, budget)
            print(
                "Growth",
                seed["fingerprint"][:16],
                diag["reason"],
                Counter(t["reason"] for t in trials),
                len(win),
                flush=True,
            )
            row = dossier(seed, base, diag, osm, tags, rdcl, [])
            row["trials"] = trials
            cards.append(row)
            cases.append((row, row["features"], geometry(base), t1))
            for r, expanded in win:
                g = geometry(expanded)
                r["view"] = native.previous.viewpoints(
                    g,
                    lambda x, y, z: budget.load(x, y, z) if f"{z}/{x}/{y}" in budget.verified else None,
                    terrain,
                    {
                        k: v["point"]
                        for k, v in inputs.cached_payload(inputs.VIEW_FIRST)["targets"].items()
                    },
                )
                card = dossier(
                    r, expanded, prior.screen(g, r["paths"]["cat"][0], budget), osm, tags, rdcl, []
                )
                card["parent"] = row["hash"]
                card["trials"] = []
                cards.append(card)
                cases.append((card, card["features"], g, g))
        manifest = {}
        report["dsm_bytes"] = rays(cards, targets, terrain, budget, folder, manifest)
        with patch.object(prior, "TOWN", TOWN), patch.object(
            sh, "transform", model_transform(sh.transform)
        ):
            prior.capacities(cases, terrain, folder)
    cards.sort(key=lambda r: (r["lot_count"], len(r["needs"]), r["hash"]))
    size = max(budget.peak, terrain.peak, sum(p.stat().st_size for p in folder.iterdir()))
    require(size <= LIMIT, "scratch")
    report.update(
        cards=cards,
        targets=targets,
        osm_nodes=nodes,
        dsm=manifest,
        peak_bytes=size,
        persistent_bytes=0,
        amx=d["amx"],
        amx_bytes=archive.size,
        native=budget.manifest,
        reused={**d["cached"], **d["native"]},
        coarse=terrain.pins,
    )
    return report


def packet(d):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["lot_count", "town", "footprint", "lane", "needs", "link"])
    for r in d["cards"]:
        if r.get("parent"):
            writer.writerow(
                [
                    r["lot_count"],
                    r["town"],
                    r["fingerprint"],
                    r["lane"],
                    "+".join(r["needs"]),
                    "index.html?plot=AMX-" + r["hash"] + "#snowrecon-furano-followup",
                ]
            )
    return f.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-new-tiles", type=int, choices=[800], required=True)
    parser.add_argument("--max-total-lots", type=int, choices=[5], required=True)
    parser.parse_args()
    require_space()
    m, d = source()
    prior_data = m.prior_products()
    folder = Path(os.environ["SNOWRECON_SCRATCH"])
    require(folder == SCRATCH, "scratch path")
    folder.mkdir(mode=0o700)
    try:
        with native.guarded(), patch.object(view, "allowed", allowed), patch.object(
            view, "space", require_space
        ), patch.object(book, "space", require_space):
            report = build(m, d, prior_data, folder)
    finally:
        shutil.rmtree(folder)

    def scalar(v):
        if isinstance(v, np.generic):
            return v.item()
        raise TypeError(type(v))

    report = json.loads(json.dumps(report, default=scalar, allow_nan=False))
    (ROOT / inputs.FURANO_FOLLOWUP_PACKET).write_text(packet(report))
    (ROOT / inputs.FURANO_FOLLOWUP).write_text(
        fringe.encode(inputs.stamped(inputs.FURANO_FOLLOWUP, report))
    )


if __name__ == "__main__":
    main()
