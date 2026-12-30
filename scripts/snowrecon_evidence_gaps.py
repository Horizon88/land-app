"""Audit reported US sites. Never write a decision into a source deck."""

from affine import Affine
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from itertools import groupby
from pathlib import Path
from shapely.ops import transform
from snowrecon_lidar_pending_west import prior, west, read
from unittest.mock import patch
from urllib.parse import urlsplit
import json
import numpy as np
import re
import requests
import shapely as sh
import snowrecon_carson as carson
import snowrecon_dd_mt as mtdd
import snowrecon_dd_west as dd
import snowrecon_fs_edge_corners as edge
import snowrecon_lidar_pending_west as pending
import snowrecon_owner_blocks as ob
import snowrecon_owner_blocks_west as obw
import subprocess
import sys

ROOT = edge.ROOT
DATA = ROOT / "data"
US = ROOT / "docs/snowrecon_us"
OUT = DATA / "snowrecon_us_evidence_gaps.json"
PLAN = OUT.with_suffix("") / "plan.json"
CLAIMS = DATA / "snowrecon_us_lidar_claims.json"
ORDER = ["pass", "discretion", "steep_review", "near", "pending_lidar"]
FLIGHT = {"366": "id-counties", "365": "wa-north", "363": "wa-south"}
REFS = {
    "366": "759ee8ee9ac4bcc9a24fa223ead686327912464e",
    "365": "1623f94814a37cf1149e65afa589ef9dcef0dd6e",
    "364": "cf18d6f6cd3917d9d84ca8dac209306478db1018",
    "363": "a5a6cfe3ccd1dc31b25642626fb2ea6bb1c96c3b",
    "359": "46a42ac73f26486357a0f5b537e043c6509486ed",
    "362": "8df621dd9cedc0a70708c4b012ec20d59f64ed31",
    "361": "437fe6a602fbd1631287b2e2703f401afeba0c67",
    "358": "c7fbd71b30a17b454c7526bc92ebf83b0b8e89fb",
    "357": "d9772266181b1d0aaf31055d2c008fe73970c1da",
    "356": "91017817650543debb36152568cfbe573e38aec4",
    "329": "269cfe467b73210a092322200ca3dc593cffdb14",
    "339": "062a201ac00f156099e37ca3bfe1bd8576da975e",
    "333": "1b6d57b3348b994b00b1dac6a26fd9629d0bb5a4",
    "332": "a578080fe4c971b2649bc3242208c6304d54a3fb",
    "335": "e55a005a17edd859c4065238b25c775d8ddf1066",
}


def at(n, path):
    return json.loads(
        subprocess.check_output(["git", "show", REFS[n] + ":" + str(path.relative_to(ROOT))], cwd=ROOT)
    )


def files():
    for p in sorted(
        set(prior.lever.deck_files())
        | set(US.glob("**/layouts.json"))
        | set(US.glob("r2-shadow/??.json"))
        | set(US.glob("fs-edge/??.json"))
        | set(US.glob("lidar-*.json"))
        | {
            US / "wy-ranch/rescreen.json",
            US / "nv-sweep/r0-newcells.json",
            US / "wyoming/snow-evidence.json",
            ROOT / "docs/snowrecon_v2.json",
            US / "sweetgrass/sweetgrass.json",
        }
    ):
        if p.exists():
            yield p, read(p), None
    for n, name in FLIGHT.items():
        p = US / "fs-edge" / f"{name}.json"
        yield p, at(n, p), n


def candidates():
    for p, d, n in files():
        if not isinstance(d, dict):
            continue
        rows = [d["card"]] if p.stem == "sweetgrass" else d.get("rows", []) + d.get("rejected", [])
        for r in rows:
            shadow = r.get("shadow_only", False)
            tier = r.get("tier") or (r.get("calibration") or {}).get("tier")
            if shadow:
                tier = "pass" if r["would_pass_if_R2"] == "yes" else r["would_pass_if_R2"]
            if tier in ("steep terrain review", "confirmed_with_steep_review"):
                tier = "steep_review"
            if tier not in ORDER:
                continue
            k = r.get("snowrecon_id") or r["id"]
            state = r.get("state") or r["area"][-2:]
            lots = r["parcels"] if shadow else prior.lots(r)
            yield dict(
                id=k,
                source=str(p.relative_to(ROOT)),
                tier=tier,
                state=state,
                shadow_only=shadow,
                lots=sorted(lots),
                pr=n,
                raw=r,
            )


def groups(rows):
    out = []
    for row in rows:
        lots = set(row["lots"])
        group = [row]
        for g in out.copy():
            if g[0]["state"] == row["state"] and any(lots.intersection(v["lots"]) for v in g):
                group.extend(g)
                out.remove(g)
        out.append(group)

    def key(v):
        return v["shadow_only"], ORDER.index(v["tier"]), len(v["lots"]), v["id"]

    return sorted([sorted(g, key=key) for g in out], key=lambda g: key(g[0]))


