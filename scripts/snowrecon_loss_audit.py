"""Read-only loss attribution. No station, DEM, registry or parcel service calls."""

from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import math
import shutil
import zlib

import numpy as np
from pyproj import Geod
from rasterio.features import shapes
from rasterio.transform import Affine
import shapely as sh
from shapely.geometry import shape
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[1]
BASE = "afeb88aec670e2302ea2cdaf13105b581ef03822"
US = "docs/snowrecon_us/"
OUT = ROOT / "data/snowrecon_us_loss_audit"
NA = "not_recorded"
ACRE = 4046.8564224
GEOD = Geod(ellps="WGS84")
PRS = dict(
    zip(
        "id-sweep idwy-assemblies-2 idwy-assemblies-3 idwy-newsites payette mtid-gaps wyoming panhandle wy-sweep wy-ranch wave2 utah rich plateaus nevada nv-sweep nvca-assemblies nv-shadow r0-newcells carson pnw-sweep pnw-recovery orwa-assemblies-2 orwa-assemblies-3 wa-west south-cascades warners-east-cascades central-cascades east-or".split(),
        [
            221,
            246,
            251,
            256,
            214,
            226,
            186,
            172,
            217,
            208,
            163,
            167,
            196,
            183,
            162,
            218,
            241,
            279,
            309,
            173,
            219,
            230,
            250,
            258,
            213,
            184,
            170,
            189,
            164,
        ],
    )
)
PRS["or-gaps"] = 225
IDWY = ["idwy-assemblies-2", "idwy-assemblies-3", "idwy-newsites"]
CAUSES = ["cap", "edge", "overlap", "steep", "other"]
SOURCES = {}
WINDOWS = {}
MASKS = defaultdict(list)


def path(deck, name):
    return ("docs/nevada/" if deck == "nevada" else US + deck + "/") + name + ".json"


def load(file):
    raw = (ROOT / file).read_bytes()
    SOURCES[file] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw)


def acres(g):
    return (
        sum(
            abs(GEOD.geometry_area_perimeter(orient(p))[0])
            for p in sh.get_parts(g)
            if p.geom_type == "Polygon"
        )
        / ACRE
    )


def window(deck, key, state, files, stats=None):
    key = str(key)
    assert (deck, key) not in WINDOWS and state in (
        "ID",
        "WY",
        "UT",
        "OR",
        "WA",
        "NV",
        "OR/WA",
    )
    w = dict(
        deck=deck,
        window=key,
        state=state,
        source=files,
        owner_check="not_allowed",
        same_owner_split=NA,
        loss={c: dict(acres=NA, parcels=NA) for c in CAUSES},
    )
    WINDOWS[deck, key] = w
    s = stats or {}
    fields = (
        "records",
        "screened",
        "private",
        "public",
        "tribal",
        "edge",
        "county_mismatch",
        "outside",
        "outside_dem",
        "off_mask",
        "routed",
        "evaluated",
        "relief_options",
        "road_reject",
        "relief_reject",
        "high",
        "query_cells",
        "band_m2",
        "steep_rejects",
        "source_gap_pixels",
    )
    counts = {k: s[k] for k in fields if isinstance(s.get(k), (int, float))}
    if counts:
        w["reported"] = counts
    gates = s.get("binding_gates") or s.get("binding") or s.get("rejected") or {}
    if not isinstance(gates, dict):
        gates = {}
    gates = {
        **gates,
        **{
            k.split("_", 1)[1]: v
            for k, v in s.items()
            if k.startswith(("bind_", "binding_")) and isinstance(v, int)
        },
    }
    if gates:
        w["reported_gate_counts"] = gates
    edge = {
        k: s[k]
        for k in ("edge", "county_mismatch", "outside", "outside_dem")
        if k in counts
    }
    if edge:
        w["loss"]["edge"]["raw_counts"] = edge
    if "public" in counts:
        w["loss"]["overlap"]["public_filter_count"] = s["public"]
    if s.get("edge") == 0 and s.get("county_mismatch", 0) == 0:
        w["loss"]["edge"].update(acres=0, parcels=0, scope="explicit edge counters")
    if s.get("private") == 0 and s.get("routed") == 0:
        for cause in ("cap", "steep", "other"):
            w["loss"][cause].update(acres=0, parcels=0, scope="eligible pool empty")
    return w


