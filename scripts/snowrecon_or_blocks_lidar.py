"""Oregon ledger replay and limited retries of the seven unresolved western sites."""

import gzip, hashlib, json, shutil, sys, subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import numpy as np
import requests
import shapely as sh
import snowrecon_owner_blocks_west as ob
import snowrecon_lidar_west as west
from snowrecon_lidar_west import ROOT, prior, read

BASE = "78db701ca3c7e6e99442d61f400cb097faf23e48"
RETRY = "404f75425d0909a9348a37321041207fe8fb1b90"
OUT = ROOT / "data/snowrecon_us_or_blocks_lidar.json"
DIR = OUT.with_suffix("")
OR = ob.OUT / "or"
CLAIMS = OUT.parent / "snowrecon_us_lidar_claims.json"
LIMIT = 2**31
LANE = "OR-BLOCKS-LIDAR"
WEST = "fae546ddc8de50d20573e3ec47572858e52f4baf"
COUNTIES = "Union Grant Wallowa Baker Harney Deschutes Klamath Lake Jefferson Linn Lane Marion Hood_River Wasco Clackamas Umatilla".split()


@lru_cache(None)
def ledger(st):
    with gzip.open(ob.OUT / st.lower() / "ledger.json.gz") as f:
        return json.load(f)


def key(v):
    return v["snowrecon_id"]


@lru_cache(None)
def layouts(st):
    return {key(d["result"]): d for d in ledger(st)["layouts"] if "result" in d}


def selection():
    rows = [d["result"] for d in layouts("OR").values() if d["result"]["tier"] == "pending_lidar"]
    assert len(rows) == 49 and len({r["representative"] for r in rows}) == 1
    rep = min(rows, key=lambda r: (len(r["lots"]), -r["return_m"], key(r)))
    assert rep["representative"] == key(rep)
    yield "OR", rep
    for s in read(DIR / "retries.json"):
        st = s["state"]
        (row,) = [
            d["result"]
            for d in layouts(st).values()
            if d["result"]["lots"] == s["lots"] and d["result"]["area"] == s["area"]
        ]
        assert row["floor_m"] == s["floor_m"]
        yield st, row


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
    if any(cluster["lots"][i]["strip"] for i in shapes):
        raise ValueError("New boundary strip needs review before measurement")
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
    for st, v in selection():
        uid = key(v)
        dest = work / (uid + ".json")
        print(st, uid, v["lots"], flush=True)
        if dest.exists():
            continue
        info = dict(catalog=west.rt.TNM)
        try:
            r = get_geometry(st, v)
            save(work / (uid + ".shape"), r["geometry"])
            save(work / (uid + ".members"), r["parcel_shapes"])
            try:
                urls = prior.catalog(r, meter)
            except requests.RequestException as exc:
                info["first_error"] = (
                    str(exc.response.status_code) if exc.response is not None else type(exc).__name__
                )
                urls = prior.catalog(r, meter)
            info["products"] = urls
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


def metadata():
    from snowrecon_pnw_sweep import SOURCES

    def fetch(k):
        county = k.replace("_", " ")
        url = SOURCES[county][0]
        with requests.get(url, params={"f": "json"}, timeout=30) as response:
            response.raise_for_status()
            return county, (url, [f["name"] for f in response.json()["fields"]])

    with ThreadPoolExecutor(5) as pool:
        return dict(pool.map(fetch, COUNTIES))


def capabilities(table):
    seeds = Counter(s["county"] for s in ledger("OR")["seeds"])
    out = {}
    for county, (url, fields) in table.items():
        names = [
            f
            for f in fields
            if f.lower()
            in ("owner", "ownername", "reference_owner_name", "ownerline1", "ownerline2", "ownerline3")
        ]
        other = [f for f in fields if f in ("Taxpayer", "MAILING_NA", "MNAM")]
        if not fields:
            raise ValueError("No metadata for " + county)
        out[county] = dict(
            url=url,
            query="f=json",
            checked=date.today().isoformat(),
            field_count=len(fields),
            schema_sha256=hashlib.sha256(json.dumps(fields).encode()).hexdigest(),
            owner_field=bool(names),
            comparison_fields=names,
            excluded_ambiguous_fields=other,
            seed_count=seeds[county],
            basis="no seeds" if not seeds[county] else "same_owner" if names else "contiguity",
        )
    return out


