"""CR-B grid survey and historical comparison. Plot Swipe consumes snowrecon_live_crb."""

import argparse, csv, ctypes, json, math, subprocess
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import snowrecon_return_definition as r
from snowrecon_return_definition import core, lidar, sh, T, ROOT, ndimage

MARGIN = json.loads((ROOT / "scripts/snowrecon_us_gates.json").read_bytes())[
    "discretion_margin_m"
]


def verdict(tier, m=None, q=None, other=True):
    if m is None or tier == "context_only":
        return "pending"
    if tier == "lidar_route_lower_bound":
        return r.profile_verdict(m)
    assert tier == "lidar_search" and q is not None
    misses = [x for x in (150 - m, 135 - q) if x > 0]
    if not misses:
        return "pass"
    return (
        "discretion" if other and len(misses) == 1 and misses[0] <= MARGIN else "fail"
    )


@lru_cache(None)
def solver():
    # Unit tests only compile a small shared library. Keep the larger tile
    # reserve for the survey, with a separate compilation allowance here.
    if r.shutil.disk_usage("/").free < 5 * 2**30 + 32 * 2**20:
        raise RuntimeError("disk guard")
    f = T / "crb.so"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-shared",
            "-fPIC",
            str(ROOT / "scripts/snowrecon_crb.cpp"),
            "-o",
            str(f),
        ],
        check=True,
    )
    fn = ctypes.CDLL(str(f)).connected
    fn.argtypes = [ctypes.c_int] * 2 + [ctypes.c_void_p] * 5
    return fn


def prepare(local, base):
    bits, xy, a, b = r.graph(local)
    # Shorter moves are runout-only. Test all boundary chords exactly.
    bits = bits.astype("uint32")
    mask = np.zeros(bits.shape, bool)
    mask[a, b] = True
    from rasterio.transform import from_origin

    tf = from_origin(xy[0, 0] - 2 * b[0] - 1, xy[0, 1] + 2 * a[0] + 1, 2, 2)
    near_edge = ndimage.binary_dilation(
        r.rasterize(
            [local.boundary], out_shape=bits.shape, transform=tf, all_touched=True
        ),
        iterations=3,
    )
    for j, (dx, dy) in enumerate(
        [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)], 12
    ):
        ok = mask & np.roll(mask, (-dy, -dx), (0, 1))
        ix = np.where((ok & near_edge)[a, b])[0]
        lines = sh.linestrings(np.stack((xy[ix], xy[ix] + [2 * dx, -2 * dy]), axis=1))
        ok[a[ix], b[ix]] = sh.covers(local, lines)
        bits[ok] |= 1 << j
    distance = np.linalg.norm(xy - base, axis=1)
    near = np.where(distance <= 10)[0]
    near = np.array(
        [j for j in near if local.covers(sh.LineString([xy[j], base]))], int
    )
    return bits, xy, a, b, near, distance[near]


def search(gr, base, zgrid, dst):
    bits, xy, a, b, near, dist = gr
    u, v = ~dst * tuple(np.vstack((xy, base)).T)
    h = ndimage.map_coordinates(zgrid, [v - 0.5, u - 0.5], order=1, mode="nearest")
    if not np.isfinite(h).all():
        return None
    z = np.full(bits.shape, np.nan)
    z[a, b] = h[:-1]
    rise = h[near] - h[-1]
    valid = near[
        (rise >= 0)
        & ((rise < dist * math.tan(math.radians(35))) | ((dist == 0) & (rise == 0)))
    ]
    run = np.full(bits.shape, -1, "int32")
    line = run.copy()
    run[a[valid], b[valid]] = -2
    drop = ctypes.c_double()
    start = solver()(
        z.size,
        z.shape[1],
        z.ctypes.data,
        bits.ctypes.data,
        run.ctypes.data,
        line.ctypes.data,
        ctypes.byref(drop),
    )

    def trace(j, prev):
        out = []
        while j >= 0:
            y, x = divmod(j, z.shape[1])
            out.append(
                [
                    float(xy[0, 0] + 2 * (x - b[0])),
                    float(xy[0, 1] - 2 * (y - a[0])),
                    float(z[y, x]),
                ]
            )
            last = j
            j = int(prev[y, x])
        return out, last

    if start < 0:
        return dict(m=0.0, path=[], runout=[])
    path, end = trace(start, line)
    tail, _ = trace(end, run)
    if dist.size and list(base) != tail[-1][:2]:
        tail.append([*base, float(h[-1])])
    return dict(m=drop.value, path=path, runout=tail)


