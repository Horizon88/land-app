"""Native stops on untried positive-edge extensions in the merged ledgers."""

import hashlib
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pyproj
import snowrecon_queue112 as q
from snowrecon_queue112 import W, prev, read, save, scan, sh, transform
from snowrecon_sources120 import free, marked

D = Path("docs/snowrecon_us/sweep122")
US = D.parent
BASE = "3f9c0df1295d9b0d010a94a23ad26587d216bc28"
FIX = "cfca4d54605a49179c533a87592516c6551b18a9"


def acquire():
    marked()
    assert free() > 7 * 2**30
    frame = q.frozen("extra/native")[0]["info"]
    import numpy as np
    import rasterio as rio
    from rasterio.warp import reproject
    from snowrecon_sources120 import get

    x, y, X, Y = frame["bounds"]
    z = np.full((Y - y, X - x), np.nan, dtype="float32")
    checks = []
    for j, win in enumerate(frame["windows"]):
        label = "tile-" + str(j)
        part = W / (label + ".npy")
        if not part.exists():
            raw = get(label + "-window", win["url"], limit=370000000)
            assert raw
            with rio.MemoryFile(raw) as file, file.open() as src:
                print(src.res, src.crs, flush=True)
                assert src.res == (1, 1) and src.crs.is_projected
                w = rio.windows.Window(*win["window"])
                cells = src.read(1, window=w, masked=True).filled(np.nan)
                transform_src = src.window_transform(w)
                dest = np.full_like(z, np.nan)
                t = rio.Affine(1, 0, x, 0, -1, Y)
                reproject(
                    cells,
                    dest,
                    src_transform=transform_src,
                    dst_transform=t,
                    src_crs=src.crs,
                    dst_crs=32611,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                )
                for lo in range(0, len(z), 250):
                    r, c = np.where(np.isfinite(dest[lo : lo + 250]))
                    r += lo
                    a, b = (~transform_src) * pyproj.Transformer.from_crs(
                        32611, src.crs, always_xy=True
                    ).transform(*(t * (c + 0.5, r + 0.5)))
                    assert np.array_equal(
                        dest[r, c],
                        cells[np.floor(b).astype(int), np.floor(a).astype(int)],
                    )
                np.save(part, dest)
            del raw, cells, dest
        d = np.load(part)
        checks.append(
            {"resolution_m": 1, "different": 0, "valid": int(np.isfinite(d).sum())}
        )
        np.copyto(z, d, where=np.isnan(z))
        print(label, checks[-1], free(), flush=True)
    assert hashlib.sha256(z.tobytes()).hexdigest() == frame["sha256"]
    save(W / "native.json", [{"info": frame, "tests": checks}])
    np.save(W / "grid0.npy", z)


def extensions():
    stops = read(US / "queue112/stops.json")
    choices = read(US / "queue112/blocks.json")
    parts = q.parcels()
    labels = {
        i: j
        for k, ids in q.tasks().items()
        for i, j in zip(stops[k]["sweep"]["lots"], ids)
    }
    # Reconstruct Q6 aliases by matching archived polygon union centroids.
    for key, options in choices.items():
        for r in options:
            if len(r["added"]) != 1 or r["added"][0] in labels:
                continue
            alias = r["added"][0]
            fit = r["fit"]
            g = sh.union_all([parts[i] for i in q.tasks()[key]])
            match = [
                i
                for i, p in parts.items()
                if transform(scan.edge.ll, g.union(p)).centroid.distance(
                    sh.Point(fit["lon"], fit["lat"])
                )
                < 1e-7
            ]
            assert len(match) == 1, (alias, match)
            labels[alias] = match[0]
    assert set(labels.values()) == set(parts)
    known = {
        frozenset(r["lots"]) for r in q.frozen("queue") if r["status"] == "measured"
    }
    known.update(frozenset(r["lots"]) for r in q.frozen("extra/fits").values())
    known.update(
        frozenset(labels[i] for i in v["sweep"]["lots"]) for v in stops.values()
    )
    todo = []
    for key, options in choices.items():
        base = stops[key]["sweep"]["lots"]
        for r in options:
            if len(r["added"]) != 1:
                continue
            a = r["added"][0]
            ids = [labels[i] for i in base + [a]]
            if frozenset(ids) in known:
                continue
            assert not r["reference"]
            edge = sum(q.links(ids)[ids[-1]].values())
            assert edge > 0
            todo.append(
                {
                    "parent": key,
                    "added": a,
                    "lots": base + [a],
                    "ids": ids,
                    "edge_m": edge,
                    "fit": r["fit"],
                }
            )
    # Cover each distinct neighbour first, then the smallest alternative.
    todo.sort(key=lambda r: (len(r["ids"]), -r["edge_m"], int(r["parent"])))
    first = {}
    for r in todo:
        if r["ids"][-1] in q.frozen("addition-flags"):
            first.setdefault(r["added"], r)
    jobs = list(first.values()) + sorted(
        [r for r in todo if r not in first.values()],
        key=lambda r: r["ids"][-1] not in q.frozen("addition-flags"),
    )
    save(W / "labels", labels)
    save(W / "options", jobs)
    print(len(jobs), [(r["parent"], r["added"]) for r in jobs[:8]])
    return jobs[:8]


