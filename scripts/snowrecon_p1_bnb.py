"""Run 134. Offline P1 combination ledger and JMA elevation check."""

import argparse, csv, hashlib, io, json, os, shutil, tempfile
from pathlib import Path
from unittest.mock import patch
from itertools import combinations
from functools import lru_cache
import numpy as np
import shapely as sh
import snowrecon_inputs as inputs
from snowrecon_registry_worklist import priority
from snowrecon_verified_fringe import require, core, b, c, lidar, ROOT

PIN = "1ad7267b382c6181890c063adc13a75beac1fec8"
PINS = {
    "json": "ee7224d4ee25ad03fd58aab423bfeda94d51d0b2c24c320d24b418ddd8c3e221",
    "py": "ad613d25fc2ca62de3dfe4b043d9f05fee2b45525173772b682e60ff8d784c20",
}
REPORT = ROOT / "docs/snowrecon_p1_bnb.json"
CSV = ROOT / "data/snowrecon_p1_bnb.csv"
NOTICE = "proposed, not applied"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(ext):
    path = ("docs/" if ext == "json" else "scripts/") + "snowrecon_p1_wholesite." + ext
    raw = (ROOT / path).read_bytes()
    require(sha(raw) == PINS[ext], "Run 133 pin")
    return raw


def select(d, n=12):
    book = b.read("docs/snowrecon_registry_worklist.json")
    rows = []
    for key, s in d["sites"].items():
        source = book["sites"][key]
        require(
            source["needs"] == s["needs"] and source["km"] == s["km"], "priority drift"
        )
        rows.append(
            dict(
                id=key,
                priority=list(priority(source)),
                km=min(s["km"].values()),
                targets=s["original"]["view"]["clear"],
                needs=s["needs"],
            )
        )
    rows.sort(key=lambda x: (x["priority"], -len(x["targets"]), len(x["needs"])))
    chosen = [x["id"] for x in rows if x["km"] <= 60][:n]
    return chosen, rows


def overlap(kind, width):
    if width > 5:
        return "blocked"
    return (
        "public_edge"
        if kind in ("kokuyu", "public_road", "public_river")
        else "sliver_review"
    )


def resort(l):
    return (
        l["kind"] == "ski interface"
        or "ski" in l["blocks"]
        or l["overlaps"].get("winter_sports", [0, 0, 0])[2] > 5
        or bool(l.get("ski_lease"))
    )


def bound(seq):
    if any("high_m" not in x for x in seq):
        return None
    return max(x["high_m"] for x in seq) - min(x["low_m"] for x in seq)


def focus(s, geoms):
    lead = s["blocks"][s["improvements"][0]] if s["improvements"] else s["original"]
    key = "natural" if lead["mode"] == "natural" else "graded_5m_track"
    top = sh.Point(lead["paths"][key]["coordinates"][0][:2])
    line = sh.LineString([lead["low"], lead["road"]])
    return sorted(
        i
        for i, *_ in s["ring"]
        if i not in s["lots"]
        and (geoms[i].intersects(top) or geoms[i].intersects(line))
    )


