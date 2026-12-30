"""Parent-only #406 comparisons. See the packet README for run order and budget."""

import json, subprocess, sys, requests, hashlib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from datetime import date
from urllib.parse import urlparse
import snowrecon_neighbour_evidence as n
from snowrecon_neighbour_evidence import w, sh, save, read, ROOT, guard, transform

OUT = ROOT / "data/snowrecon_us_blocks_ut_nv_id"
WORK = ROOT / ".west/blocks39"
PIN = "cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9"
CARDS = ROOT / "docs/snowrecon_us/blocks-ut-nv-id.json"


def setup():
    n.WORK, n.OUT, n.PIN = WORK, OUT, PIN


def collect():
    start = guard()
    setup()
    WORK.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True)
    if not (WORK / "bytes").exists():
        (WORK / "bytes").write_text("0")
    sites = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_lead_verdicts.json"], cwd=ROOT
        )
    )["sites"]
    rows = [
        {
            k: r[k]
            for k in (
                "id",
                "lots",
                "state",
                "county",
                "snow",
                "return_m",
                "neighbours",
                "lidar",
            )
        }
        for r in sites
        if r["id"].startswith(("UT-", "NW-ID-RP57", "NV-ELKO", "FSE-MonteCristo"))
    ]
    assert len(rows) == 20
    rows.sort(key=lambda r: -r["return_m"])
    save(OUT / "scope.json", dict(commit=PIN, sites=rows))
    get = requests.get

    def measured(*args, **kwargs):
        guard()
        with get(
            *args, **kwargs, stream=True, headers={"Accept-Encoding": "identity"}
        ) as response:
            body = bytearray()
            while True:
                n.locked_reserve(16384)
                chunk = response.raw.read(16384, decode_content=True)
                if not chunk:
                    break
                body.extend(chunk)
            response._content = bytes(body)
            response._content_consumed = True
            return response

    def one(pair):
        r, lot = pair
        k = w.source(r["state"], r["county"])
        pid = w.KEYS.get(k, "PARCEL_ID")
        where = "County='Elko'" if k == "NV" else "1=1"
        entry = dict(url=w.URLS[k], date=str(date.today()), neighbours=[])
        try:
            [(key, p, token, _)] = list(w.lot_rows(k, f"{where} AND {pid}='{lot}'"))
            assert key == lot
            geo = {lot: sh.geometry.mapping(p)}
            fwd = w.projector(p.centroid.x)[0]
            for other, q, b, attrs in w.lot_rows(k, where, p.buffer(0.00001).bounds):
                if other == lot or not p.intersects(q):
                    continue
                if not n.re.fullmatch("[A-Za-z0-9._ -]+", other):
                    raise ValueError()
                common = transform(fwd, p.intersection(q))
                basis = (
                    ("same_owner" if token == b else "different_owner")
                    if token and b
                    else "contiguity_only"
                )
                a = dict(
                    lot=other,
                    basis=basis,
                    contact=(
                        "overlap"
                        if common.area
                        else "edge" if common.length else "corner"
                    ),
                    contact_m=common.length,
                    overlap_m2=common.area,
                    area_m2=transform(fwd, q).area,
                )
                entry["neighbours"].append(a)
                if other in geo:
                    entry["ambiguous"] = True
                geo[other] = sh.geometry.mapping(q)
            entry["neighbours"].sort(key=lambda a: a["lot"])
            for a in entry["neighbours"]:
                other = a["lot"]
                if (
                    other == "NO RECORD"
                    or sum(b["lot"] == other for b in entry["neighbours"]) > 1
                ):
                    a["reason"] = "missing or nonunique identifier"
                    geo.pop(other, None)
                else:
                    a["reason"] = "corner only" if not a["contact_m"] else a["basis"]
            save(WORK / (lot + ".geo"), geo)
            entry["status"] = "checked"
        except (
            ValueError,
            RuntimeError,
            KeyError,
            TypeError,
            requests.RequestException,
        ) as e:
            entry.update(
                status="pending_retry",
                error=type(e).__name__,
                host=urlparse(entry["url"]).hostname,
            )
        print(lot, entry["status"], len(entry["neighbours"]), flush=True)
        return lot, entry

    with patch.object(requests, "get", measured), ThreadPoolExecutor(7) as pool:
        table = dict(pool.map(one, [(r, x) for r in rows for x in r["lots"]]))
    save(
        OUT / "adjacency.json",
        dict(
            start_free=start,
            end_free=guard(),
            bytes_reserved=int((WORK / "bytes").read_text()),
            lots=table,
        ),
    )


