"""Evidence only. Join the connected parcel ledger to published and fresh 3DEP checks."""

import gzip, json, sys, shutil, subprocess
from collections import Counter
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import numpy as np
import requests
import shapely as sh
import snowrecon_lidar_west as west
import snowrecon_owner_blocks_west as ob
from snowrecon_lidar_west import read, prior, ROOT

BASE = "870000d20bf5f4ebf160d1d7293bba8b2850fa31"
OLD = "3450a360f302c1d6a4569ac69baadc6fff2e2d1d"
OUT = ROOT / "data/snowrecon_us_lidar_blocks_wywaut.json"
DIR = OUT.with_suffix("")
CLAIMS = OUT.parent / "snowrecon_us_lidar_claims.json"
CARDS = ob.DOC / "lidar-blocks-wywaut.json"
LANE = "LIDAR-BLOCKS-WYWAUT"
LIMIT = 2**31


@lru_cache(None)
def ledger(st):
    with gzip.open(ob.OUT / st.lower() / "ledger.json.gz") as f:
        return json.load(f)


def key(v):
    return v["snowrecon_id"]


@lru_cache(None)
def layouts(st):
    return {key(r["result"]): r for r in ledger(st)["layouts"] if "result" in r}


def special(v):
    return not v["known_site_variant"] and key(v) == v["representative"]


def priority(v):
    focus = special(v) and v["tier"] in ["near", "steep terrain review"]
    return (not focus, not special(v), len(v["lots"]), -v["return_m"], key(v))


def groups(st):
    groups = []
    for d in layouts(st).values():
        v = d["result"]
        if v["tier"] != "pending_lidar" and not (
            special(v) and v["tier"] == {"WA": "steep terrain review", "UT": "near"}[st]
        ):
            continue
        lots = set(v["lots"])
        members = [v]
        for old in groups.copy():
            if v["area"] == old[1][0]["area"] and lots.intersection(old[0]):
                groups.remove(old)
                lots.update(old[0])
                members.extend(old[1])
        groups.append((lots, sorted(members, key=priority)))
    return sorted(groups, key=lambda x: priority(x[1][0]))


@lru_cache(None)
def past():
    earlier = json.loads(
        subprocess.check_output(
            ["git", "show", OLD + ":data/snowrecon_us_lidar_pending_west.json"], cwd=ROOT
        )
    )
    reused = {x["source"]["id"] for x in earlier["sites"] if x.get("metrics")}
    refs = []
    for path, commit in [
        (prior.PLAN, "92128c990c046baec3c6d1cf4b654475bd6f468b"),
        (west.PLAN, "90c0d7ae4f82a617ffe3ad0224b650bba3aa60c8"),
    ]:
        report = Path(str(path).replace(".plan.json", ".json"))
        audit = {a["id"]: a for a in read(report)["rows"]}
        for s in read(path)["sites"]:
            a = audit.get(s["id"])
            if not a or s["state"] not in ("WA", "UT") or a["lidar_check"]["status"] == "no_lidar":
                continue
            refs.append(
                dict(
                    id=s["id"],
                    prior_site=s["id"] in reused,
                    state=s["state"],
                    lots=s["parcels"],
                    commit=commit,
                    path=str(report.relative_to(ROOT)),
                    status=a["lidar_check"]["status"],
                    floor_m=a["floor_m"],
                    metrics=a["metrics"],
                    check=a["lidar_check"],
                )
            )
    return refs, earlier["sites"]


def choose(st, lots, rows):
    v = rows[0]
    if v["lidar_class"] == "confirmed_with_steep_review":
        return "card", None
    refs = [x for x in past()[0] if x["state"] == st and set(x["lots"]) <= lots]
    if refs:
        return "copy", min(
            refs,
            key=lambda x: (
                not x["status"].startswith("confirmed"),
                not x["prior_site"],
                len(x["lots"]),
                x["id"],
            ),
        )
    for x in past()[1]:
        if (
            x["state"] == st
            and set(x["source"]["lots"]) == set(v["lots"])
            and x["lidar_check"]["status"] == "no_lidar"
        ):
            return "gap", x
    return "fresh", None


def candidates():
    for st in ("WA", "UT"):
        for lots, rows in groups(st):
            kind, ref = choose(st, lots, rows)
            yield st, lots, rows, kind, ref


