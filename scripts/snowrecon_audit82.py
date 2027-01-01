"""Reported-lot inventory and Montana checks. No changes to shared gates or scores."""

import json, sys, subprocess, gzip, re
from collections import Counter, defaultdict
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import snowrecon_ravalli75 as prev
from snowrecon_ravalli75 import read, save, edge, sh, transform, np, gate, a, n, rb
import snowrecon_id80 as idaho


ROOT = edge.ROOT
DATA = ROOT / "data"
US = ROOT / "docs/snowrecon_us"
W = ROOT / ".west/id82"
OUT = DATA / "snowrecon_us_audit82"
DOC = US / "audit82"
PIN = "cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9"


def init():
    for f in [W, OUT, DOC]:
        f.mkdir(exist_ok=True, parents=True)
    prev.W = W
    prev.init()
    idaho.W = idaho.b.W = W
    n.WORK = W
    idaho.m.u.disk_sample = rb.disk
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    rb.disk()


def r2():
    return {p.stem: read(p) for p in (DATA / "snowrecon_us_r2_dossiers").glob("*.json")}


def cases():
    return {
        k: [p["id"] for p in v["parcels"]]
        for k, v in r2().items()
        if k.startswith("MT-") and k not in ("MT-2", "MT-10")
    }


def basics():
    save(
        W / "rule",
        json.loads(
            subprocess.check_output(
                ["git", "show", PIN + ":data/snowrecon_us_rule6.json"]
            )
        ),
    )
    assert len(read(W / "rule")["sites"]) == 132
    assert len(read(W / "ranks")) == 560


def fetchlots(ids):
    fields = "OBJECTID,PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode,PropType,Subdivision,TotalValue,TotalBuildingValue"
    data = a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields=fields,
        f="geojson",
        geometryPrecision=9,
        outSR=4326,
    )
    assert not data.get("exceededTransferLimit")
    return data["features"]


def resort(ids, file):
    operators = idaho.old.operating()
    _, irs = idaho.irs("MT")
    exempt = idaho.index(
        [
            (
                idaho.norm(x["NAME"]),
                idaho.unit(x["STREET"], x["CITY"], x["STATE"], x["ZIP"]),
            )
            for x in irs
            if idaho.old.category(x, operators) == "ski_or_club"
        ]
    )
    refs = fetchlots(idaho.YC)
    assert len(refs) == 3
    controls = idaho.index([idaho.identity("MT", v["properties"]) for v in refs])
    areas = list(idaho.maps())
    tree = sh.STRtree([p for label, p in areas])
    rows = {}
    for chunk in a.chunks(sorted(set(ids)), 75):
        for feat in fetchlots(chunk):
            r = feat["properties"]
            pair = idaho.identity("MT", r)
            pid = r["PARCELID"]
            p = edge.polygon(transform(edge.xy, sh.geometry.shape(feat["geometry"])))
            i = tree.nearest(p)
            gap = p.distance(areas[i][1])
            hit = any(idaho.match(pair, controls))
            exact = pair[0] in operators
            club = any(idaho.match(pair, exempt))
            sub = bool(
                re.search(
                    r"YELLOWSTONE CLUB|MOONLIGHT|BIG SKY RESORT|SKI RESORT",
                    r["Subdivision"] or "",
                    re.I,
                )
            )
            excluded = (
                hit
                or exact
                or sub
                or any(p.intersection(areas[j][1]).area > 0 for j in tree.query(p))
            )
            rows[pid] = dict(
                gap_m=gap,
                control_match=hit,
                operator_match_exact=exact,
                club_code=club,
                subdivision_trigger=sub,
                subdivision_present=bool(r["Subdivision"]),
                built=r["PropType"] == "Improved Property",
                high_value=(r["TotalValue"] or 0) >= 1000000
                or (r["TotalBuildingValue"] or 0) >= 500000,
                land=gate.land_status(inside=excluded, near=gap <= 5 or club),
            )
    print(
        file,
        Counter(x["land"] for x in rows.values()),
        sorted(set(ids) - rows.keys()),
        flush=True,
    )
    save(W / file, rows)


def first():
    resort([*cases()["MT-4"], *idaho.YC], "madison")
    print(read(W / "madison"), flush=True)
    with patch.object(prev, "scope", cases):
        prev.roots()


def ring():
    save(W / "WY.geo", {})
    save(W / "MT.geo", read(W / "base"))
    prev.b.rings()


def extend():
    prev.adjacency()


def layer():
    with patch.object(a.m.top, "SMA", idaho.b.SMA):
        prev.layers()


def layouts():
    active = read(W / "active")
    empty = {
        i: a.land("MT", i)["sources"]
        for i in active
        if sh.from_wkb(a.land("MT", i)["private"]).is_empty
    }
    save(W / "empty", empty)

    def lookup(p):
        return [i for i in active if i not in empty] if p == W / "active" else read(p)

    with patch.object(prev, "read", lookup), patch.object(prev, "ladder", lambda f: {}):
        prev.layouts()


def catalog():
    a.e.setup()
    n.audit.guard = rb.disk
    shapes = read(W / "shapes")
    plans = read(W / "layouts")
    jobs = {}
    for label, nums in [
        ("MT-1", [1]),
        ("MT-12", [12, 13]),
        ("MT-4", [4]),
        ("MT-6", [5, 6, 7, 8]),
        ("MT-9", [9, 11]),
    ]:
        group = [
            k
            for k, v in plans.items()
            if int(v["site"][3:]) in nums
            and v["reason"] == "queued"
            and v["fit"]["status"] == "qualified"
        ]
        for k in group:
            plans[k]["grid"] = label
        area = sh.union_all([sh.geometry.shape(shapes[k]) for k in group])
        jobs[label] = n.row(label, area)
    save(W / "jobs", jobs)
    save(W / "layouts", plans)

    def check(k):
        try:
            n.audit.metadata(jobs[k])
        except Exception as ex:
            print(k, type(ex).__name__, flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(check, jobs))
    resort([x["pid"] for x in read(W / "MT.geo").values()], "check10")


def travel():
    items = [[k, None, None, g] for k, g in read(W / "shapes").items()]
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    save(W / "travel", {k: n.travel(data, k) for k, _, _, _ in items})