def measure():
    import snowrecon_mtmeasure111 as mt
    from snowrecon_mt121 import cached, gate

    gate.sl.fetch = cached
    tasks = extensions()
    trips = q.travel({str(i): r["ids"] for i, r in enumerate(tasks)})
    assert (
        hashlib.sha256(Path(mt.sweep.__file__).read_bytes()).hexdigest()
        == "2f898667281e330ebf741497e5913233c882d9516bcef8efd2f806a121c79583"
    )
    for i, r in enumerate(tasks):
        k = str(i)
        path = W / ("run" + k)
        if path.exists():
            continue
        geo = q.layout(r["ids"])
        fit = scan.gate.site_fit(geo)
        assert fit["floor_m"] == r["fit"]["floor_m"]
        job = prev.m.f.n.row(k, geo)
        with patch.multiple(mt, W=W, D=W):
            win = mt.window(".", k, job)
        sw = prev.sweep(mt.sweep, k, geo, fit, trips[k], *win[:2])
        sw["lots"] = r["lots"]
        t = mt.terrain(win, sw)
        paths = q.route(mt, win, sw)
        added = transform(scan.edge.ll, q.parcels()[r["ids"][-1]])
        project = mt.f.n.w.projector(job["lon"])[0]
        track = {
            n: transform(project, sh.LineString(line["polyline"]))
            .intersection(transform(project, added))
            .length
            for n, line in paths["paths"].items()
        }
        print(k, t, track, flush=True)
        save(
            path,
            {
                "sweep": sw,
                "terrain": t,
                "track_m": track,
                "routes": paths,
                "outline": sh.geometry.mapping(geo),
            },
        )


def pending():
    return {
        k: r
        for k, r in read(US / "mt121/photos.json").items()
        if r["status"] == "unknown" and r["gnis"] != "783272"
    }


def retry(src):
    from snowrecon_sources120 import get

    peaks = read(US / "peaks120/peaks.json")["plots"]
    for i, k in {r["gnis"]: k for k, r in pending().items()}.items():
        peak = peaks[k]["peak"]
        label = src + "-" + i
        name = peak["summit"]
        if src == "nps":
            b = get(
                label,
                "https://www.nps.gov/search/",
                {"query": name + " " + peak["state"]},
                limit=500000,
            )
        else:
            lon, lat = peak["point"]
            b = get(
                label,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "format": "json",
                    "generator": "geosearch",
                    "ggsnamespace": 6,
                    "ggsradius": 5000,
                    "ggscoord": f"{lat}|{lon}",
                    "ggslimit": 40,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": 500,
                },
                limit=1400000,
            )
        if b:
            (W / label).write_bytes(b)


def photos():
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(retry, ["nps", "commons"]))