def measure(g, base, src, country="Japan", src_crs=3857):
    if country not in {"Japan", "USA"}:
        raise ValueError("unknown grid family")
    if not base:
        return dict(reason="crb_pending_base")
    if src[2] != 1:
        return dict(reason="partial_coverage")
    if country == "USA" and not np.allclose(
        [src[1].a, src[1].e, src[1].b, src[1].d], [1, -1, 0, 0]
    ):
        return dict(reason="pending_lidar • native metre grid required")
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    if not local.is_valid:
        local = sh.union_all([v for v in sh.get_parts(sh.make_valid(local)) if v.area])
    station = core.transformer(4326, crs)(*base)
    if not local.covers(sh.Point(station)):
        return dict(reason="crb_pending_base outside footprint")
    gr = prepare(local, station)
    vals = []
    for step in ((2, 3, 4, 5) if country == "Japan" else (1, 2)):
        for off in lidar.OFFSETS:
            grid, dst, inside = lidar.resample(g, *src[:2], step, off, src_crs=src_crs)
            result = search(gr, station, grid, dst)
            if result is None:
                return dict(reason="partial_coverage • resampling halo")
            vals.append(result["m"])
            if step == (3 if country == "Japan" else 1) and off == (0, 0):
                sample = result
                for key in ("path", "runout"):
                    sample[key] = [
                        [*core.transformer(crs, 4326)(x, y), h]
                        for x, y, h in sample[key]
                    ]
    return dict(**lidar.summary(vals), reference=sample, tier="lidar_search")


