"""Native coverage and diagnostic register for the #679 Valley backlog."""

import json
import sys
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from unittest.mock import patch

import snowrecon_rescreen106 as r
from snowrecon_rescreen106 import W, data, e, k, read, save, scan, se, sh, transform

D = r.D.parent / "c68"


def acquire():
    rows = {
        i: v for i, v in data("rescreen106/diff").items() if v["new"] == "pending_lidar"
    }
    assert len(rows) == 68 and {x["county"] for x in rows.values()} == {"Valley"}
    save(W / "catalog", rows)
    r.fetch()
    r.masks()
    r.boundaries()
    r.D = D
    r.maps()


def prepare():
    r.start()
    rows = read(W / "catalog")
    cuts = read(W / "Valley.cuts")
    metrics = data("rescreen106/sources")["Valley"]
    assert all(x["metrics"] == metrics[i] for i, x in cuts.items())
    # Share a grid only within a connected group, in first-seen rank order.
    lots = {i: sh.from_wkb(x["shape"]) for i, x in cuts.items()}
    parts = sh.get_parts(sh.union_all(list(lots.values())))
    groups = {}
    plans = {}
    shapes = {}
    bins = defaultdict(list)
    for key, x in sorted(
        rows.items(), key=lambda t: (-t[1]["coarse_m"], len(t[1]["ids"]), t[0])
    ):
        p = sh.union_all([lots[i] for i in x["ids"]])
        assert len(sh.get_parts(p)) == 1 and x["max_m"] <= 5
        geo = transform(scan.edge.ll, p)
        fit = k.r.f.fit(geo)
        assert fit == x["fit"]
        (component,) = [
            j for j, q in enumerate(parts) if q.contains(p.representative_point())
        ]
        label = groups.setdefault(component, "c68-" + chr(97 + len(groups)))
        name = f"case-{len(plans) + 1:02}"
        plans[name] = {"grid": label, "fit": fit, "key": key}
        shapes[name] = sh.geometry.mapping(geo)
        bins[label].append(geo)
    save(W / "plans", plans)
    save(W / "footprints", shapes)
    jobs = {
        j: k.r.b.n.row(j, sh.union_all(v, grid_size=1e-11)) for j, v in bins.items()
    }
    save(W / "jobs", jobs)

    def query(j):
        if (W / (j + ".json")).exists():
            return
        a = k.r.c.a.e.a
        _, p, inv = a.route.project(jobs[j])
        box = transform(inv, p.buffer(500).envelope).bounds
        response = e.get(
            a.route.TNM,
            bbox=",".join(map(str, box)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=100,
            outputFormat="JSON",
        )
        assert response["total"] == len(response["items"])
        save(W / (j + ".json"), sorted({x["downloadURL"] for x in response["items"]}))
        save(
            W / (j + ".query"),
            {
                "date": date.today().isoformat(),
                "url": a.route.TNM,
                "bbox": box,
                "total": response["total"],
            },
        )
        print(j, box, response["total"], flush=True)

    with e.ThreadPoolExecutor(3) as pool:
        list(pool.map(query, jobs))


def native():
    r.start()
    se.previous.native()


def washington():
    import snowrecon_wa106 as wa

    wa.D = W
    save(W / "windows.json", data("rescreen106/windows"))
    wa.acquire()
    wa.strips()
    assert read(W / "strips.json") == data("rescreen106/strips")


def benewah():
    save(
        W / "catalog",
        {
            i: {"county": "Benewah", "ids": i.split("+")}
            for i, x in data("gaps88/layouts").items()
            if "discretion" in x["status"]
        },
    )
    r.fetch()
    r.masks()
    r.boundaries()


def register():
    us = scan.gate.us
    sl = us.sl
    annual = lru_cache(None)(us.annual)
    out = {}

    def add(key, county, fit, source, status, drop=None, **extra):
        point = fit["lat"], fit["lon"]
        ids = {s["id"] for s in fit["stations"]}
        audit = []
        for km, i in sorted(
            (sl.distance(point, pos), i) for i, (_, _, pos) in inv.items()
        ):
            if km > 60 and len(audit) >= 6:
                break
            row = annual(i)
            if not row:
                continue
            assert row["ghcn_id"].startswith("USS")
            audit.append(
                {
                    "id": i,
                    "km": km,
                    "reason": "included" if km <= 60 else "> 60 km",
                    "ghcn": row["ghcn_id"],
                }
            )
        assert {a["id"] for a in audit if a["km"] <= 60} == ids
        out[key] = dict(
            county=county,
            centroid=point,
            n=fit["n"],
            r2=fit["r2"],
            floor_m=fit["floor_m"],
            sixth=audit[5],
            stations=audit,
            source=source,
            status=status,
            return_m=drop,
            shortfall_m=None if drop is None else 150 - drop,
            candidate=False,
            **extra,
        )

    with patch.object(sl, "fetch", lambda key, url: (sl.CACHE / key).read_text()):
        inv = us.inventory()
        wa = read(W.parent / (W.name + "wa") / "candidates")
        corners = data("rescreen106/corners")
        for i, x in data("rescreen106/blocks").items():
            fit = scan.gate.site_fit(
                transform(scan.edge.ll, sh.from_wkb(wa[i]["shape"]))
            )
            assert fit["n"] == 5 and fit["r2"] == x["fit"]["r2"]
            t = corners[i]
            add(
                i,
                t["county"],
                fit,
                "rescreen106/blocks",
                "floor_near_miss",
                lot=t["lot"],
                travel=x["travel"],
                high_m=t["high_m"],
                cell_gap_m=t["cell_gap_m"],
            )
        review = data("id79/review")
        originals = read(r.g.ROOT / "data/snowrecon_us_id79/records.json")
        for i, x in review["rows"].items():
            if 145 <= (x.get("return_m") or 0) < 150:
                add(
                    i,
                    x["county"],
                    x["fit"],
                    "id79/review",
                    x["outcome"],
                    x["return_m"],
                    prior_returns_m=sorted(
                        {v["return_m"] for v in originals.get(i, [])}
                    ),
                    boundary_holds=x["boundary_holds"],
                    travel=x["travel"],
                )
        assert originals.keys() <= out.keys()
        cuts = read(W.parent / (W.name + "ben") / "Benewah.cuts")
        metrics = data("rescreen106/sources")["Benewah"]
        assert all(v["metrics"] == metrics[i] for i, v in cuts.items())
        known = {frozenset(i.split("+")): i for i in out}
        for i, x in data("gaps88/layouts").items():
            if "discretion" not in x["status"]:
                continue
            old = known.get(frozenset(i.split("+")))
            if old:
                out[old]["also"] = "gaps88/layouts"
                assert out[old]["return_m"] == x["terrain"]["return_m"]
                continue
            geo = transform(
                scan.edge.ll,
                sh.union_all([sh.from_wkb(cuts[j]["shape"]) for j in i.split("+")]),
            )
            fit = scan.gate.site_fit(geo)
            assert fit["r2"] == x["fit"]["r2"]
            add(
                i,
                "Benewah",
                fit,
                "gaps88/layouts",
                x["status"],
                x["terrain"]["return_m"],
                travel=x["travel"],
            )
        gap = data("id83/gap")
        add(
            "RP38N14E270010A",
            "Idaho",
            gap["fit"],
            "id83/gap",
            "operating land review",
            gap["best"][0]["drop_m"],
            travel=data("id83/report")["RP38N14E270010A"]["getting_there_km"],
        )
    print(Counter((x["county"], x["status"]) for x in out.values()))
    save(D / "register.json", out)


def verify():
    r.start()
    r.D = D
    r.maps()
    history = data("king101/Front/contacts")["Valley"]
    geos = read(W / "footprints")
    rows = read(W / "catalog")
    checks = {}
    for name, job in read(W / "plans").items():
        row = rows[job["key"]]
        ids = set(row["ids"])
        flags = r.checkmap(sh.geometry.shape(geos[name]))
        assert not any(flags.values()) and row["land"] == "unresolved"
        assert all(history["screen"][i]["land"] == "unresolved" for i in ids)
        assert all(ids <= set(history["groups"][i]) for i in ids)
        edges = {
            i: {
                j["lot"]
                for j in history["contacts"][i]
                if j["same_record"] and j["shared_m"] > 0
            }
            & ids
            for i in ids
        }
        seen = {min(ids)}
        for _ in ids:
            seen = seen.union(*(edges[i] for i in seen))
        assert seen == ids
        checks[name] = dict(
            **flags,
            edges={i: sorted(v) for i, v in edges.items()},
            neighbors={i: len(history["contacts"][i]) for i in ids},
        )
    save(W / "verified", checks)


def finish():
    import hashlib
    import inspect

    rows = read(W / "catalog")
    verified = read(W / "verified")
    metrics = data("rescreen106/sources")["Valley"]
    grids = {}
    results = {}
    for label in read(W / "jobs"):
        checks = read(W / (label + ".identity"))
        assert sum(i["valid"] for i in checks) > 0 and all(
            i["resolution_m"] == 1 and i["different"] == 0 for i in checks
        )
        grids[label] = {
            "identity": checks,
            "info": read(W / (label + ".info")),
            "query": read(W / (label + ".query")),
            "products": read(W / (label + ".json")),
        }
    for name, job in read(W / "plans").items():
        x = rows[job["key"]]
        result = r.native_result(name, x, metrics)
        t = result["measurement"]
        assert not t["missing"] and t["required"] > 0 and len(x["travel"]) == 7
        result.update(
            job,
            ids=x["ids"],
            coarse_m=x["coarse_m"],
            records=x["records"],
            checks=verified[name],
            overlap_m=x["max_m"],
            failed=[
                i
                for i, g in scan.gate.us.evaluate(k.r.f.inputs(t))["gates"].items()
                if not g["pass"]
            ],
        )
        results[name] = result
    assert len(results) == len(rows) == 68
    meters = {}
    for suffix in ["", "wa", "ben"]:
        path = W.with_name(W.name + suffix)
        meters[suffix or "native"] = {
            "bytes": int((path / "bytes").read_text()),
            "disk": list(map(int, (path / "disk").read_text().split())),
        }
    assert sum(m["bytes"] for m in meters.values()) < 2**30
    assert min(min(m["disk"]) for m in meters.values()) >= 6 * 2**30
    groups = dict.fromkeys(
        [
            "no indexed product",
            "non-COG",
            "partial coverage",
            "meter cap",
            "DOGAMI control",
            "WA DNR 403",
        ],
        0,
    )
    groups.update(Counter(x["reason"] for x in rows.values()))
    summary = {
        "groups": groups,
        "meters": meters,
        "controls": json.loads((W / "cal.log").read_text().splitlines()[-1]),
        "pins": read(W / "pins"),
        "s2": k.r.c.SHA,
        "private": scan.PIN,
        "footprint": hashlib.sha256(
            inspect.getsource(r.shared_footprint).encode()
        ).hexdigest(),
        "outcomes": Counter(x["status"] for x in results.values()),
    }
    save(D / "summary.json", summary)
    save(D / "grids.json", grids)
    save(D / "layouts.json", results)
    print(
        summary["outcomes"], max(x["measurement"]["return_m"] for x in results.values())
    )


if __name__ == "__mp_main__":
    k.r.c.a.e.guard = k.r.guard
    k.r.c.a.e.WORK = W

if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()
