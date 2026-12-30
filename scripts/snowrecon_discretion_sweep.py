"""Run 117: replay only recorded native measurements and outstanding tile lists."""

import argparse, csv, hashlib, io, json, os, shutil, subprocess
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from functools import lru_cache

import numpy as np
import shapely as sh
import snowrecon_hb_discretion as hb
from snowrecon_fewlot_niseko_ring import (
    b,
    bst,
    c,
    native,
    previous,
    inputs,
    require,
    view,
    fringe,
)
import snowrecon_fewlot_niseko_ring as ring

PINS = {
    "view_first": "33edda5a0897585dfd8ba6c19a044a6982d9e78340bc9edc4879034a49a843c1",
    "cache_complete": "eb4f5c37dcbfd2e94753216c89b943064132d670fa4d23db4611b55580b5e71f",
    "backlog_105": "68887dd8ab96f6c67e27a3a8e546397d488b35dfd562c79b35666178bb7de8a1",
    "view_clear_dem1a": "9a42b84b276ffc4eb54676c18f028a5f0021d7b82d913c44dc8bb71a7f1c8e84",
    "skithrough_preview": "54d5734454ae81236d32c67e697c0fcbe0775980adaa8ebb4ad744933c110c87",
    "fewlot": "fdbd2bc230e8af7005456b4e02ffb4cf049e1585a34368da1883ecdd454015bd",
    "fewlot_niseko_ring": "d0181d0c820c784189e32fbbcfef7f04da993742ae9c167743e5a34cf0ec454f",
    "sapporo_fewlot_ops": "55c6c4982d5f2c0ffa1c8a1b290c4a089b056488f4d84cab69ed7ff89ef937d4",
}
REFS = {
    "fewlot": "842185dcd84e4ffd0cde048795d2e6d54ef82c62",
    "sapporo_fewlot_ops": "d76241529045545380f46dc2c0582343872e72e0",
    "fewlot_furano": "b2fd68d9e989a14f7dbcd1b277619fc01a917bfd",
}
# Only the recorded missing window key from the initial cached Kutchan replay.
CAT_REPLAY = {
    "17/116815/48182": "98b6cf227823bf7d9af245be60c84008e4e2a177936f7f0026d46e1b81f83d54"
}
ROOT = inputs.ROOT
RING = "fewlot_niseko_ring"
LOT = json.loads((ROOT / "scripts/snowrecon_lot_policy.json").read_bytes())[
    "pitch_max_lots"
]
OUT = ROOT / "docs/snowrecon_discretion_sweep.json"


def sources():
    result = {}
    for name, h in PINS.items():
        path = f"docs/snowrecon_{name}.json"
        raw = (ROOT / path).read_bytes() if (ROOT / path).exists() else b""
        if name in REFS and hashlib.sha256(raw).hexdigest() != h:
            raw = subprocess.check_output(
                ["git", "--no-lazy-fetch", "show", REFS[name] + ":" + path], cwd=ROOT
            )
        require(hashlib.sha256(raw).hexdigest() == h, "source drift " + name)
        result[name] = json.loads(raw)
    # Exclusion only. The separate Run 114 covers Biei and Kamifurano.
    path = "docs/snowrecon_fewlot_furano.json"
    raw = subprocess.check_output(
        ["git", "--no-lazy-fetch", "show", REFS["fewlot_furano"] + ":" + path], cwd=ROOT
    )
    require(
        hashlib.sha256(raw).hexdigest()
        == "c203ce3cf33f14388bfe1034193400b362b768f048b6732750c2a44f5648a947",
        "exclusion drift",
    )
    require(
        {r["town"] for r in json.loads(raw)["rows"]}.isdisjoint(
            r.get("town") for d in result.values() for r in d["rows"]
        ),
        "Furano overlap",
    )
    return result


def classify(m, mode, floor, other):
    t = hb.terrain(dict(m, return_mode=mode))
    if any(x is None for x, _ in t.values()):
        return None
    return hb.review(t, floor=floor, other_gates=other)