def terrain(g, base, online=True):
    r.space()
    ks = r.keys(g, 17)
    r.reserve(ks, online)
    missing = sorted(ks - r.manifest.keys())
    if missing:
        return dict(reason="tile budget or cache gap", missing=missing)
    src = lidar.surface(g, masks=True)
    info = dict(coverage=src[2], digest=src[4], base=base)
    if src[2] < 1:
        y, x = np.where(src[-1])
        left, top, *_ = lidar.tile_bounds(g, 17)
        return dict(
            **info,
            reason="partial_coverage",
            missing=sorted(
                set(
                    (17, left + int(j), top + int(i))
                    for i, j in zip(y // 256, x // 256)
                )
            ),
        )
    return dict(**info, **measure(g, base, src))


BASE_SOURCES = [
    "yubari_ring",
    "sapporo_verified",
    "verified_fringe",
    "furano_verified",
    "furano_followup",
    "fringe_g02_22",
    "niseko_g02_22",
    "discretion_sweep",
    "sweetgrass_niseko",
    "capacity_new_sites",
    "sapporo_fewlot_ops",
    "g02_22_search",
]


def recorded(value):
    if isinstance(value, list):
        if value and isinstance(value[0], (dict, list)):
            for row in value:
                yield from recorded(row)
    if isinstance(value, dict):
        low = value.get("low")
        if (
            isinstance(low, list)
            and len(low) == 2
            and all(isinstance(v, (float, int)) for v in low)
            and 120 < low[0] < 150
        ):
            for key in ("id", "fingerprint", "hash"):
                if isinstance(value.get(key), str):
                    yield value[key], low
        else:
            for row in value.values():
                if isinstance(row, (dict, list)):
                    yield from recorded(row)


def layouts():
    stations = {
        i: x.get("base_pt") for i, x in r.read("terrain").items() if isinstance(x, dict)
    }
    for source in BASE_SOURCES:
        for k, low in recorded(r.read(source)):
            stations[k] = low
            if source == "furano_followup":
                stations["AMX-" + k] = low
    for x in r.read("sweetgrass_niseko")["trials"]:
        if x.get("low"):
            stations[x["outline"]] = x["low"]
            stations["SG-" + x["outline"][:12]] = x["low"]
    for x in r.read("discretion_sweep")["rows"] + r.read("verified_fringe")["sapporo"]:
        if x.get("point"):
            stations[x["id"]] = x["point"]
            stations.setdefault(x["id"][:12], x["point"])
    for name, field in [("g02_22_resume", "sites"), ("candidate_book_v2", "groups")]:
        stations.update(
            {x["id"]: x["low"] for x in r.read(name)[field] if x.get("low")}
        )
    stations.update({i: s["original"]["low"] for i, s in r.whole()["sites"].items()})
    stations["HB-035"] = r.read("hb035_tomamu")["blocks"][0]["low"]
    for label, i, o, g in r.catalog():
        if o.get("country") == "USA" or g is None:
            continue
        base = o.get("low") or stations.get(i)
        if base:
            yield i, g, base


def batch():
    jobs = {i: (g, b) for i, g, b in layouts()}
    for i in sorted(
        jobs,
        key=lambda i: (
            i not in ("HB-035", r.AKA, "MP-01", "MP-14", "MP-08", "RN-01"),
            i not in r.whole()["sites"],
            i,
        ),
    ):
        g, base = jobs[i]
        file = T / ("crb-" + i.replace("/", "_"))
        if file.exists():
            continue
        x = terrain(
            g,
            base,
            i in ("HB-035", r.AKA, "MP-01", "MP-14", "MP-08", "RN-01") or "/" in i,
        )
        r.save(file, x)
        print(i, x.get("median"), x.get("reason"), flush=True)


def execute(fn, limit=1500):
    r.space()
    r.LIMIT = limit
    with r.guard(), patch.object(lidar, "load", r.tile), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        fn()


def fill():
    """Visit the previously measured layouts first. Never fetch outside the cap."""
    old = list(
        csv.DictReader((ROOT / "data/snowrecon_return_definition_effect.csv").open())
    )
    ids = {x["id"] for x in old if x["D1_m"] and x["country"] == "Japan"}
    jobs = {i: (g, b) for i, g, b in layouts() if i in ids and "/" not in i}
    for i, (g, b) in sorted(jobs.items(), key=lambda v: len(r.keys(v[1][0], 17))):
        file = T / ("crb-" + i)
        if file.exists() and "tile budget" not in file.read_text():
            continue
        x = terrain(g, b, True)
        r.save(file, x)
        print(i, x.get("median"), x.get("reason"), flush=True)


def explain(m, q, road=None, screen=None):
    text = []
    for name, v, limit, sign, margin in [
        ("Median", m, 150, 1, 10),
        ("p25", q, 135, 1, 10),
        ("Road", road, 1000, -1, 100),
    ]:
        if v is None:
            continue
        delta = sign * (limit - v)
        if 0 < delta <= margin:
            text.append(
                f"{name} {v} m · {delta} m {'under' if sign==1 else 'over'} {limit} m"
            )
    for name, (area, pct, width) in (screen or {}).get("overlaps", {}).items():
        text.append(f"{name} {area} m² · {pct}% · {width} m wide")
    return " / ".join(text)


def preserve(jobs):
    """Keep all measured routes on subsets. Never join phases across stations."""
    proof = []
    for root, group in r.families().items():
        ids = {js: (root if k == root else root + "/" + k) for js, k in group.items()}
        for lots, i in sorted(ids.items(), key=lambda kv: len(kv[0])):
            child = jobs.get(i, {})
            if "median" not in child:
                continue
            for smaller in r.itertools.combinations(lots, len(lots) - 1):
                j = ids.get(smaller)
                parent = jobs.get(j, {})
                if "median" not in parent:
                    continue
                if parent["base"] != child["base"]:
                    child.setdefault("other_station_options", []).append(j)
                    continue
                # Crops can differ by subcell interpolation. The old line is
                # still a legal, measured route on its original source grid.
                best = np.maximum(parent["estimates"], child["estimates"]).tolist()
                if best != child["estimates"]:
                    child.setdefault("standalone", child["estimates"])
                    child.setdefault("retained", []).append(j)
                    child.update(lidar.summary(best))
                proof.append([j, i])
    # Different stations are alternatives, never a phase-by-phase splice.
    for root, group in r.families().items():
        for lots, k in group.items():
            i = root if root == k else root + "/" + k
            if i not in jobs:
                continue
            options = []
            for subset, name in group.items():
                if len(subset) >= len(lots) or not set(subset).issubset(lots):
                    continue
                j = root if name == root else root + "/" + name
                if jobs.get(j, {}).get("tier") == "lidar_search" and jobs[j][
                    "base"
                ] != jobs[i].get("base"):
                    options.append(j)
            if options:
                jobs[i]["other_station_options"] = options
    return proof


@lru_cache(None)
def native_profiles(name):
    """Accept only profiles whose linked audit identifies 1 m input."""
    if name == "sweetgrass.json + close.json":
        return (
            {
                k
                for k, v in r.read("return_definition")["profiles"].items()
                if v["source"] == name
            }
            if r.read("us/sweetgrass/sweetgrass")["source"]["source_m"] == 1
            else set()
        )
    d = json.loads((ROOT / "data" / name).read_bytes())
    rows = d.get("rows", d.get("sites", []))
    approved = set()
    for k, v in (rows.items() if isinstance(rows, dict) else enumerate(rows)):
        i = v.get("measured_id") or v.get("id") or k
        src = (
            (v.get("lidar") or {}).get("source")
            or (v.get("lidar_check") or {}).get("source")
            or v.get("dem")
            or v.get("source")
        )
        if d.get("source_resolution_m") == 1 or src == "1m":
            approved.add(i)
        elif isinstance(src, dict):
            urls = src.get("products") or src.get("urls")
            if src.get("source_m") == 1 or (
                urls and all("/Elevation/1m/" in u for u in urls)
            ):
                approved.add(i)
        elif src == "data/snowrecon_us_lidar_west.json" and i in native_profiles(
            "snowrecon_us_lidar_west.json"
        ):
            approved.add(i)
    return approved


def score_preview(rows):
    """Use Plot Swipe's own scoring function without touching the live snapshot."""
    js = """
    import fs from 'node:fs';
    const source=fs.readFileSync('docs/snowrecon_lands.js').toString('base64');
    const {score}=await import('data:text/javascript;base64,'+source);
    const values=JSON.parse(fs.readFileSync(0,'utf8'));
    console.log(JSON.stringify(values.map(back=>{
      const part=score({back}).parts.find(p=>p.key==='back');
      return part.known?part.points:null;
    })));
    """
    points = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", js],
            cwd=ROOT,
            input=json.dumps([row["median_m"] for row in rows]).encode(),
        )
    )
    assert len(points) == len(rows)
    for row, value in zip(rows, points):
        row["back_points"] = value


