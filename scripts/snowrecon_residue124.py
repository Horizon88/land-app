"""v21.24 Montana. Only anonymous comparisons leave the cadastral session."""

import csv
import io
import json
import re
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
import snowrecon_ends123 as e
from snowrecon_ends123 import US, W, edge, m, read, save, sh, transform

D = US / "residue124"
lock = threading.Lock()
session = requests.Session()
session.trust_env = False
session.headers.update(
    {
        "User-Agent": "SnowRecon/21.24 public mountain terrain research (github.com/Horizon88/land-app)",
        "Accept-Encoding": "identity",
    }
)


def fetch(tag, url, params=None, limit=16000000, headers=None, expected=None):
    with lock:
        file = W / "log"
        log = read(file) if file.exists() else []
        host = urlsplit(url).hostname
        if any(
            v["host"] == host and v["status"] in [401, 403, 499, 429, 503] for v in log
        ):
            return
        free = shutil.disk_usage(W).free
        assert free >= 6 * 2**30 and sum(v["bytes"] for v in log) + limit <= 2**30
        item = {
            "tag": tag,
            "host": host,
            "utc": datetime.now(timezone.utc).isoformat(),
            "status": "error",
            "retry_after": None,
            "bytes": 0,
            "free": free,
        }
        log.append(item)
        try:
            with session.get(
                url,
                params=params,
                headers=headers,
                stream=True,
                allow_redirects=False,
                timeout=25,
            ) as r:
                item.update(
                    status=r.status_code, retry_after=r.headers.get("Retry-After")
                )
                if r.is_redirect:
                    item["redirect"] = r.headers["Location"]
                if r.status_code != (206 if headers else 200):
                    return
                if expected and r.headers.get("Content-Range") != expected:
                    return
                data = r.raw.read(limit + 1, decode_content=True)
                item["bytes"] = len(data)
                if len(data) <= limit:
                    return r.headers, data
        except (requests.RequestException, OSError):
            return
        finally:
            save(file, log)


def get(*a, **kw):
    result = fetch(*a, **kw)
    if result:
        return result[1]


def configure():
    e.get = m.get = get


trio = [e.SG["lots"][i]["parcel"] for i in ("base", "north", "west")]