def download(item):
    setup()
    n.download(item)


def acquire():
    from multiprocessing import get_context

    geo = n.geometries()
    table = read(OUT / "adjacency.json")["lots"]
    tasks = []
    for r in n.scope():
        roots = r["lots"]
        if not set(roots) <= geo.keys():
            continue
        lots = set(roots) | {
            a["lot"]
            for x in roots
            for a in table[x]["neighbours"]
            if n.eligible(a) and a["lot"] in geo and a["reason"] == a["basis"]
        }
        p = sh.union_all([geo[x] for x in lots])
        if p.envelope.area > 0.005:
            p = sh.union_all([geo[x] for x in roots])
        k = roots[0]
        if not (WORK / (k + ".info")).exists():
            tasks.append((k, n.row(k, p)))
    with get_context("spawn").Pool(4) as pool:
        pool.map(download, tasks, chunksize=1)


def roads():
    import zipfile

    geo = n.geometries()

    def fetch(code):
        name = f"tl_2025_{code}_roads.zip"
        path = WORK / name
        if (w.CACHE / name).exists() or path.exists():
            return
        guard()
        with requests.get(
            "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name,
            stream=True,
            timeout=50,
        ) as res:
            if not res.ok:
                print(code, res.status_code)
                return
            with path.with_suffix(".tmp").open("wb") as f:
                for chunk in res.iter_content(65536):
                    n.locked_reserve(len(chunk))
                    f.write(chunk)
            if zipfile.is_zipfile(path.with_suffix(".tmp")):
                path.with_suffix(".tmp").rename(path)
        print(code, path.exists(), flush=True)

    codes = [
        code
        for code, (_, p) in n.county_shapes().items()
        if any(p.intersects(q.envelope.buffer(0.025)) for q in geo.values())
    ]
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, codes))


def retry():
    # Use previously documented product URLs when the TNM index is unavailable.
    geo = n.geometries()
    old = {
        r["id"]: r["dem"] for r in read(n.DATA / "snowrecon_us_lidar_west.json")["rows"]
    }
    items = []
    for r in n.scope():
        k = r["lots"][0]
        f = WORK / (k + ".info")
        if (
            not f.exists()
            or f.with_suffix(".initial").exists()
            or not read(f).get("reason")
            or not old.get(r["id"])
        ):
            continue
        urls = [t["url"] for t in old[r["id"]]["tiles"] if t.get("cog")]
        if not urls:
            continue
        save(WORK / (k + ".json"), urls)
        # Keep the original service error if a retry cannot start within budget.
        save(f.with_suffix(".initial"), read(f))
        items.append((k, n.row(k, sh.union_all([geo[i] for i in r["lots"]]))))
        if int((WORK / "bytes").read_text()) > n.LIMIT - 200 * 2**20:
            break
    from multiprocessing import get_context

    with get_context("spawn").Pool(3) as pool:
        pool.map(download, items, chunksize=1)


def plans():
    table = read(OUT / "adjacency.json")["lots"]
    for r in n.scope():
        graph = n.defaultdict(set)
        for lot in r["lots"]:
            for a in table[lot]["neighbours"]:
                if n.eligible(a) and a["reason"] == a["basis"]:
                    graph[lot].add(a["lot"])
                    graph[a["lot"]].add(lot)
        keys = {n.key(r["lots"])}
        for group in n.ob.groups(graph, set(r["lots"])):
            # Only extend past three on documented common ownership.
            if len(group) > 3 and r["state"] != "ID":
                break
            keys.add(n.key(group))
        r["plans"] = sorted(keys, key=lambda x: (x.count("+"), x))
        yield r


def jobs():
    return list(
        dict.fromkeys((k, r["snow"]["floor_m"]) for r in plans() for k in r["plans"])
    )


def travel():
    with patch.object(n, "jobs", jobs):
        n.distances()


def run(item):
    setup()
    # Keep downloaded TIGER files local while reusing the shared source cache.
    w.CACHE = WORK
    try:
        guard()
    except SystemExit as exc:
        raise RuntimeError("disk guard") from exc
    k, floor = item
    if (WORK / (k + "_" + str(floor) + ".result")).exists():
        return
    geo = n.pool_geo()
    if not set(k.split("+")) <= geo.keys():
        return
    p = sh.union_all([geo[x] for x in k.split("+")])
    if p.geom_type != "Polygon":
        return
    epsg, proj, _ = n.audit.route.project(n.row(k, p))
    coverage = sh.union_all(
        [
            sh.box(*info["bounds"])
            for f in WORK.glob("*.npy")
            for info in [read(f.with_suffix(".info"))]
            if info["epsg"] == epsg
        ]
    )
    if coverage.covers(proj):
        n.run_one(item)