def plan(r, d, p, limit=25000, n=12):
    chosen, log = select(d, n)
    lots = d["lots"]
    geoms = {i: p[l["hash"]][0] for i, l in enumerate(lots) if l["hash"] in p}

    @lru_cache(None)
    def seam(i, j):
        if not geoms[i].intersects(geoms[j]):
            return None
        stats = r.tom.seams(
            dict(
                lots=[i, j],
                area_m2=core.to_metres(
                    geoms[i].union(geoms[j]), core.local_crs(geoms[i])
                ).area,
            ),
            [geoms[i], geoms[j]],
        )
        return stats[0] if stats else None

    out = {}
    budget = limit
    for key in chosen:
        s = d["sites"][key]
        need = set(s["needs"])
        queue = []
        pruned = []
        deferred = []
        for ids in s["untested"]:
            ub = bound([lots[i]["native"] for i in ids])
            score = [ub, sum(lots[i]["area"] for i in ids)]
            reasons = []
            for i in ids:
                l = lots[i]
                if resort(l):
                    reasons.append(["resort", i])
                if l["review"] and "sliver_review" not in need:
                    reasons.append(["sliver_review", i])
                if l["kind"] == "ski-through only" and "allow_skithrough" not in need:
                    reasons.append(["allow_skithrough", i])
                if (
                    l["forest"]["status"].endswith("_review")
                    and l["forest"]["status"] not in need
                ):
                    reasons.append([l["forest"]["status"], i])
            if not reasons:
                for i, j in combinations(ids, 2):
                    pair = seam(i, j)
                    if pair and (pair["width_m"] > 5 or "sliver_review" not in need):
                        reasons.append(
                            [
                                "seam" if pair["width_m"] > 5 else "sliver_review",
                                i,
                                j,
                                pair["width_m"],
                            ]
                        )
                        break
            if reasons:
                pruned.append([ids, *score, reasons[0]])
            else:
                queue.append([ids, *score])
        queue.sort(
            key=lambda x: (-(x[1] if x[1] != None else float("inf")), -x[2], x[0])
        )
        cap = min(3000, budget)
        corridor = focus(s, geoms) if len(queue) > cap else None
        todo = []
        for order, (ids, ub, area) in enumerate(queue, 1):
            row = [ids, ub, area, order]
            if len(todo) >= cap or (
                corridor is not None and not set(ids).intersection(corridor)
            ):
                deferred.append(row)
            else:
                todo.append(row)
        print(key[:16], len(queue), len(pruned), len(todo), corridor, flush=True)
        budget -= len(todo)
        out[key] = dict(
            queued=todo, pruned=pruned, deferred=deferred, corridor=corridor
        )
    return out, log


def fit(stations, z, mesh, threshold):
    eligible = [
        x for x in stations if x["period"] == "1991–2020" and x["cm"] is not None
    ]
    result = dict(stations=stations, margin_cm=mesh - threshold, required_cm=threshold)
    if len(eligible) < 3 or np.ptp([x["elevation"] for x in eligible]) < 100:
        return dict(result, status="station_fit_unavailable")
    alt = np.array([x["elevation"] for x in eligible], dtype=float)
    vals = np.array([x["cm"] for x in eligible], dtype=float)
    slope, intercept = np.polyfit(alt, vals, 1)
    se = float(
        np.sqrt(np.sum((vals - (slope * alt + intercept)) ** 2) / (len(vals) - 2))
    )
    nearest = min(eligible, key=lambda x: x["km"])
    adjusted = float(nearest["cm"] + slope * (z - nearest["elevation"]))
    return dict(
        result,
        status="fit",
        station=nearest["id"],
        slope_cm_m=float(slope),
        intercept_cm=float(intercept),
        adjusted_cm=adjusted,
        se_cm=se,
        mesh_high_risk=mesh - adjusted > 30 or result["margin_cm"] < se,
    )


def snow(r, sites):
    table = json.loads((r.climate.CACHE / "amedas").read_bytes())

    def within(point, z, table):
        return sorted(
            [
                (k, km, st["alt"] - z, False)
                for k, st in table.items()
                if st["elems"][5] == "1"
                and (
                    km := core.hav_km(
                        point[::-1], [st[n][0] + st[n][1] / 60 for n in ("lat", "lon")]
                    )
                )
                <= 40
            ],
            key=lambda x: x[1],
        )

    out = {i: {} for i in sites}
    with r.guard(), patch.object(r, "station_choice", within):
        pins = r.normals(out, {i: x["original"] for i, x in sites.items()})
    for i, t in out.items():
        s = sites[i]
        base = s["original"]
        a = t["snow"]
        threshold = base["snow"]["G02-22"]["v1"]["required_cm"]
        require(a["mesh"] == s["snow"]["mesh"], "mesh drift")
        out[i] = dict(
            mesh=a["mesh"],
            base_m=base["base_m"],
            **fit(a["stations"], base["base_m"], a["mesh"]["G02-22"], threshold),
        )
    return out, pins