def rule3(flags, cat_line=None, return_line=None, cat_hits=None, return_hits=None):
    required = ("floor", "road", "intermediate", "capacity", "transport")
    failed = [k for k in required + ("vertical", "relief") if flags.get(k) is False]
    if failed:
        return "still_fail (" + ", ".join(failed) + ")"
    if any(flags.get(k) is not True for k in required):
        return "review"

    def mapped(line):
        return (
            isinstance(line, (list, tuple))
            and len(line) >= 2
            and all(
                isinstance(p, (list, tuple))
                and len(p) >= 2
                and all(type(v) in (int, float) and math.isfinite(v) for v in p[:2])
                for p in line
            )
            and len({tuple(p[:2]) for p in line}) > 1
        )

    if (
        flags.get("steep") is not False
        or not mapped(cat_line)
        or not mapped(return_line)
        or cat_hits is None
        or return_hits is None
    ):
        return "review"
    return "still_fail (steep)" if cat_hits or return_hits else "pass"


def rule4(width, private):
    if private is False:
        return "still_fail (public)"
    if width is None or private is not True:
        return "review"
    return "pass" if 0 <= width <= 5 else "still_fail (overlap)"


def ids(r):
    if r.get("parcel"):
        return sorted(k.strip() for k in r["parcel"].split("+"))
    return sorted(r.get("ids") or r["parcels"])


def record(w, r, geometry=None):
    lots = ids(r)
    gates = (r.get("calibration") or {}).get("gates") or r.get("gates") or {}
    flags = {k: v.get("pass") if isinstance(v, dict) else v for k, v in gates.items()}
    if "cat" in flags:
        flags["transport"] = flags.pop("cat")
    reason = r.get("binding_gate")
    if reason == "return":
        reason = "intermediate"
    a = (
        r.get("acres")
        if r.get("acres") is not None
        else r["m2"] / ACRE if "m2" in r else NA
    )
    item = dict(lots=lots, acres=a)
    if r.get("shadow_only") or r.get("diagnostic"):
        item["diagnostic"] = True
    if flags.get("steep") is False or reason == "steep":
        item.update(
            under_standing_rules=rule3(flags),
            cat_avoidance=NA,
            return_avoidance=NA,
            steep_only=all(
                flags.get(k) is True
                for k in ("floor", "road", "intermediate", "capacity", "transport")
            )
            and flags.get("vertical") is not False
            and flags.get("relief") is not False,
        )
        w.setdefault("steep_rows", []).append(item)
        if item["steep_only"] and not item.get("diagnostic"):
            g = geometry if geometry is not None else shape(r["geometry"])
            w.setdefault("_review", []).append(sh.make_valid(g))
            w.setdefault("_starts", []).append(
                (lots, r.get("county") or r["area"].split(",")[0])
            )
            w["county"] = r.get("county") or r["area"].split(",")[0]
            w["state"] = r["area"][-2:]
    for k, field in [
        ("floor", "vert_above_snowline_m"),
        ("intermediate", "return_15_25_m"),
        ("relief", "drop"),
    ]:
        gate = gates.get(k)
        value = gate.get("value") if isinstance(gate, dict) else r.get(field)
        if value is None:
            value = r.get(
                {"floor": "above_m", "intermediate": "return_m", "relief": "drop"}[k]
            )
        if value is not None and 145 <= value < 150:
            w.setdefault("close_calls", []).append(
                dict(lots=lots, gate=k, value_m=value, shortfall_m=150 - value)
            )
    if (
        reason
        and reason != "steep"
        and (flags.get(reason) is False or (not flags and r.get("tier") == "fail"))
    ):
        w.setdefault("_other", []).append((reason, lots, a))
    if not reason and not gates:
        return
    w.setdefault("_seeds", []).append((len(lots), lots))


def finish(w):
    options = w.pop("_seeds", [])
    if options:
        w["seed_lots"] = min(options)[1]
    others = w.pop("_other", [])
    if others:
        loss = w["loss"]["other"]
        # Do not add overlapping layout areas or turn a row count into a lot count.
        for gate in ["all"] + sorted({v[0] for v in others}):
            by_lots = {
                tuple(ids): area
                for k, ids, area in others
                if k == gate or gate == "all"
            }
            lots = set().union(*by_lots)
            total = NA
            if sum(map(len, by_lots)) == len(lots) and NA not in by_lots.values():
                total = sum(by_lots.values())
            group = dict(parcels=len(lots), acres=total, layouts=len(by_lots))
            if gate == "all":
                loss.update(group)
            else:
                loss[gate] = group