def compute():
    from multiprocessing import get_context

    for path in [
        w.CACHE / "tl_2025_us_county.zip",
        *w.CACHE.glob("tl_2025_*_roads.zip"),
    ]:
        if not (WORK / path.name).exists():
            (WORK / path.name).symlink_to(path)
    tasks = sorted(jobs(), key=lambda j: j[0].count("+"))
    with get_context("spawn").Pool(3) as pool:
        for _ in pool.imap_unordered(run, tasks, chunksize=2):
            guard()


def land():
    """Measure additional public strips and identify the USFS/BLM side of each block."""
    from threading import Lock

    get = requests.get
    lock = Lock()
    total = [0]

    def limited(*args, **kwargs):
        guard()
        with get(
            *args, **kwargs, stream=True, headers={"Accept-Encoding": "identity"}
        ) as res:
            data = bytearray()
            while True:
                with lock:
                    if total[0] >= 64 * 2**20:
                        raise RuntimeError("PAD allocation")
                    total[0] += 16384
                n.locked_reserve(16384)
                chunk = res.raw.read(16384, decode_content=True)
                if not chunk:
                    break
                data.extend(chunk)
            res._content = bytes(data)
            res._content_consumed = True
            return res

    geo = n.geometries()
    url = n.ob.co.west.PAD

    def scan(r):
        ids = {x for k in r["plans"] for x in k.split("+")} & geo.keys()
        box = sh.box(*sh.total_bounds([geo[x] for x in ids])).buffer(0.0001)
        try:
            polys = list(
                w.raw(
                    url,
                    ["Own_Type", "Mang_Name"],
                    "Own_Type <> 'PVT' OR Own_Type IS NULL",
                    box.bounds,
                )
            )
            public = sh.union_all([q for a, q in polys])
            edge = sh.union_all(
                [q for a, q in polys if a["Mang_Name"] in ("USFS", "BLM")]
            )
            out = {}
            for x in sorted(ids):
                p = geo[x]
                fwd = w.projector(p.centroid.x)[0]
                q = sh.make_valid(transform(fwd, p))
                cut = p.intersection(public)
                strip = (
                    n.ob.overlap(q, sh.make_valid(transform(fwd, cut)))
                    if cut.area
                    else None
                )
                if strip:
                    strip["bounds_utm"] = strip.pop("bounds_utm12")
                near = edge.intersection(p.envelope.buffer(0.0001))
                out[x] = dict(
                    strip=strip,
                    forest_or_blm_gap_m=(
                        q.distance(transform(fwd, near)) if not near.is_empty else None
                    ),
                )
            print(r["county"], len(out), flush=True)
            return r["id"], dict(lots=out)
        except (ValueError, RuntimeError, KeyError, requests.RequestException) as e:
            return r["id"], dict(
                status="pending_retry",
                reason=str(e) if isinstance(e, RuntimeError) else type(e).__name__,
            )

    with patch.object(requests, "get", limited), ThreadPoolExecutor(4) as pool:
        results = dict(pool.map(scan, plans()))
    save(OUT / "land.json", dict(url=url, bytes_reserved=total[0], sites=results))


def show(k, x):
    text = f"{k} · {x['vertical_m']} m above floor · {x['return_m']} m return · {x['steep_max_run_m']} m steep run · {x['road_m']} m to road · {x['days']} days"
    if x.get("assessment"):
        text += " · terrain " + x["assessment"]
    if x.get("shortfall"):
        s = x["shortfall"]
        text += (
            f" · {s['gate']} {s['value']} m, {-s['margin']} m below {s['threshold']} m"
        )
    return text


