"""ID/WA same-record neighbor audit and remaining stop sweeps."""

import sys
from itertools import combinations

import pyproj
import snowrecon_blocks91 as b
import snowrecon_idwa110 as prev
from snowrecon_idwa110 import W, data, folder, k, r, read, save, scan, sh, transform

D = prev.D.parent / "idwa111"
ROOTS = {"Idaho": "RP36N14E110010A", "Kootenai": "48N01E345800"}


def neighbors():
    r.start()
    for county, anchor in ROOTS.items():
        file = W / (county + ".ledger")
        if file.exists():
            continue
        g = r.g
        g.SERV[county] = b.services(county)
        lots = g.roots(county, [anchor])
        assert lots[anchor][1]
        links = {}
        for _ in range(5):
            unseen = {i: v for i, v in lots.items() if i not in links}
            if not unseen:
                break
            for i, parcel in unseen.items():
                found, more = g.contacts(county, {i: parcel})
                links.update(found)
                lots.update(more)
        assert set(links) == set(lots)
        assert all(g.same(lots[anchor][1], x[1]) for x in lots.values())
        print(county, len(lots), [len(v) for v in links.values()], flush=True)
        save(
            W / (county + "-0.geo"),
            {i: [sh.geometry.mapping(x[0])] for i, x in lots.items()},
        )
        save(file, {"contacts": links, "flags": {i: x[2] for i, x in lots.items()}})
    r.masks()
    r.boundaries()
    from unittest.mock import patch

    with patch.object(r, "D", W):
        r.maps()


def fetch(grids):
    r.start()
    jobs = {}
    for label, info in grids.items():
        inv = pyproj.Transformer.from_crs(info["epsg"], 4326, always_xy=True).transform
        p = transform(inv, sh.box(*info["bounds"]).buffer(-61))
        jobs[label] = k.r.b.n.row(label, p)
        save(
            W / (label + ".json"), [v["url"] for v in info["windows"] if "window" in v]
        )
    save(W / "jobs", jobs)
    k.r.c.native()
    for label, info in grids.items():
        assert prev.grid(W, label)[2]["sha256"] == info["sha256"]


def blocks():
    fetch(
        {
            "Idaho": data("bitterroot80/run")["grids"]["IDW7"],
            "Kootenai": data("recovery93/kootenai")["grid"],
        }
    )


def queue():
    return [
        (i, x)
        for i, x in data("idwa110/inventory").items()
        if x["status"] == "15-layout limit"
    ]


def parcels():
    county = "Valley" if W.name.endswith("Valley") else "Bear Lake"
    rows = [x for _, x in queue()[:30] if x["county"] == county]
    ids = sorted({i for x in rows for i in x["ids"]})
    url, field = r.service(county)
    for n, i in enumerate(ids):
        path = W / (county + "-" + str(n) + ".geo")
        if path.exists():
            continue
        features = r.e.get(
            url + "/query",
            where=field + "=" + repr(i),
            outFields=field,
            outSR=4326,
            geometryPrecision=9,
            f="geojson",
        )["features"]
        assert len(features) == 1 and str(features[0]["properties"][field]).strip() == i
        save(path, {i: [features[0]["geometry"]]})
    r.masks()
    r.boundaries()
    from unittest.mock import patch

    with patch.object(r, "D", W):
        r.maps()


def valley():
    import requests

    g = data("c68/grids")["c68-a"]
    q = g["query"]
    if not (W / "catalog").exists():
        try:
            response = r.e.get(
                q["url"],
                bbox=",".join(map(str, q["bbox"])),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=100,
                outputFormat="JSON",
            )
        except requests.HTTPError as exc:
            if exc.response.status_code != 504:
                raise
            save(W / "catalog", {"status": 504, "source": "#690"})
        else:
            urls = sorted({v["downloadURL"] for v in response["items"]})
            assert urls == g["products"] and response["total"] == len(urls)
            save(W / "catalog", {"status": 200, "source": "USGS TNM", "products": urls})
    fetch({"Valley": g["info"]})


