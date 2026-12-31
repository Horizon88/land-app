"""v20.51 B. Exact-footprint comparisons only. No reservations or tier writes."""

import itertools, sys, subprocess, re
from unittest.mock import patch
import requests
import snowrecon_broadwater5 as b
from snowrecon_broadwater5 import n, e, sh, transform, contact, read, save, guard

W = e.ROOT / ".west/r51"
OUT = e.D / "snowrecon_us_rank_broadwater_park"
CARD = e.DOC / "rank-broadwater-park.json"
if __name__ in ("__main__", "__mp_main__"):
    e.WORK = b.W = W
RANKS = (7, 8, 9, 24)


def sites():
    return [r for r in read(W / "ranks")["sites"] if r["rank"] in RANKS]


def checked(*args, **kwargs):
    disk()
    return checked_original(*args, **kwargs)


def collect(site):
    ids = site["lots"]

    def fetch(where="1=1", box=None):
        for row, p in n.w.raw(b.URL, ["PARCELID", "OwnerName"], where, box):
            i = row["PARCELID"]
            assert re.fullmatch("[0-9]{17}", i)
            yield i, p, n.ob.normalize(row["OwnerName"])

    with patch.object(requests, "get", checked):
        anchors = list(fetch("PARCELID IN ('" + "','".join(ids) + "')"))
        assert (
            len(anchors) == len(ids)
            and anchors[0][2]
            and len({t for _, _, t in anchors}) == 1
        )
        area = sh.union_all([p for _, p, _ in anchors])
        project = n.w.projector(area.centroid.x)[0]
        geo = {}
        ledger = {}
        for i, p, t in fetch(box=area.buffer(0.0001).bounds):
            if not p.intersects(area):
                continue
            links = {}
            for j, q, _ in anchors:
                if i != j and p.intersects(q):
                    v = contact(transform(project, p), transform(project, q))
                    v["type"] = (
                        "overlap"
                        if v["overlap_m2"]
                        else "edge" if v["shared_m"] else "corner"
                    )
                    links[j] = v
            same = t == anchors[0][2]
            reason = (
                "parent"
                if i in ids
                else (
                    "other or unknown block"
                    if not same
                    else (
                        "eligible"
                        if any(v["connected"] for v in links.values())
                        else (
                            "corner only"
                            if all(v["type"] == "corner" for v in links.values())
                            else "overlap over 5 m"
                        )
                    )
                )
            )
            ledger[i] = dict(
                contacts=links, reason=reason, block=site["id"] if same else None
            )
            if reason in ("parent", "eligible"):
                geo[i] = sh.geometry.mapping(p)
    assert set(ids) <= geo.keys()
    save(W / (site["id"] + ".ledger"), ledger)
    return geo


def contacts():
    allgeo = {}
    for site in sites():
        geo = collect(site)
        allgeo.update(geo)
        print(site["rank"], list(geo), flush=True)
    save(W / "geo", allgeo)
    land()


checked_original = b.mt.metered


def groups(site):
    ledger = read(W / (site["id"] + ".ledger"))
    geo = {
        k: sh.geometry.shape(p)
        for k, p in read(W / "geo").items()
        if ledger.get(k, {}).get("reason") in ("eligible", "parent")
    }
    graph = {k: set() for k in geo}
    for i, j in itertools.combinations(geo, 2):
        if b.connection([i, j], geo)["connected"]:
            graph[i].add(j)
            graph[j].add(i)
    return sorted({n.key(g) for g in n.ob.groups(graph)}, key=lambda k: (len(k), k))


def dd(site):
    return read(e.D / "snowrecon_us_due_diligence" / (site["id"] + ".neighbours.json"))[
        "neighbour_evidence"
    ]


def land():
    import json

    for region in ["park", "broadwater"]:
        folder = W / region
        folder.mkdir(exist_ok=True)
        save(
            folder / "geo",
            {
                k: v
                for k, v in read(W / "geo").items()
                if k.startswith("43") == (region == "broadwater")
            },
        )

        def parse(txt):
            return sh.force_2d(sh.geometry.shape(json.loads(txt)))

        with patch.object(b.mt, "metered", checked), patch.object(
            b, "W", folder
        ), patch.object(sh, "from_geojson", parse):
            b.land()