def get_geometry(st, v):
    d = layouts(st)[key(v)]
    cluster = next(c for c in ledger(st)["clusters"] if c["key"] == d["cluster"])
    src = cluster["source"]
    url = read(ob.OUT / "sources.json")[src]["url"]
    pid = ob.KEYS.get(src, "PARCEL_ID")
    args = pid + " IN (" + ",".join("'" + s.replace("'", "''") + "'" for s in v["lots"]) + ")"
    features = list(ob.raw(url, [pid], args, cluster["query_bbox"]))
    if sorted(str(a[pid]).strip() for a, _ in features) != sorted(v["lots"]):
        raise ValueError("ambiguous geometry")
    shapes = {str(a[pid]).strip(): g for a, g in features}
    members = [sh.geometry.mapping(shapes[i]) for i in v["lots"]]
    full = sh.union_all(list(shapes.values()))
    if abs(full.centroid.x - v["lon"]) > 1e-6 or abs(full.centroid.y - v["lat"]) > 1e-6:
        raise ValueError("parcel centroid changed")
    for i, g in shapes.items():
        if cluster["lots"][i]["strip"]:
            mask = sh.union_all(
                [
                    p
                    for _, p in ob.raw(
                        ob.ob.co.west.PAD, ["Own_Type"], "Own_Type <> 'PVT' OR Own_Type IS NULL", g.bounds
                    )
                ]
            )
            shapes[i] = g.difference(mask)
    return dict(
        v,
        parcel_shapes=members,
        geometry=sh.geometry.mapping(sh.union_all(list(shapes.values()))),
        return_15_25_m=v["return_m"],
        state=st,
    )


class Meter(west.Meter):
    def charge(self, n):
        if shutil.disk_usage(ROOT).free <= 5 * 2**30:
            raise RuntimeError("disk guard")
        super().charge(n)


def save(p, d):
    p.write_text(json.dumps(d, allow_nan=False) + "\n")


def gather(work):
    meter = Meter()
    log = work / "meter"
    if log.exists():
        vars(meter).update(read(log))
    meter.charge(0)
    save(log, vars(meter))
    for st, lots, rows, kind, ref in candidates():
        v = rows[0]
        uid = key(v)
        dest = work / (uid + ".json")
        print(st, uid, len(rows), kind, v["lots"], flush=True)
        if kind != "fresh" or dest.exists():
            continue
        info = dict(catalog=west.rt.TNM)
        try:
            r = get_geometry(st, v)
            save(work / (uid + ".shape"), r["geometry"])
            save(work / (uid + ".members"), r["parcel_shapes"])
            info["products"] = urls = prior.catalog(r, meter)
            if not urls:
                info["reason"] = "empty TNM index"
            else:
                with prior.gateway(meter) as register:
                    grid = prior.surface(r, urls, register, info, buffer_m=24, private_only=True)
                if isinstance(grid, str):
                    info["reason"] = grid
                else:
                    z, t = grid
                    np.savez(work / (uid + ".npz"), z=z.astype("float32"), t=list(t)[:6])
        except prior.Budget:
            info["reason"] = "meter cap"
        except (OSError, requests.RequestException, ValueError, RuntimeError) as e:
            if "disk guard" in str(e):
                raise
            print(type(e).__name__, str(e)[:120], flush=True)
            info.update(reason="lookup or read failed", error=type(e).__name__)
        finally:
            save(log, vars(meter))
        save(dest, info)
        print(info.get("reason", "ok"), meter.used, flush=True)
        if info.get("reason") == "meter cap":
            break


def process(work):
    selected = []
    for st, lots, rows, kind, ref in candidates():
        v = rows[0]
        if kind == "fresh" and (work / (key(v) + ".npz")).exists():
            selected.append(
                dict(v, geometry=read(work / (key(v) + ".shape")), return_15_25_m=v["return_m"], state=st)
            )
    with patch.object(west, "selection", lambda: selected):
        west.tiger(work)
        west.process(work)


UGRC = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Lidar/FeatureServer/0"


def alt(work):
    for st, lots, rows, kind, ref in candidates():
        v = rows[0]
        uid = key(v)
        dest = work / (uid + ".alt")
        if st != "UT" or kind not in ("gap", "fresh") or dest.exists() or (work / (uid + ".npz")).exists():
            continue
        try:
            f = work / (uid + ".shape")
            g = read(f) if f.exists() else get_geometry(st, v)["geometry"]
            shape = sh.geometry.shape(g)
            # Intersect tile polygons rather than assuming every project contains a terrain model.
            paths = sorted(
                {
                    a["PATH"]
                    for a, p in ob.raw(UGRC, ["PATH"], "1=1", shape.bounds)
                    if p.intersection(shape).area > 0
                    and a.get("PATH")
                    and a["PATH"].startswith(
                        "https://storage.googleapis.com/state-of-utah-sgid-downloads/lidar/"
                    )
                    and any(t in a["PATH"].upper() for t in ("/DEM", "/DTM", "/BARE"))
                }
            )
            result = dict(source=UGRC, paths=paths, alt_lidar_available=bool(paths))
        except (OSError, ValueError, RuntimeError, requests.RequestException):
            result = dict(source=UGRC, alt_lidar_available=None, reason="index or geometry unavailable")
        save(dest, result)
        print(uid, result, flush=True)


