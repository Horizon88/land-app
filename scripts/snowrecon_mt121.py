"""Rebuild Montana polygons from one cadastral export, no recorded identities."""

import json
import subprocess
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import snowrecon_remainder104 as q
import snowrecon_us_gates as gate
from snowrecon_remainder104 import edge, sh, transform
from snowrecon_sources120 import W, free, get, history, marked, read, save

D = Path("docs/snowrecon_us/mt121")
PIN = "576c349d"
MT = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"


@lru_cache(None)
def prior(name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_mt119/" + name + ".json"]
        )
    )


def priority():
    return next(
        k for k, v in prior("population").items() if v["native_m"] == 175.6771240234375
    )


def comparisons():
    sets = defaultdict(list)
    for k, row in prior("extensions").items():
        for key, v in row["extensions"].items():
            if v["status"] == "missing_cache":
                sets[key].append(dict(v, original=k))
    assert len(sets) == 412 and sum(map(len, sets.values())) == 1027
    return sets


def order(key):
    def score(v):
        p = prior("population")[v["original"]]
        return (
            -max(p.get("p90_m") or 0, p.get("native_m") or 0),
            p["stations"][5]["km"],
            v["root"],
        )

    return min(map(score, comparisons_cached()[key]))


comparisons_cached = lru_cache(None)(comparisons)


def fse():
    return [priority(), *prior("missing")]


def parcels(tag, keys):
    groups = defaultdict(list)
    for k in keys:
        for parcel in k.split("+"):
            if parcel not in groups[parcel[:2]]:
                groups[parcel[:2]].append(parcel)
    out = {}
    for county, lots in groups.items():
        for n in range(0, len(lots), 30):
            batch = lots[n : n + 30]
            name = f"{tag}-dnrc-{county}-{n}"
            p = W / name
            if not p.exists():
                b = get(
                    name,
                    MT + "/query",
                    {
                        "where": "PARCELID IN ("
                        + ",".join(repr(i) for i in batch)
                        + ")",
                        "outFields": "PARCELID",
                        "outSR": 4326,
                        "geometryPrecision": 9,
                        "f": "geojson",
                    },
                )
                d = json.loads(b or "{}")
                assert not d.get("exceededTransferLimit")
                rows = {
                    x["properties"]["PARCELID"]: x["geometry"]
                    for x in d.get("features", [])
                    if x.get("geometry")
                }
                assert set(rows) <= set(batch)
                save(p, rows)
            out.update(read(p))
    save(W / (tag + "-lots"), out)
    print(tag, len(out), sum(map(len, groups.values())), flush=True)


def fetch_layer(tag, layer, keys):
    url, where = {
        "sma": (q.u.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')"),
        "state": (q.a.b.STATE, "1=1"),
    }[layer]
    lots = read(W / (tag + "-lots"))
    for j, batch in enumerate(keys):
        label = f"{tag}-{layer}-{j}"
        file = W / label
        if file.exists():
            continue
        rings = [
            list(sh.ops.orient(g, sign=-1).exterior.coords)
            for g in sh.get_parts(
                sh.union_all([sh.geometry.shape(lots[k]).envelope for k in batch])
            )
        ]
        b = get(
            label,
            url + "/query",
            {
                "f": "geojson",
                "geometry": json.dumps({"rings": rings}, separators=(",", ":")),
                "geometryType": "esriGeometryPolygon",
                "inSR": 4326,
                "outSR": 5070,
                "spatialRel": "esriSpatialRelIntersects",
                "where": where,
                "outFields": "OBJECTID",
                "returnZ": "false",
                "returnM": "false",
            },
            limit=16000000,
        )
        try:
            d = json.loads(b or "{}")
        except ValueError:
            d = {}
        good = (
            "features" in d
            and not d.get("exceededTransferLimit")
            and not d.get("properties", {}).get("exceededTransferLimit")
            and all(x.get("geometry") for x in d["features"])
        )
        save(
            file,
            {
                "lots": batch,
                "geoms": [v["geometry"] for v in d["features"]] if good else None,
                "error": d.get("error", {}).get("code"),
            },
        )
        print(label, len(b or ""), good, len(d.get("features", [])), flush=True)


def boundaries(tag):
    from concurrent.futures import ThreadPoolExecutor

    groups = defaultdict(list)
    for i in read(W / (tag + "-lots")):
        groups[i[:2]].append(i)
    batches = [v[n : n + 10] for v in groups.values() for n in range(0, len(v), 10)]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda layer: fetch_layer(tag, layer, batches), ["sma", "state"]))