def grids():
    pnw = defaultdict(set)
    for r in load(path("pnw-sweep", "sources")).values():
        for i in r["cells"]:
            pnw[i].add(r["state"])
    for d, folder, state in [
        ("id-sweep", "id-sweep", "ID"),
        ("wy-sweep", "wy-sweep", "WY"),
        ("wy-sweep", "wy-sweep/idaho", "ID"),
        ("pnw-sweep", "pnw-sweep", None),
        ("nv-sweep", "nv-sweep", "NV"),
    ]:
        fs = [
            path(folder, n)
            for n in ("fits", "report", "index")
            if n != "index" or folder == d
        ]
        fit, report, *deck = map(load, fs)
        if not state:
            fs.append(path(d, "sources"))
        stats = (
            {str(r["cell"]): r for r in report["cells"]}
            if "cells" in report
            else {k.replace("cell-", ""): v for k, v in report["windows"].items()}
        )
        prefix = "south-" if folder != d else ""
        for r in fit["rows"]:
            i = r["cell"]
            s = stats.get(str(i))
            st = state or "/".join(sorted(pnw[i])) or "OR/WA"
            w = window(d, prefix + str(i), st, fs, s)
            w["stage"] = (
                "reported"
                if s is not None
                else "outside" if not r.get("intersects", r["inside"]) else "fit_only"
            )
            if s and st in ("WY", "ID"):
                m = s.get("mask", s)
                if "affine" in m:
                    MASKS[st].append((folder, m))
        if deck:
            for r in deck[0]["rows"]:
                w = WINDOWS[d, r["zone"].split("-")[-1]]
                record(w, r)
    for d in ("wy-sweep", "wy-ranch"):
        f = path(d, "rescreen/report")
        for r in load(f).get("cells" if d == "wy-sweep" else "windows"):
            w = window(d, "rescreen-" + str(r.get("cell", r.get("name"))), "WY", [f], r)
            w["pr"] = 297 if d == "wy-sweep" else 296
            w["band_exclusions"] = r.get("classification", r.get("band_exclusions", {}))
            n = w["band_exclusions"].get(
                "public_overlap", w["band_exclusions"].get("public", 0)
            )
            if n:
                w["loss"]["overlap"]["public_filter_count"] = n
    return pnw


