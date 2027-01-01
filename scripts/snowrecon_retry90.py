"""Read-only county retries and source coverage for private corridor selection."""

import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import snowrecon_gaps88 as g
from snowrecon_gaps88 import W, b, c, f, gate, m, read, save, sh, transform

D = g.D.parent / "retry90"
OLD = g.D


def guard():
    line = subprocess.check_output(["df", "-h", "/"]).decode().splitlines()[-1]
    free = (
        int(subprocess.check_output(["df", "-k", "/"]).splitlines()[-1].split()[3])
        * 1024
    )
    if free < 6 * 2**30:
        raise SystemExit("disk stop")
    with (W / "df").open("a") as h:
        print(free, line.split()[3], file=h)
    with (W / "disk").open("a") as h:
        print(free, file=h)
    return free


def setup():
    W.mkdir(exist_ok=True, parents=True)
    D.mkdir(exist_ok=True)
    g.guard = guard
    g.setup()
    g.D = D
    g.SERV["King"] = (f.KING, "PIN", "", "", "APPR_IMPR")
    g.SERV["Okanogan"] = (
        "https://www.okanogancounty.org/government/assessor/",
        "",
        "",
        "",
        "",
    )


def selected():
    retry = {
        k: {
            "county": v["county"],
            "rank": v["rank"],
            "travel": v["travel"],
            "batch": "retry",
        }
        for k, v in read(OLD / "wa.json").items()
        if v["status"] == "adjacency_pending"
    }
    pending = read(OLD / "pending.json")
    return {
        **retry,
        **{k: dict(v, batch="deferred") for k, v in list(pending.items())[:60]},
    }


def retry():
    sites = selected()

    def work(county):
        url, field, names, *_ = g.SERV[county]
        path = W / ("county-" + county)
        out = read(path) if path.exists() else {}
        for k, v in sites.items():
            if v["county"] != county or k in out:
                continue
            time.sleep(1.5 if v["batch"] == "retry" else 0.4)
            v.update(source=url, status="adjacency_pending")
            try:
                if not field:
                    resp = b.rb.checked(url, params={"f": "json"}, timeout=7)
                    resp.raise_for_status()
                    if not resp.json().get("fields"):
                        raise ValueError("no layer")
                    raise ValueError("unverified fields")
                data = g.roots(county, k.split("+"))
                ledger, extra = g.contacts(county, data)
                allrows = {**data, **extra}
                v.update(
                    status="county geometry",
                    contacts=ledger,
                    groups={
                        i: sorted(j for j, (_, u, _) in allrows.items() if g.same(t, u))
                        for i, (_, t, _) in allrows.items()
                    },
                    flags={i: x for i, (_, _, x) in allrows.items()},
                )
                if names:
                    v["screen"] = g.screen(county, allrows, set())
                save(
                    W / ("geometry-" + k),
                    {i: sh.geometry.mapping(a) for i, (a, _, _) in allrows.items()},
                )
            except (OSError, ValueError, KeyError, AssertionError) as exc:
                v["reason"] = type(exc).__name__
            out[k] = v
            print(county, k, v["status"], v.get("reason", ""), flush=True)
            save(path, out)

    m.footprints()
    g.ski()
    g.operating()
    g.exempt("wa")
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(work, sorted({v["county"] for v in sites.values()})))
    save(
        W / "county",
        {k: read(W / ("county-" + v["county"]))[k] for k, v in sites.items()},
    )


def state():
    ledger = read(OLD.parent / "floor86/adjacency.json")
    ids = sorted({i for k in selected() for i in k.split("+")})
    geo = {}
    for batch in c.a.chunks(ids, 18):
        d = m.post(
            f.URL,
            where="ORIG_PARCEL_ID IN (" + ",".join(map(repr, batch)) + ")",
            outFields="ORIG_PARCEL_ID,COUNTY_NM,VALUE_BLDG,VALUE_LAND",
            geometryPrecision=9,
            f="geojson",
            outSR=4326,
        )
        for r in d["features"]:
            v = r["properties"]
            k = v[f.FIELD]
            if str(v["COUNTY_NM"]) == ledger[k]["county"]:
                geo[k] = r
    assert set(geo) == set(ids)
    save(W / "state", geo)
    lots = {}
    for i, r in geo.items():
        a = r["properties"]
        imp, val = a["VALUE_BLDG"], a["VALUE_LAND"]
        flags = {
            "improved": g.improved(imp),
            "high_value": imp + val >= 1e6 if None not in (val, imp) else None,
            "recorded_class": "unknown",
            "public": None,
        }
        lots[i] = (sh.make_valid(sh.geometry.shape(r["geometry"])), (), flags)
    save(W / "screens", g.screen("WA", lots, set()))


def tnm():
    from datetime import date

    import pyproj

    grids = read(OLD / "summary.json")["grids"]
    jobs = {}
    for key, r in grids.items():
        if key.startswith("WA"):
            info = r["info"]
            geom = transform(
                pyproj.Transformer.from_crs(
                    info["epsg"], 4326, always_xy=True
                ).transform,
                sh.box(*info["bounds"]),
            )
            jobs[key] = b.n.row(key, geom)
    save(W / "jobs", jobs)
    c.west.metadata()
    report = {}
    for key in jobs:
        urls = read(W / (key + ".json"))
        before = {w["url"] for w in grids[key]["info"]["windows"]}
        report[key] = {
            "checked": date.today().isoformat(),
            "urls": urls,
            "new": sorted(set(urls) - before),
            "missing": {
                k: v["terrain"]["missing"]
                for k, v in read(OLD / "layouts.json").items()
                if v.get("grid") == key
            },
        }
        print(key, report[key]["new"])
    save(D / "tnm.json", report)