def ids(tag, j):
    src = read(W / f"{tag}-sma-{j}")
    rows = read(W / (tag + "-lots"))
    rings = [
        list(sh.ops.orient(g, sign=-1).exterior.coords)
        for g in sh.get_parts(
            sh.union_all([sh.geometry.shape(rows[k]).envelope for k in src["lots"]])
        )
    ]
    opts = {
        "f": "json",
        "geometry": json.dumps({"rings": rings}, separators=(",", ":")),
        "geometryType": "esriGeometryPolygon",
        "inSR": 4326,
        "where": "ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
        "returnIdsOnly": "true",
    }
    key = f"{tag}-ids-{j}"
    if not (W / key).exists():
        b = get(key, q.u.SMA + "/query", opts)
        d = json.loads(b or "{}")
        if "objectIds" in d:
            save(W / key, d["objectIds"] or [])
    return read(W / key) if (W / key).exists() else None


def smaobject(i):
    p = W / f"public-{i}"
    if p.exists():
        return sh.from_wkb(p.read_bytes())
    for precision, cap in [(3, 48000000), (2, 95000000)]:
        b = get(
            f"public-{i}-{precision}",
            q.u.SMA + "/query",
            {
                "objectIds": str(i),
                "outFields": "OBJECTID",
                "outSR": 5070,
                "returnM": "false",
                "returnZ": "false",
                "f": "geojson",
                "geometryPrecision": precision,
            },
            limit=cap,
        )
        if not b:
            continue
        v = json.loads(b)
        if len(v.get("features", [])) != 1:
            continue
        g = sh.from_geojson(b)
        p.write_bytes(g.wkb)
        print(i, len(b), g.bounds, flush=True)
        return g
    return None


@lru_cache(None)
def masks():
    cache = Path.home() / ".cache/snowrecon/us"
    _, _, geos, cols = edge.pyogrio.raw.read(
        f"/vsizip/{cache / 'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Own_Type"],
    )
    trees = {"pad": q.u.index(sh.from_wkb(geos[cols[0] != "PVT"]))}
    with edge.fiona.open("zip://" + str(cache / "tl_2025_us_aiannh.zip")) as src:
        trees["tribal"] = q.u.index(
            [
                transform(edge.xy, sh.geometry.shape(x.geometry))
                for x in src.filter(bbox=(-117, 44, -104, 50))
            ]
        )
    return trees


def retain(tag):
    geos = read(W / (tag + "-lots"))
    out = {}
    for file in sorted(W.glob(tag + "-state-*")):
        state = read(file)
        j = file.name.split("-")[-1]
        nums = ids(tag, j)
        raw = [smaobject(i) for i in nums or []]
        if state["geoms"] is None or nums is None or None in raw:
            print("missing layer", j)
            continue
        trees = {
            **masks(),
            "state": q.u.index([sh.geometry.shape(g) for g in state["geoms"]]),
            "sma": q.u.index(raw),
        }
        for k in state["lots"]:
            g = q.c.geometry({"geometry": geos[k]})
            public = {
                src: edge.clip(tree, g.envelope.buffer(10).envelope)
                for src, tree in trees.items()
            }
            p, checks = q.permitted_footprint(g, public)
            out[k] = {
                "checks": checks,
                "retained": p.wkb_hex,
                "raw_m2": g.area,
                "kept_m2": p.area,
            }
        save(W / (tag + "-kept"), out)
    return out