def views(r, d, p, keys, limit):
    m = d["manifest"]
    pins = {k: m["tiles"][k] for k in m["observer_inventory"]}
    # Lazily restore missing Run 133 ray tiles, verifying each against the original pin.
    original = r.Tiles._load
    cache = r.Tiles(limit)

    def load(tile, x, y, z, layer="dem1a_png"):
        k = f"{z}/{x}/{y}"
        if not tile.path(k).is_file():
            require(cache.reserve([(x, y)]), "missing ray tile " + k)
        return original(tile, x, y, z, layer)

    with patch.object(r.Tiles, "_load", load):
        return r.fixed_views(keys, p, pins)


def evaluate(r, sites, p, rec, env, rows, limit):
    forest = {k: l["forest"] for k, l in rec.items()}
    t = r.Tiles(limit)
    metrics = {}
    import pickle

    for row in rows:
        value = pickle.loads(r.task_key(row).read_bytes())
        require("error" not in value, "unresolved terrain measurement")
        metrics[row] = value
    # Run 133 expects hash references before conversion to public lot indexes.
    return r.evidence(sites, p, rec, forest, metrics, t, {}, env)


def site_refs(d, plans):
    return {
        i: dict(
            town=d["sites"][i]["town"],
            ring=[d["lots"][j]["hash"] for j, *_ in d["sites"][i]["ring"]],
        )
        for i in plans
    }


def lot_terrain(r, d, plans, p, limit):
    from snowrecon_terrain import diagnose

    ids = {i for k in plans for block in d["sites"][k]["untested"] for i in block}
    t = r.Tiles(limit)
    out = {}

    def measure(g, src):
        complete = True
        for step in (2, 3, 4, 5):
            for offset in lidar.OFFSETS:
                grid, _, inside = lidar.resample(g, *src[:2], step, offset)
                m, masks = diagnose(grid, inside, step, "DEM1A")
                if m and masks["steep"].any():
                    return True
                if not m:
                    complete = False
        return False if complete else None

    with r.guard(), patch.object(lidar, "load", t.load), patch.object(
        core, "transformer", lru_cache(128)(core.transformer)
    ):
        for n, i in enumerate(sorted(ids)):
            if n % 50 == 0:
                r.space()
                print("individual lots", n, len(ids), flush=True)
            l = d["lots"][i]
            g = p[l["hash"]][0]
            if t.reserve(c.tiles(g)):
                src = lidar.surface(g)
                require(src[4] == l["native"]["dem_sha256"], "lot DEM drift")
                out[i] = measure(g, src)
            else:
                out[i] = None
    return out, t.verified


def prove(r, d, p, plans):
    """Independent exact replay of the blocking predicate on full assemblies.
    The bound is a lower bound on *additional* required switches, never an
    inference from area about V2 capacity or a proxy for a clear sightline.
    """
    samples = []
    lots = d["lots"]
    for key, planrow in plans.items():
        ordered = sorted(planrow["pruned"], key=lambda row: sha(str(row[0]).encode()))
        for ids, ub, area, reason in ordered[:100]:
            geoms = [p[lots[i]["hash"]][0] for i in ids]
            g = sh.union_all(geoms)
            seams = r.tom.seams(
                dict(lots=ids, area_m2=core.to_metres(g, core.local_crs(g)).area), geoms
            )
            mandatory = set()
            if any(lots[i]["kind"] == "ski-through only" for i in ids):
                mandatory.add("allow_skithrough")
            if any(lots[i]["review"] for i in ids) or any(
                x["width_m"] <= 5 for x in seams
            ):
                mandatory.add("sliver_review")
            if any(x["width_m"] > 5 for x in seams):
                mandatory.add("seam")
            if any(resort(lots[i]) for i in ids):
                mandatory.add("resort")
            mandatory.update(
                lots[i]["forest"]["status"]
                for i in ids
                if lots[i]["forest"]["status"].endswith("_review")
            )
            extra = mandatory - r.switches(d["sites"][key]["needs"])
            require(reason[0] in extra, "unsound gate bound")
            samples.append(dict(site=key, ids=ids, extra=sorted(extra), seams=seams))
    require(len(samples) >= 200, "too few proofs")
    return samples


