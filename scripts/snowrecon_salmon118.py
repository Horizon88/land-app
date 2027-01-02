"""Desk-only fallback. Preserve the trace containing each partial block."""

import gzip
from collections import Counter
from itertools import combinations
from pathlib import Path

import shapely as sh
import snowrecon_search_gate2 as gate
from pyproj import Transformer
from shapely.ops import transform
from snowrecon_peaks118 import U, data, ll, us
from snowrecon_probe118 import W, history, json, read, save

D = U / "salmon118"


def connected(ids, links):
    reached = {ids[0]}
    for _ in ids:
        for a, b, m in links:
            if m > 0 and (a in reached or b in reached):
                reached.update([a, b])
    return set(ids) <= reached


def salmon():
    rows = []
    c = us("id95/Salmon/contacts")["Custer"]
    layouts = us("id95/Salmon/layouts")
    sites = us("id95/sites")
    for r in us("id95/Salmon/corridors"):
        n = r["rank"]
        site = sites[f"Salmon{n}"]
        options = []
        for a in layouts.values():
            if n not in a["ranks"]:
                continue
            ids = a["ids"]
            edges = [
                (i, ids.index(z["lot"]), z["shared_m"])
                for i, k in enumerate(ids)
                for z in c["contacts"].get(k, [])
                if z["same_record"] and z["lot"] in ids and z["shared_m"] > 0
            ]
            same = all(set(ids) <= set(c["groups"].get(k, [])) for k in ids)
            ok = same and connected(list(range(len(ids))), edges)
            options.append(
                {
                    "size": len(ids),
                    "edges": edges,
                    "verified_path": ok,
                    "prior": a["status"],
                    "outside_m": a.get("outside_m", {}).get(str(n)),
                    "fit": a.get("fit"),
                }
            )
        reason = site["status"]
        if reason == "no_open_parcel_geometry":
            reason = "ownership_unverified"
        if reason == "recorded match":
            reason = "missing_cache"
            if any(
                v["verified_path"]
                and v["outside_m"] == 0
                and v["fit"]
                and v["fit"]["floor_m"] is None
                for v in options
            ):
                reason = "no_R0_floor"
        rows.append(
            {
                "label": f"Salmon {n}",
                "county": site["county"][0],
                "outline": {
                    "type": "LineString",
                    "coordinates": [ll(*p) for p in r["line"]],
                },
                "rank_m": r["rank_m"],
                "proxy_m": r["drop_m"],
                "basis": "S2 trace",
                "prior": site["status"],
                "travel": site["travel"],
                "options": options,
                "status": reason,
            }
        )
    return rows


def payette():
    rows = []
    project = Transformer.from_crs(4326, 32611, always_xy=True).transform
    # These are the original whole footprints and a historical proxy, never
    # evidence that adjacent parcels share a record.
    for i, v in enumerate(us("payette/index")["rows"], 1):
        if v["area"] != "Washington, ID":
            continue
        g = sh.geometry.shape(v["geometry"])
        fit = gate.site_fit(g)
        lots = [transform(project, sh.geometry.shape(p)) for p in v["parcels"]]
        edges = [
            [i, j, lots[i].boundary.intersection(lots[j].boundary).length]
            for i, j in combinations(range(len(lots)), 2)
        ]
        rows.append(
            {
                "label": f"Payette {i}",
                "county": "Washington",
                "centroid": [g.centroid.x, g.centroid.y],
                "n_lots": len(v["parcels"]),
                "nf": v["usfs_adjacent"],
                "historical_proxy_m": v["return_15_25_m"],
                "internal_contacts_m": edges,
                "adjacent_lines": len(v["neighbors"]["coordinates"]),
                "fit": fit,
                "rank_m": None,
                "proxy_m": None,
                "basis": "historical footprint",
                "status": "ownership_unverified",
            }
        )
    return rows