def evidence():
    hits = defaultdict(list)
    for p in sorted(DATA.glob("snowrecon_us_lidar*.json")):
        if p == CLAIMS or ".plan." in p.name:
            continue
        d = read(p)
        for field in ("rows", "sites"):
            rows = d.get(field, [])
            for k, r in (
                rows.items()
                if isinstance(rows, dict)
                else ((x.get("id") or x.get("measured_id"), x) for x in rows)
            ):
                status = (
                    (r.get("lidar_check") or {}).get("status") or r.get("lidar_class") or r.get("status")
                )
                if status == "no_lidar" and p.name in (
                    "snowrecon_us_lidar_audit_mtwy.json",
                    "snowrecon_us_lidar_west.json",
                ):
                    continue
                if k and status:
                    hits[k].append([p.name, status])
    for k, r in read(DATA / "snowrecon_us_standing_rules_diff.json")["rows"].items():
        if r.get("coverage_1m") is False:
            hits[k].append(["snowrecon_us_standing_rules_diff.json", "no_lidar"])
    return hits


def inventory():
    rows = list(candidates())
    hits = evidence()
    claims = {k: v for k, v in read(CLAIMS).items() if v["lane"] != LANE}
    follow = {
        r["snowrecon_id"]: r["status"]
        for r in at("364", DATA / "snowrecon_us_fs_edge_mt_lidar.json")["rows"]
    }
    reserved = {}
    for n in FLIGHT:
        for lots, c in at(n, CLAIMS).items():
            if lots not in claims:
                reserved[lots] = c
    for group in groups(rows):
        a = group[0]
        lots = sorted(set().union(*(r["lots"] for r in group)))
        exclude = []
        records = []
        for v in group:
            k = v["id"]
            if k in follow:
                exclude.append("#357 MT lidar")
                records.append((k, "#364", follow[k]))
            if v["pr"]:
                exclude.append(FLIGHT[v["pr"]])
            for p, status in hits[k]:
                records.append((k, p, status))
            r = v["raw"]
            if v["source"] in [
                "docs/snowrecon_us/owner-blocks/layouts.json",
                "docs/snowrecon_us/owner-windows/layouts.json",
            ]:
                records.append((k, v["source"], "measured_1m"))
            if r.get("lidar_class") in [
                "confirmed",
                "confirmed_with_steep_review",
                "fails_on_lidar",
                "weakened",
                "no_lidar",
            ]:
                records.append((k, v["source"], r["lidar_class"]))
            if v["shadow_only"] and r["lidar_v2"]["lidar"] != "not_checked":
                records.append((k, v["source"], r["lidar_v2"]["lidar"]))
        for ls, c in {**claims, **reserved}.items():
            if set(ls.split("+")).intersection(lots):
                exclude.append(c["lane"])
                records.append((c.get("id"), c.get("source"), c.get("status")))
        yield dict(
            id=a["id"],
            state=a["state"],
            tier=a["tier"],
            lots=lots,
            shadow_only=a["shadow_only"],
            exclude=sorted(set(exclude)),
            evidence=sorted(set(records)),
            members=[{k: v for k, v in r.items() if k != "raw"} for r in group],
        )


LANE = "EVIDENCE-GAPS-US"


def priorities(s):
    return ORDER.index(s["tier"]), s["shadow_only"], len(s["lots"]), s["id"]


def inputs():
    return {r["id"]: r["raw"] for r in candidates()}


def exact_claims(existing, layouts):
    """Reserve complete footprints only. Overlapping comparisons stay in the ledger."""
    claims = {k: v for k, v in existing.items() if v["lane"] != LANE}
    used = {lot for key in claims for lot in key.split("+")}
    for uid, lots, status in layouts:
        footprint = set(lots)
        if not footprint or footprint & used:
            continue
        claims["+".join(sorted(footprint))] = dict(
            lane=LANE, source=str(OUT.relative_to(ROOT)), id=uid, status=status
        )
        used.update(footprint)
    return claims


def audit_layouts(sites):
    # Direct checks take precedence over all adjoining comparisons.
    for s in sites:
        if "lidar" in s:
            yield s["id"], s["members"][0]["lots"], s["lidar"]["status"]
    for s in sites:
        for a in s.get("neighbors", {}).get("adjacent", []):
            if "lidar" in a:
                yield (
                    s["id"] + "+" + a["lot"],
                    [*s["members"][0]["lots"], a["lot"]],
                    a["lidar"]["status"],
                )


def write_claims(layouts):
    claims = exact_claims(read(CLAIMS), layouts)
    CLAIMS.write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n")


def collect(work):
    edge.guard()
    work.mkdir(exist_ok=True)
    sites = sorted(inventory(), key=priorities)
    edge.save(work / "inventory", sites)
    todo = [s for s in sites if not s["exclude"] and not s["evidence"]]
    rows = inputs()
    write_claims((s["id"], s["members"][0]["lots"], "reserved") for s in todo)
    acquire(work, todo, rows)