def boundary():
    reused = read(b.OUT / "comparison.json")["lots"]
    jobs = {}
    details = {}
    for region in ("park", "broadwater"):
        with patch.object(b, "W", W / region):
            layers = {src: read(b.W / src) for src in ("pad", "state")}
            nf = sh.union_all(
                [sh.geometry.shape(r["geometry"]) for r in layers["pad"] if r["forest"]]
            )
            assert not nf.is_empty
            geo = b.geometry()
            for k, p in b.polygons().items():
                if k in reused:
                    details[k] = dict(reused[k], source="#466 comparison.json")
                    continue
                f = n.w.projector(p.centroid.x)[0]
                lot = transform(f, p)
                forest = transform(f, nf)
                public = {}
                for src, rows in layers.items():
                    cut = transform(
                        f,
                        geo[k].intersection(
                            sh.union_all(
                                [sh.geometry.shape(r["geometry"]) for r in rows]
                            )
                        ),
                    )
                    v = n.ob.overlap(transform(f, geo[k]), cut)
                    public[src] = dict(
                        area_m2=cut.area, depth_m=v["max_depth_m"] if v else 0
                    )
                details[k] = dict(
                    forest_distance_m=forest.distance(lot), public=public, high=None
                )
                if lot.distance(forest) <= 5:
                    jobs[k] = n.row(k, p)
    save(W / "details", details)
    save(W / "jobs", jobs)
    for k in jobs:
        disk()
        e.acquire(k)


def disk():
    free = (
        int(subprocess.check_output(["df", "-k", str(W)]).splitlines()[-1].split()[3])
        * 1024
    )
    assert free >= 5 * 2**30
    with (W / "disk").open("a") as f:
        print(free, file=f)
    return free


def highs():
    import numpy as np

    details = read(W / "details")
    for k, job in read(W / "jobs").items():
        folder = W / ("broadwater" if k.startswith("43") else "park")
        nf = sh.union_all(
            [
                sh.geometry.shape(r["geometry"])
                for r in read(folder / "pad")
                if r["forest"]
            ]
        )
        epsg, p, inv = b.a.route.project(job)
        info = read(W / (k + ".info"))
        assert info["epsg"] == epsg
        forest = transform(n.w.projector(job["lon"])[0], nf)
        x, _, _, y = info["bounds"]
        t = b.a.Affine(1, 0, x, 0, -1, y)
        z = np.load(W / (k + ".npy"), mmap_mode="r")
        band = b.a.geometry_mask(
            [p.intersection(forest.buffer(5.01))],
            z.shape,
            t,
            invert=True,
            all_touched=True,
        )
        rows, cols = np.where(band)
        points = sh.points(cols + x + 0.5, y - rows - 0.5)
        dist = sh.distance(points, forest)
        keep = sh.covers(p, points) & (dist <= 5)
        values = z[rows, cols]
        missing = int(np.sum(keep & ~np.isfinite(values)))
        details[k].update(edge_cells=int(keep.sum()), missing_cells=missing)
        if missing or not keep.any():
            details[k]["reason"] = (
                "missing edge cells"
                if missing
                else "no private 1 m cell centre within 5 m"
            )
            continue
        i = np.argmax(np.where(keep, values, -np.inf))
        ll = transform(inv, points[i])
        details[k]["high"] = dict(
            lot=k,
            lon=ll.x,
            lat=ll.y,
            distance_m=float(dist[i]),
            elevation_m=float(values[i]),
        )
    return details


def choose(rows, parent):
    eligible = [
        k
        for k, r in rows.items()
        if set(parent.split("+")) <= set(k.split("+"))
        and k.count("+") < 3
        and r["high"]
        and r["assessment"] in ("pass", "steep terrain review")
        and r["cat_clear"]
        and r["return_clear"]
        and r["road_link"]["connected"]
        and r["public_depth_m"] <= 5
        and r["return_m"] >= rows[parent]["return_m"]
    ]
    return min(
        eligible,
        key=lambda k: (
            len(k),
            -rows[k]["high"]["elevation_m"],
            -rows[k]["return_m"],
            -rows[k]["days"],
            k,
        ),
        default=parent,
    )