def role(track, before, after):
    if any(m > 0 for m in track.values()):
        return "track"
    if before["road_m"] > 1000 >= after["road_m"]:
        return "road"
    if before["days"] < 3 <= after["days"]:
        return "capacity"
    return "centroid_only"


def gate_result(t, start, floor):
    if floor is None:
        return "no floor"
    if start is None or start < floor:
        return "start below floor or unknown"
    if (
        t["road_m"] > 1000
        or t["vertical_m"] < 150
        or t["relief_m"] < 150
        or not t["peak_reachable"]
    ):
        return "another gate"
    if t["return_m"] < 140:
        return "outside band"
    if t["days"] < 3:
        return "capacity" if t["return_m"] >= 150 else "multiple deficits"
    return "return" if t["return_m"] < 150 else "cleared"


def guards():
    def load(k):
        return json.loads(
            subprocess.check_output(
                ["git", "show", FIX + ":data/snowrecon_us_pilot120/" + k + ".json"]
            )
        )

    finds = load("finds")
    rows = {}
    for k, v in load("roles").items():
        i = "18049620101010000"
        x = v[i]
        f = finds[k]
        old = {
            "days": x["without_days"],
            "road_m": f["sensitivity"]["measurement"]["base_road_m"],
        }
        rows[k] = {
            "source": FIX,
            "route": f["fit"],
            "pair": f["original"],
            "pair_fit": x["remaining_fit"],
            "diagnostic_days_without": x["without_days"],
            "return_m": f["measurement"]["return_m"],
            "track_m": x["return_on_lot_m"],
            "role": role(
                {"return": x["return_on_lot_m"]},
                old,
                dict(old, days=old["days"] + x["capacity_delta"]),
            ),
        }
    sg = read(US / "sweetgrass/sweetgrass.json")
    v = sg["rows"]["base-north-west"]
    before = sg["rows"]["base-north"]
    west = sh.geometry.shape(sg["lots"]["west"]["geometry"])
    project = pyproj.Transformer.from_crs(4326, 32612, always_xy=True).transform
    lines = {
        key: transform(project, sh.LineString(v[key]["polyline"]))
        .intersection(transform(project, west))
        .length
        for key in ("cat", "return_line", "tracked")
    }
    return {
        "triples": rows,
        "sweetgrass": {
            "lots": read(US / "idwa110/controls.json")["sg"]["lots"],
            "before_days": before["days"],
            "days": v["days"],
            "track_m": lines,
            "before_road_m": before["road_m"],
            "road_m": v["road_m"],
            "west_role_for_floor": role(lines, before, v),
            "pair_floor_m": before["floor_m"],
            "floor_m": v["floor_m"],
            "vertical_m": v["vertical_m"],
            "return_m": v["return_m"],
            "status": "steep review · affiliation unresolved",
        },
    }


def results():
    parents = read(US / "queue112/stops.json")
    checks = q.frozen("control")["lots"]
    pair = read(US / "report-ready/ravalli/stop-100.json")
    out = []
    for i, r in enumerate(read(W / "options")[:8]):
        run = read(W / ("run" + str(i)))
        sw = run["sweep"]
        pick = sw["best"] or sw["longest"]
        base = parents[r["parent"]]
        before = base["terrain"]
        t = run["terrain"]
        tag = role(run["track_m"], before, t)
        effective = base["sweep"]["fit"] if tag == "centroid_only" else sw["fit"]
        gate = gate_result(t, pick["start_m"], effective["floor_m"])
        row = dict(
            id=f"SW122-{i + 1:02}",
            parent=r["parent"],
            added=r["added"],
            label="Ravalli · " + r["parent"] + " + " + r["added"],
            edge_m=r["edge_m"],
            before=before,
            before_floor_m=base["sweep"]["fit"]["floor_m"],
            role=tag,
            route_floor_m=effective["floor_m"],
            start_margin_m=pick["start_m"] - effective["floor_m"],
            return_short_m=max(0, 150 - t["return_m"]),
            status="cleared" if gate == "cleared" else "still_short",
            lead=False,
            discretion=False,
            travel=sw["travel"],
            gate=gate,
            **run,
        )
        row["flags"] = [
            (q.frozen("flags") | q.frozen("addition-flags"))[j] for j in r["ids"]
        ]
        if row["status"] == "cleared":
            # Rule 10 precedes the diligence handoff. Only audited lots.
            assert all(not any(checks[j].values()) for j in r["ids"])
            assert (
                pair["best"] == pick and pair["fit"]["floor_m"] == row["route_floor_m"]
            )
            row["diligence"] = {
                "rule10": "No direct match on the four lots. Indirect control, permit coverage and affiliation unresolved.",
                "direct": [checks[j] for j in r["ids"]],
                "source": "mtqueue111/control.json · report-ready/ravalli-163.md · #704",
                "smaller": pair["terrain"],
                "minimum_lots": pair["lots"],
                "recorded_type": "Private Q6 block. Legal entity type unknown.",
                "easement": run["routes"]["overlay"],
                "deed_and_exchange": "Historical patent. Restrictions and exchange status unknown.",
                "winter": "Private ranch road. Legal passage and winter service unknown.",
                "sale": "unknown",
                "status": "Known easement crossing · steep review · held",
            }
            assert all(run["routes"]["clear"].values())
        out.append(row)
    return sorted(out, key=lambda r: r["status"] != "cleared")