def cached(name, url):
    return (gate.sl.CACHE / name).read_text()


def fit(g):
    point = transform(edge.ll, g).centroid
    lat, lon = point.y, point.x
    f = gate.floor(lat, lon, 60)
    valid = []
    for km, k in sorted(
        (gate.sl.distance((lat, lon), p), k)
        for k, (_, _, p) in gate.inventory().items()
    ):
        if gate.annual(k):
            valid.append((km, k))
        if len(valid) == 6:
            break
    return dict(
        lat=lat,
        lon=lon,
        sixth_km=valid[5][0],
        sixth_station=valid[5][1],
        **{k: f[k] for k in ("n", "r2", "floor_m")},
    )


def union(kept, key):
    parts = key.split("+")
    if any(k not in kept or kept[k]["kept_m2"] == 0 for k in parts):
        return None
    return sh.union_all([sh.from_wkb(kept[k]["retained"]) for k in parts])


def runfse():
    gate.sl.fetch = cached
    kept = retain("fse")
    for k in fse():
        g = union(kept, k)
        print(k, fit(g) if g else None, flush=True)


def ext():
    from concurrent.futures import ThreadPoolExecutor

    parcels("ext", sorted(comparisons_cached(), key=order))
    groups = defaultdict(list)
    for k in read(W / "ext-lots"):
        groups[k[:2]].append(k)
    batches = [v[n : n + 10] for v in groups.values() for n in range(0, len(v), 10)]

    def public():
        allids = set()
        for j, batch in enumerate(batches):
            save(W / f"ext-sma-{j}", {"lots": batch})
            allids.update(ids("ext", j) or [])
        print("objects", len(allids), flush=True)
        for i in sorted(allids):
            smaobject(i)

    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(public)
        fetch_layer("ext", "state", batches)
        a.result()
    retain("ext")


def edges(k, kept):
    from itertools import combinations

    shapes = {x: sh.from_wkb(kept[x]["retained"]) for x in k.split("+")}
    links = []
    for i, j in combinations(shapes, 2):
        common = shapes[i].boundary.intersection(shapes[j].boundary).length
        if common > 0:
            links.append([i, j, common])
    return links


def fits():
    gate.sl.fetch = cached
    out = {}
    for tag, keys in [("fse", fse()), ("ext", sorted(comparisons_cached(), key=order))]:
        parts = read(W / (tag + "-kept"))
        for k in keys:
            g = union(parts, k)
            r = out[tag + ":" + k] = {
                "group": tag,
                "key": k,
                "candidate": False,
                "discretion": False,
            }
            if g is None:
                r.update(
                    status="missing_geometry",
                    missing=[
                        x
                        for x in k.split("+")
                        if x not in parts or not parts[x]["kept_m2"]
                    ],
                )
                continue
            f = fit(g)
            r.update(
                fit=f,
                area_m2=g.area,
                edges=edges(k, parts),
                status="still_n5"
                if f["n"] == 5
                else "r2_fail"
                if f["floor_m"] is None
                else "role_check",
            )
        print(
            tag,
            Counter(v["status"] for v in out.values() if v["group"] == tag),
            flush=True,
        )
    save(W / "fits", out)


def road(p):
    g = transform(edge.ll, p)
    lines = q.f.n.roads(g, g.centroid.x)
    if lines is None or lines.is_empty:
        return None
    return transform(q.f.n.w.projector(g.centroid.x)[0], g).distance(lines)


def role(before, after):
    a, b = before.get("maximum_m"), after.get("maximum_m")
    c, d = before.get("road_m"), after.get("road_m")
    tag = "centroid_only"
    if None not in (c, d) and c > 1000 >= d:
        tag = "road_lot"
    elif None not in (a, b) and b - a > 10:
        tag = "return_lot"
    return {
        "role": tag,
        "without_proxy_m": a,
        "with_proxy_m": b,
        "without_road_m": c,
        "with_road_m": d,
    }


