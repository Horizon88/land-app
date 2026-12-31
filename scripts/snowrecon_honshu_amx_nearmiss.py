"""Replay AMX near misses and saved budget indexes on GSI DEM1A only."""

import hashlib, sys, time, subprocess
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import shapely as sh
import snowrecon_honshu_amx_south as south

m = south.m
a, s, b = m.a, m.s, m.b
read, write, require = m.read, m.write, m.require
W = m.W.parent / "honshu-amx-nearmiss"
OUT = "docs/snowrecon_honshu_amx_nearmiss.json"
PINS = "scripts/snowrecon_honshu_amx_nearmiss_sources.json"
BAND = "unresolved_near_miss"
CODES = ("15224", "15222", "15212", "15202", "15581", "07364", "07368")
LIMIT = 8000
SECONDS = 2700


def parent(c):
    return south if c.startswith("07") else m


def setup(c):
    p = parent(c)
    p.setup()
    if p is south:
        south.configure(c)
    else:
        m.configure_town(c)
    W.mkdir(exist_ok=True)
    s.DIRS.extend([a.WORK, a.DEM])
    a.DEM = W / "dem"
    a.DEM.mkdir(exist_ok=True)
    s.road_tree = lambda: m.road_index("tohoku" if p is south else "chubu")
    return p


def fingerprint(keys):
    return hashlib.sha256(m.encode(sorted(keys)).encode()).hexdigest()


def prepare(c):
    start = time.monotonic()
    p = parent(c)
    record = read(p.OUT)["towns"][c]
    src = m.shard(c, record, p.SHARDS)
    cache = p.W
    distances = read(cache / (c + ".distances"))
    for suffix in ["growth", "inventory"]:
        require(s.sha(cache / (c + "." + suffix)) == distances[suffix], c)
    inv = read(cache / (c + ".inventory"))
    d = read(cache / (c + ".growth"))
    pins = read(p.PINS)
    tiles = {f"14/{x}/{y}": s.sha(a.mvt(x, y)) for x, y in inv["tiles"]}
    require(all(pins["amx"][k] == v for k, v in tiles.items()), c)
    require(len(inv["rows"]) == len(src["lots"]), c)
    for (key, w, size), lot in zip(inv["rows"], src["lots"]):
        require(lot[:3] == [key[0], key[1], key[2] if a.numbered(key) else None], c)
    t = (south.SouthTown if p is south else m.ScreenTown)(c, inv)
    t.info = {int(i): v for i, v in d["info"].items()}
    t.heights = {int(i): v for i, v in d["heights"].items()}
    roots = sorted([(-r["span_m"], int(i)) for i, r in src["roots"].items() if r["stop"] == BAND])
    selected = sorted(
        [(-r["span_m"], i) for i, r in enumerate(src["assemblies"]) if r["first_stop"] == BAND]
    )
    deferred = src.get("deferred_indexes", [])
    require(
        deferred == [i for i, r in enumerate(src["assemblies"]) if r["first_stop"] == "deferred_budget"],
        c,
    )
    del d
    # The beam orders options using the original, pinned coarse spans only.
    # Some second-ring lots were never visited by the original root cut.
    ring = set()
    for _, i in roots:
        near = t.adj(i)
        ring.update(near)
        for j in near:
            ring.update(t.adj(j))
    need = {k for j in ring if j not in t.heights for k in s.keys(t.gs[j], 15)}
    m.belt.acquire(need)
    for k in need:
        require(s.sha(a.existing(k)) == pins["dem"][a.NAME(k)], k)
    rows = {}

    def add(ids, pool, index, span):
        ids = tuple(sorted(ids))
        r = rows.setdefault(ids, dict(lots=list(ids), links=[]))
        r["links"].append([pool, index])
        if span is not None:
            r["dem5a_m"] = span
        return ids

    tables = {}
    for neg, i in roots:
        sets, beam, second = s.grow(t, i)
        for ids in sets:
            add(ids, "root", i, None)
        tables[i] = dict(span_m=-neg, beam=beam, ring2_m=sorted(second.items()))
    for neg, i in selected:
        add(src["assemblies"][i]["lots"], "band", i, -neg)
    for i in deferred:
        add(src["assemblies"][i]["lots"], "deferred", i, None)
    parts = {}
    for ids, r in rows.items():
        for i in ids:
            if i not in parts:
                lot = src["lots"][i]
                checks = t.lot(i)
                require(checks["role"] in ("base", "ski_through") and lot[2], (c, i))
                parts[i] = dict(parcel=lot[:4], checks=checks)
        r["fingerprint"] = fingerprint([parts[i]["parcel"][:3] for i in ids])
        if "dem5a_m" not in r:
            r["dem5a_m"] = t.extent(ids)
    require(len({r["fingerprint"] for r in rows.values()}) == len(rows), c)
    info = dict(
        roots=tables,
        lots=parts,
        rows=list(rows.values()),
        amx=tiles,
        dem5={a.NAME(k): s.sha(a.existing(k)) for k in need},
        seconds=time.monotonic() - start,
    )
    print(c, len(roots), len(selected), len(deferred), len(rows), len(need), flush=True)
    write(W / (c + ".plan"), info)