def keys(lots, ids):
    return tuple(lots[i]["hash"] for i in ids)


def selected_rows(plans, lots):
    return list(
        dict.fromkeys(
            keys(lots, ids) for s in plans.values() for ids, *_ in s["queued"]
        )
    )


def objective(x):
    graded = x["mode"] == "graded"
    return dict(
        vertical_m=x["relief_1a"],
        length_m=x["graded_5m_track_length_m"] if graded else x["path_length_m"],
        drop_m=x["graded_5m"] if graded else x["path_drop_m"],
        days=x["capacity"]["days"],
    )


def frontier(s):
    prior = [s["original"]] + [s["blocks"][k] for k in s["improvements"]]
    scores = [objective(x) for x in prior]
    maxima = {
        k: max((x[k] for x in scores if x[k] is not None), default=None)
        for k in scores[0]
    }
    maxima["views"] = sorted(set().union(*(v["view"]["clear"] for v in prior)))
    return maxima


def clears_maximum(value, baseline):
    """Compare in published metres or days without rounding sub-threshold gains up."""
    from decimal import Decimal

    return (
        value is not None
        and baseline is not None
        and Decimal(str(value)) - Decimal(str(baseline)) >= Decimal("0.01")
    )


def gains(r, row, s, best):
    if row["stops"] or not r.switches(row["needs"]) <= r.switches(s["needs"]):
        return []
    vals = objective(row)
    gain = [key for key, val in vals.items() if clears_maximum(val, best[key])]
    if set(row["view"]["clear"]) - set(best["views"]):
        gain.append("views")
    if all(row["delta"][k] == 0 for k in ("vertical_m", "length_m", "drop_m")) and (
        len(row["lots"]) < s["lot_count"]
        or r.switches(row["needs"]) < r.switches(s["needs"])
    ):
        gain.append("simpler")
    return gain


def restore(r, d, plans):
    """Verify the full archive before filtering streams to referenced parcel labels."""
    needed = {i for k in plans for i, *_ in d["sites"][k]["ring"]}
    parts = {}
    for info in d["manifest"]["archives"].values():
        refs = {
            d["lots"][i]["hash"]: d["lots"][i]["ref"]
            for i in needed
            if d["lots"][i]["pin"] == info["sha256"]
        }
        if not refs:
            continue
        r.space()
        source = r.v.CACHE / Path(info["url"]).name
        require(r.view.digest(source) == info["sha256"], "MOJ pin")
        labels = {(ref["所在"], ref["地番"]) for ref in refs.values()}
        items = (
            x
            for x in r.v.fringe.stream(source)
            if (x[1]["所在"], x[1]["地番"]) in labels
        )
        for g, ref in b.whole_lots(items):
            k = c.digest(g)
            if k in refs:
                require(ref == refs[k], "reference drift")
                parts[k] = (g, ref, info["sha256"])
    require(len(parts) == len(needed), "missing whole lot")
    return parts


def membership(blocks):
    return sha(json.dumps(sorted(blocks), separators=(",", ":")).encode())


def packet(d):
    text = io.StringIO()
    w = csv.writer(text, lineterminator="\n")
    w.writerow(
        [
            "lot_count",
            "site",
            "fingerprint",
            "town",
            "所在",
            "地番",
            "needs",
            "lane",
            "gain",
            "vertical_m",
            "length_m",
            "drop_m",
            "days",
            "view",
            "proposal",
        ]
    )
    for count in range(1, 6):
        for k, s in d["sites"].items():
            for code in s["kept"]:
                row = s["tested"][code]
                if len(row["lots"]) != count:
                    continue
                for i in row["lots"]:
                    l = d["lots"][str(i)]
                    w.writerow(
                        [
                            count,
                            k,
                            code,
                            s["town"],
                            l["ref"]["所在"],
                            l["ref"]["地番"],
                            " + ".join(row["needs"]),
                            (
                                "ski-through only"
                                if l["hash"] in row["ski_only"]
                                else "base"
                            ),
                            ",".join(row["gain"]),
                            *[
                                row["delta"][a]
                                for a in ("vertical_m", "length_m", "drop_m", "days")
                            ],
                            ",".join(row["delta"]["views"]),
                            NOTICE,
                        ]
                    )
    return text.getvalue()


