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

BASE = "78db701ca3c7e6e99442d61f400cb097faf23e48"
OLD = "fae546ddc8de50d20573e3ec47572858e52f4baf"
OUT = ROOT / "data/snowrecon_us_lidar_id_south_nv.json"
DIR = OUT.with_suffix("")
CLAIMS = OUT.parent / "snowrecon_us_lidar_claims.json"
CARDS = ob.DOC / "lidar-id-south-nv.json"
LANE = "LIDAR-ID-SOUTH-NV"
LIMIT = 2**31
NORTH = {
    "Boundary",
    "Bonner",
    "Kootenai",
    "Shoshone",
    "Benewah",
    "Latah",
    "Clearwater",
    "Nez Perce",
    "Lewis",
    "Idaho",
}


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
        if v["tier"] != "pending_lidar" or (
            st == "ID" and v["area"].split(",")[0] in NORTH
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
            ["git", "show", OLD + ":data/snowrecon_us_lidar_pending_west.json"],
            cwd=ROOT,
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
            if (
                not a
                or s["state"] not in ("ID", "NV")
                or a["lidar_check"]["status"] == "no_lidar"
            ):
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


def choose(st, lots):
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
    return "fresh", None


def candidates():
    for st in ("ID", "NV"):
        for lots, rows in groups(st):
            kind, ref = choose(st, lots)
            yield st, lots, rows, kind, ref


def get_geometry(st, v):
    d = layouts(st)[key(v)]
    cluster = next(c for c in ledger(st)["clusters"] if c["key"] == d["cluster"])
    src = cluster["source"]
    url = read(ob.OUT / "sources.json")[src]["url"]
    pid = ob.KEYS.get(src, "PARCEL_ID")
    args = (
        pid
        + " IN ("
        + ",".join("'" + s.replace("'", "''") + "'" for s in v["lots"])
        + ")"
    )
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
                        ob.ob.co.west.PAD,
                        ["Own_Type"],
                        "Own_Type <> 'PVT' OR Own_Type IS NULL",
                        g.bounds,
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
        if dest.exists() or (kind == "copy" and (work / (uid + ".shape")).exists()):
            continue
        info = dict(catalog=west.rt.TNM)
        try:
            r = get_geometry(st, v)
            save(work / (uid + ".shape"), r["geometry"])
            save(work / (uid + ".members"), r["parcel_shapes"])
            if kind == "copy":
                continue
            info["products"] = urls = prior.catalog(r, meter)
            if not urls:
                info["reason"] = "empty TNM index"
            else:
                with prior.gateway(meter) as register:
                    grid = prior.surface(
                        r, urls, register, info, buffer_m=24, private_only=True
                    )
                if isinstance(grid, str):
                    info["reason"] = grid
                else:
                    z, t = grid
                    np.savez(
                        work / (uid + ".npz"), z=z.astype("float32"), t=list(t)[:6]
                    )
        except prior.Budget:
            info["reason"] = "meter cap"
        except (OSError, requests.RequestException, ValueError, RuntimeError) as e:
            if "disk guard" in str(e):
                raise
            if kind == "copy":
                raise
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
                dict(
                    v,
                    geometry=read(work / (key(v) + ".shape")),
                    return_15_25_m=v["return_m"],
                    state=st,
                )
            )
    with patch.object(west, "selection", lambda: selected):
        west.process(work)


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
    site["floor_rule"] = "R0"
    if v["area"] in ("Carson City, NV", "Washoe, NV"):
        seed = next(
            a for a in ledger(st)["seeds"] if a["county"] == v["area"].split(",")[0]
        )
        floor = next(
            a for a in read(ROOT / seed["deck"])["rows"] if key(a) == seed["id"]
        )
        if any(x["floor_m"] != floor["floor_m"] for x in rows):
            raise ValueError("Sierra floor drift")
        site.update(
            floor_rule="#173 Sierra",
            floor_source=seed["id"],
            floor_stations=floor["floor_stations"],
        )
    if kind == "copy":
        site.update(
            measured_id=ref["id"],
            measured_lots=ref["lots"],
            floor_m=ref["floor_m"],
            source=ref["path"],
            commit=ref["commit"],
            method="published reference",
            metrics=ref["metrics"],
        )
        check = ref["check"]
        dd = ROOT / "data/snowrecon_us_due_diligence" / (ref["id"] + ".json")
        if ref["status"].startswith("confirmed") and dd.exists():
            site.update(diligence=str(dd.relative_to(ROOT)))
    else:
        path = work / (uid + ".json")
        dem = read(path) if path.exists() else dict(reason="meter cap")
        site.update(
            dem=dem, method="3DEP window" if not dem.get("reason") else "coverage audit"
        )
        if dem.get("reason"):
            check = dict(
                status="no_lidar" if dem.get("products") == [] else "pending_retry",
                reason=dem["reason"],
            )
        else:
            result = read(work / (uid + ".measured"))
            site.update(result)
            check = west.evaluate_site(v, result["metrics"])
        if check["status"] == "pending_retry":
            from urllib.parse import urlsplit

            site["hosts"] = sorted(
                {
                    urlsplit(x).hostname
                    for x in [dem.get("catalog", west.rt.TNM), *dem.get("products", [])]
                }
            )
    site.update(
        lidar_check=check,
        lidar_pass=check["status"].startswith("confirmed"),
        proposed_tier_under_standing_rules={
            "confirmed": "pass",
            "confirmed_with_steep_review": "steep terrain review",
            "weakened": "discretion",
            "fails_on_lidar": "fail",
            "no_lidar": "pending_lidar",
        }.get(check["status"], "pending_lidar"),
    )
    return site