def run_prepare(c):
    if setup(c) is south:
        with patch.object(s.g, "national", south.pending_forest), patch.object(
            s.rules, "national", south.a13_only
        ):
            prepare(c)
    else:
        prepare(c)


def jobs(c, phase):
    data = read(W / (c + ".plan"))
    prev = read(W / (c + ".band")) if phase == "resume" else {}
    indexes = [
        i for i, r in enumerate(data["rows"]) if (r["links"][0][0] == "deferred") == (phase == "resume")
    ]
    return data, prev, indexes


def evaluate(c, phase):
    start = time.monotonic()
    p = setup(c)
    data, prev, indexes = jobs(c, phase)
    end = start + SECONDS - data["seconds"] - prev.get("elapsed", 0)
    path = W / (c + "." + phase)
    inv = read(p.W / (c + ".inventory"))
    t = (south.SouthTown if p is south else m.ScreenTown)(c, inv)
    t.info = {int(i): v["checks"] for i, v in data["lots"].items()}
    del inv
    usable = lru_cache(None)(t.usable)
    pieces = lru_cache(None)(lambda i: m.belt.gaps.pieces(usable(i)))
    heights = lru_cache(None)(lambda i: a.coverage(usable(i)))
    pending = []
    needed = set()
    used = set(prev.get("new", []))
    results = {}
    budget_reason = None

    def flush():
        nonlocal budget_reason
        if not pending:
            return
        if time.monotonic() + len(needed) * 0.27 + 10 >= end:
            budget_reason = "time"
        if a.disk() < 6.5 * 2**20:
            budget_reason = "disk"
        if not budget_reason:
            try:
                m.belt.acquire(needed)
            except RuntimeError as e:
                budget_reason = "fetch_error"
                print("GSI unavailable", c, str(e)[:100], flush=True)
            used.update(a.NAME(k) for k in needed if a.existing(k).exists())
        for j in pending:
            if time.monotonic() >= end:
                budget_reason = "time"
            if budget_reason:
                results[j] = dict(
                    first_stop="deferred_budget", coverage_class="unverified", reason=budget_reason
                )
                continue
            ids = data["rows"][j]["lots"]
            parts = defaultdict(list)
            for i in ids:
                for k, v in pieces(i).items():
                    parts[k].append(v)
            cov = m.belt.gaps.breakdown(parts)
            gaps = cov["share_pct"]
            kind = (
                "absent"
                if gaps.get("absent")
                else "nodata_pixels" if gaps.get("nodata_pixels") else "covered"
            )
            if not cov["area_m2"]:
                r = dict(first_stop="boundary_review", usable_m2=0)
                kind = "empty"
            elif kind != "covered":
                r = dict(first_stop="no_dem1a")
            else:
                r = a.measure(t, ids, usable, heights)
                if r["first_stop"] == "no_dem":
                    r["first_stop"] = "no_dem1a"
                    kind = r.get("reason", "nodata_pixels")
                else:
                    relief = r.get("relief_m", r["span_m"])
                    r["dem1a_m"] = relief
                    coarse = data["rows"][j]["dem5a_m"]
                    if coarse is not None:
                        r["delta_m"] = relief - coarse
                    if r["first_stop"] == "return_bound":
                        r["p25_shortfall_at_least_m"] = 140 - r["p25_upper_m"]
                    if r.get("tier"):
                        r.update(first_stop="needs_moj2026", tier="amx_screen_" + r["tier"])
                        print("SURVIVOR", c, j, ids, r["tier"], flush=True)
            results[j] = dict(coverage_class=kind, coverage=cov, **r)
        pending.clear()
        needed.clear()

    for j in indexes:
        if budget_reason:
            results[j] = dict(
                first_stop="deferred_budget", coverage_class="unverified", reason=budget_reason
            )
            continue
        ids = data["rows"][j]["lots"]
        poly = sh.union_all([usable(i) for i in ids])
        extra = {k for k in s.keys(poly, 17) if not a.existing(k).exists()} if poly.area else set()
        if len(used) + len(needed | extra) > LIMIT:
            results[j] = dict(
                first_stop="deferred_budget",
                coverage_class="unverified",
                reason="tiles",
                required=len(extra - needed),
            )
            continue
        needed.update(extra)
        pending.append(j)
        if len(needed) >= 200 or len(pending) >= 500:
            flush()
    flush()
    print(c, phase, len(used), Counter(v["first_stop"] for v in results.values()), flush=True)
    write(
        path,
        dict(
            rows=results, dem=s.DEM, sources=s.PINS, new=sorted(used), elapsed=time.monotonic() - start
        ),
    )