def compact(site):
    # Full replay evidence on kept or borderline rows. Other comparisons retain
    # actual measurements and gate results without repeated per-pixel metadata.
    for k, row in site["tested"].items():
        if (
            k in site["kept"]
            or row["reason"] != "no new maximum"
            or row["shortfalls"]
            or row["mode"] == "graded"
        ):
            continue
        for key in (
            "review",
            "top",
            "low",
            "road",
            "base_m",
            "uphill",
            "dem1a_sha256",
            "graded_3m",
            "graded_5m",
            "snow",
            "view",
            "cat_km_per_100m",
            "shortfalls",
            "delta",
        ):
            if key == "view":
                row["targets"] = row[key]["clear"]
            elif key == "snow":
                row["mesh"] = row[key]["code"]
            row.pop(key, None)


def collect(r, d, plans, log, p, rows):
    manifest = dict(
        run133=PIN,
        hashes=PINS,
        worklist=d["manifest"]["book"],
        osm=d["manifest"]["osm"],
        archives=d["manifest"]["archives"],
        tiles={},
        capacity={},
    )

    def merge(a, b):
        for k, v in b.items():
            require(k not in a or a[k] == v, "pin drift " + k)
            a[k] = v

    results = {}
    for n in range(0, len(rows), 200):
        _, trial, m, pins, _ = r.stage("results" + str(n), None)
        results.update(trial)
        merge(manifest["tiles"], pins)
        for name, src in m["capacity"].items():
            merge(manifest["capacity"].setdefault(name, {}), src)
    require(set(results) == set(rows), "trial count")
    sight, manifest["views"] = r.stage("views", None)
    steep, terrain = r.stage("steep", None)
    merge(manifest["tiles"], terrain)
    merge(
        manifest["tiles"],
        {k: d["manifest"]["tiles"][k] for k in d["manifest"]["observer_inventory"]},
    )
    manifest["downloaded"] = {
        f.stem.replace("-", "/"): (
            r.view.digest(f) if f.stat().st_size else "unavailable"
        )
        for f in sorted(r.TMP.glob("17-*.png"))
    }
    raw = {i: d["sites"][i] for i in plans}
    adjusted, manifest["jma"] = snow(r, raw)
    lots = d["lots"]
    used = sorted({i for s in raw.values() for i, *_ in s["ring"]})
    subset = {str(i): dict(lots[i], sustained_steep=steep.get(i)) for i in used}
    sites = {}
    travel = {}
    for key, q in plans.items():
        s = raw[key]
        best = frontier(s)
        old = s["original"]
        tested = {}
        kept = []
        top = {}
        for ids, ub, area, order in q["queued"]:
            hashes = keys(lots, ids)
            e = results[hashes]
            code = sha("+".join(hashes).encode())[:16]
            require(code not in tested and code not in s["blocks"], "duplicate")
            e["view"] = r.best_view(hashes, sight)
            row = dict(
                r.details(e),
                lots=ids,
                delta=r.delta(e, old),
                relief_ub=ub,
                area_sum=area,
                order=order,
            )
            row["gain"] = gains(r, row, s, best)
            row["reason"] = (
                row["stops"][0]
                if row["stops"]
                else (
                    "additional needs"
                    if not r.switches(row["needs"]) <= r.switches(s["needs"])
                    else "proposed" if row["gain"] else "no new maximum"
                )
            )
            if row["reason"] == "no new maximum" and any(
                value is not None and best[k] is not None and value > best[k]
                for k, value in objective(row).items()
            ):
                row["reason"] = "below 0.01 m or 0.01 day minimum"
            tested[code] = row
            if row["gain"]:
                kept.append(code)
                travel[code] = e
        # Sort on the actual improvements before using ID as the final tie breaker.
        kept.sort(
            key=lambda code: (
                len(tested[code]["lots"]),
                len(tested[code]["needs"]),
                -len(tested[code]["gain"]),
                r.choice(code, tested),
            )
        )
        for code in kept[:2]:
            tested[code].update(r.details(travel[code], True))
            top[code] = tested[code]
        for code in s["improvements"]:
            if len(top) == 2:
                break
            top[code] = s["blocks"][code]
        if len(top) < 2 and len(s["lots"]) <= 5:
            top["reference"] = dict(old, lots=s["lots"], travel=s["travel"])
        sites[key] = dict(
            town=s["town"],
            needs=s["needs"],
            lots=s["lots"],
            travel=s["travel"],
            osm=s["osm"],
            original=old,
            baseline=best,
            snow=adjusted[key],
            count=len(s["untested"]),
            inventory=membership(s["untested"]),
            interfaces=[i for i, *_ in s["ring"] if resort(lots[i])],
            public_overlaps=[
                dict(lot=i, kind=t, m2=a, pct=pct, width_m=w, decision=overlap(t, w))
                for i, *_ in s["ring"]
                for t, (a, pct, w) in lots[i]["overlaps"].items()
                if t in ("kokuyu", "public_road", "public_river")
            ],
            tested=tested,
            pruned=q["pruned"],
            budget_deferred=q["deferred"],
            corridor=q["corridor"],
            kept=kept,
            display=top,
        )
    for site in sites.values():
        compact(site)
    if travel:
        with r.guard():
            r.travel(travel, p)
        for s in sites.values():
            for code in s["kept"]:
                s["tested"][code]["travel"] = travel[code]["travel"]
    return dict(
        manifest=manifest,
        selection=log,
        sites=sites,
        lots=subset,
        proofs=r.stage("proof", None),
        notice=NOTICE,
        ledger_columns=[
            "Run 133 lot indexes",
            "relief and return ceiling m (null if incomplete)",
            "area sum m2 for ordering only",
            "pruned: mandatory blocker with lot indexes and seam width m if applicable / deferred: 1-based queue order",
        ],
        prune_rule="Minimum one extra requirement or hard stop against zero allowed. No inference from area about capacity or from elevation alone about views.",
    )