def miss(m):
    if m.get("coverage_ratio") != 1:
        return
    choices = []
    for mode in ("natural", "graded"):
        r = classify(m, mode, "pass", True)
        if r is None and all(
            x is not None for x, _ in hb.terrain(dict(m, return_mode=mode)).values()
        ):
            return
        if r and len(r["misses"]) == 1:
            v = r["misses"][0]
            if Decimal(v["shortfall_m"]) <= 10:
                choices.append(dict(mode=mode, **v))
    if choices:
        return min(
            choices, key=lambda q: (q["mode"] == "graded", Decimal(q["shortfall_m"]))
        )


def records(row, path):
    if isinstance(row, dict):
        if "relief_1a" in row:
            yield path, row
        for k, v in row.items():
            if isinstance(v, (dict, list)) and k not in (
                "outline",
                "map",
                "view",
                "bounds",
            ):
                yield from records(v, path + "/" + k)
    elif isinstance(row, list):
        for i, v in enumerate(row):
            yield from records(v, path + "/" + str(i))


def sweep(docs):
    counts = {}
    near = []
    old = {r["fingerprint"]: r for r in docs["cache_complete"]["rows"]}
    for name, d in docs.items():
        count = counts[name] = dict(records=0, excluded=0, full=0, one=0, discretion=0)
        for i, row in enumerate(d["rows"]):
            values = list(records(row, str(i))) or [(str(i), row)]
            for path, m in values:
                count["records"] += 1
                if (
                    name == "sapporo_fewlot_ops"
                    or row.get("town")
                    in ("富良野市", "上富良野町", "美瑛町", "中富良野町", "南富良野町")
                    or row.get("gate") in ("pending_moj", "alternative", "find")
                ):
                    count["excluded"] += 1
                    continue
                if m.get("coverage_ratio") != 1 or not m.get("dem1a_sha256"):
                    continue
                count["full"] += 1
                v = miss(m)
                if not v:
                    continue
                count["one"] += Decimal(v["shortfall_m"]) <= hb.MARGIN
                ref = row if name == RING else old[row["fingerprint"]]
                near.append(
                    dict(
                        source=name,
                        path=path,
                        town=row["town"],
                        lots=ref["lots"],
                        lot_count=len(ref["lots"]),
                        id=row.get("fingerprint") or "+".join(ref["lots"]),
                        vertical=v,
                        record=m,
                    )
                )
    return counts, near


def space():
    require(shutil.disk_usage("/").free > 4 * 1024**3, "4 GiB disk floor")


def allowed(url):
    require(
        url.startswith(native.PREFIX)
        and url.endswith(".png")
        and native.KEY.fullmatch(url[len(native.PREFIX) : -4]),
        "network denied",
    )


class Budget(ring.Budget):
    def __init__(self, folder, limit):
        super().__init__(100000, folder)
        self.allowed = set()
        self.downloaded = set()
        self.cap = limit
        self.controls = set()

    def acquire(self, keys):
        ready = []
        for k in sorted(set(keys) - self.manifest.keys()):
            require(native.KEY.fullmatch(k), "key")
            path = view.native_path(k)
            if k not in self.controls and path.is_file() and path.stat().st_size:
                ready.append(k)
            elif (
                k not in self.controls
                and previous.cached(k).is_file()
                and previous.cached(k).stat().st_size
            ):
                path = previous.cached(k)
                self.manifest[k] = self.verified[k] = view.digest(path)
                self.paths[k] = path
            elif k in self.allowed and len(self.downloaded) < self.cap:
                self.downloaded.add(k)
                ready.append(k)
        for i in range(0, len(ready), 16):
            space()
            super().acquire(ready[i : i + 16])


def fill(gates, updates):
    for key, val in updates.items():
        if gates.get(key) is None:
            gates[key] = val
    return gates


def rank(r):
    return (
        r["lot_count"],
        len(r["needs"]),
        Decimal(r["vertical"]["shortfall_m"]),
        -len(r.get("visible", [])),
        not r.get("both"),
        min(r.get("km", {}).values(), default=float("inf")),
        r.get("cat_per100", float("inf")),
        r["gates"].get("road_m", float("inf")),
    )