def clip():
    from unittest.mock import patch

    inputs = read(W / "county-Klickitat")
    with patch.object(g, "read", lambda p: inputs if p == D / "wa.json" else read(p)):
        g.waclip()


def plan():
    from unittest.mock import patch

    inputs = read(W / "county-Klickitat")

    def source(p):
        if p == D / "wa.json":
            return inputs
        if p == D / "idaho.json":
            return {}
        return read(p)

    with patch.object(g, "read", source):
        g.plan()
    plans = read(W / "plans")
    old = read(OLD / "layouts.json")
    for k, x in plans.items():
        parents = [
            i for i, v in inputs.items() if tuple(k.split("+")) in g.blocks(i, v)
        ]
        x["parents"] = parents
        if k in old:
            x.update(status=old[k]["status"], source="#622")
            x.pop("grid", None)
            if "terrain" in old[k]:
                x["terrain"] = old[k]["terrain"]
    save(W / "plans", plans)
    print(Counter(x.get("grid", x["status"]) for x in plans.values()))


def controls():
    import json

    result = read(OLD / "summary.json")["controls"]
    pin = "46d2faee3711d3e1ec6a5b276297dca550120100"
    source = "data/snowrecon_us_coverage88/affiliation.json"
    evidence = json.loads(c.pinned(pin, source))
    for i, v in evidence["comparisons"].items():
        if v["complete"] and v["match"]:
            result.insert(
                -1,
                {
                    "label": "Wyoming " + i,
                    "lots": [i],
                    "land": gate.EXCLUDED,
                    "source": pin + "/" + source,
                },
            )
    return result


def publish():
    records = read(W / "county")
    ledger = read(g.D.parent / "floor86/adjacency.json")
    screens = read(W / "screens")
    layouts = read(W / "plans")
    layers = read(D / "layers.json")
    travel = g.prev.travel(
        {i: sh.geometry.shape(p) for i, p in read(W / "footprints").items()}
    )
    grids = {}
    for k, v in layouts.items():
        v["travel"] = travel.get(k, records[v["parent"]]["travel"])
        if "grid" not in v:
            continue
        label = v["grid"]
        grids[label] = {
            "info": read(W / (label + ".info")),
            "identity": read(W / (label + ".identity")),
        }
        t = read(W / (k + ".result"))
        v["terrain"] = t
        if t["missing"]:
            v["status"] = "pending_lidar"
            continue
        assert grids[label]["identity"] and all(
            x["different"] == 0 and x["resolution_m"] == 1
            for x in grids[label]["identity"]
        )
        t.update(
            cat_clear=t["routes"]["cat"]["clear"],
            return_clear=t["routes"]["return"]["clear"],
        )
        v["status"] = gate.decision(
            f.inputs(t),
            v["fit"],
            native_verified=True,
            lots=[layers[i] for i in k.split("+")],
            cat_clear=t["cat_clear"],
            descent_clear=t["return_clear"],
            land=v["land"],
        )
    for k, v in records.items():
        ids = k.split("+")
        if "contacts" not in v:
            v["state_only"] = {i: ledger[i]["neighbours"] for i in ids}
        if "screen" not in v:
            v["screen"] = {i: screens[i] for i in ids}
            for i in ids:
                for field, value in v.get("flags", {}).get(i, {}).items():
                    if value is not None and field in ("improved", "high_value"):
                        v["screen"][i][field] = value
        groups = v.get("groups", {})
        v["ownership"] = "unverified"
        if all(groups.get(i) for i in ids):
            v["ownership"] = (
                "same record"
                if set(ids) <= set(groups[ids[0]])
                else "multi_owner_assemblage"
            )
        v["outcomes"] = Counter(
            x["status"] for x in layouts.values() if k in x["parents"]
        )
    save(D / "sites.json", records)
    save(D / "layouts.json", layouts)
    save(D / "deferred.json", dict(list(read(OLD / "pending.json").items())[60:]))
    save(D / "grids.json", grids)
    print(Counter(x["status"] for x in layouts.values()))
    print(Counter((x["batch"], x["status"]) for x in records.values()))


def summary():
    sizes = [int((p / "bytes").read_text()) for p in [W, W / "ctrl"]]
    free = [
        int(line.split()[0])
        for p in [W, W / "ctrl"]
        for line in (p / "df").read_text().splitlines()
    ]
    assert sum(sizes) <= 2**31 and min(free) >= 6 * 2**30
    save(
        D / "summary.json",
        {
            "bytes": sum(sizes),
            "free_bytes": free,
            "sha256": c.SHA,
            "controls": controls(),
            "operating_sources": read(W / "pins"),
            "module_status": "S2-P pending merge",
        },
    )
    print(sum(sizes), min(free))


if __name__ == "__main__":
    import sys

    setup()
    for op in sys.argv[1:]:
        {
            "native": g.wag,
            "measure": g.measure,
            "controls": g.controls,
            "retry": retry,
            "state": state,
            "tnm": tnm,
            "clip": clip,
            "plan": plan,
            "publish": publish,
            "summary": summary,
        }[op]()