def acquire(work, todo, rows):
    meter = pending.Meter()
    log = work / "meter"
    if log.exists():
        vars(meter).update(read(log))

    def fetch(s):
        k = s["id"]
        path = work / (k + ".json")
        if path.exists():
            return
        r = rows[k]
        info = dict(catalog=west.rt.TNM)
        try:
            urls = prior.catalog(r, meter)
            info["urls"] = urls
            coverage = edge.rules.coverage(
                sh.geometry.shape(r["geometry"]), [u.split("/")[-1] for u in urls]
            )
            info["coverage"] = coverage
            if coverage is False:
                info.update(status="no_lidar", reason="TNM index has no intersecting product")
            else:
                with prior.gateway(meter) as register:
                    grid = prior.surface(r, urls, register, info, buffer_m=24, private_only=True)
                if isinstance(grid, str):
                    info.update(status="pending_retry", reason=grid, host="prd-tnm.s3.amazonaws.com")
                else:
                    z, t = grid
                    np.savez(work / (k + ".npz"), z=z.astype("float32"), t=list(t)[:6])
                    info["status"] = "acquired"
        except prior.Budget:
            info.update(status="deferred", reason="meter cap")
        except (OSError, ValueError, requests.RequestException) as exc:
            info.update(
                status="pending_retry",
                reason=type(exc).__name__,
                host="prd-tnm.s3.amazonaws.com" if "urls" in info else west.rt.TNM,
            )
        finally:
            with meter.lock:
                edge.save(log, vars(meter))
        edge.save(path, info)
        print(k, info["status"], meter.used, flush=True)

    with patch.object(prior, "LIMIT", 2**31), ThreadPoolExecutor(3) as pool:
        for _, batch in groupby(todo, key=lambda s: s["tier"]):
            list(pool.map(fetch, batch))


def proposed(status):
    return {
        "confirmed": "pass",
        "confirmed_with_steep_review": "steep_review",
        "weakened": "discretion",
        "fails_on_lidar": "fail",
    }.get(status, "pending_lidar")


def measure(work, sites=None, rows=None):
    rows = rows or inputs()
    for s in sites or read(work / "inventory"):
        k = s["id"]
        arr = work / (k + ".npz")
        out = work / (k + ".metrics")
        if not arr.exists() or out.exists():
            continue
        edge.guard()
        r = rows[k]
        with np.load(arr) as values:
            z, t = values["z"].astype(float), Affine(*values["t"])
        v, replay = west.measure(dict(r, state=s["state"]), z, t, k == "TRK-06057-017020001000", work)
        check = west.evaluate_site(r, v)
        baseline = {
            "vert_above_floor_m": r.get("vert_above_snowline_m", r.get("vertical_m")),
            "return_m": r.get("return_15_25_m", r.get("return_m")),
            "steep_max_run_m": r.get("steep_max_run_m"),
            "days": r.get("active_capacity_days", r.get("days_without_refill", r.get("days"))),
        }
        delta = {
            name: v[name] - x for name, x in baseline.items() if x is not None and v[name] is not None
        }
        edge.save(
            out,
            dict(
                check=check,
                baseline=baseline,
                delta=delta,
                metrics=v,
                replay=replay,
                proposed_tier=proposed(check["status"]),
            ),
        )
        print(k, check["status"], flush=True)


def cadastral(state, county, bounds):
    if state == "MT":
        for a, p in obw.raw(ob.co.DNRC, ["PARCELID", "OwnerName", "PropType"], box=bounds):
            if re.fullmatch(r"\d{17}", a["PARCELID"] or ""):
                yield a["PARCELID"], p, ob.normalize(a.get("OwnerName")), a["PropType"] not in (
                    "Vacant Land",
                    "Improved Property",
                )
    elif state == "CA":
        for a, p in obw.raw(carson.CA, ["PARCEL_APN"], box=bounds):
            if a["PARCEL_APN"]:
                yield a["PARCEL_APN"], p, None, False
    else:
        key = obw.source(state, county)
        for pid, p, token, a in obw.lot_rows(key, box=bounds):
            public = bool(a.get("PUBLIC_STD")) or (
                state == "UT" and str(a.get("OWN_TYPE")).lower() != "private"
            )
            yield pid, p, token, public