def blocks(sources):
    """Replay #313 against the original adjacency and eligibility decisions."""
    result = []
    for c in ledger("OR")["clusters"]:
        if sources[c["county"]]["owner_field"]:
            raise ValueError("Seeded layer changed. Review permitted comparison fields before regrouping.")
        for block in c["blocks"]:
            graph = {i: set(c["lots"][i]["neighbours"]).intersection(block) for i in block}
            roots = set(c["roots"]).intersection(block)
            connected = ob.ob.component(min(roots), graph, dict.fromkeys(block, True))
            if connected != set(block):
                raise ValueError("Disconnected block")
            original = {
                tuple(sorted(d["lots"]))
                for d in ledger("OR")["layouts"]
                if d["cluster"] == c["key"] and set(d["lots"]) <= connected
            }
            best = any(
                len(d["lots"]) <= 3 and d["tier"] in ("pass", "steep terrain review", "discretion")
                for d in ledger("OR")["layouts"]
                if d["cluster"] == c["key"] and set(d["lots"]) <= connected
            )
            ordered = []
            for lots in ob.ob.groups(graph, roots):
                if len(lots) > 3 and best:
                    break
                ordered.append(lots)
            if set(ordered) != original:
                raise ValueError("Layout set changed")
            result.append(
                dict(
                    county=c["county"],
                    basis="contiguity",
                    lots=sorted(block),
                    sizes=Counter(map(len, ordered)),
                )
            )
    return result


def replay(work, v):
    """Use the original connected block extent so bilinear reprojection is identical."""
    uid = key(v)
    p = sh.geometry.shape(read(work / (uid + ".shape")))
    c = next(c for c in ledger("OR")["clusters"] if c["county"] == "Deschutes")
    src = c["source"]
    url = read(ob.OUT / "sources.json")[src]["url"]
    pid = ob.KEYS[src]
    if not (work / "neighbours").exists():
        save(
            work / "neighbours",
            {
                a[pid]: sh.geometry.mapping(g)
                for a, g in ob.raw(url, [pid], box=c["query_bbox"])
                if a[pid] in c["blocks"][0]
            },
        )
    lots = {i: sh.geometry.shape(g) for i, g in read(work / "neighbours").items()}
    assert set(lots) == set(c["blocks"][0])
    job = (src, c["county"], c["roots"], c["query_bbox"])
    name = ob.keyname(job)
    (work / (name + ".land")).touch()
    if not (ob.CACHE / "dem/USGS_13_n45w122.tif").exists():
        raise RuntimeError("Need the cached #325 10 m source")
    with patch.object(ob, "WORK", work), patch.object(
        ob, "dataset", lambda job: (None, None, lots, None, None)
    ):
        ob.dem(job)
    with np.load(work / (name + ".npz")) as f:
        measured = ob.check(
            dict(v, geometry=sh.geometry.mapping(p)), f["z"], ob.Affine(*f["t"][:6]), int(f["epsg"])
        )
    for field in ("return_m", "vertical_m", "days", "steep_max_run_m", "gates"):
        if measured[field] != v[field]:
            raise ValueError("R0 drift in " + field)
    return dict(
        v,
        geometry=sh.geometry.mapping(p),
        parcel_shapes=[sh.geometry.mapping(p)],
        cat_line=measured["cat_line"],
        descent=measured["descent"],
        strips=[],
        discretion_variants=[],
    )


def pinned(commit, path):
    return json.loads(subprocess.check_output(["git", "show", commit + ":" + path], cwd=ROOT))


def claim_refs():
    path = str(CLAIMS.relative_to(ROOT))
    sources = [(sha, pinned(sha, path)) for sha in (WEST, RETRY)]
    seen = set()
    for _, registry in sources:
        for k in registry:
            lots = set(k.split("+"))
            if seen.intersection(lots):
                raise ValueError("duplicate lidar claim")
            seen.update(lots)
    for _, v in selection():
        hits = [
            dict(commit=sha, key=k, id=row["id"])
            for sha, registry in sources
            for k, row in registry.items()
            if set(v["lots"]).intersection(k.split("+"))
        ]
        if not hits:
            raise ValueError("Missing previous claim")
        yield key(v), hits


def process(work):
    rows = [
        dict(v, geometry=read(work / (key(v) + ".shape")), return_15_25_m=v["return_m"], state=st)
        for st, v in selection()
        if (work / (key(v) + ".npz")).exists()
    ]
    if rows:
        with patch.object(west, "selection", lambda: rows):
            west.tiger(work)
            west.process(work)