def local(tile, _):
    p = Path.home() / ".cache/snowrecon/us/dem" / f"USGS_13_{tile}.tif"
    if not p.exists():
        raise FileNotFoundError(tile)
    return p


def screen(k):
    from unittest.mock import patch

    import snowrecon_batch104 as proxy

    dest = W / ("check-" + k)
    if dest.exists():
        return read(dest)
    p = union(read(W / "ext-kept"), k)
    f = fit(p)
    with patch.object(proxy, "W", W), patch.object(proxy.paths, "source", local):
        try:
            rec = proxy.check(p, f["floor_m"])
        except FileNotFoundError as e:
            rec = {"missing_tile": str(e)}
    rec.update(road_m=road(p), kind="10 m estimate")
    if rec.get("maximum_m") is not None:
        rec["p90_m"] = rec["maximum_m"] * proxy.paths.ratio["p90"]
    save(dest, rec)
    return rec


def jobs():
    queue = []
    for v in read(W / "fits").values():
        if v["status"] != "role_check":
            continue
        k = v["key"]
        queue.append(k)
        for x in comparisons_cached()[k]:
            for lot in x["edges_m"]:
                queue.append("+".join(i for i in k.split("+") if i != lot))
    return list(dict.fromkeys(queue))


def worker(chunk):
    gate.sl.fetch = cached
    for k in chunk:
        screen(k)


def screens():
    from concurrent.futures import ProcessPoolExecutor

    todo = jobs()
    print(len(todo), flush=True)
    worker(todo[:1])
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(worker, [todo[1::2], todo[2::2]]))


def connected(k, links):
    seen = {k.split("+")[0]}
    for _ in k.split("+"):
        for a, b, m in links:
            if m > 0 and (a in seen or b in seen):
                seen.update([a, b])
    return seen == set(k.split("+"))


def assess():
    rows = list(read(W / "fits").values())
    for r in rows:
        k = r["key"]
        if r["group"] == "fse":
            r["archived_m"] = (
                prior("population")[k]["native_m"]
                if k == priority()
                else prior("missing")[k]["native"]
            )
            continue
        r["connected"] = connected(k, r["edges"])
        r["comparisons"] = []
        qualify = r["status"] == "role_check"
        if qualify:
            r["screen"] = screen(k)
            r["status"] = "centroid_only"
        for x in comparisons_cached()[k]:
            a = {"original": x["original"], "added": list(x["edges_m"])}
            r["comparisons"].append(a)
            if qualify:
                a["roles"] = {
                    i: role(
                        screen("+".join(j for j in k.split("+") if j != i)), r["screen"]
                    )
                    for i in a["added"]
                }
                if (
                    r["connected"]
                    and a["roles"]
                    and all(v["role"] != "centroid_only" for v in a["roles"].values())
                ):
                    a["floor_via_extension"] = True
                    r["status"] = "recovered_floor"
    print(
        Counter(
            (v["status"], v.get("connected"), bool(v.get("screen", {}).get("best")))
            for v in rows
        )
    )
    for v in rows:
        if v["status"] == "recovered_floor":
            print(v["key"], v["screen"])
    save(W / "rows", rows)


PEAKS = D.parent / "peaks120" / "peaks.json"


def retry(source):
    peaks = {
        r["peak"]["gnis"]: r["peak"]
        for r in read(PEAKS)["plots"].values()
        if r["status"] == "unknown"
    }
    for i, n in peaks.items():
        key = source + "-" + i
        term = n["summit"]
        if source == "agency":
            b = get(
                key,
                "https://images-api.nasa.gov/search",
                {"q": term, "media_type": "image", "page_size": 25},
            )
        elif source == "usgs":
            b = get(key, "https://www.usgs.gov/search", {"keywords": term})
        else:
            b = get(
                key,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrsearch": '"' + term + '" filetype:bitmap',
                    "gsrnamespace": 6,
                    "gsrlimit": 30,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": 500,
                },
            )
        if b:
            (W / key).write_bytes(b)