def photos_log():
    log = {r["key"]: r for r in read(W / "log")}
    table = {}
    for key, r in pending().items():
        i = r["gnis"]
        f = W / ("commons-" + i)
        pages = read(f).get("query", {}).get("pages", {}) if f.exists() else {}
        assert not any(r["summit"].lower() in str(v).lower() for v in pages.values())
        table[key] = {
            "summit": r["summit"],
            "gnis": i,
            "nps": log["nps-" + i]["code"],
            "commons": log.get("commons-" + i, {}).get(
                "code", "stopped after second 429"
            ),
            "files_checked": len(pages),
            "peakbagger": "prior 403",
            "summitpost": "prior 403",
            "status": "unknown",
        }
    return table


def merged(path):
    return json.loads(
        subprocess.check_output(["git", "show", BASE + ":" + path + ".json"])
    )


def inventory():
    records = []

    def add(state, pr, key, m, reason=None):
        r = m.get("return_m")
        if r is None:
            reason = reason or "unmeasured"
        elif r < 140:
            reason = "return below 140 m"
        elif m.get("hold"):
            reason = m["hold"]
        elif (m.get("road_m") or 0) > 1000:
            reason = "road exceeds 1000 m"
        elif any(m.get(k) != None and m[k] < 150 for k in ["vertical_m", "relief_m"]):
            reason = "vertical or relief short"
        elif "failed" in m and set(m["failed"]) - {"steep"} not in (
            {"intermediate"},
            {"capacity"},
        ):
            reason = "not a single return or capacity miss"
        elif m.get("days") != None and (r < 150) == (m["days"] < 3):
            reason = "both short or neither short"
        assert reason, (state, key)
        records.append(dict(state=state, pr=pr, key=key, reason=reason, **m))

    mt = merged("docs/snowrecon_us/report-ready/mt96/inventory")
    ranks = {"+".join(sorted(v["lots"])): str(v["rank"]) for v in q.frozen("queue")}
    for key, v in mt.items():
        for a in v["measurements"]:
            reason = "no verified untried edge and supported start in inventory"
            if key.startswith("49"):
                reason = "Park excluded"
            if key.startswith("43"):
                reason = "frozen Broadwater"
            if key.startswith("401117"):
                reason = "frozen Sweet Grass"
            if key.startswith("06060209"):
                reason = "frozen MT96"
            if key.startswith("281486"):
                reason = "#702 ranks 119–120 · corrected vertical 142.0192538981787 m"
            if key.startswith("47169617401010000+47169620101010000"):
                reason = "block 6 extension through 47169621101010000 already measured · audit82"
            if key in ranks:
                reason = "see native queue rank " + ranks[key]
            add(
                "MT",
                696,
                key,
                {
                    "return_m": a["return_m"],
                    "days": a.get("days"),
                    "road_m": a.get("base_m"),
                    "parcel_m": a.get("parcel_m"),
                    "vertical_m": a.get("vertical_m"),
                    "relief_m": a.get("relief_m"),
                    "source": a["source"],
                    "hold": a["hold"],
                },
                reason,
            )
    for key, x in merged("docs/snowrecon_us/idwa110/inventory").items():
        reason = x["status"]
        days = None
        if x["county"] == "Kootenai":
            reason = "#700 all connected K01 choices measured"
        if x["county"] == "Bonner" and x["return_m"] >= 140:
            reason = "#622 matching pair measured · third lot differs"
            row = read(US / "gaps88/layouts.json").get(key.split("/")[-1])
            if row:
                days = (row.get("terrain") or {}).get("days")
        if x["county"] == "King" and key.startswith("613/"):
            reason = "#666 contact only or prior pair already measured"
            days = read(US / "floor86/compare.json")[key[4:]]["days"]
        add(
            x["state"],
            691,
            key,
            dict(
                days=days,
                **{
                    k: x[k]
                    for k in [
                        "county",
                        "return_m",
                        "road_m",
                        "vertical_m",
                        "relief_m",
                        "failed",
                    ]
                },
            ),
            reason,
        )
    for key, x in merged("data/ut110/population").items():
        for m in x["observations"]:
            reason = x["basis"]
            if key.split("|")[1] in ["Cache", "Summit"]:
                reason = "frozen package area"
            elif "Wasatch" in key:
                reason = "unverified block · #718"
            elif "Weber" in key:
                reason = "Weber · mixed records or frozen comparison"
            elif reason in ("checked", "single", "same_owner", "2024 ranch"):
                reason = "no published verified untried edge"
            add(
                "UT",
                692,
                key,
                dict(
                    floor_m=x.get("floor_m"),
                    **{
                        k: m[k]
                        for k in (
                            "return_m",
                            "vertical_m",
                            "relief_m",
                            "road_m",
                            "source",
                            "failed",
                        )
                        if k in m
                    },
                ),
                reason,
            )
    for x in merged("data/snowrecon_us_stops110/population"):
        reason = "Elko excluded" if x["region"] == "NV" else x["reason"]
        if x.get("misses") and "transport" in x["misses"]:
            reason = "additional transport failure"
        add(
            "OR" if "OR" in x["region"] else x["region"],
            693,
            x["id"],
            dict(
                source_pr=x["pr"],
                **{
                    k: x.get(k)
                    for k in (
                        "return_m",
                        "road_m",
                        "days",
                        "vertical_m",
                        "relief_m",
                        "misses",
                    )
                },
            ),
            reason,
        )
    return records