def decision(v, work):
    uid = key(v)
    path = work / (uid + ".json")
    dem = read(path) if path.exists() else {"reason": "meter cap"}
    evidence = dict(id=uid, area=v["area"], lots=v["lots"], floor_m=v["floor_m"], dem=dem)
    if "reason" in dem:
        check = dict(
            status="no_lidar" if dem.get("products") == [] else "pending_retry", reason=dem["reason"]
        )
    else:
        measurement = read(work / (uid + ".measured"))
        evidence.update(measurement)
        check = west.evaluate_site(v, measurement["metrics"])
    status = check["status"]
    return dict(
        **evidence,
        lidar_check=check,
        lidar_pass=status.startswith("confirmed"),
        proposed_tier_under_standing_rules={
            "confirmed": "pass",
            "confirmed_with_steep_review": "pass",
            "weakened": "discretion",
            "fails_on_lidar": "fail",
            "no_lidar": v["tier_10m"],
        }.get(status, "pending_lidar"),
    )


def publish(work):
    sources = capabilities(read(work / "fields"))
    result = blocks(sources)
    claims = dict(claim_refs())
    records = {}
    for st, v in selection():
        uid = key(v)
        records[uid] = dict(decision(v, work), claims=claims[uid], state=st)
    _, reference = next(selection())
    site = records[key(reference)]
    card = replay(work, reference)
    check = site["lidar_check"]
    card["audit_line"] = "49 connected layouts · 10 m reference only · " + (
        "1 m lidar pending, indexed tile is not cloud optimized"
        if check.get("reason") == "no usable COG"
        else check.get("reason", check["status"])
    )
    rows = {}
    clusters = {c["key"]: c for c in ledger("OR")["clusters"]}
    for uid, d in layouts("OR").items():
        v = d["result"]
        if v["tier"] != "pending_lidar":
            continue
        c = clusters[d["cluster"]]
        strips = {i: c["lots"][i]["strip"] for i in v["lots"] if c["lots"][i]["strip"]}
        rows[uid] = dict(
            reference=key(reference),
            lots=v["lots"],
            published=v["tier"],
            passed_at_source=v["passed"],
            lidar_class=check["status"],
            proposed_tier_under_standing_rules=(
                "unverified" if strips else site["proposed_tier_under_standing_rules"]
            ),
            private_class_review=strips or None,
        )
    held = sum(bool(x["private_class_review"]) for x in rows.values())
    card["audit_line"] += f" · {held} other layouts need private classification for boundary strips"
    summary = read(OR / "report.json")
    retries = {uid: x["lidar_check"] for uid, x in records.items() if uid != key(reference)}
    summary["cards"] = 1
    summary["followup"] = dict(
        blocks_by_basis=dict(same_owner=0,contiguity=len(result)),
        sites_by_reference_lot_count={str(len(reference["lots"])): 1},
        sites=1,
        layouts=len(rows),
        private_class_review=held,
        classes={check["status"]: 1},
        new_sites=[],
        retries=retries,
    )
    # Every footprint in this lane was already claimed. Keep the shared registry unchanged.
    if any(v["lidar_pass"] for v in records.values()):
        raise ValueError("Review new confirmations against published pass lots before handoff")
    save(
        OUT,
        dict(
            base=BASE,
            diagnostic=True,
            prior_retry_commit=RETRY,
            blocks=result,
            layouts=rows,
            records=records,
            meter=dict(read(work / "meter"), limit=LIMIT),
        ),
    )
    save(OR / "sources.json", sources)
    save(OR / "report.json", summary)
    save(OR / "layouts.json", dict(read(OR / "layouts.json"), rows=[card]))
    save(
        DIR / "plan.json",
        dict(
            retry=[uid for uid, r in records.items() if r["lidar_check"]["status"] == "pending_retry"],
            deferred=[uid for uid, r in records.items() if r["dem"].get("reason") == "meter cap"],
        ),
    )
    save(DIR / "handoff_dd.json", dict(lane=LANE, sites=[]))


if __name__ == "__main__":
    work = Path(sys.argv[1])
    work.mkdir(exist_ok=True)
    if not (work / "fields").exists():
        save(work / "fields", metadata())
    with patch.object(prior, "LIMIT", LIMIT):
        gather(work)
    process(work)
    publish(work)