def travel(c, rows):
    path = W / (c + ".travel")
    ids = south.digest([r["fingerprint"] for r in rows])
    if not path.exists():
        inv = read(parent(c).W / (c + ".inventory"))
        gs = {i: sh.from_wkb(inv["rows"][i][1]) for i in {i for r in rows for i in r["lots"]}}
        coords = [sh.union_all([gs[i] for i in r["lots"]]).centroid.coords[0] for r in rows]
        values = [dict(direct_km=v) for v in m.travel(coords)]
        if parent(c) is south:
            for v, xy in zip(values, coords):
                v["morioka"] = south.morioka(xy)
        write(path, dict(ids=ids, values=values))
    data = read(path)
    require(data["ids"] == ids and len(rows) == len(data["values"]), c)
    return data["values"]


def summary(towns):
    groups = defaultdict(list)
    overlap = Counter()
    for c, t in towns.items():
        for r in t["rows"]:
            keys = {k for k, i in r["links"]}
            overlap["+".join(sorted(keys))] += 1
            groups["distinct"].append(r)
            for k in keys:
                label = c if k == "deferred" else t["source"]
                groups[label + "/" + k].append(r)
    pools = {}
    for key, rows in groups.items():
        pools[key] = dict(
            total=len(rows),
            coverage=Counter(r["coverage_class"] for r in rows),
            measured=sum("dem1a_m" in r for r in rows),
            verdicts=Counter(r.get("tier", r["first_stop"]) for r in rows),
        )
    band = [r for r in groups["distinct"] if any(k == "band" for k, i in r["links"]) and "dem1a_m" in r]
    connected = [r for r in band if "relief_m" in r]
    return dict(
        pools=pools,
        overlap=overlap,
        band_comparison=dict(
            paired=len(band),
            disconnected=len(band) - len(connected),
            reached_145=sum(r["relief_m"] >= 145 for r in connected),
            reached_150=sum(r["relief_m"] >= 150 for r in connected),
            largest_gain_m=max((r["delta_m"] for r in connected), default=None),
            largest_loss_m=min((r["delta_m"] for r in connected), default=None),
            outside_calibration_sample=sum(abs(r["delta_m"]) > 4.037578556077136 for r in connected),
        ),
    )


def order(towns):
    queue = []
    for c, t in towns.items():
        r = t["rows"]
        queue.append(
            dict(
                code=c,
                source=t["source"],
                evidence=Path(OUT).name + "#/towns/" + c,
                screen=sum("tier" in x for x in r),
                no_dem1a=sum(x["first_stop"] == "no_dem1a" for x in r),
                deferred_budget=len(t["deferred_indexes"]),
            )
        )
    return sorted(queue, key=lambda v: (-v["screen"], -v["deferred_budget"], -v["no_dem1a"], v["code"]))


