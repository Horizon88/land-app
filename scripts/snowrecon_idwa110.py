"""Replay #689's pinned distinct-stop sweep against native Idaho and Washington grids."""

import hashlib
import json
import subprocess
import sys
from unittest.mock import patch

import numpy as np
import snowrecon_cal74 as cal
import snowrecon_mt96 as m
from affine import Affine
from snowrecon_c68 import W, data, k, r, read, save, scan, sh, transform

D = r.D.parent / "idwa110"
PIN = "10f52814ff60190a99c28af57d9b6ba36bfd4e67"
MT = "06060209101010000"


def folder(suffix):
    return W.with_name(W.name + suffix)


def pinned():
    # Keep the search implementation out of this branch. Use the exact reviewed files.
    for module in ("reach", "sweep"):
        name = "snowrecon_" + module + "109.py"
        (W / name).write_bytes(
            subprocess.check_output(["git", "show", PIN + ":scripts/" + name])
        )
    assert (
        hashlib.sha256((W / "snowrecon_sweep109.py").read_bytes()).hexdigest()
        == "2f898667281e330ebf741497e5913233c882d9516bcef8efd2f806a121c79583"
    )
    with patch.object(sys, "path", [str(W), *sys.path]):
        import snowrecon_sweep109 as sw
    return sw


def grid(root, label):
    info = read(root / (label + ".info"))
    checks = read(root / (label + ".identity"))
    assert (
        not info["missing"]
        and sum(i["valid"] for i in checks) > 0
        and all(i["different"] == 0 and i["resolution_m"] == 1 for i in checks)
    )
    z = np.load(root / (label + ".npy"), mmap_mode="r")
    assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
    x, _, _, y = info["bounds"]
    return z, Affine(1, 0, x, 0, -1, y), info


def sweep(sw, key, geo, fit, travel, z, t):
    job = m.f.n.row(key, geo)
    epsg, p, inv = sw.rt.project(job)
    roads = m.f.n.roads(geo, job["lon"])
    assert roads is not None, key
    payload = {"lots": key.split("+"), "fit": fit, "travel_km": travel}

    def project(src, dest, **kw):
        kw.update(src_crs=epsg, dst_crs=epsg)
        sw.rasterio.warp.reproject(src, dest, **kw)

    assert t.a == 1
    (W / "native").mkdir(exist_ok=True)
    with (
        patch.multiple(
            sw,
            options={key: payload},
            key=None,
            site={"lots": [None]},
            window=lambda i: (z, t, job, p, inv),
            W=W,
            reproject=project,
        ),
        patch.object(sw.f.n, "roads", return_value=roads),
    ):
        return sw.screen(0, key)


def controls():
    sw = pinned()
    info = data("mt96/options")[MT]
    z, t, g = grid(folder("mt"), "mt")
    assert g["sha256"] == info["native"]["sha256"]
    geo = sh.geometry.shape(read(folder("mt") / "jobs")["mt"]["geometry"])
    mt = sweep(sw, MT, geo, info["fit"], info["travel_km"], z, t)
    print(mt["best"])
    original = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":docs/snowrecon_us/reach109/layouts.json"]
        )
    )[MT]
    assert json.loads(json.dumps(mt)) == original
    cal.W = W / "cal"
    cal.init()
    z, t = cal.sg.grid()
    geo = sh.geometry.shape(read(cal.sg.OUT)["card"]["geometry"])
    fit = scan.gate.site_fit(geo)
    # The calibration cache is already bilinearly sampled to the analysis grid.
    _, p, _ = sw.rt.project(m.f.n.row("Sweet Grass", geo))
    mask = sw.geometry_mask([p], z.shape, t, invert=True)
    z = z.astype(float)
    a, b, _, grade = sw.rt.links(z, mask, p, t)
    angle = sw.base_angle(z)
    band = (angle >= 15) & (angle <= 25)
    ok = band.flat[a] & band.flat[b] & (abs(grade) >= 15) & (abs(grade) <= 25)
    high = np.where(grade[ok] > 0, b[ok], a[ok])
    low = np.where(grade[ok] > 0, a[ok], b[ok])
    start, _ = sw.highest(z, high, low)
    ends = np.unique(low)
    sg = {
        "lots": ["40111708101010000", "40111705101010000", "40111707101010000"],
        "floor_m": fit["floor_m"],
        "endpoints": len(ends),
        "drop_m": float((z.flat[start[ends]] - z.flat[ends]).max()),
    }
    assert sg["drop_m"] == 482.558837890625
    sg["sha256"] = hashlib.sha256(z.tobytes()).hexdigest()
    calibration = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert calibration == read(r.g.ROOT / "data/s2p90/control.json")
    save(
        D / "controls.json",
        {"mt": mt, "sg": sg, "calibration": calibration, "pin": PIN},
    )