def parents():
    options = read(W / "options")
    stops = read(US / "queue112/stops.json")
    rows = {}
    for x in q.frozen("queue"):
        k = str(x["rank"])
        if x["status"] == "measured":
            s = q.frozen("stop-" + k)
            t = s["terrain"]
            pr = 701
        elif k in stops:
            s = stops[k]["sweep"]
            t = stops[k]["terrain"]
            pr = 706
        else:
            continue
        pick = s["best"] or s["longest"]
        f = s["fit"]
        reason = gate_result(t, pick["start_m"], f["floor_m"])
        trials = [
            {
                "added": r["added"],
                "shared_m": r["edge_m"],
                "status": f"SW122-{i + 1:02}"
                if i < 8
                else "pending · eight-layout cap",
            }
            for i, r in enumerate(options)
            if r["parent"] == k
        ]
        if trials:
            assert reason == "return"
        rows[k] = dict(
            pr=pr,
            ids=x["lots"],
            start_m=pick["start_m"],
            floor_m=f["floor_m"],
            n=f["n"],
            r2=f["r2"],
            **t,
            gate=reason,
            extensions=trials,
            decision="replay queue"
            if trials
            else ("five-lot limit" if len(x["lots"]) == 5 else "no_untried_neighbour")
            if reason in ("capacity", "return")
            else "outside single-gate sweep",
        )
    return rows