def ring(work, s, r):
    k = s["id"]
    dest = work / (k + ".ring")
    if dest.exists():
        return
    state = s["state"]
    county = r["area"].split(",")[0].split(" · ")[-1]
    key = obw.source(state, county)
    url = {"MT": ob.co.DNRC, "CA": carson.CA}.get(state, obw.URLS.get(key))
    seeds = set(s["members"][0]["lots"])
    parcel = sh.geometry.shape(r["geometry"])
    info = dict(source=url, date=date.today().isoformat(), seeds=sorted(seeds), adjacent=[])
    try:
        bounds = parcel.buffer(0.001).bounds
        lots = {}
        for pid, p, token, public in cadastral(state, county, bounds):
            if pid in lots:
                prev = lots[pid]
                p = sh.union_all([p, prev[0]])
                if token != prev[1]:
                    token = None
                public = public or prev[2]
            lots[pid] = (p, token, public)
        if not seeds <= lots.keys():
            info["missing"] = sorted(seeds - lots.keys())
            raise ValueError("incomplete root coverage")
        base = sh.union_all([lots[i][0] for i in seeds])
        tokens = [lots[i][1] for i in seeds]
        if not base.intersects(parcel):
            raise ValueError("geometry mismatch")
        for pid, (p, token, public) in sorted(lots.items()):
            if pid in seeds or not base.intersects(p):
                continue
            contact = base.intersection(p)
            same = all(t == token for t in tokens) if token and all(tokens) else None
            reason = (
                "point contact"
                if not contact.length
                else (
                    "cadastral overlap"
                    if contact.area > 1e-12
                    else (
                        "public or non-private class"
                        if public
                        else (
                            "different recorded ownership"
                            if same is False
                            else "five-lot limit" if len(seeds) >= 5 else None
                        )
                    )
                )
            )
            item = dict(lot=pid, same_owner=same, reason=reason)
            if not reason:
                item["geometry"] = sh.geometry.mapping(p)
            info["adjacent"].append(item)
        info["status"] = "checked"
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        RuntimeError,
        sh.errors.GEOSException,
    ) as ex:
        info.update(
            status="not_checked",
            reason=type(ex).__name__ if not info.get("missing") else "seed absent in current layer",
        )
    edge.save(dest, info)
    print(k, info["status"], len(info["adjacent"]), flush=True)


def neighbors(work):
    rows = inputs()
    todo = [
        s for s in read(work / "inventory") if s["tier"] in ("near", "discretion") and not s["exclude"]
    ]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda s: ring(work, s, rows[s["id"]]), todo))


def additions(work):
    # Use the original published seed (including any clipped strips) and one direct addition.
    rows = inputs()
    for path in sorted(work.glob("*.ring")):
        k = path.stem
        dest = path.with_suffix(".extensions")
        if dest.exists():
            continue
        d = read(path)
        r = rows[k]
        extra = {v["lot"]: sh.geometry.shape(v["geometry"]) for v in d["adjacent"] if "geometry" in v}
        if not extra:
            continue
        cuts = read(next(work.glob("boundary-" + k + "-*.land")))
        for pid, v in cuts.items():
            if v.get("usable"):
                extra[pid] = sh.geometry.shape(v["usable"])
        base = sh.geometry.shape(r["geometry"])
        job = ("extra", k, sorted(extra), None)
        name = obw.keyname(job)
        (work / (name + ".land")).touch()
        with patch.object(obw, "WORK", work), patch.object(
            obw, "dataset", return_value=(None, None, dict(extra, seed=base), None, None)
        ):
            obw.dem(job)
        dem = work / (name + ".npz")
        if not dem.exists():
            continue
        with np.load(dem) as data:
            z, t, epsg = data["z"], Affine(*data["t"][:6]), int(data["epsg"])
            result = dict(tiles=data["tiles"].tolist(), rows={})
        fwd = obw.projector(r["lon"])[0]
        road = []
        area = sh.box(*sh.total_bounds([base, *extra.values()])).buffer(0.04)
        sources = []
        with west.fiona.open("zip://" + str(obw.CACHE / "tl_2025_us_county.zip")) as counties:
            for feat in counties.filter(bbox=area.bounds):
                if not area.intersects(sh.geometry.shape(feat.geometry)):
                    continue
                roadfile = "tl_2025_" + feat.properties["GEOID"] + "_roads.zip"
                file = next(
                    (
                        p / roadfile
                        for p in (obw.CACHE, obw.CACHE / "truckee", work)
                        if (p / roadfile).exists()
                    ),
                    None,
                )
                if not file:
                    with patch.object(obw, "WORK", work):
                        file = obw.roadpath(feat.properties["GEOID"])
                sources.append(roadfile)
                with west.fiona.open("zip://" + str(file), include_fields=["MTFCC"]) as ds:
                    road.extend(
                        transform(fwd, sh.geometry.shape(f.geometry))
                        for f in ds.filter(bbox=area.bounds)
                        if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                    )
        tree = sh.STRtree(road)
        result["roads"] = sources
        for pid, p in extra.items():
            edge.guard()
            poly = base.union(p)
            road_m = ob.road(transform(fwd, poly), tree)
            inp = dict(r, geometry=sh.geometry.mapping(poly), road_m=road_m, rule="R0")
            v = obw.check(inp, z, t, epsg)
            if v:
                result["rows"][pid] = dict(
                    road_m=road_m,
                    **{
                        key: v[key]
                        for key in (
                            "vertical_m",
                            "return_m",
                            "days",
                            "steep_max_run_m",
                            "cat_clear",
                            "return_clear",
                            "gates",
                            "tier",
                        )
                    },
                )
        edge.save(dest, result)
        print(k, Counter(v["tier"] for v in result["rows"].values()), flush=True)