def window(c):
    """Coalesce adjacent COG tile ranges, then use the same native window reader."""
    from concurrent.futures import ThreadPoolExecutor
    import os, requests, rasterio as rio
    import snowrecon_ravalli75 as prev

    exp = a.e
    disk = rb.disk
    folder = W / ("tiles-" + c)
    folder.mkdir(exist_ok=True)
    job = read(W / "jobs")[c]
    epsg, p, _ = gate.rt.project(job)

    def collect(url):
        disk()
        file = folder / url.split("/")[-1]
        if file.exists():
            return
        tmp = file.with_suffix(".part")
        r = requests.head(url, timeout=45)
        r.raise_for_status()
        size = int(r.headers["Content-Length"])
        with tmp.open("wb") as f:
            f.truncate(size)

            def get(pair):
                l, h = pair
                disk()
                assert 0 <= l < h <= size and h - l < min(size, 16 * 2**20)
                _, body = n.audit.fetch_range(
                    "GET",
                    url,
                    dict(Range=f"bytes={l}-{h-1}", **{"Accept-Encoding": "identity"}),
                    h - l,
                    f"bytes {l}-{h-1}/{size}",
                )
                assert os.pwrite(f.fileno(), body, l) == len(body)

            get((0, 524288))
            spans = []
            with rio.open(tmp) as ds:
                assert ds.res == (1, 1)
                clip = ds.window(
                    *exp.transform_bounds(epsg, ds.crs, *p.buffer(75).bounds)
                )
                for (y, x), w in ds.block_windows(1):
                    if not rio.windows.intersect(w, clip):
                        continue
                    off = int(ds.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0)
                    length = int(ds.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0)
                    if length:
                        spans.append((off, off + length))
            if not spans:
                return
            ranges = []
            for l, h in sorted(spans):
                if (
                    ranges
                    and l - ranges[-1][1] < 20000
                    and h - ranges[-1][0] < 8 * 2**20
                ):
                    ranges[-1] = (ranges[-1][0], h)
                else:
                    ranges.append((l, h))
            print(file.name, len(ranges), sum(h - l for l, h in ranges), flush=True)
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(get, ranges))
        tmp.replace(file)

    prev.W = prev.rb.W = prev.a.e.WORK = W
    exp.setup()
    n.audit.guard = disk
    original = rio.open

    def local(path, *args, **kwargs):
        if str(path).startswith("/vsicurl/"):
            url = next(
                u for u in read(W / (c + ".json")) if path.endswith(u.split("/")[-1])
            )
            collect(url)
            path = folder / url.split("/")[-1]
        return original(path, *args, **kwargs)

    def jobs(path):
        if path == W / "jobs":
            return {c: job}
        return read(path)

    with patch.object(prev, "read", jobs), patch.object(rio, "open", local):
        prev.acquire()


def acquire():
    import shutil

    for c in ["MT-1", "MT-12", "MT-4", "MT-6", "MT-9"]:
        if (W / (c + ".info")).exists() or not (W / (c + ".json")).exists():
            continue
        if not read(W / (c + ".json")):
            continue
        rb.disk()
        try:
            window(c)
        except Exception as ex:
            print("pending", c, type(ex).__name__, flush=True)
        if (W / ("tiles-" + c)).exists():
            shutil.rmtree(W / ("tiles-" + c))


def replay_one(item):
    base, item = item
    idaho.b.W = n.WORK = base
    idaho.b.replay(item)


def replay():
    from multiprocessing import get_context

    (W / "results").mkdir(exist_ok=True)
    shapes = read(W / "shapes")
    q = {
        k: dict(v, county=v["grid"], extension=False)
        for k, v in read(W / "layouts").items()
        if v.get("grid") and (W / (v["grid"] + ".identity")).exists()
    }
    save(W / "plans", q)
    save(W / "shapes79", shapes)
    with get_context("spawn").Pool(3) as pool:
        list(
            pool.imap_unordered(
                replay_one,
                [
                    (W, (k, v, shapes[k]))
                    for k, v in q.items()
                    if not (W / "results" / k).exists()
                ],
            )
        )


def exposure():
    idaho.b.exposures()


def key(ids):
    return "+".join(sorted(i.split(":")[-1] for i in ids))


def us(name):
    return DATA / ("snowrecon_us_" + name)


def source(path):
    return str(path.relative_to(ROOT))


def inventory():
    rows = {}

    def add(ids, path, pr, state=None, county=None, label=None, rank=None, ret=None):
        k = key(ids)
        v = rows.setdefault(k, dict(lots=k.split("+"), refs=[], names=[], ranks=[]))
        if state:
            v["state"] = state
        if county:
            v["county"] = county
        if label and label not in v["names"]:
            v["names"].append(label)
        if rank:
            v["ranks"].append(rank)
        ref = f"#{pr} {source(path)}"
        if ref not in v["refs"]:
            v["refs"].append(ref)
        if ret is not None:
            v.setdefault("reported_returns_m", []).append(ret)
        return v

    for x in read(W / "rule")["sites"]:
        v = add(
            x["lots"],
            us("rule6.json"),
            411,
            x["state"],
            x["county"],
            x["id"],
            ret=x["return_m"],
        )
        v.update(
            comparison=x["aligned"],
            prior_lidar=x["lidar"],
            travel=x["travel_km"],
            land=x["resort"],
        )
    for x in read(us("lead_verdicts.json"))["sites"]:
        for alt in x["alternatives"]:
            add(
                alt["lots"],
                us("lead_verdicts.json"),
                395,
                x["state"],
                x["county"],
                ret=alt.get("return_m"),
            )["alternative_to"] = x["id"]
    for pr, p in [
        (454, US / "top5-dd/top5.json"),
        (461, US / "top5-pair/top5.json"),
        (547, ROOT / "scripts/rank82.cjs"),
    ]:
        for x in read(W / "ranks") if pr == 547 else read(p)["sites"]:
            i = x["id"]
            st = next(
                (
                    s
                    for s in ["MT", "UT", "WA", "ID", "NV", "WY", "AK", "OR"]
                    if s in i.split("-")
                ),
                None,
            )
            if not st:
                st = (
                    "MT"
                    if x["tab"]
                    in ("swmt", "bitterroot", "swan-bigbelt", "central-mt", "montana")
                    else (
                        "OR"
                        if i.startswith(("EOR", "WEC-41", "SC-41", "PNW-41"))
                        else "WA"
                    )
                )
            v = add(
                x["lots"], p, pr, st, label=i, rank=x["rank"] if pr == 547 else None
            )
            v["tab"] = x["tab"]
    for label, x in r2().items():
        add(
            [i["id"] for i in x["parcels"]],
            us("r2_dossiers") / (label + ".json"),
            "R2",
            x["state"],
            x["parcels"][0]["county"],
            label,
        )["shadow"] = label
    urls = {}
    for name, pr in [("neighbour_evidence", 406), ("blocks_ut_nv_id", 430)]:
        folder = us(name)
        adj = read(folder / "adjacency.json")["lots"]
        for i, row in adj.items():
            for j in [i] + [v["lot"] for v in row["neighbours"]]:
                urls[j] = row["url"]
        for x in read(folder / "scope.json")["sites"]:
            v = add(
                x["lots"], folder / "scope.json", pr, x["state"], x["county"], x["id"]
            )
            path = us("due_diligence") / (x["id"] + ".neighbours.json")
            if pr == 406 and path.exists():
                row = read(path)["neighbour_evidence"]
                v["best"] = row.get("best_measured")
                v["best_source"] = source(path)
            if pr == 430:
                v["best"] = read(folder / "sites.json")[x["id"]]["best"]
                v["best_source"] = source(folder / "sites.json")
        for k in read(folder / "layouts.json"):
            add(k.split("+"), folder / "layouts.json", pr)
    for x in read(us("block_meagher/plan.json")):
        add(x["lots"].split("+"), us("block_meagher/plan.json"), 416)
    p = US / "broadwater/audit.json"
    for x in read(p)["layouts"]:
        add(x["lots"], p, 414, "MT", "Broadwater", x["id"])
    for p in sorted((US / "fs-edge/mt-corners").glob("FSE*.json")):
        d = read(p)
        for k in d["layouts"]:
            add(k.split("+"), p, 431, "MT")
        add(d["parent_lots"], p, 431, "MT", label=p.stem)
    for pr, p in [
        (466, us("broadwater5/comparison.json")),
        (470, us("rank_broadwater_park/comparison.json")),
    ]:
        for x in ([read(p)] if pr == 466 else read(p)["sites"]):
            for k in x["layouts"]:
                add(k.split("+"), p, pr, "MT")
            if pr == 470:
                add(x["lots"], p, pr, "MT", label=x["id"]).update(
                    best=x["best"], best_source=source(p)
                )
    for k, v in rows.items():
        url = next((urls[i] for i in v["lots"] if i in urls), None)
        if url:
            state = (
                "MT"
                if url == a.URL["MT"]
                else next((name[:2] for name, u in n.w.URLS.items() if u == url), None)
            )
            if state:
                v.setdefault("state", state)
            if state == "UT":
                v.setdefault("county", url.split("/")[-3].split("_")[-1])
        if "state" not in v and re.fullmatch("[0-9]{17}", v["lots"][0]):
            v["state"] = "MT"
        if "state" not in v and re.fullmatch("[0-9]{7}", v["lots"][0]):
            v["state"] = "NV"
    print(
        len(rows),
        Counter(v.get("state") for v in rows.values()),
        [k for k, v in rows.items() if "state" not in v][:5],
    )
    save(W / "inventory", rows)
    save(W / "urls", urls)