def figures(r):
    return {
        k: r[k]
        for k in (
            "return_m",
            "vertical_m",
            "steep_max_run_m",
            "days",
            "cat_clear",
            "return_clear",
            "road_link",
            "road_m",
        )
    }


def compare(site, lots, prev, recent, exposure):
    pid = site["id"]
    parent = n.key(site["lots"])
    prior = dd(site)
    keys = groups(site)
    keys = [k for k in keys if set(k.split("+")) & set(site["lots"])]
    assert set(prior["layout_keys"]) <= set(keys)
    rows = {}
    for k in keys:
        fit = prev[k]["fits"][str(prior["floor_m"])]
        assert fit["status"] == "measured"
        parts = k.split("+")
        high = max(
            (lots[i]["high"] for i in parts if lots[i]["high"]),
            key=lambda h: h["elevation_m"],
            default=None,
        )
        row = rows[k] = dict(
            **figures(fit),
            assessment=fit["assessment"],
            gates=fit["gates"],
            high=high,
            public_depth_m=max(
                m["depth_m"] for i in parts for m in lots[i]["public"].values()
            ),
            source="#406 layouts.json",
            reserve=len(parts) > 3,
        )
        if k in recent["layouts"] and recent["layouts"][k]["status"] == "measured":
            row["common_window_466"] = dict(
                **figures(recent["layouts"][k]), floor_m=recent["floor_m"]
            )
        for record in b.REF["layouts"]:
            if record["site"] == pid and n.key(record["lots"]) == k:
                row["common_window_414"] = figures(record["measurement"])
    best = choose(rows, parent)
    for k in {parent, best}:
        key = pid if k == parent else "MB-" + k.replace("+", "-")
        rows[k]["published_exposure"] = dict(site=key, **exposure[key])
    ledger = read(W / (pid + ".ledger"))
    for j, contacts in prior["table"].items():
        assert {x["lot"] for x in contacts} <= set(ledger)
    return dict(
        **site,
        block=pid,
        owner_type=dict(value="private", classification="ranch_entity"),
        ledger=ledger,
        floor_m=prior["floor_m"],
        parent=parent,
        prior_return_m=prior["prior_return_m"],
        layouts=rows,
        best=best,
        previous_best=prior["best_measured"],
        outcome="block_improvement" if best != parent else "no_better_layout",
    )


def line(k, r):
    h = r["high"]
    edge = (
        f"{h['lot']} at {h['elevation_m']} m, {h['distance_m']:.3f} m from forest"
        if h
        else "no forest-edge cell"
    )
    link = "connected" if r["road_link"]["connected"] else "unconnected"
    label = "clears terrain checks" if r["assessment"] == "pass" else r["assessment"]
    text = f"{k} · {label} · {r['return_m']} m return, {r['vertical_m']} m vertical, {r['days']:.2f} days, {r['steep_max_run_m']:.2f} m steep run · road {link} · {edge}."
    if "published_exposure" in r:
        x = r["published_exposure"]
        text += f" Published footprint · {x['steep_share_pct']}% sustained steep, {x['longest_sustained_steep_m']:.2f} m longest section, {x['avalanche_exposure']['area_m2']} m² above return (exposure only)."
    for label in ("414", "466"):
        if "common_window_" + label in r:
            text += (
                f" #{label} window · {r['common_window_'+label]['return_m']} m return."
            )
    return text