def named(pnw):
    import ast

    for d, state in [
        ("payette", "ID"),
        ("mtid-gaps", "ID"),
        ("wyoming", None),
        ("panhandle", None),
        ("wave2", None),
        ("wy-ranch", "WY"),
        ("utah", "UT"),
        ("rich", "UT"),
        ("plateaus", "UT"),
        ("nevada", "NV"),
        ("carson", "NV"),
        ("pnw-recovery", None),
        ("wa-west", "WA"),
    ]:
        f = path(
            d, {"wyoming": "screen", "wave2": "plots", "rich": "plots"}.get(d, "index")
        )
        j = load(f)
        files = [f]
        if d in (
            "payette",
            "mtid-gaps",
            "wy-ranch",
            "rich",
            "nevada",
            "pnw-recovery",
            "wa-west",
        ):
            files.append(path(d, "report"))
            report = load(files[-1])
        else:
            report = j
        zones = report.get("windows") or report.get("zones") or report["screened"]
        if d in ("wyoming", "wave2", "panhandle"):
            script = "scripts/snowrecon_" + d + ".py"
            files.append(script)
            code = (ROOT / script).read_bytes()
            SOURCES[script] = hashlib.sha256(code).hexdigest()
            lookup = next(
                ast.literal_eval(t.value)
                for t in ast.parse(code).body
                if isinstance(t, ast.Assign)
                and getattr(t.targets[0], "id", "") == "ZONES"
            )
        for k, s in zones.items():
            st = state
            if d in ("wyoming", "wave2", "panhandle"):
                st = lookup[k][0]
            if d == "pnw-recovery":
                st = "/".join(sorted(pnw[int(k.split("-")[1])])) or "OR/WA"
            if d == "wa-west" and k.startswith("hood"):
                st = "OR"
            if (
                st == "MT"
                or k == "red-lodge"
                or (d == "carson" and k not in ("Mount Rose", "Spooner", "Kingsbury"))
            ):
                continue
            window(d, k, st, files, s)
        for r in j["rows"]:
            if r["area"].endswith((", MT", ", CA")):
                continue
            key = r.get("zone") or r["area"].split(" · ")[0]
            record(WINDOWS[d, key], r)
    for d in ["south-cascades", "warners-east-cascades", "central-cascades", "east-or"]:
        f = path(d, "index")
        j = load(f)
        for county, areas in j["screened"].items():
            if county == "Modoc":
                continue
            for a, s in areas.items():
                st = (
                    "WA"
                    if county
                    in (
                        "Chelan",
                        "Kittitas",
                        "Okanogan",
                        "Klickitat",
                        "Skamania",
                        "Yakima",
                    )
                    else "OR"
                )
                window(d, county + "/" + a, st, [f], s)
        for r in j["rows"]:
            if r["area"].endswith("CA"):
                continue
            record(WINDOWS[d, r["county"] + "/" + r["area"].split(",")[0]], r)
    for d, file in [("east-or", "closeout"), ("mtid-gaps", "shadow")]:
        f = path(d, file)
        for r in load(f)["cells"]:
            if r.get("state") == "MT":
                continue
            key = file + "-" + r.get("grid", "or") + "-" + str(r["cell"])
            w = window(d, key, r.get("state", "OR"), [f], r.get("stats"))
            w["diagnostic"] = True
            for v in r.get("sites", []):
                record(w, v)
    f = "data/snowrecon_us_wy_terrain_first.json"
    terrain = load(f)
    for c in terrain["cells"]:
        w = WINDOWS["mtid-gaps", "shadow-wy-" + str(c["cell"])]
        w["source"] = w["source"] + [f]
        w["terrain_first"] = {
            k: c[k] for k in ("relief150", "query_pixels", "routed", "terrain_ready")
        }
    for r in terrain["rows"]:
        w = WINDOWS["mtid-gaps", "shadow-wy-" + str(r["cell"])]
        for name, k in [("relief", "drop_m"), ("intermediate", "return_m")]:
            value = r[k]
            if value is not None and 145 <= value < 150:
                w.setdefault("close_calls", []).append(
                    dict(
                        lots=r["ids"],
                        gate=name,
                        value_m=value,
                        shortfall_m=150 - value,
                        pr=278,
                    )
                )
    f = "data/snowrecon_us_nv_shadow.json"
    j = load(f)
    for r in j["fits"]["rows"]:
        window("nv-shadow", r["range"] + "/" + str(r["cell"]), "NV", [f])[
            "diagnostic"
        ] = True
    for r in j["rows"]:
        record(WINDOWS["nv-shadow", r["range"] + "/" + str(r["cell"])], r)
    f = path("nv-sweep/r0-newcells", "report")
    for r in load(f)["cells"]:
        w = window("r0-newcells", r["cell"], "NV", [f], r["counts"])
        w["stage"] = r["status"]
        w["overlap_rows"] = [
            dict(
                lot=p["apn"],
                intersection_m2=p["public_overlap_m2"],
                width_m=NA,
                state_private=NA,
                under_standing_rules=rule4(None, None),
            )
            for p in r["parcels"]
        ]
    f = path("nvca-assemblies", "report")
    j = load(f)
    for k, r in j["seeds"].items():
        window("nvca-assemblies", k, "NV", [f], r)
    for r in j["assemblies"]:
        record(WINDOWS["nvca-assemblies", r["seed"]], r)
    for d in ["orwa-assemblies-2", "orwa-assemblies-3"]:
        files = [path(d, n) for n in ("seeds", "assemblies", "report")]
        s, a, report = map(load, files)
        cells = report["windows"] if d.endswith("2") else s["per_cell"]
        for k, r in cells.items():
            i = int(k.split("-")[-1])
            window(d, i, "/".join(sorted(pnw[i])) or "OR/WA", files, r)
        for v in a["rows"]:
            r = v["row"]
            parts = v.get("parts") or [
                a["parts"][r["snowrecon_id"].split("-")[1] + ":" + k] for k in ids(r)
            ]
            record(
                WINDOWS[d, r["zone"].split("-")[-1]],
                r,
                sh.union_all([shape(g) for g in parts]),
            )