def decks():
    rows = read(W / "inventory")
    needed = {name: k for k, v in rows.items() for name in v["names"]}
    geo = {}
    for path in sorted(
        set(
            [
                *n.audit.deck_files(),
                *US.glob("fs-edge/*.json"),
                *US.glob("owner-blocks/**/layouts.json"),
                *US.glob("owner-blocks/gaps/*.json"),
                *US.glob("owner-windows/layouts.json"),
                *US.glob("r2-shadow/*.json"),
            ]
        )
    ):
        if not path.exists():
            continue
        d = read(path)
        if not isinstance(d, dict):
            continue
        for x in d.get("rows", []) + d.get("improvements", []):
            if not isinstance(x, dict) or not x.get("geometry"):
                continue
            k = needed.get(x.get("snowrecon_id")) or needed.get(
                x.get("profile_data", {}).get("id")
            )
            if k:
                geo[k] = dict(source=source(path), geometry=x["geometry"])
    print(
        "decks",
        len(geo),
        Counter(v.get("tab") for k, v in rows.items() if k not in geo and v["names"]),
        flush=True,
    )
    save(W / "decks", geo)


def parcels():
    rows = read(W / "inventory")
    urls = read(W / "urls")
    jobs = defaultdict(set)
    for k, v in rows.items():
        if v.get("state") == "MT":
            jobs["MT"].update(v["lots"])
        elif v.get("state") in ("UT", "NV", "WA", "ID") and not v.get("shadow"):
            for i in v["lots"]:
                name = next(
                    (name for name, u in n.w.URLS.items() if u == urls.get(i)), None
                )
                if name:
                    jobs[name].add(i)

    def fetch(task):
        name, ids = task
        url = a.URL["MT"] if name == "MT" else n.w.URLS[name]
        field = "PARCELID" if name == "MT" else n.w.KEYS.get(name, "PARCEL_ID")
        try:
            data = idaho.m.post(
                url,
                where=field + " IN (" + ",".join(map(repr, ids)) + ")",
                outFields=field,
                f="geojson",
                outSR=4326,
                geometryPrecision=9,
            )
            items = defaultdict(list)
            for f in data["features"]:
                i = str(f["properties"][field]).strip()
                if i in ids and f.get("geometry"):
                    items[i].append(f["geometry"])
            print(name, len(items), len(ids), flush=True)
            return {
                k: dict(source=url, geometry=v[0])
                for k, v in items.items()
                if len(v) == 1
            }
        except Exception as ex:
            print(name, type(ex).__name__, flush=True)
            return {}

    results = {}
    with ThreadPoolExecutor(5) as pool:
        for g in pool.map(
            fetch,
            [
                (name, ids)
                for name, items in jobs.items()
                for ids in a.chunks(sorted(items), 70)
            ],
        ):
            results.update(g)
    save(W / "parcelgeo", results)