def report():
    land = read(OUT / "land.json")["sites"]
    ledger = read(OUT / "layouts.json")
    table = read(OUT / "adjacency.json")["lots"]
    travel_data = read(OUT / "travel.json")
    prior = {r["id"]: r for r in read(n.DATA / "snowrecon_us_lidar_west.json")["rows"]}
    inventory = (ROOT / "docs/snowrecon_us/land-screen.js").read_text()
    screens = {
        i: status
        for i, status in n.re.findall(
            r'\["([^"]+)", "([^"]+)", (?:true|false)\]', inventory
        )
    }
    cards, sites, handoff = {}, {}, []
    for r in plans():
        pid = r["id"]
        root = n.key(r["lots"])
        floor = str(r["snow"]["floor_m"])
        flags = land[pid].get("lots", {})
        external = [
            a
            for k in r["lots"]
            for a in table[k]["neighbours"]
            if a["lot"] not in r["lots"]
        ]
        known = {
            a["lot"]
            for a in external
            if a["reason"] != "missing or nonunique identifier"
        }
        trouble = sum(
            a["reason"] == "missing or nonunique identifier" for a in external
        )
        status = screens.get(pid, "pending")
        excluded = status not in (
            "no resort or club evidence",
            "owner not checked",
            "pending",
        )
        fits = {k: ledger[k]["fits"][floor] for k in r["plans"]}
        measured = {k: x for k, x in fits.items() if x["status"] == "measured"}
        pending = sum(
            x["status"] in ("pending_retry", "unverified") for x in fits.values()
        )

        def rank(k):
            x = measured[k]
            return (
                k.count("+") >= 3,
                not x["road_link"]["connected"],
                -x["return_m"],
                k.count("+"),
                x["road_m"],
                -x["days"],
                k,
            )

        candidates = [
            k
            for k, x in measured.items()
            if x["assessment"] in ("pass", "steep terrain review")
            and ledger[k]["basis"] != "contiguity_only"
            and not ledger[k]["boundary_review"]
            and not excluded
            and all(i in flags for i in k.split("+"))
        ]
        best = min(candidates, key=rank, default=None)
        near = [
            k
            for k, x in measured.items()
            if k != root
            and x["assessment"] == "discretion"
            and ledger[k]["basis"] != "contiguity_only"
            and not ledger[k]["boundary_review"]
            and not excluded
        ]
        baseline = measured.get(root)
        outcome = "pending_retry"
        reason = fits[root].get("reason") or "incomplete 1 m coverage"
        if excluded:
            reason = "resort/club excluded"
        elif not all(table[k]["status"] == "checked" for k in r["lots"]):
            reason = "cadastral service incomplete"
        elif baseline:
            if len(fits) == 1:
                outcome = "no_eligible_neighbours"
            elif (
                best
                and best != root
                and (root not in candidates or rank(best) < rank(root))
            ):
                outcome = "block_improvement"
            elif trouble:
                reason = "ambiguous identifiers"
            elif not pending:
                outcome = "no_better_layout"
        if outcome != "pending_retry":
            reason = None
        note = [
            f"Block comparison · {len(known)} distinct adjoining IDs · {len(measured)}/{len(fits)} measured · {outcome.replace('_',' ')}"
        ]
        if trouble:
            note.append(f"{trouble} contacts with missing or repeated IDs")
        if reason:
            note.append(reason)
            if fits[root].get("host"):
                note.append(urlparse(fits[root]["host"]).hostname or fits[root]["host"])
        if pending:
            note.append(f"{pending} unresolved layouts")
        if outcome == "block_improvement":
            note.append(
                "Fewer lots qualify independently; compare return and capacity below"
            )
        if status != "no resort or club evidence":
            note.append(
                "Resort/club review pending" if not excluded else "Excluded resort/club"
            )
        if r["state"] != "ID":
            note.append("Multi-lot ownership unverified · contiguity only")
        elif ledger[root]["basis"] == "contiguity_only":
            note.append("Parent includes different ownership")
        if not baseline and pid in prior:
            old = prior[pid]
            x = old["metrics"]
            baseline = dict(
                vertical_m=x["vert_above_floor_m"],
                return_m=x["return_m"],
                days=x["days"],
                steep_max_run_m=x["steep_max_run_m"],
                road_m=old["road_m"],
            )
            note.append("Prior lidar only · " + show(root, baseline))
        elif baseline:
            note.append("Parent · " + show(root, baseline))
        else:
            note.append(
                f"Prior lidar · {r['snow']['vertical_m']} m above floor · {r['return_m']} m return"
            )
        for lot in r["lots"]:
            strip = flags.get(lot, {}).get("strip")
            if strip:
                note.append(
                    f"{lot} public overlap {strip['max_depth_m']} m · "
                    + (
                        "strip accepted"
                        if strip["status"] == "strip"
                        else "boundary review"
                    )
                )
        alternatives = ([best] if best and best != root else []) + near
        for k in alternatives:
            label = "Best eligible measurement" if k == best else "Discretion only"
            note.append(label + " · " + show(k, measured[k]))
            t = travel_data[k]
            note.append(
                f"Getting there (km) · airstrip {t['strip']} · public {t['public']} · airline {t['airline']} · major {t['major']} · town {t['town']} · 50k {t['city50k']} · 100k {t['city100k']}"
            )
            note.append(
                "Alternative owner type, title, easements, access, winter service, sale and resort status unknown"
            )
        if not best and not near:
            note.append("No verified alternative")
        if best == root:
            note.append("Parent retained")
        note.append("Comparison only · published decision unchanged")
        cards[pid] = " · ".join(note)
        sites[pid] = dict(
            root=root,
            floor_m=r["snow"]["floor_m"],
            layouts=r["plans"],
            distinct_external_ids=len(known),
            ambiguous_contacts=trouble,
            measured=len(measured),
            pending=pending,
            outcome=outcome,
            reason=reason,
            land_screen=status,
            parent=baseline,
            parent_rerun=root in measured,
            discretion_only=near,
            best=best,
            best_metrics=measured.get(best),
        )
        if outcome == "block_improvement":
            handoff.append(
                dict(
                    parent=pid,
                    lots=best.split("+"),
                    added=sorted(set(best.split("+")) - set(r["lots"])),
                    metrics=measured[best],
                    travel_km=travel_data[best],
                    context="terrain comparison only; rule 7 and resort review needed",
                )
            )
    save(OUT / "sites.json", sites)
    save(OUT / "handoff.json", handoff)
    save(CARDS, cards)