def reasons(g):
    failed = {i for i, v in g.items() if not v["pass"]}
    ret = g["intermediate"]["value"]
    out = []
    if 120 <= ret <= 150:
        out.append("return")
    if ret >= 150 and failed == {"road"} and g["road"]["value"] <= 2500:
        out.append("road")
    for name, gate in [("supported vertical", "floor"), ("relief", "vertical")]:
        if abs(g[gate]["value"] - 150) <= 20:
            out.append(name)
    return out


def inventory():
    rows = {}
    diff = data("rescreen106/diff")

    def add(src, key, state, ids, t, land, travel, county="", hold=None):
        if not t or t.get("missing") or "gates" not in t:
            return
        g = t["gates"]
        why = reasons(g)
        if land == scan.gate.EXCLUDED:
            hold = land
        if county in ["Kootenai", "Benewah", "Shoshone"]:
            hold = "final " + county
        if "RP38N14E270010A" in ids:
            hold = "Idaho County final"
        if not why and not hold:
            hold = "outside bands"
        rows[src + "/" + key] = {
            "state": state,
            "county": county,
            "ids": ids,
            "land": land,
            "travel": travel,
            "reason": why,
            "status": hold or "15-layout limit",
            "return_m": g["intermediate"]["value"],
            "road_m": g["road"]["value"],
            "vertical_m": g["floor"]["value"],
            "relief_m": g["vertical"]["value"],
            "failed": [i for i, v in g.items() if not v["pass"]],
        }

    for i, x in data("bitterroot80/report").items():
        if x["state"] == "ID":
            add(
                "594",
                i,
                "ID",
                x["lots"],
                x.get("lidar"),
                x["land"],
                x["getting_there_km"],
                "Idaho",
            )
    for i, x in data("id83/report").items():
        if x["county"] != "Klamath":
            add(
                "604",
                i,
                "ID",
                [i],
                x.get("lidar"),
                x["land"],
                x["getting_there_km"],
                x["county"],
            )
    king = data("king101/king")["rows"]
    for i, x in data("floor86/compare").items():
        if x["state"] != "WA":
            continue
        status = king.get(i, {}).get("status", diff["613/WA/" + i]["ownership"])
        add(
            "613",
            i,
            "WA",
            x["lots"],
            {"gates": x["new_gates"]},
            "unresolved",
            x["travel"],
            diff["613/WA/" + i]["county"],
            status if reasons(x["new_gates"]) else None,
        )
    for src, table in [
        ("622", data("gaps88/layouts")),
        ("630", data("retry90/layouts")),
        ("644", data("recovery93/kootenai")["layouts"]),
        ("666", data("king101/native")),
    ]:
        for i, x in table.items():
            county = {
                "622": "Benewah" if i.startswith("RP46") else "Bonner",
                "630": "Klickitat",
                "644": "Kootenai",
                "666": "Valley",
            }[src]
            add(
                src,
                i,
                "WA" if src == "630" else "ID",
                x.get("ids", i.split("+")),
                x.get("terrain"),
                x.get("land"),
                x.get("travel"),
                county,
            )
    for src, sub in [("636", "private91"), ("651", "id95")]:
        for file in sorted((D.parent / sub).glob("*/layouts.json")):
            for i, x in read(file).items():
                add(
                    src + "/" + file.parent.name,
                    i,
                    "WA" if "Cascades" in file.parent.name else "ID",
                    x["ids"],
                    x.get("terrain"),
                    x.get("land"),
                    x.get("travel"),
                    x["county"],
                    None
                    if x["ownership"] in ["single", "same record"]
                    else x["ownership"],
                )
    for card in read(r.g.ROOT / "data/id102/review.json")["cards"]:
        for x in card["sites"]:
            add(
                "669",
                x["county"] + "-" + "+".join(map(str, x["parts"])),
                "ID",
                x["parts"],
                x.get("native"),
                x["rule10"],
                x.get("travel"),
                x["county"],
            )
    bear = data("se103/layouts")
    for i, x in bear.items():
        add(
            "672",
            i,
            "ID",
            x["lots"],
            x.get("native"),
            x["land"],
            x["travel"],
            "Bear Lake",
        )
    for i, x in data("rescreen106/bear").items():
        add(
            "679",
            i,
            "ID",
            bear[i]["lots"],
            x["measurement"],
            x["land"],
            x["travel"],
            "Bear Lake",
        )
    for i, x in data("rescreen106/native").items():
        add(
            "679",
            i,
            "ID",
            diff[i]["ids"],
            x["measurement"],
            x["land"],
            x["travel"],
            diff[i]["county"],
        )
    for i, x in data("c68/layouts").items():
        add(
            "690", i, "ID", x["ids"], x["measurement"], x["land"], x["travel"], "Valley"
        )
    from collections import Counter

    print(Counter((x["county"], x["status"]) for x in rows.values() if x["reason"]))
    queue = [i for i, x in rows.items() if x["status"] == "15-layout limit"]

    def order(i):
        x = rows[i]
        return len(x["failed"]), len(x["ids"]), -x["return_m"], i

    chosen = []
    for county in sorted({rows[i]["county"] for i in queue}):
        pool = [i for i in queue if rows[i]["county"] == county]
        chosen.append(min(pool, key=order))
    chosen.extend(i for i in queue if i.startswith("594/") and i not in chosen)
    chosen += sorted(set(queue) - set(chosen), key=order)[: 15 - len(chosen)]
    for i in chosen:
        rows[i]["status"] = "selected"
    print(chosen)
    save(W / "inventory", rows)