def photos():
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(retry, ["agency", "usgs", "commons"]))


def controls():
    for k, v in prior("terrain").items():
        sg = (
            k.startswith("40111705")
            and len(k.split("+")) <= 3
            and "40111709101010000" not in k
            and "40111717101010000" not in k
        )
        if not (sg or k.startswith("180496")):
            continue
        archive = prior("extended")[k]
        s = archive["stations"][5]
        row = {
            "group": "control",
            "key": k,
            "candidate": False,
            "discretion": False,
            "fit": dict(archive["fit"], sixth_station=s["id"], sixth_km=s["km"]),
        }
        if sg:
            row.update(
                status="steep_review",
                measurement=v["measurement"],
                roles=prior("extensions")["40111705101010000"]["extensions"][k][
                    "roles"
                ],
                reason="Sweet Grass · archived native measurement. Resort affiliation unresolved.",
            )
        else:
            screen = v["screen"]
            row.update(
                status="closed",
                screen=dict(screen, kind="10 m estimate"),
                short_m=150 - screen["longest"]["above_m"],
                reason="Archived estimate. No qualifying upper terrain, outside discretion.",
            )
        yield row


def publish():
    from unittest.mock import patch

    import snowrecon_dossiers as d

    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read("data/s2p90/control.json")
    save(D / "control.json", cal)
    rows = read(W / "rows") + list(controls())
    kept = {tag: read(W / (tag + "-kept")) for tag in ["fse", "ext"]}
    save(D / "polygons.json", kept)
    centers = {}
    for j, r in enumerate(rows, 1):
        k = r["key"]
        f = r["fit"]
        r["id"] = f"MT121-{j:03}"
        r["label"] = (
            {"fse": "FSE-19", "ext": "Extension", "control": "Prior check"}[r["group"]]
            + " · "
            + r["id"]
        )
        centers[r["id"]] = {"audit": (round(f["lon"], 7), round(f["lat"], 7))}
        if r["group"] == "control":
            continue
        r["outline"] = sh.geometry.mapping(
            transform(edge.ll, union(kept[r["group"]], k))
        )
        if f["floor_m"] is None:
            r["reason"] = (
                "Insufficient stations within 60 km."
                if f["n"] < 6
                else "Fit below r² 0.4."
            )
            r["gate"] = (
                "floor_near_miss"
                if f["n"] == 5 or 0.38 <= f["r2"] < 0.4
                else "unverified"
            )
        elif r["status"] == "centroid_only":
            r["reason"] = (
                "No original demonstrated a separate functional role for every added lot."
            )
        else:
            assert not r["screen"].get("best")
            r.update(
                short_m=150 - r["screen"]["longest"]["above_m"],
                reason="Return role documented. No qualifying upper terrain in the full 10 m screen. No native measurement.",
            )
    a = read(next((D.parent / "fs-edge/mt-corners").glob("FSE-19-*.json")))["layouts"][
        priority()
    ]
    rows[0]["archive"] = {
        k: a[k]
        for k in [
            "windows",
            "return_m",
            "vertical_m",
            "cat_clear",
            "return_clear",
            "road_m",
            "days",
            "steep_max_run_m",
            "easement_pct",
            "area_m2",
        ]
    }
    rows[0]["stations"] = prior("population")[priority()]["stations"][:6]
    with patch.object(q.f.n.access, "centers", return_value=centers):
        data = q.f.n.access.build(Path.home() / ".cache/snowrecon/story/access", [])
    for r in rows:
        r["travel"] = q.f.n.travel(data, r["id"])
    save(D / "layouts.json", rows)
    d.install(D / "index.html")
    d.build_us()
    subprocess.run(["node", "scripts/dossier_targets.mjs"], check=True)