def land(work):
    jobs = []
    for path in sorted(work.glob("*.ring")):
        d = read(path)
        lots = {v["lot"]: v for v in d["adjacent"] if "geometry" in v}
        if not lots:
            continue
        job = ("boundary", path.stem, sorted(lots), None)
        edge.save(work / (obw.keyname(job) + ".lots"), lots)
        jobs.append(job)
    with patch.object(obw, "WORK", work), ThreadPoolExecutor(4) as pool:
        list(pool.map(obw.prepare_land, jobs))


def extensions(work):
    rows = inputs()
    sites = []
    data = {}
    claims = read(CLAIMS)
    claimed = {x: c for lots, c in claims.items() for x in lots.split("+")}
    for path in sorted(work.glob("*.extensions")):
        k = path.stem
        land = read(next(work.glob("boundary-" + k + "-*.land")))
        ring = read(path.with_suffix(".ring"))
        r = rows[k]
        for item in ring["adjacent"]:
            pid = item["lot"]
            a = read(path)["rows"].get(pid)
            boundary = land.get(pid, {})
            if (
                not a
                or a["tier"] not in ("pass", "steep terrain review", "discretion")
                or boundary.get("reason")
            ):
                continue
            if pid in claimed and claimed[pid]["lane"] != LANE:
                continue
            polygon = sh.geometry.shape(r["geometry"]).union(
                sh.geometry.shape(boundary.get("usable", item["geometry"]))
            )
            label = k + "+" + pid
            state = r.get("state") or r["area"][-2:]
            sites.append(dict(id=label, state=state, tier=a["tier"], seed=k, added=pid))
            data[label] = dict(
                r,
                **a,
                snowrecon_id=label,
                geometry=sh.geometry.mapping(polygon),
                return_15_25_m=a["return_m"],
                vert_above_snowline_m=a["vertical_m"],
                active_capacity_days=a["days"],
            )
    reservations = [(c["id"], key.split("+"), c["status"]) for key, c in claims.items() if c["lane"] == LANE]
    seeds = {s["id"]: s["members"][0]["lots"] for s in read(work / "inventory")}
    reservations.extend(
        (s["id"], [*seeds[s["seed"]], s["added"]], "reserved") for s in sites
    )
    write_claims(reservations)
    edge.save(work / "extensions", sites)
    acquire(work, sites, data)
    measure(work, sites, data)


TODAY = date.today().isoformat()


def layer(r, url, where):
    p, _, fwd, inv = mtdd.winter.frame(r)
    args = dict(
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, sh.geometry.shape(r["geometry"]).bounds)),
        inSR=4326,
        where=where,
    )
    endpoint = url + "/query"
    try:
        total = dd.query(endpoint, dict(args, f="json", returnCountOnly="true"))["count"]
        hits = (
            dd.query(
                endpoint,
                dict(args, f="geojson", outFields="OBJECTID", returnGeometry="true", outSR=4326),
            )["features"]
            if total
            else []
        )
        if len(hits) != total:
            raise ValueError
        cut = p.intersection(
            sh.union_all([sh.make_valid(transform(fwd, sh.geometry.shape(x["geometry"]))) for x in hits])
        )
        return dict(
            status="checked",
            source=endpoint,
            where=where,
            date=TODAY,
            count=total,
            overlap_m2=cut.area,
            polygon=sh.geometry.mapping(transform(inv, cut)) if cut.area else None,
        )
    except (requests.RequestException, KeyError, ValueError, TypeError, sh.errors.GEOSException) as exc:
        return dict(
            status="not_checked",
            date=TODAY,
            reason=type(exc).__name__ + " or incomplete response",
            source=endpoint,
        )


def winter(r, state, work):
    key = {"MT": "MDT", "WA": "WSDOT"}.get(state)
    if not key:
        return dict(
            status="not_checked",
            reason="No applicable published winter service geometry in the shared route inventory",
        )
    p, bounds, fwd, inv = mtdd.winter.frame(r)
    info, lines = mtdd.winter.source(key, bounds)
    if not lines:
        return dict(
            status="not_checked",
            date=TODAY,
            source=info["url"],
            reason="No verified service segments returned in 30 km search",
        )
    try:
        with patch.object(mtdd.winter.w, "WORK", work / "winter"):
            (work / "winter").mkdir(exist_ok=True)
            roads, logs = mtdd.winter.w.roads(bounds, fwd)
            v = mtdd.winter.route_for(
                roads, p, [transform(fwd, sh.geometry.shape(g)) for g in lines], info, inv
            )
        distance = v["nearest_published_plowed_m"]
        return dict(
            status="checked" if distance is not None else "not_checked",
            source=info["url"],
            date=TODAY,
            network=[x["url"] for x in logs],
            nearest_published_plowed_m=distance,
            reason=v["access_winter_status"],
        )
    except (ValueError, RuntimeError, OSError, requests.RequestException) as ex:
        return dict(
            status="not_checked",
            reason=type(ex).__name__ + " building winter network",
            source=info["url"],
        )