def local(prior, src):
    name = src["town"]
    town = prior["towns"][name]
    path = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj")) / town["archive"]
    require(view.digest(path) == town["sha256"], "MOJ pin")
    parts = previous.restore({name: path}, {src["fingerprint"]: src})
    # Original and widened census can have different union pins. Require the
    # exact archived lot set, ordered z17 window and one of its recorded hashes.
    base = [parts[name][k] for k in src["lots"]]
    g = sh.union_all([r[0] for r in base])
    require(
        c.digest(g) in (src["fingerprint"], src.get("union_digest"))
        and view.keys(g) == src["keys"]
        and list(g.bounds) == src["bounds_xy"],
        "component drift",
    )
    return base


def audit(base):
    import snowrecon_handoff_audit as check

    refs = [{k: p.get(k) for k in ("所在", "地番")} for _, p, _ in base]
    row = dict(
        parcel_count=len(base),
        parcels=refs,
        parcel_geometries=[sh.geometry.mapping(g) for g, _, _ in base],
    )
    with patch.dict(
        os.environ, SNOWRECON_MOJ_CACHE=os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj")
    ):
        matches, errors = check.match(row, check.archive((base[0][2], [row])))
    return refs if not errors and len(matches) == len(base) else []


def amx(d, keys):
    return [(sh.geometry.shape(d["shapes"][k]), {}, None) for k in keys]