def build():
    towns = {}
    pins = dict(amx={}, dem={}, new_dem1a={}, sources={}, parents={})
    for p in (m, south):
        for name in (p.OUT, p.PINS):
            pins["parents"][name] = s.sha(m.ROOT / name)
    for c in CODES:
        plan = read(W / (c + ".plan"))
        p = parent(c)
        pins["amx"].update(plan.pop("amx"))
        pins["dem"].update(plan.pop("dem5"))
        plan.pop("seconds")
        plan.update(source=Path(p.OUT).name, needs_moj2026=c, deferred_indexes=[])
        towns[c] = plan
        measured = {}
        for phase in ["band", "resume"] if c in ("15212", "15224") else ["band"]:
            stage = read(W / (c + "." + phase))
            require(not set(measured).intersection(stage["rows"]), c)
            measured.update(stage["rows"])
            pins["new_dem1a"][c] = stage["new"]
            pins["sources"].update(stage["sources"])
            for name, sha in stage["dem"].items():
                require(pins["dem"].setdefault(name, sha) == sha, name)
        require(len(measured) == len(plan["rows"]), c)
        for i, (r, km) in enumerate(zip(plan["rows"], travel(c, plan["rows"]))):
            r.update(measured[str(i)], **km)
            if "dem1a_m" in r:
                r["dem1a_basis"] = "3m_grid_relief" if "relief_m" in r else "native_span_disconnected"
                if r["dem1a_m"] < 150:
                    r["relief_shortfall_m"] = 150 - r["dem1a_m"]
            r.update(kokuyu2025="pending_reopen" if p is south else "checked", needs_moj2026=c)
            if r["first_stop"] == "deferred_budget":
                plan["deferred_indexes"].append(i)
            for name in r.get("coverage", {}).get("tiles", {}):
                k = tuple(map(int, name.split("/")))
                if a.NAME(k) not in pins["dem"]:
                    pins["dem"][a.NAME(k)] = s.sha(a.existing(k))
        for v in plan["lots"].values():
            d = v["checks"]
            v["resort_status"] = (
                "not a lead: resort or club land"
                if d["resort"]
                else "no mapped overlap, affiliation unknown"
            )
            v["built_on"] = bool(d["buildings"])
    for path in a.DEM.glob("*.png"):
        require(pins["dem"].setdefault(path.name, s.sha(path)) == s.sha(path), path.name)
    data = dict(
        towns=towns,
        summary=summary(towns),
        queue=order(towns),
        vintage=a.VINTAGE,
        ownership="unknown",
        registry="hold",
        packages=[],
        direct_km_columns=read(m.OUT)["direct_km_columns"],
        promotion_checklist=[
            "Fetch the municipality archive after reopening",
            "Verify 地番区域 and 地番 against 2026 XML",
            "Record every added or removed lot and geometry changes over 1 m²",
            "Check every adjoining lot, land status and resort affiliation",
            "Re-measure on DEM1A and apply 国有林GIS 2025",
            "Only then stage HON-SW-<first eight fingerprint hex digits>",
        ],
    )
    pins["payload_sha256"] = south.digest(data)
    return data, pins