def diligence(work):
    rows = inputs()
    corpus = {}
    manifest = read(ROOT / "docs/shards/manifest.json")
    for f in ["listings.json", *manifest["countries"]["USA"]["shards"]]:
        for v in read(ROOT / "docs" / f):
            if v.get("cf") != "USA" or not v.get("u") or "google." in (urlsplit(v["u"]).hostname or ""):
                continue
            if v.get("lon") and v.get("lat"):
                corpus[v["u"]] = sh.Point(v["lon"], v["lat"])
    todo = read(work / "inventory")
    for item in read(work / "extensions"):
        uid = item["id"]
        if not (work / (uid + ".metrics")).exists() or not read(work / (uid + ".metrics"))["check"][
            "status"
        ].startswith("confirmed"):
            continue
        root = item["seed"]
        r = rows[root]
        ring = read(work / (root + ".ring"))
        p = next(v["geometry"] for v in ring["adjacent"] if v["lot"] == item["added"])
        rows[uid] = dict(
            r, geometry=sh.geometry.mapping(sh.geometry.shape(r["geometry"]).union(sh.geometry.shape(p)))
        )
        todo.append(
            dict(item, exclude=[], members=[dict(lots=ring["seeds"] + [item["added"]])], evidence=[])
        )
    for s in todo:
        k = s["id"]
        if s["exclude"] or (work / (k + ".dd")).exists():
            continue
        audit = work / (k + ".metrics")
        lidar = read(audit)["check"]["status"] if audit.exists() else None
        if not (
            lidar in ("confirmed", "confirmed_with_steep_review")
            or any(
                e[2] in ("confirmed", "holds", "confirmed_with_steep_review", "measured_1m", "no_lidar")
                for e in s["evidence"]
            )
            and s["tier"] == "pass"
        ):
            continue
        edge.guard()
        state = s["state"]
        r = rows[k]
        lots = s["members"][0]["lots"]
        p, _, fwd, _ = mtdd.winter.frame(r)
        layers = [layer(r, mtdd.PAD, "Category='Easement'")]
        if state == "MT":
            layers.extend(layer(r, url, "1=1") for url in (mtdd.STATE, mtdd.MLR))
        union = sh.union_all(
            [transform(fwd, sh.geometry.shape(x["polygon"])) for x in layers if x.get("polygon")]
        )
        pct = 100 * union.area / p.area if any(v["status"] == "checked" for v in layers) else None
        record = DATA / "snowrecon_us_due_diligence" / (k + ".json")
        previous = read(record) if record.exists() else {}
        owner = previous.get("owner_type")
        if state == "MT" and not owner:
            values, raw = mtdd.ownership([dict(ids=lots, key=k)])
            owner = values.get(k)
            if owner:
                owner = dict(status="checked", date=TODAY, source=mtdd.DNRC, result=owner["result"])
            mtdd.privacy([owner], raw)
        w = previous.get("winter_access", {})
        if w.get("nearest_published_plowed_m") is not None:
            w = dict(
                status="checked",
                source=str(record.relative_to(ROOT)),
                date=w.get("checked_on", previous.get("date")),
                nearest_published_plowed_m=w["nearest_published_plowed_m"],
            )
        else:
            w = winter(r, state, work)
        county = r["area"].split(",")[0].split(" · ")[-1]
        register = dd.register(state, county)
        hits = sum(sh.geometry.shape(r["geometry"]).covers(pt) for pt in corpus.values())
        out = dict(
            id=k,
            parcels=lots,
            winter_access=w,
            owner_type=owner
            or dict(
                status="not_available_public", reason="No verified ownership class for this footprint"
            ),
            easements=layers,
            easement_pct=pct,
            area_m2=p.area,
            land_exchange_or_deed_limits=dict(
                status="not_checked",
                reason="County notices cannot establish parcel title. Recorder search required.",
                notice_search=register,
            ),
            sale_status=dict(
                status="checked" if not hits else "not_checked",
                source="docs/listings.json and docs/shards/manifest.json USA, excluding Google map pins",
                date=TODAY,
                result="no_listing_found" if not hits else "unknown",
                reason=(
                    "Published pin match requires confirmation"
                    if hits
                    else "No listing point in polygon in this snapshot"
                ),
                records=len(corpus),
                hits=hits,
            ),
            summary=dict(
                status="checked",
                source=k,
                date=TODAY,
                result="Title and winter access require verification. Check USFS permits before using public land.",
            ),
        )
        edge.save(work / (k + ".dd"), out)
        print(k, pct, w.get("nearest_published_plowed_m"), flush=True)


def access():
    sources = {}

    def add(path, d):
        for k, v in d["plots"].items():
            assert len(v) == 22 and all(i < len(d["points"]) for i in v[::2])
            sources.setdefault(k, path)

    paths = [
        ROOT / "docs/snowrecon_access.json",
        US / "fs-edge/access.json",
        US / "fs-edge/ornvut-access.json",
        US / "fs-edge/mt/access.json",
    ]
    for p in paths:
        add(str(p.relative_to(ROOT)), read(p))
    for n, path in [
        ("359", paths[0]),
        ("365", US / "fs-edge/wa-north-access.json"),
        ("366", US / "fs-edge/id-counties/access.json"),
    ]:
        add("#" + n + ":" + str(path.relative_to(ROOT)), at(n, path))
    return sources