def assembly(d):
    files = [path(d, x) for x in ("seeds", "assemblies", "report")]
    seeds, j, report = map(load, files)
    by_id = {r["id"]: r for r in seeds["rows"]}
    for k, stats in report["windows"].items():
        seed = by_id[k]
        w = window(d, k, seed["area"][-2:], files, stats)
        w["county"] = seed["area"].split(",")[0]
        w["roots"] = seed.get("parcels") or min(
            (s["parcels"] for s in seed["starts"]), key=lambda ids: (len(ids), ids)
        )
    if d == "idwy-newsites":
        for k, s in seeds["cells"].items():
            window(d, "gap-cell-" + k, "ID", files)["source_pixels"] = sum(
                v["pixels"] for v in s.values()
            )
    neighbors = defaultdict(dict)
    tried = defaultdict(set)
    for r in j["rows"]:
        assert not r["public_crossed"] and not r["tribal_crossed"]
        w = WINDOWS[d, r["seed"]]
        record(w, r, sh.union_all([shape(j["parcels"][k]) for k in r["parcels"]]))
        tried[r["seed"]].update(r["parcels"])
        for link in r["links"]:
            if link["m"] < 20:
                continue
            a, b = link["left"], link["right"]
            for x, y in [(a, b), (b, a)]:
                neighbors[r["area"], x][y] = link["m"]
    for r in j["rows"]:
        limit = 8 if r.get("growth") == "return" else 5
        if len(r["parcels"]) != limit:
            continue
        w = WINDOWS[d, r["seed"]]
        w.setdefault("at_cap", []).append(r["snowrecon_id"])
        for x in r["parcels"]:
            for y, length in neighbors[r["area"], x].items():
                if y in tried[r["seed"]]:
                    continue
                g = shape(j["parcels"][y])
                w.setdefault("_extra", {})[y] = dict(
                    lot=y,
                    adjoins=x,
                    shared_m=length,
                    layout=r["snowrecon_id"],
                    limit=limit,
                    acres=acres(g),
                    geometry=g,
                )


def panhandle():
    """Identify demonstrable area-cap skips using only #172's archived option members.

    A published single or pair already clears #172's pre-cap relief test.
    Adding one eligible touching member cannot reduce that relief. No route or
    elevation is computed. Only combinations provably generated by #172 count.
    """
    from pyproj import Transformer
    from shapely.ops import transform

    data = load(path("panhandle", "index"))
    transform_m = Transformer.from_crs(4326, 32611, always_xy=True).transform
    for (deck, key), w in WINDOWS.items():
        if deck != "panhandle":
            continue
        rows = [r for r in data["rows"] if r["zone"] == key]
        lots = {}
        for r in rows:
            keys = [k.strip() for k in r["parcel"].split("+")]
            assert len(keys) == len(r["parcels"])
            for k, g in zip(keys, r["parcels"]):
                lots[k] = shape(g)
        omitted = {}
        for r in rows:
            base = ids(r)
            if len(base) > 2 or r["drop"] < 145:
                continue
            for k, g in lots.items():
                if k in base:
                    continue
                links = [
                    transform(transform_m, g.intersection(lots[x])).length
                    for x in base
                    if g.touches(lots[x])
                ]
                if max(links, default=0) < 20 or any(
                    g.intersection(lots[x]).area for x in base
                ):
                    continue
                group = tuple(sorted(base + [k]))
                poly = sh.union_all([lots[i] for i in group])
                area = transform(transform_m, poly).area
                if poly.geom_type == "Polygon" and poly.is_valid and area > 2000000:
                    omitted[group] = dict(
                        lots=group,
                        m2=area,
                        shared_m=max(links),
                        anchor=r["snowrecon_id"],
                    )
        if omitted:
            members = sorted(set().union(*omitted))
            g = sh.union_all([lots[k] for k in members])
            w["area_cap_options"] = list(omitted.values())
            w["loss"]["cap"].update(
                acres=acres(g),
                parcels=len(members),
                scope="archived capped combinations only; individual lots already represented",
            )
            w["county"] = rows[0]["area"].split(",")[0]
            w["_cap"] = g
            w["_area_starts"] = list(omitted)


def wa_cache():
    # #213 stores failed gates separately, in pool.map order after road filtering.
    directory = Path.home() / ".cache/snowrecon/us/wa-west"
    for (deck, key), w in WINDOWS.items():
        if deck != "wa-west" or not w.get("reported", {}).get("routed"):
            continue
        files = [directory / (key + "." + k) for k in ("queue", "results")]
        if not all(f.exists() for f in files):
            continue
        a, b = [json.loads(f.read_bytes())["rows"] for f in files]
        if len(a) != len(b) or len(b) != w["reported"]["routed"]:
            continue
        if any(v.get("parcel", r["parcel"]) != r["parcel"] for r, v in zip(a, b)):
            continue
        assert (
            sum(v.get("binding_gate") == "steep" for v in b)
            == w["reported_gate_counts"]["steep"]
        )
        w["cache_sha256"] = {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files
        }
        for r, v in zip(a, b):
            if v.get("binding_gate") == "steep":
                w.setdefault("steep_rows", []).append(
                    dict(
                        lots=ids(r),
                        acres=r["m2"] / ACRE,
                        steep_only=NA,
                        under_standing_rules="review",
                        cat_avoidance=NA,
                        return_avoidance=NA,
                    )
                )