def recheck(item, base, idx, pistes, budget, prior):
    # Reconstruct stations from pinned surfaces. Never replace any measured cutoff.
    old = item.pop("record")
    name = item["town"]
    is_amx = item["source"] == RING
    shapes = [g for g, _, _ in base]
    require([c.digest(g) for g in shapes] == item["lots"], "lot identity")
    g = sh.union_all(shapes)
    crs = b.core.local_crs(g)
    item.update(
        geometry=sh.geometry.mapping(g),
        outline=c.digest(g),
        members=[sh.geometry.mapping(x) for x in shapes],
        relief=old["relief_1a"],
        median=old["median"],
        p25=old["p25"],
        graded=[old["graded_3m"], old["graded_5m"]],
        pitch="not pitched" if len(base) > LOT else "few lots",
        lane="pending_moj"
        if is_amx
        else "verify-doyu"
        if name in b.VERIFY_TOWNS
        else "local",
        gates={},
        needs=[],
    )
    gates = item["gates"]
    gates.update(
        {
            k: old[k]
            for k in ("road_m", "floor", "steep", "cat", "tbar", "coverage_ratio")
            if k in old
        }
    )

    def stop(reason):
        item.update(stop=reason)
        return item

    budget.missing.clear()
    if not budget.reserve(c.tiles(g)):
        item["missing"] = sorted(budget.missing)
        return stop("dem1a_pending")
    evidence = {}
    if is_amx:
        m = b.lidar.verify(
            g, graded=b.graded_return, graded_within=g, evidence=evidence
        )
    else:
        m, evidence = c.measure(g, budget, graded=True)
    for k in ("relief_1a", "dem1a_sha256", "graded_3m", "graded_5m"):
        require(m[k] == old[k], "replay drift " + k)
    grid, dst, inside = (evidence[k] for k in ("grid", "dst", "inside"))
    mask = evidence.get("grade_mask", inside)

    def point(index):
        y, x = np.unravel_index(index, grid.shape)
        return list(b.core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))

    low = point(np.where(mask, grid, np.inf).argmin())
    top = point(np.where(inside, grid, -np.inf).argmax())
    distance, road = b.access(low, idx[4])
    candidate = b.access(low, b.scan.gsi_road_index(None), details=True)
    if candidate and candidate["distance_m"] < distance:
        distance, road = candidate["distance_m"], candidate["point"]
    item.update(
        point=low,
        ha=b.core.to_metres(g, crs).area / 10000,
        km={
            k: b.core.hav_km(low[::-1], v["point"][::-1])
            for k, v in prior["lifts"].items()
        },
        both=b.floor(name, low, region="Shiribeshi", version="v1", source="G02-12")
        == "pass",
    )
    ok, _ = b.filter_lots(shapes, *idx[:2])
    fill(
        gates,
        dict(
            land=b.status(g, idx),
            ski_clear=not b.ski_overlap(g, pistes),
            forest_clear=len(ok) == len(base),
            road_m=distance,
            floor=b.floor(
                name, low, region="Shiribeshi", version="v1", source="G02-22"
            ),
            station=bool(
                mask.any()
                and inside.any()
                and np.isfinite(grid[mask].min())
                and np.isfinite(grid[inside].max())
            ),
        ),
    )
    # A missing cat window must not suppress independent lift evidence.
    lift = bst.lift_line(b.core.to_metres(g, crs), grid, dst, crs, road)
    fill(gates, dict(tbar=bool(lift)))
    window = c.tiles(bst.cat_window(road, top, crs))
    item["cat_keys"] = sorted(f"17/{x}/{y}" for x, y in window)
    if name == "倶知安町":
        require(set(CAT_REPLAY) <= set(item["cat_keys"]), "cat window drift")
        budget.allowed = set(CAT_REPLAY)
    ready = budget.reserve(window, 0)
    budget.allowed = set()
    if not ready:
        item["missing"] = sorted(budget.missing)
        return stop("dem1a_pending")
    cat = bst.cat_route(road, top, crs)
    fill(gates, dict(cat=bool(cat and cat["feasible"]), tbar=bool(lift)))
    if gates["cat"]:
        item["cat_path"] = cat["path"]
        item["cat_km"] = cat["cat_route_km"]
        item["cat_max_grade"] = cat["max_grade"]
        item["cat_per100"] = cat["cat_route_km"] * 100 / m["relief_1a"]
    if not is_amx:
        refs = audit(base)
        gates["audit"] = bool(refs)
    else:
        gates["audit"] = "pending_moj"
    needs = fringe.resume.needs(
        item["vertical"]["mode"] == "natural",
        gates["tbar"],
        None,
        name in b.VERIFY_TOWNS,
    )
    if is_amx:
        needs.append("moj2026_audit")
    item["needs"] = needs
    good = (
        gates["station"]
        and gates["road_m"] <= 1000
        and gates["steep"] < inputs.STEEP_LIMIT
        and gates["cat"]
        and (gates["tbar"] or "tbar_flag" in needs)
        and gates["land"] in ("none", "notice")
        and gates["forest_clear"]
        and gates["ski_clear"]
        and gates["audit"] in (True, "pending_moj")
    )
    decision = classify(old, item["vertical"]["mode"], gates["floor"], good)
    if decision["tier"] == "discretion":
        item.update(tier="discretion", needs=needs + ["discretion"])
        if not is_amx and item["lane"] == "local":
            item["refs"] = refs
    else:
        return stop(
            "snow"
            if gates["floor"] != "pass"
            else "other gates"
            if not good
            else "outside margin"
        )
    return item