def shard(st):
    return read(ob.OUT / st.lower() / "layouts.json")["rows"]


def existing_card(st, lots):
    return next(
        (v for v in shard(st) if set(v["lots"]) <= lots and v["lidar_class"].startswith("confirmed")), None
    )


def resolve(work, st, lots, rows, kind, ref):
    v = rows[0]
    uid = key(v)
    site = dict(
        state=st,
        area=v["area"],
        lots=sorted(lots),
        members=[key(r) for r in rows],
        measured_id=uid,
        measured_lots=v["lots"],
        floor_m=v["floor_m"],
        commit=BASE,
        source=str((ob.OUT / st.lower() / "ledger.json.gz").relative_to(ROOT)),
    )
    linked = existing_card(st, lots)
    if linked:
        site.update(
            measured_id=key(linked),
            measured_lots=linked["lots"],
            floor_m=linked["floor_m"],
            source=str((ob.OUT / st.lower() / "layouts.json").relative_to(ROOT)),
            method="published card",
        )
        check = {
            k: linked[k]
            for k in ("vertical_m", "days", "return_m", "steep_max_run_m", "cat_clear", "return_clear")
        }
        check.update(status=linked["lidar_class"])
    elif kind == "copy":
        site.update(
            measured_id=ref["id"],
            measured_lots=ref["lots"],
            floor_m=ref["floor_m"],
            source=ref["path"],
            commit=ref["commit"],
            method="published reference",
        )
        check = dict(
            ref["check"],
            **{k: ref["metrics"][k] for k in ("vert_above_floor_m", "return_m", "steep_max_run_m", "days")},
        )
    elif kind == "gap":
        site.update(
            measured_id=ref["source"]["id"],
            measured_lots=ref["source"]["lots"],
            floor_m=ref["floor_m"],
            source="data/snowrecon_us_lidar_pending_west.json",
            commit=OLD,
            method="prior coverage gap",
        )
        check = dict(status="pending_retry", reason=ref["dem"]["reason"])
    else:
        path = work / (uid + ".json")
        dem = read(path) if path.exists() else dict(reason="meter cap")
        site.update(dem=dem, method="3DEP window" if not dem.get("reason") else "coverage audit")
        if dem.get("reason"):
            check = dict(
                status="no_lidar" if dem.get("products") == [] else "pending_retry", reason=dem["reason"]
            )
        else:
            result = read(work / (uid + ".measured"))
            site.update(result)
            check = west.evaluate_site(v, result["metrics"])
    if (work / (uid + ".alt")).exists():
        site.update(read_alt(work, uid))
    site.update(
        lidar_check=check,
        lidar_pass=check["status"].startswith("confirmed"),
        proposed_tier_under_standing_rules={
            "confirmed": "pass",
            "confirmed_with_steep_review": "pass",
            "weakened": "discretion",
            "fails_on_lidar": "fail",
            "no_lidar": v["tier_10m"],
        }.get(check["status"], "pending_lidar"),
    )
    return site


def read_alt(work, uid):
    a = read(work / (uid + ".alt"))
    return dict(alt_lidar_available=a["alt_lidar_available"], alternative_index=a)


def line(s):
    c = s["lidar_check"]
    if s.get("metrics"):
        return west.card(s).replace("Lidar: ", "1 m reference · ") + (
            " · steep upper slopes, both routes avoid >35°" if c.get("steep_review") else ""
        )
    if c["status"] == "no_lidar":
        return "No 1 m products in the USGS index · 10 m screen only"
    if c["status"] == "pending_retry":
        return (
            "Lidar unresolved · "
            + c["reason"]
            + (" · UGRC terrain tiles indexed only" if s.get("alt_lidar_available") else "")
        )
    return (
        "1 m reference · "
        + c["status"].replace("_", " ")
        + f" · return {c['return_m']} m · {c['days']} days · {len(s['members'])} linked layouts"
    )