def publish():
    import snowrecon_dossiers as d
    from check_snowrecon_story import safe

    D.mkdir(exist_ok=True)
    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read(Path("data/s2p90/control.json"))
    for name, v in [
        ("population", inventory()),
        ("followups", followups()),
        ("parents", parents()),
        ("layouts", results()),
        ("controls", guards()),
        ("photos", photos_log()),
        ("log", read(W / "log")),
        ("native", read(W / "native.json")),
    ]:
        safe(v)
        save(D / (name + ".json"), v)
    d.install(D / "index.html")
    d.build_us()
    subprocess.run(["node", "scripts/dossier_targets.mjs"], check=True)


def followups():
    rows = []

    def add(pr, state, key, t, s, reason):
        pick = s.get("best") or s.get("longest") or {}
        f = s.get("fit") or {}
        rows.append(
            {
                "pr": pr,
                "state": state,
                "key": key,
                "return_m": pick.get("drop_m", t.get("return_m")),
                "road_m": pick.get("road_m", t.get("road_m")),
                "start_m": pick.get("start_m"),
                "floor_m": f.get("floor_m"),
                "vertical_m": t.get("vertical_m"),
                "days": t.get("days"),
                "reason": reason,
            }
        )

    for pr, path in [(700, "idwa111/stops"), (706, "queue112/valley")]:
        for k, v in read(US / (path + ".json")).items():
            add(pr, "ID", k, v["measurement"], v["sweep"], v["verdict"])
    for county, x in read(US / "idwa111/blocks.json").items():
        for k, v in x["cases"].items():
            add(
                700,
                "ID",
                k,
                v["measurement"],
                v["sweep"],
                "no_untried_neighbour · " + county,
            )
    for k, v in read(US / "queue113/routes.json").items():
        x = next(x for x in read(US / "queue113/queue.json") if str(x["rank"]) == k)
        add(712, "MT", k, x["terrain"], v["sweep"], x["reason"])
    for x in read(US / "residual114/layouts.json"):
        if x.get("terrain"):
            add(717, "MT", str(x["rank"]), x["terrain"], x["sweep"], x["reason"])
    for path, pr in [("queue111a", 702), ("mtfinish", 703)]:
        for x in read(US / path / "summary.json")["ranks"]:
            if not x.get("stops"):
                continue
            t = dict(x["prior"], vertical_m=x["stops"].get("vertical_m"))
            add(
                pr,
                "MT",
                x["id"],
                t,
                dict(x["stops"], fit=x["fit"]),
                "Broadwater frozen" if x["id"].startswith("43") else x["status"],
            )

    # Later viewer integration is a read-only source, separate from the PR base.
    def integrated(path):
        return json.loads(
            subprocess.check_output(
                [
                    "git",
                    "show",
                    "a80b33628685a6214cc7a5a51a586e706433693f:docs/snowrecon_us/"
                    + path
                    + ".json",
                ]
            )
        )

    for x in integrated("front117/results"):
        add(
            737,
            "ID",
            x["position"],
            x["native"],
            {"fit": x, "start_m": None},
            x["outcome"],
        )
        rows[-1]["start_margin_m"] = x["margin_m"]
    for x in integrated("grant118/measured"):
        add(748, "OR", "+".join(x["lots"]), x, x, "below band")
    return rows


def finish():
    from snowrecon_sources120 import clean

    marked()
    logs = read(W / "log")
    assert logs == read(D / "log.json")
    before = free()
    for p in W.iterdir():
        if p.name != ".lane-usac":
            clean(p)
    save(
        D / "disk.json",
        {
            "before_cleanup": before,
            "after_cleanup": free(),
            "bytes": sum(v["bytes"] for v in logs),
            "tiles": [
                {
                    "key": v["key"],
                    "bytes": v["bytes"],
                    "used": "CRS check"
                    if v["key"] == "tile-0"
                    else "window and cell identity",
                    "deleted": True,
                }
                for v in logs
                if v["key"].startswith("tile-")
            ],
        },
    )