def outcome(work, k):
    dem = read(work / (k + ".json"))
    status = dem.pop("status")
    if status == "acquired":
        m = read(work / (k + ".metrics"))
        return dict(status=m["check"]["status"], source=dem, **m)
    return dict(
        status=status, source=dem, proposed_tier="unchanged" if status == "no_lidar" else "pending_lidar"
    )


def neighbor_report(work, k):
    d = read(work / (k + ".ring"))
    path = work / (k + ".extensions")
    if path.exists():
        checks = read(path)
        d.update(tiles=checks["tiles"], roads=checks["roads"])
        land = read(next(work.glob("boundary-" + k + "-*.land")))
    for item in d["adjacent"]:
        if not item.pop("geometry", None):
            continue
        pid = item["lot"]
        item["basis"] = "same owner" if item["same_owner"] else "contiguity only"
        if not path.exists():
            item["reason"] = "10 m DEM unavailable"
            continue
        boundary = land.get(pid, {})
        if boundary.get("strip"):
            item["overlap"] = boundary["strip"]
        item["reason"] = boundary.get("reason")
        if pid in checks["rows"]:
            item["terrain_10m"] = checks["rows"][pid]
        else:
            item["reason"] = item["reason"] or "incomplete terrain"
        uid = k + "+" + pid
        if (work / (uid + ".json")).exists():
            item["lidar"] = outcome(work, uid)
            explain_discretion(item)
            if (work / (uid + ".dd")).exists():
                item["diligence"] = read(work / (uid + ".dd"))
    return d


def explain_discretion(item):
    terrain = item.get("terrain_10m", {})
    if terrain.get("tier") != "discretion" or "lidar" not in item:
        return
    (gate,) = [key for key, g in terrain["gates"].items() if g["pass"] is False]
    g = terrain["gates"][gate]
    label = {"floor": "vertical above floor", "intermediate": "return"}[gate]
    reason = f"10 m grid · {label} {g['value']} m, {-g['margin']} m short of {g['threshold']} m"
    if item["lidar"]["status"] in ("pending_retry", "unreachable"):
        reason += " · " + item["lidar"]["source"]["reason"]
    item["reason"] = reason


def discretion_plan(sites):
    return [
        dict(id=s["id"] + "+" + a["lot"], reason=a["reason"], status=a["lidar"]["status"])
        for s in sites
        for a in s.get("neighbors", {}).get("adjacent", [])
        if a.get("terrain_10m", {}).get("tier") == "discretion" and "lidar" in a
    ]


def card(s):
    lines = []
    l = s.get("lidar")
    if l:
        m = l.get("metrics")
        line = (
            ("R2 shadow only" if s["shadow_only"] else "Lidar audit")
            + " · "
            + l["status"].replace("_", " ")
        )
        if m:
            line += f" · {m['vert_above_floor_m']} m above floor · return {m['return_m']} m"
            margin = m["gates"]["intermediate"]["margin"]
            if margin < 0:
                line += f" ({-margin} m short)"
        else:
            line += " · " + l["source"]["reason"]
        lines.append(line + ". Published tier unchanged.")
    if s.get("neighbors"):
        adjacent = s["neighbors"]["adjacent"]
        lines.append(
            f"{len(adjacent)} adjoining records · {sum('terrain_10m' in a for a in adjacent)} combinations checked at 10 m."
        )
        for a in adjacent:
            if "lidar" not in a:
                continue
            text = f"With {a['lot']} ({a['basis']}) · terrain " + a["lidar"]["status"].replace("_", " ")
            if a["terrain_10m"]["tier"] == "discretion":
                text += " · " + a["reason"]
            elif a["lidar"]["status"] == "unreachable":
                text += " · " + a["lidar"]["source"]["reason"]
            if "metrics" in a["lidar"]:
                text += f" · return {a['lidar']['metrics']['return_m']} m"
            if "diligence" in a:
                text += f" · mapped easement {a['diligence']['easement_pct']:.2f}% · title and winter access unknown"
            lines.append(text)
    if "diligence" in s:
        d = s["diligence"]
        pct = d["easement_pct"]
        winter = d["winter_access"].get("nearest_published_plowed_m")
        lines.append(
            ("Easement map unknown" if pct is None else f"Mapped easement overlap {pct:.6g}%")
            + " · "
            + ("winter route unknown" if winter is None else f"{winter:.1f} m to mapped winter service")
            + ". Recorder review required."
        )
        kind = d["owner_type"].get("result", "unknown").replace("_", " ")
        sale = (
            "No listing found in the local snapshot"
            if d["sale_status"]["result"] == "no_listing_found"
            else "Sale status unknown"
        )
        lines.append(f"Owner type · {kind}. {sale}. Exchange and deed limits need title review.")
    if "shadow_travel" in s:
        shadow = s["shadow_travel"]
        km = shadow["km"]
        lines.append(
            f"R2 shadow only · {shadow['id']} · two-lot footprint, straight-line distances (km): "
            f"airstrip {km[0]}, public airports {km[1]} / {km[2]}, airline airports {km[3]} / {km[4]}, "
            f"major airport {km[5]}, towns {km[6]} / {km[7]} / {km[8]}, "
            f"population 50k+ {km[9]}, 100k+ {km[10]}."
        )
    return lines