def scope(v):
    s = v["state"]
    c = v.get("county", "")
    names = " ".join(v["names"])
    if s in ("WY", "OR"):
        return "UsaA • interior WY / EOR"
    if (
        s == "ID"
        and c in ("Benewah", "Shoshone")
        and any(i in names for i in ("Benewah", "Shoshone"))
    ):
        return "#592 • final dossiers"
    if (
        s in ("AK", "ID")
        or c == "Ravalli"
        or "BR-" in names
        or (s == "MT" and any(i.startswith("13") for i in v["lots"]))
    ):
        return "UsaC • Ravalli / BR / Idaho windows / AK"
    if (
        "16-014-0002" in v["lots"]
        or (s == "UT" and v.get("M1") == "discretion_with_steep_review")
        or (s == "NV" and ("8340014" in v["lots"] or "Humboldt" in c + names))
    ):
        return "UsaD • Cache / Utah M1 / East Humboldt"
    if set(v["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    } or (157 in v["ranks"] and "Adams" in c):
        return "Edmund batch"
    return "B"


def floors():
    rows = read(W / "inventory")
    geo = read(W / "parcelgeo")
    deck = read(W / "decks")
    for name in ("NV", "UT-Weber"):
        fieldname = n.w.KEYS.get(name, "PARCEL_ID")
        pieces = defaultdict(list)
        ids = sorted(
            {
                i
                for k, v in rows.items()
                if k not in deck
                and (v["state"] == "NV" if name == "NV" else v.get("county") == "Weber")
                and scope(v) == "B"
                for i in v["lots"]
                if i not in geo
            }
        )
        if not ids:
            continue
        if len(ids) > 70:
            raise ValueError("check parcel source")
        result = idaho.m.post(
            n.w.URLS[name],
            where=fieldname + " IN (" + ",".join(map(repr, ids)) + ")",
            outFields=fieldname,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )
        for x in result["features"]:
            pieces[x["properties"][fieldname]].append(sh.geometry.shape(x["geometry"]))
        for i, parts in pieces.items():
            geo[i] = dict(
                source=n.w.URLS[name], geometry=sh.geometry.mapping(sh.union_all(parts))
            )
    results = {}
    todo = []
    delegated_m1 = {
        str(i).split("|")[-1]
        for x in read(DATA / "gate76d/comparison.json")["records"]
        if x["new"] == "discretion_with_steep_review"
        for i in x["path"]
        if str(i).split("|")[-1] in rows
        and rows[str(i).split("|")[-1]]["state"] == "UT"
    }
    for k, v in rows.items():
        if scope(v) != "B" or 157 in v["ranks"] or k in delegated_m1:
            continue
        if all(i in geo for i in v["lots"]):
            g = sh.union_all(
                [
                    sh.make_valid(sh.geometry.shape(geo[i]["geometry"]))
                    for i in v["lots"]
                ]
            )
            src = geo[v["lots"][0]]["source"]
        elif k in deck:
            g = sh.geometry.shape(deck[k]["geometry"])
            src = deck[k]["source"]
        else:
            continue
        if g.is_empty or not g.area:
            continue
        f = gate.site_fit(g)
        results[k] = dict(
            fit={i: f[i] for i in ["n", "r2", "floor_m", "status"]}, source=src
        )
        if not v.get("travel"):
            todo.append([k, None, None, sh.geometry.mapping(g)])
    save(W / "floors", results)
    print("fitted", len(results), flush=True)
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", todo)]
    )
    save(W / "access", {k: n.travel(data, k) for k, _, _, _ in todo})


def evidence():
    led = read(W / "ledger")
    checks = read(W / "check10")
    for v in checks.values():
        if "operator_match_exact" in v:
            v["operating_name_hit"] = v.pop("operator_match_exact")
    travel = read(W / "travel")
    rows = read(W / "layouts")
    exp = read(W / "exposure") if (W / "exposure").exists() else {}
    grids = {}
    for k, v in rows.items():
        ids = v["objects"]
        assert len(set(led[i]["block"] for i in ids)) == 1 and len(ids) <= 3
        v.update(
            travel_km=travel[k],
            land=next(
                (
                    checks[i]["land"]
                    for i in v["lots"]
                    if checks[i]["land"] == gate.EXCLUDED
                ),
                "unresolved",
            ),
            recorded_class=sorted(set(led[i]["recorded_class"] for i in ids)),
            forest_gap_m=min(
                (
                    led[i]["sma_forest_m"]
                    for i in ids
                    if led[i]["sma_forest_m"] is not None
                ),
                default=None,
            ),
        )
        path = W / "results" / k
        if not path.exists():
            v["decision"] = (
                v["fit"]["status"] if v["fit"]["status"] != "qualified" else v["reason"]
            )
            continue
        c = v["grid"]
        if c not in grids:
            tests = read(W / (c + ".identity"))
            info = read(W / (c + ".info"))
            assert (
                tests
                and all(
                    t["resolution_m"] == 1 and t["different"] == 0 and t["valid"]
                    for t in tests
                )
                and not info["missing"]
            )
            grids[c] = dict(tests=tests, info=info)
        r = read(path)
        assert not r["missing"]
        v.update(
            decision=gate.decision(
                raw_inputs(r),
                v["fit"],
                native_verified=True,
                lots=[led[i]["sources"] for i in ids],
                cat_clear=r["cat_clear"],
                descent_clear=r["return_line_clear"],
                land=v["land"],
            ),
            reason="measured",
            return_line=r["line"],
            exposure=exp.get(k),
            under_150_m=150 - r["return_m"],
            measurement={i: x for i, x in r.items() if i not in ("status", "line")},
            shape=f"Sweet Grass reference 482.558837890625 m return. This layout has {r['vertical_m']} m above floor, {r['return_m']} m return. Road gap of {r['road_m']} m. See steep share and both routes. No score change.",
        )
    print(Counter(v["decision"] for v in rows.values()), flush=True)
    return dict(
        layouts=rows,
        ledger=led,
        checks=checks,
        grids=grids,
        roots=read(W / "sources"),
        handoff={
            x: "unknown"
            for x in (
                "legal_access",
                "deed_limits",
                "swap",
                "conservation_easement",
                "winter_service",
                "sale",
                "affiliation",
            )
        },
    )


def resort_last(rows):
    for v in rows.values():
        if v.get("land") == "operating resort or private club land":
            v["land"] = gate.EXCLUDED
            v["exclusion"] = (
                "Includes a Yellowstone Club control parcel."
                if set(v["lots"]).intersection(idaho.YC)
                else "The #411 land screen identifies this Madison pair as operating resort or private club land."
            )
    return dict(sorted(rows.items(), key=lambda kv: kv[1].get("land") == gate.EXCLUDED))


def audit():
    rows = read(W / "inventory")
    own = read(W / "floors")
    acc = read(W / "access")
    final = {
        x["key"] for x in read(US / "discretion-id/evidence.json")["sites"].values()
    }
    claims = read(us("lidar_claims.json"))
    access = read(ROOT / "docs/snowrecon_access.json")
    for name in ("neighbour_evidence", "blocks_ut_nv_id"):
        for k, v in read(us(name + "/travel.json")).items():
            acc.setdefault(k, v)
    for x in read(W / "rule")["sites"]:
        rows[key(x["lots"])].setdefault("comparisons", []).append(
            {
                i: x[i]
                for i in [
                    "id",
                    "aligned",
                    "lidar",
                    "return_m",
                    "both_clear",
                    "shortfall",
                    "resort",
                ]
            }
        )
    for k, v in rows.items():
        if not v.get("travel") and k not in acc:
            i = next((i for i in v["names"] if i in access["plots"]), None)
            if i:
                acc[k] = n.travel(access, i)
    for x in read(US / "discretion-id/evidence.json")["sites"].values():
        acc[x["key"]] = x["travel"]
    byname = {i: k for k, v in rows.items() for i in v["names"]}
    for c, x in read(US / "discretion-id/evidence.json")["sites"].items():
        rows.setdefault(
            x["key"],
            dict(
                lots=x["lots"],
                refs=["#592 docs/snowrecon_us/discretion-id/evidence.json"],
                names=[c],
                state="ID",
                county=c,
                ranks=[],
                reported_returns_m=[x["return_m"]],
                travel=x["travel"],
            ),
        )
    for k, v in rows.items():
        if k in acc and acc[k]:
            v["travel"] = acc[k]
        if k in own:
            v.update(own[k])
        v["cells"] = {}
        if k in claims:
            v["claim_ref"] = claims[k]["status"]
            if v["claim_ref"] in (
                "confirmed",
                "confirmed_with_steep_review",
                "measured",
                "fails_on_lidar",
                "weakened",
            ):
                v["cells"]["R6"] = "done • " + claims[k]["source"]

    def done(v, c, s):
        v["cells"][c] = "done • " + s

    def record(k, x, p, f=None):
        if k not in rows:
            return
        v = rows[k]
        if x.get("travel_km"):
            v["travel"] = x["travel_km"]
        if x.get("return_m") is None:
            return
        done(v, "R5", source(p))
        v["return_m"] = x["return_m"]
        if x.get("status") == "measured":
            done(v, "R6", source(p))
            if f is not None:
                v["earlier_floor_m"] = float(f)
            if x.get("gates") and "cat_clear" in x and "return_clear" in x:
                failed = {i for i, g in x["gates"].items() if g["pass"] is False}
                if (
                    "steep" not in failed
                    or not x["cat_clear"]
                    or not x["return_clear"]
                    or len(failed) != 2
                ):
                    v["historic_M1"] = "outside M1"
                else:
                    v["historic_M1"] = "check discretion margin"
                v["historic_ref"] = source(p)

    for name in ["neighbour_evidence", "blocks_ut_nv_id"]:
        folder = us(name)
        p = folder / "adjacency.json"
        adj = read(p)["lots"]
        for k, v in rows.items():
            if all(
                i in adj and all("contact" in u for u in adj[i]["neighbours"])
                for i in v["lots"]
            ):
                done(v, "R1", source(p))
        p = folder / "layouts.json"
        for k, x in read(p).items():
            for f, m in x["fits"].items():
                record(k, m, p, f)
    p = us("block_meagher/retries.json")
    for x in read(p):
        record(x["lots"], x["result"], p, x["floor_m"])
    p = us("ut_blocks_finish/layouts.json")
    for group in read(p).values():
        for k, x in group.items():
            record(k, x, p)
    p = US / "broadwater/audit.json"
    for x in read(p)["layouts"]:
        record(key(x["lots"]), x["measurement"], p, x["floor_m"])
    for p in [
        us("broadwater5/comparison.json"),
        us("rank_broadwater_park/comparison.json"),
        *sorted((US / "fs-edge/mt-corners").glob("FSE*.json")),
    ]:
        d = read(p)
        for x in d.get("sites", [d]):
            for k, m in x["layouts"].items():
                record(k, m, p, x.get("floor_m"))
                if k in rows and x.get("highest_edge_lot"):
                    done(rows[k], "R2", source(p))
            if "parent_lots" in x:
                v = rows[key(x["parent_lots"])]
                done(v, "R1", source(p))
                if x.get("highest_edge_lot"):
                    done(v, "R2", source(p))
    p = us("exposure/measurements.json")
    d = read(p)
    for k, m in [(byname.get(i), m) for i, m in d["sites"].items()] + [
        (k, m) for g in d["alternatives"].values() for k, m in g.items()
    ]:
        if k in rows and m.get("status") == "computed":
            done(rows[k], "R4", source(p))
    for p in sorted(DATA.glob("snowrecon_us_rank*/sites.json")):
        for i, x in read(p).items():
            if i not in byname:
                continue
            k = byname[i]
            v = rows[k]
            if x.get("lots") and key(x["lots"]) != k:
                continue
            v["refs"].append(source(p))
            if x.get("getting_there_km"):
                v["travel"] = x["getting_there_km"]
            record(k, x, p)
    for x in read(DATA / "gate76d/comparison.json")["records"]:
        for i in x["path"]:
            k = str(i).split("|")[-1]
            if k in rows:
                rows[k]["M1"] = x["new"]
    for p in sorted(DATA.glob("snowrecon_us_rank_mt*/*.json")):
        if not p.stem.isdigit():
            continue
        x = read(p)
        if (
            isinstance(x, dict)
            and x.get("ledger")
            and x.get("roots")
            and key(x["roots"]) in rows
        ):
            done(rows[key(x["roots"])], "R1", source(p))
    e = evidence()
    e["corners"] = read(W / "corners")
    for i, x in e["roots"].items():
        v = rows[key(x["lots"])]
        done(v, "R1", "blocks.json • roots/" + i)
        v["grouping"] = "mixed" if len(set(x["blocks"])) > 1 else "same block"
        v.update(fit=x["fit"], source="blocks.json • roots/" + i)
    for i, x in e["layouts"].items():
        k = key(x["lots"])
        if k not in rows:
            continue
        v = rows[k]
        src = "blocks.json • layouts/" + i
        v.update(fit=x["fit"], source=src, travel=x["travel_km"])
        done(v, "R1", src)
        if all(j in e["corners"] for j in x["objects"]):
            done(v, "R2", src + " + corners")
        if "measurement" in x:
            done(v, "R6", src)
            done(v, "R5", src)
            v.update(return_m=x["measurement"]["return_m"], M1=x["decision"])
            if x["exposure"] is not None:
                done(v, "R4", src)
    gaps = dict(
        R1="contact ledger incomplete",
        R2="same-block high corner unverified",
        R6="no verified exact 1 m replay",
        R4="steep share, run or exposure missing",
        S4="exact footprint unavailable",
        R5="no exact return measured",
        M1="missing eligible gate and route replay",
    )
    for k, v in rows.items():
        v["scope"] = (
            "#592 • final dossiers"
            if k in final
            else "Edmund batch" if 157 in v["ranks"] else scope(v)
        )
        if v.get("historic_M1") == "outside M1":
            done(v, "M1", v["historic_ref"] + " (historical gates only)")
        if "M1" in v:
            done(
                v,
                "M1",
                (
                    v["source"]
                    if str(v.get("source")).startswith("blocks.json")
                    and "measurement"
                    in e["layouts"].get(v["source"].split("/")[-1], {})
                    else "data/gate76d/comparison.json"
                ),
            )
        if "fit" in v:
            done(v, "S4", v["source"])
            if "earlier_floor_m" in v and v["fit"]["floor_m"] is not None:
                v["floor_change_m"] = v["fit"]["floor_m"] - v["earlier_floor_m"]
        if v.get("floor_change_m") and not str(v.get("source")).startswith(
            "blocks.json"
        ):
            v["replay_status"] = (
                "Historical measurement only. Re-evaluate gates at the revised floor before reliance."
            )
        if "reported_returns_m" in v and "return_m" not in v:
            v["return_m"] = v["reported_returns_m"][0]
            done(v, "R5", v["refs"][0])
        if "return_m" in v:
            v["under_150_m"] = 150 - v["return_m"]
        for c, why in gaps.items():
            v["cells"].setdefault(c, "gap • " + why + " • " + v["refs"][0])
    deck = read(W / "decks")
    missing = [
        [k, None, None, deck[k]["geometry"]]
        for k, v in rows.items()
        if not v.get("travel") and k in deck
    ]
    if missing:
        data = n.access.build(
            Path.home() / ".cache/snowrecon/story/access", [("cited", missing)]
        )
        for k, _, _, _ in missing:
            rows[k]["travel"] = n.travel(data, k)
    if "" in rows:
        missing = rows.pop("")
        assert missing["names"] == ["MT-U08"]
        missing.update(lots=[], reason="No parcel labels in the frozen rank replay")
        rows["MT-U08"] = missing
    measured_cells = {k: v["cells"]["R6"] for k, v in rows.items()}
    for k, v in rows.items():
        best = v.get("best")
        if best:
            v["best_lidar"] = dict(
                lots=best, cell=measured_cells[best], source=v["best_source"]
            )
            v["cells"]["R6"] = measured_cells[best] + " • best " + best
    print(
        Counter(v["scope"] for v in rows.values()),
        Counter(
            c
            for v in rows.values()
            for c, s in v["cells"].items()
            if s.startswith("done")
        ),
    )
    save(DOC / "blocks.json", e)
    save(DOC / "audit.json", resort_last(rows))


def raw_inputs(r):
    g = r["gates"]
    x = dict(
        road_m=r["road_m"],
        steep_sustained=r["steep_max_run_m"] >= gate.rt.terrain.SUSTAINED_M,
        return_15_25_m=r["return_m"],
        transport=bool(g["transport"]["value"]),
        vert_above_floor_m=r["vertical_m"],
        ski_ac_above_floor=g["floor"]["ski_ac"],
        models={gate.us.CFG["active"]: dict(days_without_refill=r["days"])},
    )
    if "vertical" in g:
        x["drop"] = g["vertical"]["value"]
    assert gate.us.evaluate(x)["gates"] == g
    return x


r = prev.b.r
BASE = W


def central():
    global W
    assert (DOC / "audit.json").exists()
    W = BASE / "central"
    init()
    r.OUT = W


def schedule():
    import fiona

    r.schedule()
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as data:
        counties = {
            x["properties"]["NAME"]: transform(
                edge.xy, sh.geometry.shape(x["geometry"])
            )
            for x in data
            if x["properties"]["STATEFP"] == "30"
        }
    groups = [
        ("Crazy", ["Sweet Grass", "Park", "Meagher"]),
        (
            "Castle / Little Belt / Big Snowy / Highwood",
            ["Judith Basin", "Fergus", "Wheatland", "Cascade", "Chouteau"],
        ),
        ("Absaroka-Beartooth", ["Stillwater", "Carbon"]),
        (
            "Southwest",
            [
                "Gallatin",
                "Madison",
                "Beaverhead",
                "Deer Lodge",
                "Granite",
                "Silver Bow",
                "Jefferson",
            ],
        ),
        ("Front", ["Lewis and Clark", "Teton", "Pondera"]),
    ]
    skip = {"Ravalli", "Lincoln", "Sanders", "Mineral", "Missoula", "Flathead"}
    old = set(read(us("gate74/coverage.json"))["windows"])
    region = sh.from_wkb(read(W / "MT.region")["region"])
    sh.prepare(region)
    tasks = {}
    total = prior = excluded = 0
    for k, tiles in read(W / "schedule").items():
        x, y = map(int, k.split("_"))
        box = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
        if not region.intersects(box):
            continue
        total += 1
        if k in old:
            prior += 1
            continue
        hits = [c for c, g in counties.items() if box.intersects(g)]
        if skip.intersection(hits):
            excluded += 1
            continue
        c = max(hits, key=lambda c: box.intersection(counties[c]).area)
        label = next((g for g, cs in groups if c in cs), "Other MT")
        lon, lat = transform(edge.ll, box.centroid).coords[0]
        if c == "Meagher" and lat > 46.45:
            label = groups[1][0]
        if c == "Park" and lat < 45.65:
            label = groups[2][0]
        tasks[k] = dict(group=label, county=c, tiles=tiles)
    save(W / "target", dict(total=total, prior=prior, excluded=excluded, tasks=tasks))
    print(total, prior, excluded, len(tasks), flush=True)


def terrain():
    import requests, rasterio

    for tile in ["n47w111", "n47w110", "n46w110", "n48w111", "n48w110", "n48w112"]:
        file = r.source(tile)
        if file.exists():
            continue
        rb.disk()
        url = edge.mt.AWS + tile + "/" + file.name
        h = requests.head(url, timeout=45)
        h.raise_for_status()
        size = int(h.headers["Content-Length"])
        if size + int((W / "bytes").read_text()) > 2**31 - 30000000:
            break
        print(tile, size, flush=True)
        tmp = file.with_suffix(".part")
        tmp.touch()

        def get(off):
            import os

            rb.disk()
            end = min(off + 10 * 2**20, size)
            for attempt in range(3):
                try:
                    n.locked_reserve(end - off)
                    with requests.get(
                        url,
                        headers={"Range": f"bytes={off}-{end-1}"},
                        timeout=70,
                        stream=True,
                    ) as resp:
                        assert (
                            resp.status_code == 206
                            and resp.headers["Content-Range"]
                            == f"bytes {off}-{end-1}/{size}"
                        )
                        b = resp.content
                        with tmp.open("rb+") as f:
                            assert os.pwrite(f.fileno(), b, off) == end - off
                    return
                except requests.RequestException:
                    if attempt == 2:
                        raise

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(get, range(0, size, 10 * 2**20)))
        with rasterio.open(tmp) as ds:
            assert ds.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        tmp.replace(file)