def measure():
    sw = pinned()
    r.start()
    for index, (name, x) in enumerate(read(W / "inventory").items()):
        if x["status"] != "selected":
            continue
        county = x["county"]
        if sys.argv[-1] in ["valley", "others"] and (county == "Valley") != (
            sys.argv[-1] == "valley"
        ):
            continue
        dest = W / (str(index) + ".result")
        if dest.exists():
            continue
        root, label = {
            "Valley": (W, "c68-a"),
            "Bear Lake": (folder("extra"), "bear"),
            "King": (folder("extra"), "native91-00"),
            "Idaho": (
                folder("extra"),
                "IDW7" if name.startswith("594") else "native91-07",
            ),
            "Bonner": (folder("bon"), "bon"),
        }[county]
        cuts = read(
            (root if county in ["Valley", "Bonner"] else folder("lots"))
            / (county + ".cuts")
        )
        p = sh.union_all([sh.from_wkb(cuts[i]["shape"]) for i in x["ids"]])
        assert len(sh.get_parts(p)) == 1
        geo = transform(scan.edge.ll, p)
        fit = scan.gate.site_fit(geo)
        assert fit["status"] == "qualified"
        flags = r.checkmap(geo)
        assert not any(flags.values()) and x["land"] == "unresolved"
        z, t, info = grid(root, label)
        job = m.f.n.row(name, geo)
        epsg, area, _ = sw.rt.project(job)
        assert epsg == info["epsg"]
        a, b, A, B = area.buffer(55).bounds
        i = max(0, int((t.f - B) // 3) * 3)
        j = max(0, int((a - t.c) // 3) * 3)
        sub = z[
            i : int(np.ceil((t.f - b) / 3)) * 3, j : int(np.ceil((A - t.c) / 3)) * 3
        ]
        tr = t * Affine.translation(j, i)
        assert sh.box(*info["bounds"]).covers(area.buffer(5))
        roads = m.f.n.roads(geo, job["lon"])
        assert roads is not None
        print(name, sub.shape, flush=True)
        q = r.g.c.a.m.nw.measure(root / label, "layout", geo, sub, tr, roads)
        assert not q["missing"] and q["fit"]["floor_m"] == fit["floor_m"]
        result = sweep(sw, "+".join(x["ids"]), geo, fit, x["travel"], sub, tr)
        assert result["longest"]["drop_m"] < 150
        metrics = {i: cuts[i]["metrics"] for i in x["ids"]}
        verdict = scan.gate.decision(
            k.r.f.inputs(q),
            fit,
            native_verified=True,
            lots=list(metrics.values()),
            cat_clear=q["routes"]["cat"]["clear"],
            descent_clear=q["routes"]["return"]["clear"],
            land=x["land"],
        )
        assert verdict != "pass"
        print(name, verdict, q["return_m"], result["longest"]["drop_m"], flush=True)
        save(
            dest,
            {
                "key": name,
                "grid": label,
                "measurement": q,
                "sweep": result,
                "verdict": verdict,
                "overlaps": metrics,
                "operating": flags,
            },
        )


def acquire():
    """Use archived product lists. Each step runs with a separate scratch meter."""
    import pyproj
    import snowrecon_c68 as prior

    r.start()
    if W.name.endswith("lots"):
        rows = {
            i: x
            for i, x in data("rescreen106/diff").items()
            if i
            in [
                "636/Central-Cascades/King-3022109001",
                "636/Clearwater/Idaho-RP36N14E030011A",
            ]
        }
        rows["IDW7"] = {
            "county": "Idaho",
            "ids": data("bitterroot80/report")["ID-CD0F8C759A4EADC1"]["lots"],
        }
        rows["bear"] = {
            "county": "Bear Lake",
            "ids": sorted(
                {
                    i
                    for x in data("se103/layouts").values()
                    if x.get("native")
                    for i in x["lots"]
                }
            ),
        }
        save(W / "catalog", rows)
        r.fetch()
        r.masks()
        r.boundaries()
        return
    if W.name.endswith("mt"):
        geo = m.transform(
            m.edge.ll, m.c.geometry({"geometry": data("mt96/upper-polygons")[MT]})
        )
        save(W / "jobs", {"mt": m.f.n.row("mt", geo)})
        save(
            W / "mt.json",
            [
                v["url"]
                for v in data("mt96/options")[MT]["native"]["windows"]
                if "window" in v
            ],
        )
    elif W.name.endswith(("extra", "bon")):
        if W.name.endswith("bon"):
            save(
                W / "catalog", {"bon": {"ids": ["RP57N03W020301A"], "county": "Bonner"}}
            )
            r.fetch()
            r.masks()
            r.boundaries()
            grids = {
                "bon": read(
                    r.g.ROOT / "data/snowrecon_us_blocks_ut_nv_id/windows.json"
                )["windows"]["bonner-extension"]
            }
        else:
            grids = {
                "IDW7": data("bitterroot80/run")["grids"]["IDW7"],
                "bear": data("se103/grids")["se103-4"]["info"],
            }
            for label in ["native91-00", "native91-07"]:
                grids[label] = data("private91/grids")[label]["info"]
        jobs = {}
        for label, g in grids.items():
            inv = pyproj.Transformer.from_crs(g["epsg"], 4326, always_xy=True).transform
            # The native reader pads 60 m, then rounds out to the 3 m lattice.
            p = transform(inv, sh.box(*g["bounds"]).buffer(-61))
            jobs[label] = k.r.b.n.row(label, p)
            save(
                W / (label + ".json"), [v["url"] for v in g["windows"] if "window" in v]
            )
        save(W / "jobs", jobs)
    else:
        prior.D = W
        prior.acquire()
        for label, g in data("c68/grids").items():
            save(W / (label + ".json"), g["products"])
        prior.prepare()
        prior.verify()
        save(W / "jobs", {"c68-a": read(W / "jobs")["c68-a"]})
    k.r.c.native()


if __name__ == "__mp_main__":
    k.r.c.a.e.guard = k.r.guard
    k.r.c.a.e.WORK = W


def flags(x):
    county = x["county"]
    if county == "Valley":
        records = data("king101/Front/contacts")["Valley"]["flags"]
    elif county == "Bear Lake":
        records = {"RP10S44E310000": data("se103/neighbors")["Bear Lake-5107"]}
    elif county == "Bonner":
        records = data("gaps88/sites")[r.g.BON]["checks"]
    elif x["ids"] == ["RP36N14E110010A"]:
        records = {
            x["ids"][0]: data("bitterroot80/report")["ID-CD0F8C759A4EADC1"]["rule10"][0]
        }
    else:
        region = "Central-Cascades" if county == "King" else "Clearwater"
        records = data("private91/" + region + "/layouts")[county + "-" + x["ids"][0]][
            "lot_checks"
        ]
    return {
        i: {a: records[i].get(a) for a in ("improved", "high_value", "recorded_class")}
        for i in x["ids"]
    }


def finish():
    ledger = read(W / "inventory")
    results = {}
    for j, (name, x) in enumerate(ledger.items()):
        if x["status"] != "selected":
            continue
        result = read(W / (str(j) + ".result"))
        assert result["key"] == name
        result["records"] = flags(x)
        results[name] = result
        x["status"] = result["verdict"]
    assert len(results) == 15
    grids = {}
    meters = {}
    for suffix in ["", "mt", "lots", "extra", "bon"]:
        root = folder(suffix)
        meters[suffix or "valley"] = {
            "bytes": int((root / "bytes").read_text()),
            "disk": list(map(int, (root / "disk").read_text().split())),
        }
        for f in root.glob("*.identity"):
            grids[f.stem] = {
                "info": read(root / (f.stem + ".info")),
                "identity": read(f),
            }
    assert sum(x["bytes"] for x in meters.values()) < 2**30
    assert min(min(x["disk"]) for x in meters.values()) >= 6 * 2**30
    north = read(r.g.ROOT / "data/id105/diff.json")["layouts"]
    excluded = [
        x["parts"]
        for x in north
        if x["parts"][0].startswith("ID|") and x["rule10"] == scan.gate.EXCLUDED
    ]
    assert len(excluded) == 48
    save(D / "sources.json", {"meters": meters, "grids": grids, "clearwater": excluded})
    save(
        D / "inventory.json",
        dict(
            sorted(ledger.items(), key=lambda v: v[1]["status"] == scan.gate.EXCLUDED)
        ),
    )
    save(D / "stops.json", results)
    print(sum(x["sweep"]["endpoints"] for x in results.values()))


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        if step not in ("valley", "others"):
            globals()[step]()