def sweet():
    import snowrecon_id80 as ref
    from bs4 import BeautifulSoup
    from pyproj import Transformer

    xy = Transformer.from_crs(4326, 32612, always_xy=True).transform
    poly = sh.union_all(
        [
            sh.geometry.shape(x["geometry"])
            for x in e.SG["lots"].values()
            if x["parcel"] in trio
        ]
    )
    site = transform(xy, poly)
    old = read(US / "peaks120/checks.json")
    record = {
        "outcome": "unresolved",
        "parcels": trio,
        "planning": {},
        "permit_samples": [],
        "source": m.MT,
        "operating_25km": old["sites"]["9"]["operating_25km"],
        "trigger_source": "../peaks120/checks.json#sites/9",
        "permit_coverage": "sample only",
        "irs": "https://www.irs.gov/pub/irs-soi/eo_mt.csv",
    }
    for name, url in [
        (
            "Sweet Grass",
            "https://sgcountymt.gov/government-departments/other-departments/planning/subdivisions/",
        ),
        ("Park", "https://www.parkcounty.org/Government-Departments/Planning/"),
    ]:
        queue = [url]
        for j, u in enumerate(queue):
            if j >= 5:
                break
            b = get(name + str(j), u)
            record["planning"][u] = "unknown"
            if not b:
                loc = read(W / "log")[-1].get("redirect", "")
                if (
                    urlsplit(loc).hostname
                    in [
                        urlsplit(u).hostname,
                        "www.sgcountymt.gov",
                        "www.parkcountymt.gov",
                    ]
                    and loc not in queue
                ):
                    queue.append(loc)
                continue
            page = BeautifulSoup(b, "html.parser")
            text = page.get_text(" ", strip=True)
            record["planning"][u] = {
                "parcel_hits": sum(i in text for i in trio),
                "ski_terms": len(
                    re.findall(r"\bski\b|resort|private club", text, re.IGNORECASE)
                ),
                "scope": "public page text only",
            }
            for link in page.select("a[href]"):
                dest = requests.compat.urljoin(u, link["href"])
                if (
                    re.search(
                        "subdiv|plat |survey|development review",
                        link.get_text(),
                        re.IGNORECASE,
                    )
                    and urlsplit(dest).hostname == urlsplit(u).hostname
                    and dest not in queue
                    and not re.search(r"\.docx|\.pdf|[?#]", dest, re.IGNORECASE)
                ):
                    queue.append(dest)
    save(W / "sweet", record)
    for j, (label, url) in enumerate(old["permit_sources"]):
        data = json.loads(
            get(
                "permit" + str(j),
                url + "/" + str([1, 1, 263][j]) + "/query",
                {"where": "1=1", "f": "geojson", "outFields": "*", "outSR": 4326},
            )
            or "{}"
        )
        ds = [
            site.distance(transform(xy, sh.geometry.shape(f["geometry"])))
            for f in data.get("features", [])
            if f["geometry"]
        ]
        record["permit_samples"].append(
            {
                "source": url,
                "layer": [1, 1, 263][j],
                "count": len(ds),
                "nearest_m": min(ds, default=None),
            }
        )
    save(W / "sweet", record)
    b = get("irs", record["irs"])
    rows = list(csv.DictReader(io.StringIO(b.decode("latin1")))) if b else []
    ski = [r for r in rows if re.search(r"\bski\b|snowboard", r["NAME"], re.IGNORECASE)]
    record.update(irs_rows=len(rows), ski_rows=len(ski))

    def norm(s):
        return re.sub("[^A-Z0-9]", "", str(s or "").upper())

    def postal(r, fields):
        return tuple(
            norm(r.get(k))[:5] if "zip" in k.lower() else norm(r.get(k)) for k in fields
        )

    mail = {postal(r, ["STREET", "CITY", "STATE", "ZIP"]) for r in ski}
    names = {norm(r["NAME"]) for r in ski}
    controls = read(US / "site91/field.json")["controls"][:2]

    def cad(**opts):
        d = json.loads(
            get(
                "SG-cad",
                m.MT + "/query",
                dict(
                    f="geojson",
                    outFields="PARCELID,CertificateOfSurvey,Subdivision,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode,PropType,TotalBuildingValue,TotalValue",
                    outSR=4326,
                    **opts,
                ),
            )
            or "{}"
        )
        assert (
            "features" in d
            and not d.get("exceededTransferLimit")
            and not d.get("properties", {}).get("exceededTransferLimit")
        ), d.get("error", {}).get("code")
        return {x["properties"]["PARCELID"]: x for x in d["features"]}

    lots = cad(
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, poly.buffer(0.001).bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    assert set(trio) <= lots.keys()
    refs = cad(
        where="PARCELID IN ("
        + ",".join(repr(i) for c in controls for i in c["lots"])
        + ")"
    )
    indexes = [
        ref.index([ref.identity("MT", refs[i]["properties"]) for i in c["lots"]])
        for c in controls
    ]
    operators = ref.old.operating()
    checks = {}
    for i, f in lots.items():
        g = transform(xy, sh.geometry.shape(f["geometry"]))
        gap = site.distance(g)
        if gap > 5:
            continue
        v = f["properties"]
        pair = ref.identity("MT", v)
        p = postal(v, ["OwnerAddress1", "OwnerCity", "OwnerState", "OwnerZipCode"])
        checks[i] = {
            "gap_m": gap,
            "cos": bool(v["CertificateOfSurvey"]),
            "plat": bool(v["Subdivision"]),
            "trigger": bool(
                re.search(
                    "ski|resort|club|moonlight|big sky",
                    str(v["Subdivision"]) + " " + str(v["CertificateOfSurvey"]),
                    re.IGNORECASE,
                )
            ),
            "operating_hit": pair[0] in operators if pair[0] else None,
            "controls": [
                ref.match(pair, index) if all(pair) else None for index in indexes
            ],
            "irs_name": norm(v["OwnerName"]) in names if ski and pair[0] else None,
            "irs_mail": p in mail if ski and all(p) else None,
            "built": (v["TotalBuildingValue"] or 0) > 0
            or v["PropType"] == "Improved Property",
            "high_value": (v["TotalValue"] or 0) >= 1000000
            or (v["TotalBuildingValue"] or 0) >= 500000,
        }
    record.update(
        controls=controls,
        lots=checks,
        checked=datetime.now(timezone.utc).isoformat(),
        same_record=len({ref.identity("MT", lots[i]["properties"])[0] for i in trio})
        == 1,
    )
    save(W / "sweet", record)


def stage():
    for name in ("blocks", "ends"):
        save(W / name, read(e.D / (name + ".json")))
    blocks = read(W / "blocks")
    ends = read(W / "ends")
    seen = set(e.COMPARE)
    for v in read(e.D / "roles.json").values():
        seen.update(v["parent"].split("+"))
    chosen = []
    for k in e.choices()["Crazies"]:
        x = ends[blocks[k]["best"]]
        if (
            x["rank"] <= 108
            or not x.get("outcome", "").startswith("pending")
            or seen.intersection(k.split("+"))
        ):
            continue
        chosen.append(k)
        seen.update(k.split("+"))
        print(k, x["rank"], flush=True)
        if len(chosen) == 12:
            break
    save(W / "chosen", chosen)
    keys = sorted({i for k in chosen for i in k.split("+") + blocks[k]["adjacent"]})
    m.parcels("new", keys)
    assert set(read(W / "new-lots")) == set(keys)
    batches = [keys[n : n + 7] for n in range(0, len(keys), 7)]
    for j, batch in enumerate(batches):
        save(W / f"new-sma-{j}", {"lots": batch})
        for i in m.ids("new", j) or []:
            m.smaobject(i)
    m.fetch_layer("new", "state", batches)
    m.retain("new")
    e.shortlist()
    e.land()
    for check in read(W / "rule10")["lots"].values():
        assert (
            not (
                check["operating_hits"]
                or check["operating_name_hit"]
                or check["plat_trigger"]
                or any(any(pair) for pair in check["control_hits"])
            )
            and check["gap_m"] > 5
        )


def native():
    import snowrecon_native97 as a

    def chunk(method, url, headers, count, expected):
        assert method == "GET" and count
        data = fetch(
            url.split("/")[-1] + ":" + headers["Range"],
            url,
            limit=count,
            headers=headers,
            expected=expected,
        )
        if not data or len(data[1]) != count:
            raise OSError("range unavailable")
        return data

    a.chunk = chunk
    e.native()
    m.gate.sl.fetch = m.cached
    e.measure()


def triggers():
    from unittest.mock import patch

    import snowrecon_rule120 as a

    poly = sh.union_all(
        [
            sh.geometry.shape(x["geometry"])
            for x in e.SG["lots"].values()
            if x["parcel"] in trio
        ]
    )
    with patch.object(a, "plots", return_value={9: poly}):
        a.ski()
    sg = read(W / "sweet")
    assert all(not x for x in read(W / "triggers")["9"].values())
    sg["trigger_source"] = (
        "OpenSkiMap pinned files via snowrecon_rule120.ski on benchmark trio"
    )
    save(W / "sweet", sg)


def supplement():
    import snowrecon_mtmeasure111 as mt
    from snowrecon_sources120 import clean

    for n, geo in enumerate(read(W / "shapes").values()):
        k = "grid" + str(n)
        if not read(W / (k + ".info"))["missing"]:
            continue
        job = mt.f.n.row(k, sh.geometry.shape(geo))
        _, p, inv = mt.rt.project(job)
        raw = get(
            "TNM-" + k,
            mt.rt.TNM,
            {
                "bbox": ",".join(
                    map(str, transform(inv, p.buffer(75).envelope).bounds)
                ),
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "max": 500,
                "outputFormat": "JSON",
            },
        )
        data = json.loads(raw or "{}")
        urls = sorted({v["downloadURL"] for v in data.get("items", [])})
        if not urls and k == "grid7":
            urls = sorted(
                set(
                    subprocess.check_output(
                        [
                            "rg",
                            "--no-filename",
                            "-o",
                            r'https://prd-tnm.s3.amazonaws.com/[^" ]{1,145}USGS_1M_12_x51y507_MT_Statewide_Phase3_2021_B21.tif',
                            "docs/snowrecon_us",
                            "data",
                            "-g",
                            "*.json",
                        ],
                        text=True,
                    ).splitlines()
                )
            )
        print(k, urls, flush=True)
        if not urls or set(urls) <= set(read(W / (k + ".json"))):
            continue
        save(
            W / (k + ".first"),
            {s: read(W / (k + s)) for s in (".json", ".identity", ".info")},
        )
        save(W / (k + ".json"), urls)
        for s in ("", ".info", ".identity", ".npy"):
            if (W / (k + s)).exists():
                clean(W / (k + s))
        native()


def affiliation():
    import snowrecon_id80 as ref

    sg = read(W / "sweet")

    def cad(tag, **opts):
        data = json.loads(
            get(
                tag,
                m.MT + "/query",
                dict(
                    f="geojson",
                    outSR=4326,
                    geometryPrecision=9,
                    outFields="PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode",
                    **opts,
                ),
            )
            or "{}"
        )
        assert (
            "features" in data
            and not data.get("exceededTransferLimit")
            and not data.get("properties", {}).get("exceededTransferLimit")
        )
        return data["features"]

    fields = cad(
        "comparison-ring", where="PARCELID IN (" + ",".join(map(repr, sg["lots"])) + ")"
    )
    assert len(fields) == len(sg["lots"])
    areas = list(ref.maps())
    for label in ["Big Sky Resort"]:
        poly = next(g for name, g in areas if name == label and g.area > 0)
        features = cad(
            "operating-" + label,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, transform(edge.ll, poly).bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
        pairs = [
            ref.identity("MT", f["properties"])
            for f in features
            if f["geometry"] and e.q.c.geometry(f).intersection(poly).area > 0
        ]
        idx = ref.index(pairs)
        sg.setdefault("references", {})[label] = {
            "intersections": len(pairs),
            "complete": sum(all(x) for x in pairs),
        }
        for f in fields:
            row = f["properties"]
            pair = ref.identity("MT", row)
            checks = sg["lots"][row["PARCELID"]]
            checks[label] = ref.match(pair, idx) if all(pair) else None
            checks["club_terms"] = bool(
                re.search(
                    r"\bSKI\b|RESORT|CLUB|BIG SKY|MOONLIGHT|YELLOWSTONE CLUB",
                    row["OwnerName"] or "",
                    re.IGNORECASE,
                )
            )
        save(W / "sweet", sg)


def component():
    import snowrecon_mtmeasure111 as mt

    m.gate.sl.fetch = m.cached
    views = read(W / "variants")
    tag = "49051807101010000|base"
    v = views[tag]
    full = sh.from_wkb(read(W / "new-kept")[v["parent"]]["retained"])
    trace = transform(edge.xy, e.paths()[v["trace"]][1])
    p = next(g for g in sh.get_parts(full) if g.covers(trace))
    v.update(component_m2=p.area, full_fit=v["fit"], fit=e.fitted(p), road_m=m.road(p))
    if v["road_m"] is None:
        g = transform(edge.ll, p)
        lines = e.q.f.n.roads(g.buffer(0.08), g.centroid.x)
        if lines is not None:
            v["road_m"] = transform(e.q.f.n.w.projector(g.centroid.x)[0], g).distance(
                lines
            )
    print(v, flush=True)
    if (
        v["road_m"] is not None
        and v["road_m"] <= 1000
        and v["fit"]["status"] == "qualified"
    ):
        shapes = read(W / "shapes")
        shapes[tag] = sh.geometry.mapping(transform(edge.ll, p))
        save(W / "shapes", shapes)
        mt.b.W = W
        mt.b.travel()
        v["reason"] = "component eligible for replay"
        save(W / "variants", views)
        e.indexed()
        e.products()
        native()
        e.guards()
    else:
        v["reason"] = (
            "component road unknown"
            if v["road_m"] is None
            else "component road beyond 1000 m"
        )
        save(W / "variants", views)


def publish():
    from pathlib import Path

    import snowrecon_dossiers as d
    import snowrecon_mtmeasure111 as mt
    from check_snowrecon_story import safe

    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read("data/s2p90/control.json")
    flags = read(W / "rule10")
    variants = read(W / "variants")
    shapes = read(W / "shapes")
    kept = read(W / "new-kept")
    ends = read(W / "ends")
    rows = []
    native_info = {}
    for parent in read(W / "chosen"):
        tag = next(
            (k for k in shapes if variants[k]["parent"] == parent), parent + "|base"
        )
        v = variants[tag]
        x = ends[v["trace"]]
        lots = v["lots"]
        checks = {i: flags["lots"][i] for i in lots}
        assert all(
            not (
                c["operating_hits"]
                or c["operating_name_hit"]
                or c["plat_trigger"]
                or any(any(pair) for pair in c["control_hits"])
            )
            and c["gap_m"] > 5
            for c in checks.values()
        )
        outline = shapes.get(tag) or sh.geometry.mapping(
            transform(
                edge.ll, sh.union_all([sh.from_wkb(kept[i]["retained"]) for i in lots])
            )
        )
        row = {
            "id": "MT124-" + str(x["rank"]),
            "label": "Crazies · rank " + str(x["rank"]),
            "trace": v["trace"],
            "parcels": lots,
            "outline": outline,
            "fit": v["fit"],
            "median_m": x["median_m"],
            "p90_m": x["p90_m"],
            "land": "unresolved",
            "flags": checks,
            "lead": False,
            "discretion": False,
        }
        if tag in shapes:
            grid = "grid" + str(list(shapes).index(tag))
            archive = native_info[grid] = {
                suffix: read(W / (grid + "." + suffix))
                for suffix in ("info", "identity", "json", "first")
                if (W / (grid + "." + suffix)).exists()
            }
            assert not archive["info"]["missing"]
            run = read(W / (grid + ".result"))
            sw = run["sweep"]
            guard = read(W / "guards").get(grid)
            fit = guard["governing_fit"] if guard else v["fit"]
            t = guard["governing_terrain"] if guard else run["terrain"]
            margin = (sw["best"] or sw["longest"])["start_m"] - fit["floor_m"]
            gap = 150 - sw["inside"]["drop_m"]
            assert gap > 5 and sw["within"] == 0
            row.update(
                grid=grid,
                native=run,
                guard=guard,
                governing_fit=fit,
                terrain=t,
                start_margin_m=margin,
                status="short",
                reason=f"Best return near a mapped road falls {gap} m short of 150 m.",
            )
        else:
            assert v["road_m"] > 1000
            row.update(
                status="desk",
                reason=f"Nearest mapped road is {v['road_m']} m away. No lidar replay.",
            )
        rows.append(row)
        v["card"] = row["id"]
    items = [[r["id"], None, None, r["outline"]] for r in rows]
    data = mt.b.n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    for r in rows:
        r["travel"] = mt.b.n.travel(data, r["id"])
    log = read(W / "log")
    disk = {
        "tiles": read(W / "tiles"),
        "bytes": sum(i["bytes"] for i in log),
        "before_cleanup": shutil.disk_usage(W).free,
    }
    for name, value in {
        "layouts": rows,
        "roles": variants,
        "native": native_info,
        "boundary": kept,
        "rule10": flags,
        "sweetgrass": read(W / "sweet"),
        "control": cal,
        "requests": log,
        "disk": disk,
    }.items():
        safe(value)
        save(D / (name + ".json"), value)
    d.install(D / "index.html")
    d.build_us()
    subprocess.run(["node", "scripts/dossier_targets.mjs"], check=True)


def finish():
    from unittest.mock import patch

    with patch.object(e, "D", D):
        e.finish()


def subsets():
    """Check each untracked lot separately, including both pairs of a triple."""
    from itertools import combinations

    import snowrecon_idwa110 as old
    import snowrecon_mtmeasure111 as mt

    m.gate.sl.fetch = m.cached
    kept = read(W / "new-kept")
    checks = read(W / "guards")
    for k, guard in checks.items():
        run = read(W / (k + ".result"))
        sw = run["sweep"]
        z, t, info = old.grid(W, k)
        core = guard["track_lots"]
        others = sorted(set(sw["lots"]) - set(core))
        subsets = {}
        for count in range(len(others) + 1):
            for combo in combinations(others, count):
                ids = sorted(core + list(combo))
                p = sh.union_all([sh.from_wkb(kept[i]["retained"]) for i in ids])
                job = mt.f.n.row(k, transform(edge.ll, p))
                epsg, part, inv = mt.rt.project(job)
                assert epsg == info["epsg"]
                fit = e.fitted(p)
                win = z, t, job, part, inv
                terrain = (
                    mt.terrain(win, dict(sw, fit=fit))
                    if fit["status"] == "qualified"
                    else None
                )
                subsets["+".join(ids)] = {
                    "fit": fit,
                    "terrain": terrain,
                    "connected": len(sh.get_parts(p)) == 1,
                    "at_fixed_floor_days": mt.terrain(win, sw)["days"],
                }
                print(
                    k,
                    ids,
                    fit["floor_m"],
                    terrain and terrain["days"],
                    subsets["+".join(ids)]["at_fixed_floor_days"],
                    subsets["+".join(ids)]["connected"],
                    flush=True,
                )
        # Smallest connected route footprint meeting capacity, else track only.
        key = next(
            (
                key
                for key, v in subsets.items()
                if v["connected"] and v["terrain"] and v["terrain"]["days"] >= 3
            ),
            "+".join(sorted(core)),
        )
        governing = subsets[key]
        guard.update(
            subsets=subsets,
            governing_lots=key.split("+"),
            governing_fit=governing["fit"],
            governing_terrain=governing["terrain"],
            lot_roles={
                i: "needed capacity" if i in key.split("+") else "centroid_only"
                for i in others
            },
        )

    save(W / "guards", checks)