def bear():
    fetch({"Bear Lake": data("se103/grids")["se103-4"]["info"]})


def admissible(base, other, edge):
    return bool(
        base and base == other and edge["same_record"] is True and edge["shared_m"] > 0
    )


def connected(ids, edges):
    seen = {ids[0]}
    for _ in ids:
        seen.update(j for i in list(seen) for j in edges[i] if j in ids)
    return seen == set(ids)


def opaque(county):
    source = read(W / (county + ".ledger"))
    lots = source["contacts"]
    names = [ROOTS[county]] + sorted(set(lots) - {ROOTS[county]})
    names += sorted(
        {x["lot"] for contacts in lots.values() for x in contacts} - set(names)
    )
    code = {i: county[0] + str(n + 1).zfill(2) for n, i in enumerate(names)}
    token = county[0] + "-block"
    same = {
        x["lot"]
        for contacts in lots.values()
        for x in contacts
        if x["same_record"] is True
    }
    block = {i: token if i in same or i in lots else None for i in names}
    edges = {i: set() for i in lots}
    ledger = {}
    for i, links in lots.items():
        ledger[code[i]] = []
        for item in links:
            j = item["lot"]
            ok = admissible(block[i], block[j], item)
            if ok:
                assert j in lots
                edges[i].add(j)
            reason = (
                "same block, shared edge"
                if ok
                else "point contact"
                if item["kind"] == "point"
                else "public"
                if item["public"]
                else "different record"
                if item["same_record"] is False
                else "unresolved"
            )
            ledger[code[i]].append(
                dict(item, lot=code[j], block=block[j], eligible=ok, reason=reason)
            )
    return (
        code,
        edges,
        {
            "anchor": code[names[0]],
            "block": token,
            "contacts": ledger,
            "flags": {code[i]: x for i, x in source["flags"].items()},
        },
    )


def targets(county):
    if county in ROOTS:
        code, edges, ledger = opaque(county)
        save(W / (county + ".public"), ledger)
        anchor = ROOTS[county]
        for n in range(min(5, len(edges))):
            for others in combinations(sorted(set(edges) - {anchor}), n):
                ids = [anchor, *others]
                if connected(ids, edges):
                    row = (
                        data("recovery93/kootenai")["layouts"]["+".join(sorted(ids))]
                        if county == "Kootenai"
                        else data("idwa110/inventory")["594/ID-CD0F8C759A4EADC1"]
                    )
                    yield (
                        "+".join(code[i] for i in ids),
                        ids,
                        [code[i] for i in ids],
                        row["travel"],
                    )
    else:
        for index, (key, x) in enumerate(queue()[:30], 1):
            if county != x["county"]:
                continue
            ids = x["ids"]
            if county == "Valley":
                v = data("king101/Front/contacts")["Valley"]
                assert all(set(ids) <= set(v["groups"][i]) for i in ids)
                links = v["contacts"]
            else:
                v = data("se103/neighbors")
                links = {x["lot"]: x["contacts"] for x in v.values() if x["lot"] in ids}
            edges = {
                i: {
                    x["lot"]
                    for x in links.get(i, [])
                    if x["same_record"] and x["shared_m"] > 0
                }
                for i in ids
            }
            for i in ids:
                for j in edges[i] & set(ids):
                    edges[j].add(i)
            assert connected(ids, edges), key
            yield f"q{index:02}", ids, ids, x["travel"]