def footprints():
    for w in WINDOWS.values():
        finish(w)
        if w.get("steep_rows"):
            w["loss"]["steep"]["rows_for_review"] = len(w["steep_rows"])
        if w.get("at_cap"):
            w["loss"]["cap"]["layouts_at_limit"] = len(w["at_cap"])
        extra = w.pop("_extra", {})
        steep = w.pop("_review", [])
        options = w.pop("_starts", [])
        if not extra and not steep and "_cap" not in w:
            continue
        shapes = []
        if "_cap" in w:
            shapes.append(w.pop("_cap"))
            w["cap_review_acres"] = w["loss"]["cap"]["acres"]
            options.extend((list(k), w["county"]) for k in w.pop("_area_starts"))
        if extra:
            shapes = [v.pop("geometry") for v in extra.values()]
            w["cap_neighbors"] = list(extra.values())
            w["cap_review_acres"] = acres(sh.union_all(shapes))
        if steep:
            w["steep_review_acres"] = acres(sh.union_all(steep))
            w["loss"]["steep"].update(
                acres=w["steep_review_acres"],
                parcels=len({(c, k) for group, c in options for k in group}),
                scope="steep-only footprint, avoidance unverified",
            )
        w["_area"] = sh.union_all(shapes + steep)
        w["review_acres"] = acres(w["_area"])
        if options:
            w["suggested"], w["seed_county"] = min(
                options, key=lambda x: (len(x[0]), x)
            )
            w["counties"] = sorted({c for _, c in options})
            if len(w["counties"]) > 1:
                w.pop("county", None)
        else:
            v = next(iter(extra.values()))
            w["suggested"] = [v["adjoins"], v["lot"]]
            w["seed_county"] = w["county"]
        w["_mask"] = []
        w["masks"] = []


def weigh():
    # Clip existing packed pixels, never resample a DEM or create a new mask.
    for st in ("WA", "OR"):
        MASKS[st] = [("pnw-sweep", m) for m in load(path("pnw-sweep", "mask"))["rows"]]
    for st, cells in MASKS.items():
        jobs = [w for w in WINDOWS.values() if "_area" in w and w["state"] == st]
        for folder, m in cells:
            t = Affine(*m["affine"])
            h, b = m["shape"]
            bounds = sh.box(*(t * (0, h)), *(t * (b, 0)))
            bits = None
            for w in jobs:
                g = w["_area"]
                if not bounds.intersects(g):
                    continue
                f = US + folder + "/masks/" + str(m["cell"]) + ".bin"
                if bits is None:
                    raw = (ROOT / f).read_bytes()
                    SOURCES[f] = hashlib.sha256(raw).hexdigest()
                    assert SOURCES[f] == m["sha256"]
                    bits = np.unpackbits(
                        np.frombuffer(zlib.decompress(raw), "uint8"), count=h * b
                    ).reshape(h, b)
                w["masks"].append(f)
                x, y, X, Y = g.intersection(bounds).bounds
                l, top = np.floor(~t * (x, Y)).astype(int).clip(0)
                r, bot = np.ceil(~t * (X, y)).astype(int)
                crop = bits[top:bot, l:r]
                if not crop.any():
                    continue
                pieces = [
                    shape(p)
                    for p, v in shapes(
                        crop,
                        mask=crop.astype(bool),
                        transform=t * Affine.translation(l, top),
                    )
                    if v
                ]
                w["_mask"].append(
                    g.intersection(
                        sh.make_valid(sh.union_all([sh.make_valid(p) for p in pieces]))
                    )
                )
    for w in WINDOWS.values():
        if "_area" not in w:
            continue
        del w["_area"]
        pieces = w.pop("_mask")
        w["masked_review_acres"] = acres(sh.union_all(pieces)) if w["masks"] else NA


def rank():
    def order(w):
        value = w["masked_review_acres"]
        return (
            "area_cap_options" not in w,
            -(value if value != NA else 0),
            -w["review_acres"],
            w["deck"],
            w["window"],
        )

    ranked = []
    seen = set()
    for w in sorted((v for v in WINDOWS.values() if "review_acres" in v), key=order):
        candidates = w["suggested"]
        seeds = list(dict.fromkeys(candidates))[:3]
        keys = {(w["state"], w["seed_county"], k) for k in seeds}
        if seen & keys:
            continue
        seen.update(keys)
        ranked.append(
            dict(
                rank=len(ranked) + 1,
                deck=w["deck"],
                window=w["window"],
                state=w["state"],
                county=w["seed_county"],
                seeds=seeds,
                review_acres=w["review_acres"],
                masked_review_acres=w["masked_review_acres"],
                cap_review_acres=w.get("cap_review_acres", NA),
                steep_review_acres=w.get("steep_review_acres", NA),
                acres_by_cause={c: w["loss"][c]["acres"] for c in CAUSES[:4]},
                recoverable_acres={c: NA for c in CAUSES[:4]},
                same_owner_split=NA,
                due_diligence=dict.fromkeys(
                    (
                        "title_type",
                        "exchange_restrictions",
                        "easement_map",
                        "winter_road",
                        "sale_status",
                        "lidar",
                    ),
                    "unknown",
                ),
            )
        )
        if len(ranked) == 15:
            break
    return ranked