def scan():
    from multiprocessing import get_context

    subprocess.run(
        [
            "clang++",
            "-isysroot",
            "/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk",
            "-std=c++17",
            "-O3",
            "-shared",
            "-fPIC",
            "scripts/snowrecon_gate74.cpp",
            "-o",
            str(W / "scan.so"),
        ],
        check=True,
    )
    tasks = read(W / "target")["tasks"]
    jobs = [
        (k, v["tiles"])
        for k, v in tasks.items()
        if all(r.source(t).exists() for t in v["tiles"])
    ]
    print(len(jobs), flush=True)
    with get_context("forkserver").Pool(3, initializer=setup) as pool:
        list(pool.imap_unordered(r.scan, jobs))


def setup():
    r.W = BASE / "central"
    r.setup()


def public_edges():
    _, _, g, c = edge.pyogrio.raw.read(
        f"/vsizip/{edge.mt.CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Mang_Name"],
    )
    return sh.STRtree(sh.get_parts(sh.from_wkb(g[np.isin(c[0], ["USFS", "BLM"])])))


def corners():
    import rasterio as rio

    tree = public_edges()
    led = read(W / "ledger")
    jobs = read(W / "jobs")
    out = {}
    for k, v in read(W / "layouts").items():
        if not (W / "results" / k).exists():
            continue
        c = v["grid"]
        for i in v["objects"]:
            if i in out:
                continue
            p = sh.from_wkb(a.land("MT", i)["private"])
            gap = p.distance(tree.geometries[tree.nearest(p)])
            row = out[i] = dict(pad_federal_m=gap)
            if gap > 5:
                continue
            region = a.clip(tree, p)
            project = n.w.projector(jobs[c]["lon"])[0]
            poly = transform(project, transform(edge.ll, p))
            band = (
                transform(project, transform(edge.ll, region))
                .buffer(5)
                .intersection(poly)
            )
            if band.is_empty:
                continue
            z, t, _ = idaho.b.grid(c)
            w = (
                rio.windows.from_bounds(*poly.bounds, transform=t)
                .round_offsets()
                .round_lengths()
            )
            sub = z[w.toslices()]
            m = n.audit.geometry_mask(
                [band], sub.shape, rio.windows.transform(w, t), invert=True
            ) & np.isfinite(sub)
            row.update(
                grid=c,
                edge_cells=int(m.sum()),
                high_m=float(sub[m].max()) if m.any() else None,
            )
    save(W / "corners", out)