def measure():
    import os

    import numpy as np
    from affine import Affine

    r.start()
    # Serialize local extraction of the pinned files across optional workers.
    import fcntl

    with (W / "pin.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sw = prev.pinned()
    for county in (
        ROOTS
        if W.name.endswith("block")
        else ["Valley" if W.name.endswith("Valley") else "Bear Lake"]
    ):
        z, t, info = prev.grid(W, county)
        cuts = read(W / (county + ".cuts"))
        for seq, (name, ids, labels, travel) in enumerate(targets(county)):
            if seq % int(os.getenv("IDWA_WORKERS", "1")) != int(
                os.getenv("IDWA_INDEX", "0")
            ):
                continue
            dest = W / (name + ".result")
            if dest.exists():
                continue
            p = sh.union_all([sh.from_wkb(cuts[i]["shape"]) for i in ids])
            assert len(sh.get_parts(p)) == 1, name
            geo = transform(scan.edge.ll, p)
            flags = r.checkmap(geo)
            assert not any(flags.values())
            fit = scan.gate.site_fit(geo)
            assert fit["status"] == "qualified"
            job = prev.m.f.n.row(name, geo)
            epsg, area, _ = sw.rt.project(job)
            assert epsg == info["epsg"] and sh.box(*info["bounds"]).covers(
                area.buffer(5)
            )
            a, bottom, A, B = area.buffer(55).bounds
            i = max(0, int((t.f - B) // 3) * 3)
            j = max(0, int((a - t.c) // 3) * 3)
            sub = z[
                i : int(np.ceil((t.f - bottom) / 3)) * 3,
                j : int(np.ceil((A - t.c) / 3)) * 3,
            ]
            tr = t * Affine.translation(j, i)
            roads = prev.m.f.n.roads(geo, job["lon"])
            assert roads is not None
            q = r.g.c.a.m.nw.measure(W / county, "layout", geo, sub, tr, roads)
            assert not q["missing"] and q["fit"]["floor_m"] == fit["floor_m"]
            sweep = prev.sweep(sw, "+".join(labels), geo, fit, travel, sub, tr)
            metrics = {label: cuts[i]["metrics"] for label, i in zip(labels, ids)}
            verdict = scan.gate.decision(
                k.r.f.inputs(q),
                fit,
                native_verified=True,
                lots=list(metrics.values()),
                cat_clear=q["routes"]["cat"]["clear"],
                descent_clear=q["routes"]["return"]["clear"],
                land="unresolved",
            )
            print(name, verdict, q["return_m"], sweep["longest"]["drop_m"], flush=True)
            save(
                dest,
                {
                    "county": county,
                    "measurement": q,
                    "sweep": sweep,
                    "verdict": verdict,
                    "overlaps": metrics,
                    "operating": flags,
                },
            )


def trigger(q):
    """A single terrain miss outside discretion or a small road miss."""
    failed = {i: v for i, v in q["gates"].items() if not v["pass"]}
    if "steep" in failed and all(
        q["routes"][name]["clear"] for name in ["cat", "return"]
    ):
        del failed["steep"]
    if len(failed) != 1:
        return False
    key, v = next(iter(failed.items()))
    if key == "road":
        return 0 < v["value"] - v["threshold"] <= 250
    return (
        key in ("intermediate", "floor", "vertical")
        and 5 < v["threshold"] - v["value"] <= 10
    )


def figures(x):
    s = x["sweep"]
    t = x["measurement"]
    best = s["longest"]
    return {
        "return_m": best["drop_m"],
        "road_m": best["road_m"],
        "vertical_m": t["vertical_m"],
        "days": t["days"],
        "short_m": 150 - best["drop_m"],
        "stops": s["endpoints"],
    }


def compare():
    import rasterio.features

    root = folder("block")
    output = {}
    for county, anchor in ROOTS.items():
        ledger = read(root / (county + ".public"))
        plots = read(root / (county + ".cuts"))
        z, t, _info = prev.grid(root, county)
        code = {
            i: county[0] + str(n + 1).zfill(2)
            for n, i in enumerate([anchor] + sorted(set(plots) - {anchor}))
        }
        extremes = {}
        for i, x in plots.items():
            geo = transform(scan.edge.ll, sh.from_wkb(x["shape"]))
            _, area, _ = scan.gate.rt.project(prev.m.f.n.row(code[i], geo))
            mask = rasterio.features.geometry_mask([area], z.shape, t, invert=True)
            extremes[code[i]] = {
                "high_m": float(z[mask].max()),
                "low_m": float(z[mask].min()),
            }
        base = ledger["anchor"]
        cases = {}
        for path in sorted(root.glob(base + "*.result")):
            x = read(path)
            prior = (
                data("recovery93/kootenai")["layouts"] if county == "Kootenai" else None
            )
            if prior:
                ids = "+".join(
                    sorted(i for i, v in code.items() if v in path.stem.split("+"))
                )
                old = prior[ids]["terrain"]
            else:
                old = data("idwa110/stops")["594/ID-CD0F8C759A4EADC1"]["measurement"]
            x["prior"] = {
                i: old[i] for i in ["return_m", "vertical_m", "days", "road_m"]
            }
            cases[path.stem] = x
        assert len(cases) == (1 if county == "Idaho" else 8)
        for key, x in cases.items():
            x["added"] = key.split("+")[1:]
            x["before"] = figures(cases[base])
            x["after"] = figures(x)
            assert x["after"]["return_m"] >= x["before"]["return_m"]
        output[county] = {"ledger": ledger, "extremes": extremes, "cases": cases}
    save(D / "blocks.json", output)


def publish():
    labels = {}
    results = {}
    rows = {}
    fields = ["recorded_class", "high_value", "improved"]
    records = data("king101/Front/contacts")["Valley"]["flags"]
    records.update({x["lot"]: x for x in data("se103/neighbors").values() if x["lot"]})
    for index, (source, x) in enumerate(queue(), 1):
        county = x["county"]
        key = f"q{index:02}"
        for i in x["ids"]:
            if i not in labels:
                labels[i] = "L" + str(len(labels) + 1).zfill(2)
        row = {
            k: x[k]
            for k in [
                "county",
                "travel",
                "return_m",
                "road_m",
                "vertical_m",
                "relief_m",
                "failed",
            ]
        }
        row.update(
            source_pr=int(source.split("/")[0]),
            lots=[labels[i] for i in x["ids"]],
            records={
                labels[i]: {f: records[i].get(f) for f in fields} for i in x["ids"]
            },
        )
        if index > 30:
            row.update(
                status="pending", reason="30-layout replay limit, in #691 ledger order"
            )
        else:
            path = folder(county.split()[0]) / (key + ".result")
            v = read(path)
            assert v["sweep"]["lots"] == x["ids"]
            v["sweep"]["lots"] = row["lots"]
            v["overlaps"] = {labels[i]: z for i, z in v["overlaps"].items()}
            row.update(
                status="done", after=figures(v), trigger=trigger(v["measurement"])
            )
            results[key] = v
        rows[key] = row
    assert len(rows) == 42 and len(results) == 30
    save(D / "queue.json", rows)
    save(D / "stops.json", results)


def evidence():
    meters = {}
    grids = {}
    for suffix in ["block", "mt", "Valley", "Bear"]:
        root = folder(suffix)
        meters[suffix] = {
            "bytes": int((root / "bytes").read_text()),
            "disk": list(map(int, (root / "disk").read_text().split())),
        }
        for p in root.glob("*.identity"):
            grids[p.stem] = {
                "identity": read(p),
                "info": read(root / (p.stem + ".info")),
            }
    assert sum(v["bytes"] for v in meters.values()) < 2**30
    assert min(min(v["disk"]) for v in meters.values()) >= 6 * 2**30
    assert read(W / "controls.json") == data("idwa110/controls")
    save(
        D / "audit.json",
        {
            "grids": grids,
            "meters": meters,
            "controls": read(W / "controls.json"),
            "catalog": read(folder("Valley") / "catalog"),
            "pins": read(folder("block") / "pins"),
        },
    )


def controls():
    prev.D = W
    prev.controls()


if __name__ == "__mp_main__":
    k.r.c.a.e.guard = k.r.guard
    k.r.c.a.e.WORK = W
if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()