def check(data, pins):
    require(south.digest(data) == pins["payload_sha256"], "unexpected near-miss evidence")
    for name, sha in pins["parents"].items():
        require(s.sha(m.ROOT / name) == sha, name)
    require(set(data["towns"]) == set(CODES) and data["registry"] == "hold", "scope")
    require(
        summary(data["towns"]) == data["summary"] and order(data["towns"]) == data["queue"], "reconcile"
    )
    fingerprints = set()
    package_ids = set()
    for c, t in data["towns"].items():
        p = parent(c)
        src = read(p.OUT)["towns"][c]
        require(t["source"] == Path(p.OUT).name and t["needs_moj2026"] == c, c)
        require(len(t["roots"]) == src["funnel"]["root_stops"].get(BAND, 0), c)
        links = defaultdict(list)
        for j, r in enumerate(t["rows"]):
            ids = r["lots"]
            require(1 <= len(ids) <= 5 and ids == sorted(set(ids)), c)
            require(r["needs_moj2026"] == c and len(r["direct_km"]) == 11, c)
            require(r["kokuyu2025"] == ("pending_reopen" if p is south else "checked"), c)
            if p is south:
                require("morioka" in r, c)
            key = fingerprint([t["lots"][str(i)]["parcel"][:3] for i in ids])
            require(key == r["fingerprint"] and key not in fingerprints, "duplicate fingerprint")
            fingerprints.add(key)
            for pool, i in r["links"]:
                links[pool].append(i)
                if pool == "root":
                    require(i in ids and str(i) in t["roots"], c)
                if pool == "band":
                    require(140 <= r["dem5a_m"] < 145, c)
            for i in ids:
                d = t["lots"][str(i)]["checks"]
                require(
                    d["role"] in ("base", "ski_through") and d["resort"] == 0 and d["a13_depth"] <= 5, c
                )
                require(
                    not d["park"]
                    and d["land"] in ("none", "notice")
                    and (d["role"] != "base" or not d["protected"]),
                    c,
                )
                require(
                    not d.get("contract")
                    and d.get("gis_depth", 0) <= 5
                    and d["assessed_value"] == "unknown",
                    c,
                )
            stop = r["first_stop"]
            require(
                stop
                in {
                    "no_dem1a",
                    "deferred_budget",
                    "disconnected_relief",
                    "boundary_review",
                    "low_outside_base",
                    "relief",
                    "road",
                    "snow_fail_g02_22",
                    "snow_unverified_g02_22",
                    "return_bound",
                    "return",
                    "steep",
                    "needs_moj2026",
                },
                stop,
            )
            require(
                not {"site", "id", "owner", "order", "packet", "story", "access", "card", "deck_rank"}
                & r.keys(),
                c,
            )
            require(("tier" in r) == (stop == "needs_moj2026"), c)
            if stop == "deferred_budget":
                require("reason" in r and r["coverage_class"] == "unverified", c)
            else:
                cov = r["coverage"]
                for name in cov["tiles"]:
                    require(a.NAME(tuple(map(int, name.split("/")))) in pins["dem"], name)
                if stop == "no_dem1a":
                    require("dem1a_m" not in r and r["coverage_class"] != "covered", c)
                elif stop != "boundary_review":
                    require(
                        r["coverage_class"] == "covered" and cov["share_pct"]["covered"] >= 100 - 1e-10,
                        c,
                    )
                    if r["dem5a_m"] is not None:
                        require(r["delta_m"] == r["dem1a_m"] - r["dem5a_m"], c)
            if stop == "return_bound":
                require(len(r["grid_m"]) == 5 and max(r["grid_m"]) == r["p25_upper_m"] < 135, c)
            if "tier" in r:
                tier, misses = s.rules.vertical(r["relief_m"], r["median_m"], r["p25_m"])
                require(
                    tier != "fail" and r["tier"] == "amx_screen_" + tier and misses == r["misses"], c
                )
                require(r["low_on_base"] and r["road_m"] <= 1000 and r["snow_g02_22_v2"] == "pass", c)
                package_ids.add(key)
        require(set(links["root"]) == set(map(int, t["roots"])), c)
        require(len(links["band"]) == len(set(links["band"])) == src["funnel"]["stops"].get(BAND, 0), c)
        require(sorted(links["deferred"]) == src.get("deferred_indexes", []), c)
        require(
            t["deferred_indexes"]
            == [i for i, r in enumerate(t["rows"]) if r["first_stop"] == "deferred_budget"],
            c,
        )
        require(
            len(pins["new_dem1a"][c]) <= LIMIT and set(pins["new_dem1a"][c]) <= pins["dem"].keys(), c
        )
    require(package_ids == {v["fingerprint"] for v in data["packages"]}, "staging required")


def public_check():
    check(s.inputs.cached_payload(OUT), read(PINS))


def publish():
    import snowrecon_honshu_reopen as reopen

    m.regressions()
    setup("15224")
    data, pins = build()
    m.verify(pins)
    check(data, pins)
    write(m.ROOT / PINS, pins)
    write(m.ROOT / OUT, s.inputs.stamped(OUT, data))
    reopen.publish()
    print(data["summary"])


def cleanup():
    public_check()
    pins = read(PINS)
    require(not read(OUT)["packages"], "retain survivor tiles")
    for path in (W / "dem").glob("*.png"):
        if not path.is_symlink() and pins["dem"].get(path.name) == s.sha(path):
            path.unlink()


def sweep():
    m.regressions()

    def run(c, phase):
        if not (W / (c + "." + phase)).exists():
            subprocess.run([sys.executable, __file__, phase, c], check=True)

    for c in CODES:
        run(c, "plan")

    def closest(c):
        return -max((r["span_m"] for r in read(W / (c + ".plan"))["roots"].values()), default=0)

    for c in sorted(CODES, key=closest):
        run(c, "band")
    for c in ("15212", "15224"):
        run(c, "resume")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    steps = dict(
        control=m.regressions, sweep=sweep, check=public_check, cleanup=cleanup, publish=publish
    )
    parser.add_argument("phase", choices=[*steps, "plan", "band", "resume"])
    parser.add_argument("code", nargs="?", choices=CODES)
    args = parser.parse_args()
    if args.phase in steps:
        steps[args.phase]()
    elif not args.code:
        parser.error("town code required")
    elif args.phase == "plan":
        run_prepare(args.code)
    else:
        evaluate(args.code, args.phase)