def queue():
    target = read(W / "target")["tasks"]
    paths = []
    windows = {}
    ratio = r.CAL["corridor"]["calibration"]
    for path in sorted((W / "windows").iterdir()):
        d = read(path)
        start = len(paths)
        for x in d["paths"]:
            if x["state"] != "MT":
                continue
            x.update(
                group=target[path.name]["group"], rank_m=x["drop_m"] * ratio["median"]
            )
            paths.append(x)
        windows[path.name] = dict(cells=d["cells"], kept=len(paths) - start)
    paths.sort(key=lambda x: -x["rank_m"])
    print(len(paths), len(windows), flush=True)
    save(W / "screened", windows)
    if not paths:
        return
    tree = public_edges()
    _, pub = a.surfaces("MT")
    pts = []
    for v in paths:
        x, y = map(int, v["id"].split(".")[0].split("_"))
        i = v["line"][-1]
        pts.append(
            (x * 12000 - 2995 + 10 * (i % 1800), y * 12000 + 14995 - 10 * (i // 1800))
        )
    pts = sh.points(pts)
    on = set(pub.query(pts, predicate="covered_by")[0])
    selected = {}
    counts = Counter()
    for j, v in enumerate(paths):
        p = pts[j]
        cell = (p.x // 1000, p.y // 1000)
        if j in on:
            why = "public base"
        else:
            gap = p.distance(tree.geometries[tree.nearest(p)])
            v["pad_federal_m"] = gap
            if gap > 1000:
                why = "outside 1 km endpoint shortlist"
            elif cell in selected:
                why = "higher ranked in km cell"
            else:
                why = "parcel query"
                selected[cell] = prev.b.feature(v.copy())
        v["triage"] = why
        counts[why] += 1
    print(counts, flush=True)
    with gzip.GzipFile(str(OUT / "paths.jsonl.gz"), "wb", mtime=0) as f:
        for v in paths:
            f.write((json.dumps(v, separators=(",", ":")) + "\n").encode())
    save(W / "pool", list(selected.values()))


def query():
    def one(f):
        try:
            r.lot_check(f)
        except Exception as e:
            print(type(e).__name__, flush=True)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, read(W / "pool")))


def anchors():
    selected = {}
    tree = public_edges()
    checks = {}
    for f in read(W / "pool"):
        k = f["properties"]["id"]
        file = W / "checks" / k
        if not file.exists():
            checks[k] = dict(reason="pending_retry gis.dnrc.mt.gov")
            continue
        d = checks[k] = read(file)
        for i, v in d["parcels"].items():
            if "geometry" not in v:
                continue
            q = sh.from_wkb(v.pop("geometry"))
            gap = v["pad_federal_m"] = q.distance(tree.geometries[tree.nearest(q)])
            if gap > 5:
                v["reason"] = "outside 5 m federal edge"
            elif v["pid"] in selected:
                v["reason"] = "same parcel as " + selected[v["pid"]]
            else:
                selected[v["pid"]] = k
    print(len(selected), flush=True)
    save(W / "intersections", checks)
    save(W / "selected", selected)
    if selected:
        with patch.object(
            prev, "scope", lambda: {"MT-" + i: [i] for i in selected}
        ), patch.object(prev, "ladder", lambda f: {}):
            prev.roots()


def field():
    global W
    W = BASE / "field"
    init()
    r.OUT = W
    import shutil

    for name in [
        "pool",
        "selected",
        "intersections",
        "active",
        "base",
        "sources",
        "MT.geo",
        "WY.geo",
    ]:
        if not (W / name).exists():
            shutil.copy(BASE / "central" / name, W / name)
    for path in (BASE / "central/MT.work").glob("*.ring"):
        if not (W / "MT.work" / path.name).exists():
            shutil.copy(path, W / "MT.work" / path.name)


def second():
    target = BASE / "central"
    for name in ["pool", "intersections", "selected", "base", "sources"]:
        save(W / name, read(target / name))
    extend()


def select():
    import shutil

    tree = public_edges()
    led = read(W / "ledger")
    jobs = {}
    for i, x in led.items():
        p = sh.from_wkb(a.land("MT", i)["private"])
        x["pad_federal_m"] = (
            float(p.distance(tree.geometries[tree.nearest(p)]))
            if not p.is_empty
            else None
        )
    save(W / "ledger", led)
    rows = read(W / "layouts")
    shapes = read(W / "shapes")
    if not (W / "check10").exists():
        resort([x["pid"] for x in led.values()], "check10")
    checks = read(W / "check10")
    ranking = {
        f["properties"]["id"]: f["properties"]["rank_m"] for f in read(W / "pool")
    }
    roots = {i: ranking[k] for i, k in read(W / "selected").items()}
    for k, v in rows.items():
        v["rank_m"] = max(roots.get(i, 0) for i in v["lots"])
        if any(checks[i]["land"] == gate.EXCLUDED for i in v["lots"]):
            v["reason"] = gate.EXCLUDED
        elif not v["boundary_ok"]:
            v["reason"] = "boundary review"
        elif not any(
            led[i]["pad_federal_m"] is not None
            and led[i]["pad_federal_m"] <= 5
            and led[i]["sma_forest_m"] is not None
            and led[i]["sma_forest_m"] <= 5
            for i in v["objects"]
        ):
            v["reason"] = "no dual-source federal edge within 5 m"
        elif v["fit"]["status"] != "qualified":
            v["reason"] = v["fit"]["status"]
    order = sorted(rows, key=lambda k: (-rows[k]["rank_m"], -len(rows[k]["lots"]), k))
    eligible = [k for k in order if rows[k]["reason"] == "queued"]
    first = {}
    for k in eligible:
        first.setdefault(rows[k]["block"], k)
    selected = list(dict.fromkeys([*first.values(), *eligible]))[:15]
    print(
        len(rows),
        Counter(x["reason"] for x in rows.values()),
        len(selected),
        flush=True,
    )
    for k in eligible:
        if k not in selected:
            rows[k]["reason"] = "outside 15 layout limit"
            continue
        rows[k]["grid"] = k
        jobs[k] = n.row(k, sh.geometry.shape(shapes[k]))
    # Keep completed identity checks. Share one native grid for overlapping layouts.
    shared = defaultdict(list)
    for k in list(jobs):
        if (W / (k + ".identity")).exists():
            continue
        shared[rows[k]["block"]].append(k)
    for group in shared.values():
        if len(group) < 2:
            continue
        c = group[0] + "-union"
        jobs[c] = n.row(c, sh.union_all([sh.geometry.shape(shapes[k]) for k in group]))
        urls = set()
        for k in group:
            jobs.pop(k)
            rows[k]["grid"] = c
            if (W / (k + ".json")).exists():
                urls.update(read(W / (k + ".json")))
        if urls and all((W / (k + ".json")).exists() for k in group):
            save(W / (c + ".json"), sorted(urls))
    save(W / "jobs", jobs)
    save(W / "layouts", rows)
    a.e.setup()
    n.audit.guard = rb.disk
    for k, job in jobs.items():
        if (W / (k + ".identity")).exists():
            continue
        members = [v for v in rows.values() if v.get("grid") == k]

        def hold(reason):
            for v in members:
                v["reason"] = reason
                v.pop("grid", None)

        try:
            n.audit.metadata(job)
            urls = read(W / (k + ".json"))
            print(k, urls, flush=True)
            if not urls or any(
                re.search(r"QL2|Phase[_ ]?6", url, re.I) for url in urls
            ):
                hold("no USGS 1 m products" if not urls else "pending two controls")
                continue
            window(k)
            if (
                not (W / (k + ".identity")).exists()
                or read(W / (k + ".info"))["missing"]
            ):
                hold("incomplete native coverage")
        except Exception as ex:
            print(k, type(ex).__name__, flush=True)
            hold("pending_retry USGS " + type(ex).__name__)
        finally:
            if (W / ("tiles-" + k)).exists():
                shutil.rmtree(W / ("tiles-" + k))
            save(W / "layouts", rows)


def publish():
    d = evidence()
    d["missing_grids"] = {
        k: read(W / (k + ".info"))
        for k, v in d["layouts"].items()
        if v["reason"] == "incomplete native coverage"
    }
    d["empty_after_clipping"] = read(W / "empty")
    d["corners"] = read(W / "corners")
    central_dir = BASE / "central"
    target = read(central_dir / "target")
    windows = read(central_dir / "screened")
    groups = defaultdict(Counter)
    for k, v in target["tasks"].items():
        g = groups[v["group"]]
        g["scheduled"] += 1
        if k in windows:
            v.update(windows[k])
            g["windows"] += 1
            g["kept"] += v["kept"]
        else:
            v["reason"] = "terrain budget — missing complete buffered tile set"
    save(OUT / "windows.json", target["tasks"])
    paths = {f["properties"]["id"]: f["properties"] for f in read(W / "pool")}
    for i, k in read(W / "selected").items():
        group = paths[k]["group"]
        groups[group]["private"] += 1
        d["roots"]["MT-" + i].update(corridor=k, group=group)
    for k, v in d["layouts"].items():
        group = v["group"] = d["roots"][v["site"]]["group"]
        groups[group]["blocks"] += 1
        if "measurement" in v:
            groups[group]["measured"] += 1
        elif v["reason"] != "queued":
            v["decision"] = v["reason"]
        if v["land"] == gate.EXCLUDED:
            assert "measurement" not in v
            v["decision"] = v["land"]
            v["exclusion"] = (
                "Operating ski-area overlap on at least one lot (OpenSkiMap)."
            )
    d["layouts"] = dict(
        sorted(
            d["layouts"].items(),
            key=lambda kv: (
                kv[1]["land"] == gate.EXCLUDED,
                "measurement" not in kv[1],
                -kv[1]["rank_m"],
            ),
        )
    )
    d.update(
        groups=groups,
        total=target["total"],
        prior=target["prior"],
        screened=len(windows),
        pending=len(target["tasks"]) - len(windows),
        excluded=target["excluded"],
        parcels=read(W / "intersections"),
    )
    d["near"] = {
        k: v["fit"]
        for k, v in d["layouts"].items()
        if v["fit"]["status"] == "floor_near_miss"
    }
    d["scope"] = [
        "UsaA • EOR and interior Wyoming",
        "UsaC • Ravalli, BR, Idaho windows, Alaska",
        "UsaD • Utah M1, Cache 16-014-0002, East Humboldt",
        "Final • Shoshone and Benewah #592, Sweet Grass Rule 10 and Adams 157 in Edmund batch",
        "Excluded western counties • Ravalli, Lincoln, Sanders, Mineral, Missoula, Flathead",
    ]
    cal = r.CAL
    controls = read(BASE / "madison")
    d["benchmark"] = dict(
        group="Crazy",
        status="already cited #567",
        source="docs/snowrecon_us/gate74/calibration.json",
        lots=cal["ranking"][0]["lots"],
        floor_m=cal["corridor"]["fit"]["floor_m"],
        line=cal["corridor"]["line"],
        return_m=cal["lidar"]["inputs"]["return_15_25_m"],
        vertical_m=cal["lidar"]["inputs"]["vert_above_floor_m"],
        decision=cal["ranking"][0]["result"],
        controls=[
            dict(lot=i, land=x["land"])
            for i, x in sorted(
                controls.items(), key=lambda kv: kv[1]["land"] == gate.EXCLUDED
            )
        ],
    )
    d["operating"] = dict(
        source="OpenSkiMap",
        sha256=read(idaho.b.OUT / "audit.json")["pins"]["ski_areas"],
        operating=sorted(
            i
            for i, p in idaho.maps()
            if re.search(
                "big sky|yellowstone club|moonlight|bridger bowl|red lodge|showdown|great divide|discovery|maverick|teton pass",
                i or "",
                re.I,
            )
        ),
        moonlight="No separate operating record found. Affiliation unresolved.",
    )
    d["module"] = idaho.blob(gate.__file__)
    d["runs"] = {}
    for name, path in [("audit", BASE), ("terrain", central_dir), ("field", W)]:
        samples = [
            int(i)
            for f in ("disk", "free")
            if (path / f).exists()
            for i in (path / f).read_text().split()
        ]
        d["runs"][name] = dict(
            bytes=int((path / "bytes").read_text()),
            samples=len(samples),
            minimum_free=min(samples),
            start=samples[0],
            end=samples[-1],
        )
    print(groups, d["runs"], Counter(v["decision"] for v in d["layouts"].values()))
    save(DOC / "regional.json", d)


if __name__ == "__main__":
    init()
    for action in sys.argv[1:]:
        globals()[action]()
