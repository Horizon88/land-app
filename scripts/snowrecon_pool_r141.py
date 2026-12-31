"""Source-row census, then marginal-only Akaigawa and the deferred Biei pairs."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr141")
from collections import defaultdict, Counter
from pathlib import Path
from unittest.mock import patch
from functools import lru_cache
import snowrecon_free_base as m
from snowrecon_free_base import r, s, belt, T, core, prev, lidar, sh

TOWNS = "倶知安町 ニセコ町 蘭越町 真狩村 留寿都村 喜茂別町 京極町 豊浦町 赤井川村 共和町 富良野市 上富良野町 中富良野町 南富良野町 占冠村".split()
SOURCES = "crb_belt sweetgrass_niseko fewlot_furano furano_midlot niseko_g02_22 rankoshi_resume rankoshi_finish discretion return_scale cache_complete view_first furano_verified fewlot_niseko_ring crb_station p1_wholesite p1_bnb hb035_tomamu lift_growth fewlot candidate_book_v2 furano_followup furano_verified_cards discretion_sweep tbar_decision niseko_midlot g02_22_resume fringe_g02_22 furano_rusutsu_fringe verified_fringe backlog_105".split()


def items(name, d):
    def each(v):
        return v.items() if isinstance(v, dict) else enumerate(v)

    def group(path, rows, town=None):
        for i, x in each(rows):
            if isinstance(x, dict):
                yield path + "/" + str(i), x.get("town") or town, x

    if name.startswith("p1_"):
        for k, a in d["sites"].items():
            yield "sites/" + k + "/original", a["town"], a["original"]
            for key in ["blocks", "tested"]:
                yield from group("sites/" + k + "/" + key, a.get(key, {}), a["town"])
        return
    if name == "crb_belt":
        yield from group("table", d["table"])
        yield from group("sweep/rows", d["sweep"]["rows"])
        for i, x in enumerate(d["extensions"]):
            yield f"extensions/{i}", d["table"].get(x["id"], {}).get("town"), x
        return
    for key in (
        "rows",
        "variants",
        "records",
        "seeds",
        "trials",
        "history",
        "blocks",
        "finds",
        "cards",
        "sites",
    ):
        yield from group(
            key, d.get(key, []), "占冠村" if name == "hb035_tomamu" else None
        )
    for key in ("towns", "groups"):
        v = d.get(key, {})
        if not isinstance(v, dict):
            yield from group(key, v)
            continue
        for town, z in v.items():
            if not isinstance(z, dict):
                continue
            for sub in ("rows", "sets", "trials", "variants"):
                yield from group(f"{key}/{town}/{sub}", z.get(sub, []), town)


def classify(a):
    needs = set(a.get("needs") or [])
    stop = (
        a.get("stop")
        or a.get("gate")
        or a.get("binding")
        or a.get("live")
        or a.get("status")
    )
    lift = a.get("lift")
    flag = (
        "tbar_flag" in needs
        or stop
        in (
            "tbar",
            "lift",
            "T-bar and vertical misses",
            "lift clearance",
            "fixed-base miss",
        )
        or (
            isinstance(lift, dict)
            and (lift.get("tbar_ok") is False or lift.get("reason") == "clearance")
        )
        or a.get("fits") is False
    )
    if not flag:
        return "no lift stop"
    if a.get("median") is not None and a["median"] < 145:
        return "natural return below 145 m"
    if a.get("natural") is False or (
        isinstance(a.get("graded"), list) and (a.get("median") or 0) < 145
    ):
        return "requires grading"
    if needs - {"tbar_flag", "mesh_src=G02-22", "discretion"}:
        return "other needs"
    if (
        stop in ("road", "coverage", "audit_hold", "snow", "return", "relief")
        or a.get("stops")
        and a["stops"] != ["T-bar and vertical misses"]
    ):
        return "other stops"
    snow = a.get("snow")
    if not isinstance(snow, dict):
        return "no verified live snow"
    live = snow.get("G02-12", {})
    if not isinstance(live, dict):
        return "no verified live snow"
    verdict = live.get("v1", {}).get("verdict")
    return verdict if verdict in ("pass", "marginal") else "no live or marginal snow"


def ranges(paths):
    """Lossless inclusive runs of consecutive array indices. Keep keyed records literal."""
    spans = []
    for path in paths:
        key, i = path.rsplit("/", 1)
        if not i.isdigit() or str(int(i)) != i:
            spans.append(path)
        elif (
            spans
            and isinstance(spans[-1], list)
            and spans[-1][0] == key
            and spans[-1][-1] + 1 == int(i)
        ):
            spans[-1][-1] = int(i)
        else:
            spans.append([key, int(i), int(i)])
    return spans


def census():
    ledger = {}
    pool = []
    for name in SOURCES:
        d = r.read(name)
        groups = defaultdict(list)
        for path, town, a in items(name, d):
            why = (
                classify(a)
                if town in TOWNS
                else "outside target towns" if town else "no town recorded"
            )
            groups[town or "unknown", why].append(path)
            if why in ("pass", "marginal"):
                pool.append(
                    dict(product=name, path=path, town=town, snow=why, lots=a["lots"])
                )
        ledger[name] = [
            dict(town=k, reason=v, count=len(p), paths=ranges(p))
            for (k, v), p in sorted(groups.items())
        ]
    widened = sum(x["snow"] == "pass" for x in pool) < 10
    seen = {}
    for x in pool:
        if not widened and x["snow"] == "marginal":
            continue
        assert x["product"] == "crb_belt", x
        lots = tuple(sorted(r.whole()["lots"][i]["hash"] for i in x["lots"]))
        x["unique"] = seen.setdefault(lots, x["path"])
    return dict(ledger=ledger, pool=pool, widened=widened)


def candidates(c):
    d = r.read("crb_belt")["table"]
    items = []
    for x in c["pool"]:
        if x["path"] != x.get("unique"):
            continue
        a = d[x["path"].split("/", 1)[1]]
        pieces = [r.whole()["lots"][i] for i in a["lots"]]
        g = sh.union_all([belt.shape(v["geometry"]) for v in pieces])
        items.append(
            dict(g=g, keys=[v["hash"] for v in pieces], row=dict(town=x["town"]), a=a)
        )
    if items:
        pin = next(
            x for x in r.b.read(r.view.MOJ) if Path(x["url"]).name.startswith("01409-")
        )
        p = r.v.CACHE / Path(pin["url"]).name
        assert p.stat().st_size == pin["bytes"] and r.view.digest(p) == pin["sha256"]
        s.archives(items)
    parts = s.database()
    jobs = []
    for x in items:
        a = x["a"]
        g = prev.union(x["keys"], parts)
        # P1 display polygons were simplified. Recover the original lot by digest.
        for i, key in zip(a["lots"], x["keys"]):
            l = r.whole()["lots"][i]
            assert (
                parts[key][1:] == (l["ref"], l["pin"])
                and r.p.c.digest(parts[key][0]) == key
            )
        jobs.append(
            (
                g,
                dict(
                    shape=r.gid(g),
                    lots=x["keys"],
                    station=a["best"],
                    town=a["town"],
                    travel=a["travel"],
                    km=a["km"],
                    lot_count=len(a["lots"]),
                ),
            )
        )
    return sorted(jobs, key=lambda j: min(j[1]["km"].values()))


def continuation():
    d = prev.source()
    parts = prev.parts_of(d)
    v = r.read("free_base")
    rows = {a["shape"]: a for _, a in m.targets(d)}
    return [
        (m.geometry(rows[k], parts), rows[k])
        for k, q in v["reports"].items()
        if q["capped"]
    ]


def worker(job):
    g, a = job
    with r.guard(), patch.object(lidar, "load", belt.load):
        if a["town"] == "美瑛町":
            with patch.object(m, "CAP", 10**8):
                q = m.measure_shape(job)
            assert q["fit_count"] == len(q["lines"]) > 200
        else:
            src = lidar.surface(g)
            a["surface"] = src[4]
            assert src[2] == 1
            q = m.measure_shape(job)
            q.update(relief=src[3], surface=src[4])
        for t in q.get("stations", []):
            t.pop("reference")
        r.save(T / ("pool-" + a["shape"]), q)
        return a["shape"][:10], q["fit_count"], len(q.get("stations", []))


def run(c):
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        jobs = candidates(c) + continuation()
        print(len(jobs), flush=True)
        for g, a in jobs:
            assert not belt.reserve(r.keys(g, 17), 0), a["shape"]
        with m.ProcessPoolExecutor(4) as pool:
            for item in pool.map(
                worker,
                [j for j in jobs if not (T / ("pool-" + j[1]["shape"])).exists()],
            ):
                print(item, flush=True)


def review_pool(c, more=False):
    import snowrecon_trials_r141 as b
    import json, hashlib

    jobs = continuation() if more else candidates(c)
    d = prev.source()
    parts = {**prev.parts_of(d), **s.database()}
    pistes, env, osm = b.archives()
    areas = sh.STRtree([p for _, p in osm["area"]])
    items = {
        a["shape"]: dict(keys=a["lots"], g=g, row=dict(town=a["town"])) for g, a in jobs
    }
    records = dict(d["parcels"])
    if more:
        for _, a in jobs:
            items[a["shape"]]["ring"] = list(a["ring"])
    else:
        records.update(s.screen_lots(s.database(), list(items.values()), env, osm))
        r.p.travel({a["shape"]: a for g, a in jobs}, parts)
    reports = {k: r.cache("pool-" + k) for k in items}
    codes = {
        r.p.climate.mesh_code(*t["point"][::-1])
        for q in reports.values()
        for t in q["stations"]
    }
    snow = r.p.mesh_rows(codes)
    tracks = {}
    cards = {}
    selected = {}
    check = []
    old = r.read("free_base")["reports"]
    for g, a in jobs:
        k = a["shape"]
        q = reports[k]
        if more:
            assert q["fit_count"] == old[k]["fit_count"] and [
                l["line"] for l in q["lines"][:200]
            ] == [l["line"] for l in old[k]["lines"]]
        else:
            a["relief"] = q["relief"]
        ranking = m.candidates(a, items[k], q, env[3], snow)
        t = q["stations"][ranking[0]]
        v = belt.station_measurer(g, lidar.surface(g))(t["point"])
        assert t["estimates"] == v["estimates"]
        t["reference"] = v["reference"]
        selected[k] = t
        check.append((items[k], t))
    m.routes(check, 0)
    for g, a in jobs:
        k = a["shape"]
        q = reports[k]
        t = selected[k]
        z = m.review(a, items[k], t, q, parts, records, snow, tracks, pistes, areas)
        z["land_blocks"] = [i for i in a["lots"] if not belt.clear(records[i])]
        if z["land_blocks"]:
            z["stops"].append("land")
        z["station_result"] = z.pop("status")
        z["status"] = "conditional evidence" if not z["stops"] else "held"
        z["scope"] = "deferred pairs" if more else "marginal G02-12"
        cards[k] = z
        q["line_digest"] = hashlib.sha256(
            json.dumps(q["lines"], allow_nan=False).encode()
        ).hexdigest()
        q["start"] = 200 if more else 0
        q["tested_pairs"] = len(q.pop("lines")) - q["start"]
        q["surface"] = a.get("surface", q.get("surface"))
        for u in q["stations"]:
            if u != t:
                u["cm"] = u.pop("snow")["G02-12"]["cm"]
                for field in ["base_ha", "candidates", "road", "road_source"]:
                    u.pop(field, None)
    out = dict(reports=reports, cards=cards, tracks=tracks)
    r.save(T / ("biei" if more else "aka"), out)
    return out