def evidence():
    import re
    from html import unescape

    approved = {
        "781801": (
            68798568,
            "USDA NRCS Montana",
            "Mount Cowen spire · August 2006",
            "Mt. Cowen spire",
        ),
        "862399": (
            32887402,
            "G. Thomas",
            "Lee Peak and Ruby Dome · distant view from Highway 228",
            "Lee Peak",
        ),
    }
    log = {r["key"]: r for r in history()}
    table = {}
    for pid, v in read(PEAKS)["plots"].items():
        if v["status"] != "unknown":
            continue
        n = v["peak"]
        i = n["gnis"]
        search = {
            "peakbagger": "unknown · prior HTTP 403",
            "summitpost": "unknown · prior HTTP 403",
            "flickr": "unknown · Openverse Retry-After",
            "nps": v["search"]["nps"],
        }
        images = []
        for src in ["agency", "usgs", "commons"]:
            k = src + "-" + i
            file = W / k
            if not file.exists():
                search[src] = "unknown · " + str(log.get(k, {}).get("code", "paused"))
            elif src == "usgs":
                search[src] = (
                    "no results"
                    if b"No results found" in file.read_bytes()
                    else "unknown · search page only"
                )
            elif src == "agency":
                search[src] = (
                    "metadata results · "
                    + str(len(read(file)["collection"]["items"]))
                    + " · no verified match"
                )
            else:
                d = read(file)
                if "error" in d:
                    search[src] = "unknown · " + d["error"]["code"]
                    continue
                pages = d.get("query", {}).get("pages", {})
                search[src] = f"{len(pages)} files checked · no verified match"
                if i in approved:
                    page, credit, title, caption = approved[i]
                    image = pages[str(page)]["imageinfo"][0]
                    m = image["extmetadata"]
                    assert caption in m["ImageDescription"]["value"]
                    assert credit in unescape(
                        re.sub("<[^>]+>", "", m["Artist"]["value"])
                    )
                    assert m["LicenseShortName"]["value"] == "Public domain"
                    images.append(
                        {
                            "title": title,
                            "credit": credit,
                            "url": image["descriptionurl"],
                            "thumbnail": image["thumburl"],
                            "licence": image["descriptionurl"] + "#Licensing",
                            "rights": "Public domain",
                            "page": page,
                        }
                    )
                    search[src] = "verified · " + str(page)
        table[pid] = {
            "gnis": i,
            "summit": n["summit"],
            "search": search,
            "photos": images,
            "status": "photo_link" if images else "unknown",
        }
    save(D / "photos.json", table)
    save(D / "requests.json", history())


def finish():
    from snowrecon_sources120 import clean

    marked()
    assert history() == read(D / "requests.json") and history()
    audit = {
        "before_cleanup": free(),
        "meter": sum(i["bytes"] for i in history()),
        "minimum_before_fetch": min(i["free"] for i in history()),
    }
    for p in W.iterdir():
        if p.name != ".lane-usac":
            clean(p)
    save(D / "disk.json", dict(audit, after_cleanup=free()))


def replay():
    """Offline, with #757 available and the existing SNOTEL cache."""
    from unittest.mock import patch

    rows = read(D / "layouts.json")
    kept = read(D / "polygons.json")
    source = comparisons_cached()
    assert [r["key"] for r in rows[:433]] == fse() + sorted(source, key=order)
    assert rows[433:] and len(list(controls())) == len(rows[433:]) == 4
    for ctrl, row in zip(controls(), rows[433:]):
        assert all(row[k] == v for k, v in ctrl.items())
    with patch.object(gate.sl, "fetch", cached):
        for row in rows[:433]:
            k = row["key"]
            parts = kept[row["group"]]
            assert fit(union(parts, k)) == row["fit"]
            assert edges(k, parts) == row["edges"]
            if row["group"] == "ext":
                assert [c["original"] for c in row["comparisons"]] == [
                    c["original"] for c in source[k]
                ]
    print("433 retained fits, 1,027 comparisons and four controls reproduced")


if __name__ == "__main__":
    replay()