def fresh_card(work, v, s):
    m = s["metrics"]
    uid = key(v)
    d = layouts(s["state"])[uid]
    c = next(c for c in ledger(s["state"])["clusters"] if c["key"] == d["cluster"])
    strips = [dict(parcel=i, **c["lots"][i]["strip"]) for i in v["lots"] if c["lots"][i]["strip"]]
    return dict(
        v,
        geometry=read(work / (uid + ".shape")),
        parcel_shapes=read(work / (uid + ".members")),
        cat_line=(m["cat"] or {}).get("polyline", []),
        descent=(m["return_line"] or {}).get("polyline", []),
        strips=strips,
        discretion_variants=[],
        lidar_class=s["lidar_check"]["status"],
        vertical_m=m["vert_above_floor_m"],
        return_m=m["return_m"],
        steep_max_run_m=m["steep_max_run_m"],
        days=m["days"],
        shortfall=s["lidar_check"].get("shortfall"),
        gates=m["gates"],
    )


def wyoming():
    l = ledger("WY")
    assert all(d["tier"] == "fail" for d in l["layouts"]), "Revisit new Wyoming eligibility"
    return dict(
        blocks=[b for c in l["clusters"] for b in c["blocks"]],
        layouts=[{k: v for k, v in d.items() if k != "block_basis"} for d in l["layouts"]],
        source="docs/snowrecon_us/owner-blocks/west/wy/ledger.json.gz",
        commit=BASE,
        reason="No passing or near layouts at 10 m",
    )


def publish(work):
    wy = wyoming()
    claims = read(CLAIMS) if CLAIMS.exists() else {}
    claims = {k: v for k, v in claims.items() if v["lane"] != LANE}
    sites = {}
    rows = {}
    lines = {}
    cards = []
    handoff = []
    counts = {
        "WY": dict(blocks=len(wy["blocks"]), screened=len(wy["layouts"]), eligible=0, sites=0, classes={})
    }
    for st, lots, group, kind, ref in candidates():
        s = resolve(work, st, lots, group, kind, ref)
        sitekey = "+".join(sorted(lots))
        sites[sitekey] = s
        mid = s["measured_id"]
        inherited = {
            "+".join(a["lots"]) for a in past()[1] if lots.intersection(a["lots"]) and a["state"] == st
        }
        inherited.update(k for k in claims if lots.intersection(k.split("+")))
        if inherited:
            s["related_claims"] = sorted(inherited)
            s["prior_claims_commit"] = OLD
        else:
            claims[sitekey] = dict(
                lane=LANE, id=mid, source=str(OUT.relative_to(ROOT)), status=s["lidar_check"]["status"]
            )
        for v in group:
            rows[key(v)] = dict(
                site=sitekey,
                published=v["tier"],
                passed_at_source=v["passed"],
                floor_m=v["floor_m"],
                lidar_class=s["lidar_check"]["status"],
                lidar_pass=s["lidar_pass"],
                proposed_tier_under_standing_rules=s["proposed_tier_under_standing_rules"],
            )
        lines[mid] = line(s)
        if s.get("metrics"):
            cards.append(fresh_card(work, group[0], s))
            pass_lots = {
                lot for seed in ledger(st)["seeds"] if seed["tier"] == "pass" for lot in seed["ids"]
            }
            if s["lidar_pass"] and lots.isdisjoint(pass_lots) and not group[0]["known_site_variant"]:
                handoff.append(dict(site=sitekey, id=mid, lots=s["measured_lots"]))
    for st in ["WA", "UT"]:
        ss = [s for s in sites.values() if s["state"] == st]
        counts[st] = dict(
            layouts=sum(len(s["members"]) for s in ss),
            sites=len(ss),
            classes=Counter(s["lidar_check"]["status"] for s in ss),
        )
    DIR.mkdir(exist_ok=True)
    save(DIR / "handoff_dd.json", dict(lane=LANE, sites=handoff))
    save(
        DIR / "plan.json",
        dict(
            order=list(sites),
            retry=[k for k, s in sites.items() if s["lidar_check"]["status"] == "pending_retry"],
        ),
    )
    save(CARDS, dict(rows=cards, lines={k: v for k, v in lines.items() if k.startswith("OBW-")}))
    save(CLAIMS, claims)
    save(
        OUT,
        dict(
            diagnostic=True,
            counts=counts,
            wyoming=wy,
            sites=sites,
            layouts=rows,
            meter=dict(read(work / "meter"), limit=LIMIT),
            new_confirmed=handoff,
        ),
    )
    print(counts)


if __name__ == "__main__":
    work = Path(sys.argv[1])
    work.mkdir(exist_ok=True)
    wyoming()
    with patch.object(prior, "LIMIT", LIMIT):
        gather(work)
    process(work)
    alt(work)
    publish(work)