def matches_reference(v, s):
    return set(v["lots"]) == set(s["measured_lots"]) and v["floor_m"] == s["floor_m"]


def layout_result(v, s):
    exact = matches_reference(v, s)
    result = dict(
        site="+".join(s["lots"]),
        inherited=not exact,
        published=v["tier"],
        passed_at_source=v["passed"],
        floor_m=v["floor_m"],
        lidar_class=s["lidar_check"]["status"] if exact else "pending_lidar",
        lidar_pass=exact and s["lidar_pass"],
        proposed_tier_under_standing_rules=s["proposed_tier_under_standing_rules"]
        if exact
        else "pending_lidar",
    )
    if not exact:
        result["reference_class"] = s["lidar_check"]["status"]
        result["reason"] = (
            "Site evidence only. No independent lidar result for this lot set and floor."
        )
    return result


def card(work, v, s):
    uid = key(v)
    st = s["state"]
    d = layouts(st)[uid]
    c = next(c for c in ledger(st)["clusters"] if c["key"] == d["cluster"])
    strips = [
        dict(parcel=i, **c["lots"][i]["strip"])
        for i in v["lots"]
        if c["lots"][i]["strip"]
    ]
    m = s.get("metrics", {})
    exact = matches_reference(v, s)
    status = s["lidar_check"]["status"]
    label = f"{len(s['members'])} linked layouts · "
    if m:
        label += (
            ("1 m lidar" if exact else "Inherited 1 m reference only")
            + " · "
            + status.replace("_", " ")
        )
        label += (
            " · "
            + " + ".join(s["measured_lots"])
            + f" · floor {s['floor_m']} m · vertical {m['vert_above_floor_m']} m · return {m['return_m']} m · {m['days']:.2f} days"
        )
        if s["lidar_check"].get("steep_review"):
            label += " · steep terrain review"
        if s["lidar_check"].get("shortfall"):
            label += f" · {-s['lidar_check']['shortfall']['margin']} m short"
    else:
        label += status.replace("_", " ") + " · " + s["lidar_check"]["reason"]
    if m.get("private_road"):
        label += " · private road: " + m["private_road"]["status"]
        if not m["private_road"].get("route"):
            label += " · Road reach unverified."
    if s.get("diligence"):
        label += " · Owner type, exchange/deed limits, easements and winter access unknown. No listing match, sale status unknown."
    return dict(
        v,
        geometry=read(work / (uid + ".shape")),
        parcel_shapes=read(work / (uid + ".members")),
        strips=strips,
        discretion_variants=[],
        blockLidar=label,
        lidar_class=status if exact else "site reference only",
        cat_line=((m.get("cat") or {}).get("polyline", []) if exact else []),
        descent=((m.get("return_line") or {}).get("polyline", []) if exact else []),
    )


def publish(work):
    claims = (
        read(CLAIMS)
        if CLAIMS.exists()
        else json.loads(
            subprocess.check_output(
                ["git", "show", OLD + ":" + str(CLAIMS.relative_to(ROOT))], cwd=ROOT
            )
        )
    )
    claims = {k: v for k, v in claims.items() if v["lane"] != LANE}
    sites = {}
    rows = {}
    cards = []
    handoff = []
    counts = {}
    for st, lots, group, kind, ref in candidates():
        s = resolve(work, st, lots, group, kind, ref)
        sitekey = "+".join(sorted(lots))
        sites[sitekey] = s
        mid = s["measured_id"]
        inherited = {
            "+".join(a["lots"])
            for a in past()[1]
            if lots.intersection(a["lots"]) and a["state"] == st
        }
        inherited.update(k for k in claims if lots.intersection(k.split("+")))
        if inherited:
            s["related_claims"] = sorted(inherited)
            s["prior_claims_commit"] = OLD
        else:
            claims[sitekey] = dict(
                lane=LANE,
                id=mid,
                source=str(OUT.relative_to(ROOT)),
                status=s["lidar_check"]["status"],
            )
        for v in group:
            rows[key(v)] = layout_result(v, s)
        cards.append(card(work, group[0], s))
        if s.get("metrics"):
            pass_lots = {
                lot
                for seed in ledger(st)["seeds"]
                if seed["tier"] == "pass"
                for lot in seed["ids"]
            }
            if s["lidar_pass"] and lots.isdisjoint(pass_lots):
                handoff.append(dict(site=sitekey, id=mid, lots=s["measured_lots"]))
    for st in ["ID", "NV"]:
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
            deferred=[
                k
                for k, s in sites.items()
                if s.get("dem", {}).get("reason") == "meter cap"
            ],
            retry=[
                k
                for k, s in sites.items()
                if s["lidar_check"]["status"] == "pending_retry"
            ],
        ),
    )
    save(CARDS, dict(rows=cards))
    CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")
    save(
        OUT,
        dict(
            diagnostic=True,
            counts=counts,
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
    with patch.object(prior, "LIMIT", LIMIT):
        gather(work)
    process(work)
    publish(work)