def publish():
    with patch.object(n, "jobs", jobs), patch.object(n, "publish", lambda: None):
        n.export()
    windows = read(OUT / "windows.json")
    if (WORK / "interrupted.json").exists():
        windows["interrupted"] = read(WORK / "interrupted.json")
    windows["initial_failures"] = {f.stem: read(f) for f in WORK.glob("*.initial")}
    save(OUT / "windows.json", windows)
    ledger = read(OUT / "layouts.json")
    land = read(OUT / "land.json")["sites"]
    for r in plans():
        flags = land[r["id"]].get("lots", {})
        for k in r["plans"]:
            row = ledger[k]
            row["block_id"] = hashlib.sha256(k.encode()).hexdigest()[:16]
            row["public_depth_m"] = {
                i: (
                    (flags[i]["strip"] or {}).get("max_depth_m", 0)
                    if i in flags
                    else None
                )
                for i in k.split("+")
            }
            row["boundary_review"] = any(
                i not in flags
                or (flags[i]["strip"] or {}).get("status", "strip") != "strip"
                for i in k.split("+")
            )
            fit = row["fits"][str(r["snow"]["floor_m"])]
            if fit["status"] == "pending_retry" and not fit.get("reason"):
                fit["reason"] = "missing TIGER roads"
            if (
                fit.get("reason") == "RuntimeError"
                and windows["bytes_reserved"] > n.LIMIT - 2**24
            ):
                fit["reason"] = "download limit"
            if r["snow"]["floor_m"] is None:
                fit["reason"] = "no_R0_floor"
    save(OUT / "layouts.json", ledger)
    # Preserve the highest fully covered lot and its measured public-edge distance.
    # Proximity is for the lot, never an assertion about the highest cell itself.
    geo = n.geometries()
    peaks = {}
    for pid, entry in land.items():
        for i, a in entry.get("lots", {}).items():
            if i in peaks:
                continue
            p = geo[i]
            job = n.row(i, p)
            _, proj, _ = n.audit.route.project(job)
            data = n.window(job)
            zmax = None
            if data:
                (z, t), _ = data
                mask = n.audit.geometry_mask([proj], z.shape, t, invert=True)
                if mask.any():
                    zmax = float(z[mask].max())
            peaks[i] = dict(high_m=zmax, forest_or_blm_gap_m=a["forest_or_blm_gap_m"])
    save(OUT / "corners.json", peaks)
    report()


def bonner():
    # Reserve a focused comparison for the only documented common-owner extension.
    geo = n.geometries()
    r = next(r for r in plans() if r["state"] == "ID" and len(r["lots"]) > 1)
    lots = {x for k in r["plans"] for x in k.split("+")}
    p = sh.union_all([geo[x] for x in lots])
    prior = next(
        x
        for x in read(n.DATA / "snowrecon_us_lidar_west.json")["rows"]
        if x["id"] == r["id"]
    )
    key = "bonner-extension"
    save(WORK / (key + ".json"), [t["url"] for t in prior["dem"]["tiles"] if t["cog"]])
    download((key, n.row(key, p)))


if __name__ == "__main__":
    setup()
    stages = {
        f.__name__: f
        for f in (
            collect,
            roads,
            land,
            acquire,
            retry,
            bonner,
            travel,
            compute,
            publish,
        )
    }
    stages[sys.argv[1]]()