def write(doc):
    CSV.write_text(packet(doc))
    REPORT.write_text(
        json.dumps(
            inputs.stamped(inputs.P1_BNB, doc),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            default=lambda x: x.item(),
        )
        + "\n"
    )
    for key, s in doc["sites"].items():
        print(
            key[:16],
            s["count"],
            len(s["tested"]),
            len(s["pruned"]),
            len(s["budget_deferred"]),
            len(s["kept"]),
        )


def build(r, d, args):
    chosen, _ = select(d, args.sites)
    p = restore(r, d, chosen)
    rec = {l["hash"]: l for l in d["lots"]}
    env = r.layers()
    with r.guard(), patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        plans, log = plan(r, d, p, args.max_evals, args.sites)
        r.stage("proof", lambda: prove(r, d, p, plans))
    rows = selected_rows(plans, d["lots"])
    limit = args.max_new_tiles
    r.terrain_pass(rows, p, rec, r.Tiles(limit))
    r.stage("views", lambda: views(r, d, p, set().union(*rows), limit))
    r.stage("steep", lambda: lot_terrain(r, d, plans, p, limit))
    for n in range(0, len(rows), 200):
        r.stage(
            "results" + str(n),
            lambda: evaluate(
                r, site_refs(d, plans), p, rec, env, rows[n : n + 200], limit
            ),
        )
    write(collect(r, d, plans, log, p, rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-evals", type=int, default=25000)
    parser.add_argument("--sites", type=int, default=12)
    parser.add_argument("--max-new-tiles", type=int, default=4000)
    args = parser.parse_args()
    require(
        args.sites == 12
        and 0 < args.max_evals <= 25000
        and 0 <= args.max_new_tiles <= 4000,
        "budget",
    )
    scratch = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr134"))
    scratch.mkdir(exist_ok=True)
    require(shutil.disk_usage("/").free > 5 * 1024**3, "disk floor")
    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        pinned("py")
        import snowrecon_p1_wholesite as r

        with patch.object(r, "TMP", Path(folder)):
            build(r, json.loads(pinned("json")), args)


if __name__ == "__main__":
    main()