def fee_evidence():
    f = path("or-gaps", "report")
    for key, r in load(f)["windows"].items():
        w = window("or-gaps", key, "OR", [f], r)
        if "fee_overlaps" in r:
            w["loss"]["overlap"]["fee_overlaps"] = r["fee_overlaps"]
            w["loss"]["overlap"]["under_standing_rules"] = rule4(None, None)
    f = path("or-gaps", "shadow")
    j = load(f)
    for c in j["cells"]:
        window("or-gaps", "shadow-" + str(c["cell"]), c["state"], [f], c.get("counts"))[
            "diagnostic"
        ] = True
    for r in j["sites"]:
        record(
            WINDOWS["or-gaps", "shadow-" + str(r["cell"])],
            dict(r, **r["R0"], vert_above_snowline_m=r["R0"]["vert_above_floor_m"]),
        )


def build():
    WINDOWS.clear()
    MASKS.clear()
    SOURCES.clear()
    pnw = grids()
    for d in IDWY:
        assembly(d)
    named(pnw)
    fee_evidence()
    panhandle()
    wa_cache()
    footprints()
    weigh()
    return rank()


def markdown(data):
    windows = data["windows"]
    peak = max(
        (w for w in windows if "area_cap_options" in w),
        key=lambda w: w["loss"]["cap"]["acres"],
    )
    cap = peak["loss"]["cap"]
    steep = sum(
        r["steep_only"] is True for w in windows for r in w.get("steep_rows", [])
    )
    close = sum(len(w.get("close_calls", [])) for w in windows)
    lines = [
        "# Western US land loss audit",
        "",
        f"**{len(windows):,} window and cell records across six states and {len(PRS)} decks.** The strongest documented cap effect is {peak['window']}, Idaho. Its {len(peak['area_cap_options'])} over-limit combinations involve {cap['parcels']} lots covering {cap['acres']:,.2f} acres. The original screen already represented these lots separately. The loss was the chance to judge them together.",
        "",
        f"Across the archive, {steep} layouts failed only the steepness test. None has evidence that both routes avoid the steep pixels. The audit records {close} measurements within 5 m below a cutoff. These are measurements across layouts and studies, not distinct sites.",
        "",
        "## Fifteen windows for adjoining-lot review",
        "",
        "These are leads for the next search. No window has a verified new pass. Start with the listed parcels, check every neighbor and compare one to three lots together, with a maximum of five. Check the upper terrain, return and road connection as one site.",
        "",
        "| Rank | Seed county | Window | Cap review ac | Steep review ac | Masked ac | Seed parcel IDs |",
        "|---:|---|---|---:|---:|---:|---|",
    ]

    def fmt(v):
        return "—" if v == NA else f"{v:,.2f}"

    for r in data["top_15"]:
        lines.append(
            f"| {r['rank']} | {r['county']}, {r['state']} | {r['deck']} / {r['window']} | {fmt(r['cap_review_acres'])} | {fmt(r['steep_review_acres'])} | {fmt(r['masked_review_acres'])} | {' + '.join(r['seeds'])} |"
        )
    lines.extend(
        [
            "",
            "A dash means not recorded. Edge and narrow-overlap recoverable acres and same-title split counts are unknown for every ranked window. Acreage covers the window evidence, which can span multiple counties or layouts. The seed county applies to the listed starting lots. Overlapping windows must not be added. The [machine-readable audit](snowrecon_us_loss_audit.json) gives the exact measurements, parcel links, gate outcomes, input hashes and missing fields.",
            "",
            "## What the records support",
            "",
            "* **Area cap.** In #172, an archived single or pair with at least 145 m relief establishes eligibility before the area test. We reconstructed only its two- or three-lot combinations with other archived members in the same zone, using the original 20 m shared boundary and 2,000,000 m² cutoff in UTM 11N. Selkirk and Pine Creek each had two such exclusions. Counts are lower bounds because discarded lots were not archived.",
            "* **Lot limits.** At five high-point or eight directed lots, the audit looks for private neighbors on documented links of at least 20 m. It excludes every lot already represented in any saved layout of that seed. The cap review area here covers those neighbors only. Other seeds may already use them. These records cannot prove why each neighbor was omitted.",
            "* **Edges.** #219 reported 3, 5 and 8 outside records in cells 309, 310 and 328. That test preceded the private-land check. Their tenure and acreage remain unknown. A zero is used only for an explicit empty pool or explicit zero counters.",
            "* **Public overlap.** No archived conflict established both state-listed private status and a strip no wider than 5 m. The twelve #225 conflicts lack widths. The seven #309 records have intersection areas, which cannot establish width. #296 and #297 also retain exclusions without both tests.",
            "* **Steepness.** A favorable result requires all other gates and mapped cat and return lines that both avoid pixels over 35°. A feasible route flag is insufficient. Steep-only footprints are review acreage. The #213 cache preserves first failures without proof of other gates. No steep or overlap recovery is confirmed.",
            "* **Ranking.** Proven area-cap combinations come first. Within that group and then among other review leads, rank by the acreage intersecting stored elevation masks, then by total union acreage. Missing mask coverage ranks after positive evidence and stays unknown. Shared seed IDs are skipped within a county. Areas use WGS84 geodesic unions of saved polygons. ID and WY masks also exclude mapped public and tribal interiors, while PNW masks contain high ground. These are the available elevation proxies. They do not prove continuous relief.",
            "* **All five causes.** Each record carries area and parcel count, with `not_recorded` for missing attribution. The ranked list separates observed exclusions (`acres_by_cause`) from land verified recoverable (`recoverable_acres`), which remains unknown throughout. Other gates count identifiable failed layouts. Acreage stays unknown when shared lots prevent addition. The close-call ledger retains exact measurements from 145 m up to but excluding 150 m and their shortfalls. Different sweeps and shadow rows remain separate. Outside-grid records are retained for coverage only.",
            "* **Limits.** None of the parcel allow-lists authorizes personal grouping data for this replay. Split counts remain unknown. Public agency categories cannot establish common title. For every lead, title type, exchange constraints, mapped easements, winter access, sale status and lidar verification remain open. Obtain 1 m verification where available before any pass. This audit reads saved evidence only and changes no decisions.",
            "",
            "## Coverage and reruns",
            "",
            "Rerun the source PRs below for missing evidence. Save the actual rejected members, cutoff reason and lot area before each filter, the private classification and overlap width, and both route traces with steep-pixel intersections. The audit itself never performs these field checks.",
            "",
            "| Source | PRs | Windows | At layout limit | Steep-only layouts | Within 5 m measurements |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for d, pr in PRS.items():
        group = [w for w in windows if w["deck"] == d]
        refs = [pr] + {
            "wy-sweep": [297],
            "wy-ranch": [296],
            "nv-sweep": [233],
            "mtid-gaps": [278],
        }.get(d, [])
        lines.append(
            f"| {d} | {', '.join('#'+str(x) for x in refs)} | {len(group)} | {sum(bool(w.get('at_cap')) for w in group)} | {sum(r['steep_only'] is True for w in group for r in w.get('steep_rows',[]))} | {sum(len(w.get('close_calls',[])) for w in group)} |"
        )
    lines.extend(
        [
            "",
            f"Source snapshot `{BASE}`. Run `python scripts/snowrecon_loss_audit.py` with the #213 queue and results cache to reproduce the extra first-failure rows. No network calls. The disk log is in the JSON.",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    before = shutil.disk_usage(ROOT).free
    if before < 5 * 2**30:
        raise SystemExit("Disk guard")
    top = build()
    data = dict(
        diagnostic=True,
        commit=BASE,
        source_prs=PRS,
        source_sha256=SOURCES,
        top_15=top,
        windows=list(WINDOWS.values()),
    )
    assert len(top) == 15 and set(PRS) == {r["deck"] for r in WINDOWS.values()}
    document = markdown(data)
    disk = data["disk"] = dict(
        before_bytes=before, download_bytes=0, scratch_bytes=0, limit_bytes=500 * 2**20
    )
    out = OUT.with_suffix(".json")

    def encode():
        return json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n"

    if len(encode().encode()) + len(document.encode()) + 1024 >= disk["limit_bytes"]:
        raise SystemExit("Budget")
    OUT.with_suffix(".md").write_text(document)
    out.write_text(encode())
    disk.update(after_bytes=shutil.disk_usage(ROOT).free)
    out.write_text(encode())


if __name__ == "__main__":
    main()