def publish():
    OUT.mkdir(exist_ok=True)
    lots = highs()
    prev = read(n.OUT / "layouts.json")
    travel = read(n.OUT / "travel.json")
    recent = read(b.OUT / "comparison.json")
    exposure = read(e.D / "snowrecon_us_exposure/measurements.json")["sites"]
    published = {
        r["snowrecon_id"]: r for r in read(e.DOC / "owner-blocks/layouts.json")["rows"]
    }
    cards = {}
    handoff = []
    results = []
    for s in sites():
        p = compare(s, lots, prev, recent, exposure)
        results.append(p)
        rank = s["rank"]
        key = p["best"]
        parent = p["parent"]
        rows = p["layouts"]
        ref = published["MB-" + key.replace("+", "-")]
        assert key == ref["snowrecon_id"][3:].replace("-", "+")
        p["published_pair"] = {
            k: ref[k]
            for k in ("snowrecon_id", "floor_m", "return_m", "steep_max_run_m", "days")
        }
        p["before"] = dict(
            adjoining="done #406 adjacency.json · gap in contact lengths and depths",
            layouts="done #406 layouts.json · gap in forest-edge cells outside #466",
            lidar="done #406 layouts.json and #313 owner-blocks/layouts.json",
            exposure="done #453/#460 exposure/measurements.json",
            margins="done #406 layouts.json gates",
        )
        add = sorted(set(key.split("+")) - set(s["lots"]))
        handoff.append(
            dict(
                site=s["id"],
                layout=key,
                added_lots=add,
                published=ref["snowrecon_id"],
                getting_there_km=travel[key],
                follow_up=(
                    "Reconcile existing checks on the exact pair before any change"
                    if add
                    else "No addition"
                ),
                deed_limits="unknown",
                winter_access="unknown",
                sale="unknown",
                easements="unknown",
                resort_screen="defer to existing screen",
            )
        )
        why = {
            7: "The pair adds a forest edge and keeps the return. The longer-return alternative has no forest-edge cell.",
            8: "The added lot raises the forest-edge high point and connects the mapped road. The parent is recorded as improved property.",
            9: "The existing pair already reaches the highest edge. The western lot alone also clears the checks, with less capacity.",
            24: "Reserve · the pair adds a forest edge without losing return.",
        }[rank]
        lines = [
            why,
            f"Parent · prior return {p['prior_return_m']} m. At the parent snow floor of {p['floor_m']} m, #406 measured "
            + line(parent, rows[parent]),
        ]
        if add:
            lines.append("Forest-edge pair at the same floor · " + line(key, rows[key]))
        lines.append(
            f"Already published as {ref['snowrecon_id']} · {ref['return_m']} m return, {ref['steep_max_run_m']} m steep run at {ref['floor_m']} m floor. Different lidar windows are shown separately. No new lead or tier change."
        )
        if p["previous_best"] != key:
            lines.append(
                "Earlier comparison · "
                + line(p["previous_best"], rows[p["previous_best"]])
            )
        t = travel[key]
        lines.append(
            f"Pair distances in km · strip {t['strip']}, public airport {t['public']}, airline {t['airline']}, major {t['major']}, town {t['town']}, 50k city {t['city50k']}, 100k city {t['city100k']}."
        )
        lines.append(
            "Private ranch entity · road links are terrain evidence only. Route to the exact edge cell, deed limits, easements, winter access and sale status remain unverified here."
        )
        cards[s["id"]] = dict(
            tab=s["tab"], lines=lines, comparisons=[line(k, v) for k, v in rows.items()]
        )
    retries = read(e.D / "snowrecon_us_block_meagher/retries.json")
    park = sites()[1]["lots"][0]
    variants = {
        k: {
            f: dict(status=v["status"], return_m=v.get("return_m"))
            for f, v in r["fits"].items()
        }
        for k, r in prev.items()
        if park in k.split("+")
    }
    for item in retries:
        if park in item["lots"].split("+"):
            v = item["result"]
            variants.setdefault(item["lots"], {})[str(item["floor_m"])] = dict(
                status=v["status"],
                return_m=v.get("return_m"),
                source="#416 retries.json",
            )
    save(OUT / "park-variants.json", variants)
    save(OUT / "comparison.json", dict(lots=lots, sites=results))
    save(OUT / "handoff.json", handoff)
    save(
        OUT / "sources.json",
        dict(
            start_free=read(W / "start"),
            end_free=disk(),
            df_free_bytes=list(map(int, (W / "disk").read_text().split())),
            reserved=read(W / "bytes"),
            limit=n.LIMIT,
            dnrc=b.URL,
            pad=b.PAD,
            state=b.STATE,
            windows={k: read(W / (k + ".info")) for k in read(W / "jobs")},
        ),
    )
    save(
        OUT / "ranking.json",
        dict(
            sha=read(W / "ranks")["sha"],
            sites=sites(),
            excluded={"6": "already covered by #466", "23": "already covered by #416"},
        ),
    )
    save(CARD, cards)


if __name__ == "__main__":
    b.init()
    for cmd in sys.argv[1:]:
        {"contacts": contacts, "boundary": boundary, "publish": publish}[cmd]()