def dossier(work, key):
    # Carry only the class, date and source from an existing record.
    d = read(work / (key + ".dd"))
    old = DATA / "snowrecon_us_due_diligence" / (key + ".json")
    if old.exists():
        prior_dd = read(old)
        value = prior_dd.get("owner_type", {})
        if value.get("status") == "checked":
            d["owner_type"] = dict(
                status="checked",
                source=str(old.relative_to(ROOT)),
                date=value.get("checked_on", prior_dd.get("date")),
                result=value.get("result", value.get("value", "unknown")),
            )
    return d


def publish(work):
    sites = read(work / "inventory")
    sources = access()
    cards = {}
    stats = defaultdict(Counter)
    for s in sites:
        k = s["id"]
        state = stats[s["state"]]
        state["sites"] += 1
        state["fully_evidenced"] += 0
        missing = []
        s["access"] = {m["id"]: sources.get(m["id"], "missing_from_access_table") for m in s["members"]}
        g = (
            "missing_from_access_table"
            if "missing_from_access_table" in s["access"].values()
            else "sourced"
        )
        if g != "sourced":
            missing.append("G")
        if not s["evidence"]:
            missing.append("L")
        if s["tier"] in ("discretion", "near") and not any(
            "fs-edge/" in m["source"] or "owner-" in m["source"] for m in s["members"]
        ):
            missing.append("N")
        previous = [
            m["id"]
            for m in s["members"]
            if (DATA / "snowrecon_us_due_diligence" / (m["id"] + ".json")).exists()
        ]
        s["previous_dd"] = sorted(set(previous))
        eligible = any(
            e[2] in ("confirmed", "confirmed_with_steep_review", "holds", "measured_1m")
            or e[2] == "no_lidar"
            and s["tier"] == "pass"
            for e in s["evidence"]
        )
        if (eligible or (work / (k + ".dd")).exists()) and not previous:
            missing.append("D")
        s["missing"] = missing
        if s["exclude"]:
            state["excluded"] += 1
            s["final"] = dict(L="excluded", N="excluded", D="excluded", G=g)
            continue
        if (work / (k + ".json")).exists():
            s["lidar"] = outcome(work, k)
        if (work / (k + ".ring")).exists():
            s["neighbors"] = neighbor_report(work, k)
        if (work / (k + ".dd")).exists():
            s["diligence"] = dossier(work, k)
        status = s.get("lidar", {}).get("status", "prior_evidence")
        n = s.get("neighbors", {}).get("status", "not_applicable")
        d = s.get("diligence")
        dd = "prior_file" if previous else "not_applicable"
        if d:
            complete = all(
                d[x]["status"] == "checked"
                for x in (
                    "owner_type",
                    "land_exchange_or_deed_limits",
                    "winter_access",
                    "sale_status",
                    "summary",
                )
            ) and all(x["status"] == "checked" for x in d["easements"])
            dd = "complete" if complete else "open_items"
            if complete and g == "sourced" and status not in ("pending_retry", "deferred"):
                state["fully_evidenced"] += 1
        s["final"] = dict(L=status, N=n, D=dd, G=g)
        state[status] += 1
        if card(s):
            cards[k] = card(s)
    write_claims(audit_layouts(sites))
    alaska = next(v for t, v in read(work / "cards") if t == "alaska")
    excluded = {v[0]: sources.get(v[0], "missing_from_access_table") for v in alaska}
    meter = read(work / "meter")
    edge.save(
        OUT,
        dict(
            base="0cb7870356290c5a2a4201beaf99cfe727503324",
            open_heads=REFS,
            date=TODAY,
            sites=sites,
            states=stats,
            alaska=dict(reason="unverified snow; access only", access=excluded),
            meter=dict(**meter, limit=2**31, after=edge.guard()),
        ),
    )
    edge.save(US / "evidence-gaps.json", cards)
    edge.save(
        PLAN,
        dict(
            discretion=discretion_plan(sites),
            retry=[
                p.stem
                for p in sorted(work.glob("*.json"))
                if read(p).get("status") in ("pending_retry", "deferred")
            ],
            human=[
                "Recorder and title review including easement instruments",
                "Confirm winter access rights and plowing",
                "USFS permits before any use of federal land",
            ],
        ),
    )


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if work.is_relative_to(ROOT):
        raise ValueError("Use external scratch")
    collect(work)
    measure(work)
    neighbors(work)
    land(work)
    additions(work)
    extensions(work)
    diligence(work)
    subprocess.run(
        ["node", "scripts/snowrecon_access_inventory.cjs", str(work / "cards")], cwd=ROOT, check=True
    )
    publish(work)