def run(folder, cap):
    space()
    docs = sources()
    counts, near = sweep(docs)
    prior = docs["view_first"]
    data = docs[RING]
    budget = Budget(folder, cap)
    budget.controls = set(data["controls"])
    budget.allowed = budget.controls
    report = dict(
        counts=counts,
        pins=PINS,
        refs=REFS,
        controls=sorted(budget.controls),
        rows=[],
        frontier=[],
        pending=[],
        manifest=budget.manifest,
        margin=hb.MARGIN,
        pitch_max_lots=LOT,
    )
    with (
        patch.object(native, "allowed", allowed),
        native.guarded(),
        patch.object(view, "space", space),
        patch.object(b.core, "transformer", lru_cache(32)(b.core.transformer)),
    ):
        try:
            budget.acquire(budget.controls)
        except (RuntimeError, OSError):
            space()
        if not all(
            budget.verified.get(k) == data["manifest"][k] for k in budget.controls
        ):
            report.update(
                preflight="dem1a_pending",
                pending=[
                    dict(
                        source=name,
                        path=i,
                        gate="dem1a_pending",
                        missing=r.get("missing", []),
                    )
                    for name in [RING, "backlog_105"]
                    for i, r in enumerate(docs[name]["rows"])
                    if r["gate"] in ("pending", "dem1a_pending")
                ],
                frontier=[
                    dict(
                        source=r["source"],
                        path=r["path"],
                        vertical=r["vertical"],
                        lot_count=r["lot_count"],
                        stop="dem1a_pending",
                    )
                    for r in near
                ],
                downloaded=sorted(budget.downloaded),
                peak_bytes=budget.peak,
            )
            return report
        report.update(preflight="ok")
        require(
            all(budget.verified.get(k) == data["manifest"][k] for k in budget.controls),
            "preflight",
        )
        print("Controls OK", flush=True)
        cache = {r["fingerprint"]: r for r in docs["cache_complete"]["rows"]}
        with patch.object(ring, "TOWNS", ["札幌市", "倶知安町", "京極町", "喜茂別町"]):
            bounds = ring.boundaries()
        idx, pistes, roads, pins = ring.layers(bounds)
        require(pins == prior["roads"], "roads")
        print("Layers OK", flush=True)
        with (
            patch.object(b.lidar, "load", budget.load),
            patch.object(b.scan, "gsi_road_index", lambda *a, **k: roads[1]),
        ):
            seen = {}
            for item in sorted(near, key=lambda r: r["lot_count"]):
                key = item["id"]
                if key in seen:
                    seen[key]["also"] = item["source"]
                    if "tier" in seen[key]:
                        counts[item["source"]]["discretion"] += 1
                    continue
                base = (
                    amx(data, item["lots"])
                    if item["source"] == RING
                    else local(prior, cache[key])
                )
                item["visible"] = (
                    docs[item["source"]]["rows"][int(item["path"].split("/")[0])]
                    .get("view", {})
                    .get("clear", [])
                )
                item["shares"] = [
                    dict(
                        hash=q["lots"][0][:12],
                        lots=len(set(q["lots"]) & set(item["lots"])),
                    )
                    for q in data["finds"]
                    if set(q["lots"]) & set(item["lots"])
                ]
                r = seen[key] = recheck(item, base, idx, pistes, budget, prior)
                print(r["town"], r["gates"], r.get("stop"), r["needs"], flush=True)
                if "tier" in r:
                    counts[r["source"]]["discretion"] += 1
                    report["rows"].append(r)
                else:
                    report["frontier"].append(r)
            complete(report, docs, cache, budget, idx, pistes, folder)
    require(budget.peak <= 750_000_000, "scratch cap")
    report.update(downloaded=sorted(budget.downloaded), peak_bytes=budget.peak)
    require(
        all(budget.manifest.get(k) == h for k, h in CAT_REPLAY.items()),
        "Kutchan tile pin",
    )
    report["cat_replay"] = CAT_REPLAY
    # All successful new reads and all reused native pixels carry content hashes.
    for k, h in budget.manifest.items():
        for prior_pins in (data["manifest"], prior["native"]):
            if k in prior_pins and prior_pins[k] != "404":
                require(h == prior_pins[k], "prior tile drift " + k)
    report["rows"].sort(key=rank)
    return report