def forest():
    inventory = json.loads(
        gzip.decompress(Path("data/id102/inventory.json.gz").read_bytes())
    )
    regions = {
        "Salmon-Challis": {"Custer", "Clark"},
        "Sawtooth": {"Blaine", "Camas"},
        "Payette": {"Adams", "Washington"},
    }
    rows = []
    for region, counties in regions.items():
        for county in sorted(counties):
            blocks = [v for v in inventory["blocks"] if v["county"] == county]
            cards = [v for v in data("id102/review")["cards"] if v["county"] == county]
            options = []
            for card in cards:
                lots = card["lots"]
                for site in card["sites"]:
                    ids = site["parts"]
                    links = [
                        (i, ids.index(v["feature"]), v["shared_m"])
                        for i, k in enumerate(ids)
                        for v in lots[str(k)]["neighbours"]
                        if v["feature"] in ids and v["same"] and v["shared_m"] > 0
                    ]
                    options.append(
                        {
                            "block": card["rank"],
                            "size": len(ids),
                            "edges": links,
                            "verified_path": connected(list(range(len(ids))), links),
                            "proxy_m": site.get("proxy_m"),
                            "fit": site.get("fit"),
                            "prior": site["status"],
                            "travel": site["travel"],
                            "status": "missing_cache",
                        }
                    )
            extra = data("id105/blocks").get(county, {}).get("layouts", [])
            for v in extra:
                t = v.get("terrain") or {}
                options.append(
                    {
                        "size": len(v["parts"]),
                        "prior": v["status"],
                        "proxy_m": t.get("proxy_m"),
                        "fit": t.get("fit"),
                        "status": v.get("limit") or "missing_cache",
                        "travel": v["travel"],
                    }
                )
            options.sort(key=lambda o: -(o["proxy_m"] or 0))
            rows.append(
                {
                    "region": region,
                    "county": county,
                    "prior_blocks": len(blocks),
                    "prior_sizes": dict(Counter(len(v["parts"]) for v in blocks)),
                    "status": "missing_cache",
                    "layouts": options,
                }
            )
    return rows


def desk():
    rows = salmon() + payette()
    cal = us("gate74/calibration")["corridor"]["calibration"]
    for i, r in enumerate(rows, 1):
        r.update(id=f"ID118-{i}", candidate=False, discretion=False, measured=False)
        if r["proxy_m"] is not None:
            assert abs(r["rank_m"] - cal["median"] * r["proxy_m"]) < 1e-6
            r["p90_m"] = cal["p90"] * r["proxy_m"]
    rows.sort(
        key=lambda r: (
            r["rank_m"] is None,
            -(r["rank_m"] or r.get("historical_proxy_m") or 0),
        )
    )
    return rows


def catalog():
    from snowrecon_probe118 import metadata

    for r in [v for v in desk() if v.get("prior") == "recorded match"][:10]:
        p = W / r["id"]
        if p.exists():
            continue
        box = sh.geometry.shape(r["outline"]).bounds
        b = metadata(
            "TNM " + r["id"],
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            {
                "bbox": ",".join(map(str, box)),
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "max": 100,
                "outputFormat": "JSON",
            },
        )
        d = json.loads(b or "{}")
        save(
            p,
            {
                "total": d.get("total"),
                "valid_cells": None,
                "reason": "Trace envelope only. Native validity requires a verified footprint and raster.",
            },
        )
        print(r["label"], d.get("total"), flush=True)


def archive():
    from snowrecon_dossiers import grid_shape

    x = next(c for c in data("id102/review")["cards"] if c["rank"] == 10)["sites"][0]
    grid = x["native"]["grid"]
    return {
        "id": "ID118-210",
        "label": "Blaine · archive 10",
        "county": x["county"],
        "outline": grid_shape(grid),
        "basis": "survey window",
        "status": "missing_cache",
        "rank_m": None,
        "proxy_m": x["proxy_m"],
        "fit": x["fit"],
        "archive_m": x["native"]["inputs"]["return_15_25_m"],
        "archive_cells": grid["required"] - grid["missing"],
        "travel": x["travel"],
        "candidate": False,
        "discretion": False,
        "measured": False,
    }


def publish():
    from snowrecon_dossiers import install
    from snowrecon_peaks118 import D as peaks
    from snowrecon_peaks118 import ledger
    from snowrecon_probe118 import elko_allowed

    for p in [D, peaks, U / "peaks118"]:
        p.mkdir(exist_ok=True)
    log = history()
    assert [r["http"] for r in log[:4]] == [404, 200, 403, 403]
    assert not elko_allowed(log[2:4], False)
    save(
        D / "sources.json",
        {
            "requests": log,
            "decision": "NO-GO",
            "reason": "Published policy links denied access. Automated use remains unverified. No clause was available to quote.",
            "labels": ["robots.txt", "Disclaimers", "Policy Center", "Privacy"],
            "urls": [
                "https://elko-search.gsacorp.io/robots.txt",
                "https://elko-search.gsacorp.io/",
                "https://www.elkocountynv.net/your_services_2/policies.php",
                "https://www.elkocountynv.net/privacy/index.php",
            ],
            "lookups": 0,
            "pace_seconds": 10,
            "cap": 200,
            "ownership_unverified": 58,
        },
    )
    rows = desk() + [archive()]
    for r in rows:
        if (W / r["id"]).exists():
            r["catalog"] = read(W / r["id"])
    save(D / "layouts.json", rows)
    save(D / "forest.json", forest())
    save(peaks / "peaks.json", ledger())
    for name, src in [
        ("salmon118", D / "layouts.json"),
        ("peaks118", peaks / "peaks.json"),
    ]:
        page = U / name / "index.html"
        if name == "peaks118":
            save(page.parent / "peaks.json", read(src))
        install(page)