def publish():
    import snowrecon_crb_sites as sites

    r.space()
    cards = sites.cards()
    for i, x in cards.items():
        for option in x.get("options", []):
            path = T / ("subset-" + i + str(len(option["indices"])))
            if path.exists():
                trial = r.cache(path.name)
                if list(option["indices"]) == trial["indices"]:
                    option.update(result=trial, reason=trial.get("reason", "measured"))
    prev = r.read("return_definition")
    source = list(
        csv.DictReader((ROOT / "data/snowrecon_return_definition_effect.csv").open())
    )
    jobs = {}
    for row in source:
        i = row["id"]
        path = T / ("crb-" + i.replace("/", "_"))
        if i in cards and "coverage" in cards[i]:
            jobs[i] = {
                k: v
                for k, v in cards[i].items()
                if k
                in (
                    "tier",
                    "base",
                    "coverage",
                    "digest",
                    "estimates",
                    "median",
                    "p25",
                    "reason",
                    "missing",
                    "reference",
                    "phase",
                )
            }
        elif path.exists():
            jobs[i] = r.cache(path.name)
    proof = preserve(jobs)
    assert len(proof) >= 120
    downloads = {
        f.name: r.view.digest(f) if f.stat().st_size else "404"
        for f in sorted(T.glob("dem1a_png*.png"))
    }
    publish_comparison(cards, jobs, proof, downloads, prev, source)