def complete(report, docs, cache, budget, idx, pistes, folder):
    prior = docs["view_first"]
    data = docs[RING]
    backlog = docs["backlog_105"]["rows"]
    pending = report["pending"]

    # Later measured snapshots close the earlier identical requests.
    def reconcile(first, last):
        closed = {r["fingerprint"] for r in last if r["gate"] != "dem1a_pending"}
        return sum(
            r["gate"] == "dem1a_pending" and r["fingerprint"] in closed for r in first
        )

    report["resolved_before_sweep"] = {
        "view_first": reconcile(prior["rows"], docs["view_clear_dem1a"]["rows"]),
        "cache_complete": reconcile(docs["cache_complete"]["rows"], backlog),
    }
    groups = [r for r in data["rows"] if r["gate"] == "pending"]
    for r in groups:
        budget.allowed = set(r["missing"])
        base = amx(data, r["lots"])
        g = sh.union_all([p[0] for p in base])
        result = dict(
            source=RING,
            id="+".join(r["lots"]),
            lot_count=r["lot_count"],
            town=r["town"],
            lane="pending_moj",
        )
        # The shared measurement reaches its final gate before optional z15 sight lines.
        with patch.object(previous, "viewpoints", lambda *a: None):
            ring.measure(result, g, base, idx, pistes, budget, None, prior)
        result.pop("view", None)
        if result.get("point"):
            result["geometry"] = sh.geometry.mapping(g)
        print(
            "AMX", result["lot_count"], result["gate"], result.get("graded"), flush=True
        )
        pending.append(result)
        if miss(result):
            raise ValueError("new near miss requires review")
    for r in sorted(
        (r for r in backlog if r["gate"] == "dem1a_pending"),
        key=lambda r: len(cache[r["fingerprint"]]["lots"]),
    ):
        space()
        src = cache[r["fingerprint"]]
        result = dict(
            source="backlog_105",
            id=r["fingerprint"],
            town=r["town"],
            lot_count=len(src["lots"]),
            gate="pending",
            pitch="not pitched",
            missing=r["missing"],
        )
        pending.append(result)
        if r["lot_hold"]:
            result["hold"] = "parcel mismatch"
            continue
        budget.allowed = set(r["missing"])
        budget.acquire(src["keys"])
        result["missing"] = sorted(set(src["keys"]) - budget.verified.keys())
        if result["missing"]:
            print("Outstanding", r["town"], len(result["missing"]), flush=True)
            continue
        base = local(prior, src)
        with patch.object(fringe, "claimed", view.claimed):
            runner = fringe.Search(prior["towns"], {})
        runner.budget = budget
        row = dict(fingerprint=r["fingerprint"], town=r["town"])
        with previous.historical_overlay():
            view.measure(row, base, idx, pistes, runner)
        result.update(
            gate=row["gate"],
            measurement=row["measurement"],
            missing=row.get("extra_missing", []),
        )
        print(r["town"], result["gate"], flush=True)
        for path, m in records(row, "completion"):
            if miss(m):
                raise ValueError("new near miss requires review")


def packet(rows, amx):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(
        [
            "lot_count",
            "town",
            "source",
            "id",
            "tier",
            "metric",
            "measured_m",
            "shortfall_m",
            "needs",
            "lane",
        ]
        + (["geometry_sha256"] if amx else ["所在", "地番"])
    )
    for row in rows:
        if (row["lane"] == "pending_moj") != amx:
            continue
        if not amx and (
            row["lane"] != "local" or row["gates"].get("audit") is not True
        ):
            continue
        for i, k in enumerate(row["lots"]):
            writer.writerow(
                [row[x] for x in ("lot_count", "town", "source", "id", "tier")]
                + [row["vertical"][x] for x in ("metric", "measured_m", "shortfall_m")]
                + ["+".join(row["needs"]), row["lane"]]
                + ([k] if amx else [row["refs"][i][j] for j in ("所在", "地番")])
            )
    return f.getvalue()


def publish(d):
    space()
    for amx, suffix in [(False, ""), (True, "_pending_moj")]:
        (ROOT / f"data/snowrecon_discretion_sweep{suffix}.csv").write_text(
            packet(d["rows"], amx)
        )
    OUT.write_text(fringe.encode(inputs.stamped(inputs.DISCRETION_SWEEP, d)))
    print(
        d["counts"],
        len(d["rows"]),
        "discretion",
        len(d["manifest"]),
        "keys",
        len(d["downloaded"]),
        "requested",
        d["peak_bytes"],
        "scratch bytes",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-new-tiles", type=int, default=2000)
    cap = parser.parse_args().max_new_tiles
    folder = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr117"))
    require(folder == Path("/tmp/sr117") and 3 <= cap <= 2000, "limits")
    space()
    folder.mkdir(mode=0o700)
    try:
        publish(run(folder, cap))
    finally:
        shutil.rmtree(folder)