def publish_comparison(cards, jobs, proof, downloads, prev, source):
    """Rebuild the comparison independently of the native terrain search."""
    from collections import Counter

    sg = r.read("us/sweetgrass/sweetgrass")
    bench = prev["benchmark"]
    for layout in bench.values():
        layout["tier"] = (
            "lidar_route_lower_bound"
            if sg["source"]["source_m"] == 1
            else "context_only"
        )
        layout["status"] = verdict(layout["tier"], layout["D1"])
        layout["missing"] = [u.split("/")[-1] for u in sg["source"]["products"]]
    profiles = prev["profiles"]
    trio = r.read("us/sweetgrass/close")["benchmark"]
    prior = r.read("score_sources")["continuous"]
    rows = []
    roads = r.read("score_roads")["roads"]
    for row in source:
        i = row["id"]
        usa = row["country"] == "USA"
        job = jobs.get(i, {})
        card = cards.get(i, {})
        tier = job.get("tier", "context_only")
        m = job.get("median")
        q = job.get("p25")
        reason = job.get("reason") or card.get("reason", "")
        route = profiles.get(i, {}).get("D1") if usa else prior.get(i)
        if (
            usa
            and route is not None
            and route >= 150
            and i not in native_profiles(profiles[i]["source"])
        ):
            reason = "pending_lidar • unverified source resolution"
            route = None
        if m is None and route is not None and not i.startswith("N44-"):
            tier = "lidar_route_lower_bound"
            m = route
            reason = f"Single stored lidar route • lower bound {m} m • no grid p25"
        if m is None and not reason:
            reason = (
                "pending_lidar"
                if usa
                else row["reason"] or "crb_pending_base • no linked station"
            )
        result = verdict(
            tier, m, q, other=row["lane"] not in ("failed", "held", "blocked")
        )
        retained = None
        if result != "pass" and tier == "lidar_search":
            for j in job.get("other_station_options", []):
                alt = jobs[j]
                if verdict(alt["tier"], alt["median"], alt["p25"]) == "pass":
                    result = "pass"
                    retained = j
                    m, q = alt["median"], alt["p25"]
                    reason = "Retained smaller layout at its own station • " + j
                    break
        if result == "discretion" and row["lane"] not in (
            "passed",
            "pass",
            "discretion",
        ):
            result = "pending"
            reason = "within discretion margin • other gates not all verified"
        if result == "pass" and (
            row["D0"] == "conditional" or row["lane"] == "conditional"
        ):
            result = "conditional"
        if row["rule10"] == "True":
            result = "not a lead: resort or club land"
        live = row["lane"]
        label = explain(m, q, roads.get(i, {}).get("m"), card.get("screen"))
        if tier == "lidar_route_lower_bound" and abs(m - 150) <= MARGIN:
            delta = m - 150
            label = f"Discretion review • single-profile lower bound {m} m • {abs(delta)} m {'above' if delta>=0 else 'below'} 150 m • p25 unmeasured"
        if job.get("coverage", 1) < 1:
            label += f" DEM1A {job['coverage']*100}%"
        rows.append(
            dict(
                retained=retained,
                source=(
                    profiles.get(i, {}).get("source")
                    if usa and route is not None
                    else row["source"]
                ),
                country=row["country"],
                list=row["list"],
                id=i,
                live=live,
                D0=row["D0"],
                D1_context=row["D1_m"],
                crb=result,
                median_m=m,
                p25_m=q,
                tier=tier,
                rule10=row["rule10"],
                reason=reason,
                near=label,
            )
        )
    rows.sort(key=lambda x: (x["rule10"] == "True", x["list"], x["id"] != trio))
    score_preview(rows)
    packet = ROOT / "data/snowrecon_crb_effect.csv"
    with packet.open("w") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    counts = {
        c: dict(Counter(row["crb"] for row in rows if row["country"] == c))
        for c in ["Japan", "USA"]
    }
    flips = [n for n, x in enumerate(rows) if x["crb"] != x["D0"]]
    data = dict(
        metric="crb",
        live_metric="connected",
        margin=MARGIN,
        thresholds=[150, 135],
        pitch=[15, 25],
        runout_max_exclusive=35,
        step_m=10,
        cards=cards,
        measurements=jobs,
        benchmark=bench,
        counts=counts,
        changes_vs_D0=flips,
        changes_vs_lane=[n for n, x in enumerate(rows) if x["live"] != x["crb"]],
        entries=rows,
        nested=proof,
        downloads=downloads,
        profile_review=[
            n
            for n, x in enumerate(rows)
            if x["tier"] == "lidar_route_lower_bound"
            and x["rule10"] == "False"
            and abs(x["median_m"] - 150) <= MARGIN
        ],
    )
    assert len(data["downloads"]) <= r.LIMIT
    r.save(r.D / "snowrecon_crb.json", r.inputs.stamped(r.inputs.CRB, data))
    print(
        len(rows),
        "entries",
        len(proof),
        "nested pairs",
        len(flips),
        "return changes",
        counts,
        flush=True,
    )


def main():
    import snowrecon_crb_sites as sites

    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", required=True)
    parser.add_argument("--countries", choices=["japan,usa"], required=True)
    parser.add_argument("--sites", required=True)
    parser.add_argument("--max-new-tiles", type=int, default=1500)
    args = parser.parse_args()
    if not 0 <= args.max_new_tiles <= 1500:
        parser.error("tile cap")
    if set(args.sites.split(",")) != {x.rstrip("b") for x in sites.CODES} | {
        i
        for i, x in r.read("return_definition")["cards"].items()
        if x.get("cadastral_index") is not None
    }:
        parser.error("run the full survey")

    def build():
        sites.archives()
        sites.land()
        if not (T / "ski").exists():
            sites.ski_tags()
        batch()
        fill()
        sites.exact()
        sites.trials()
        publish()

    execute(build, args.max_new_tiles)


if __name__ == "__main__":
    main()
