"""Evidence only. Join the connected parcel ledger to published and fresh 3DEP checks."""

import gzip
import hashlib
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from urllib.parse import urlparse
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
PENDING = "fae546ddc8de50d20573e3ec47572858e52f4baf"
OUT = ROOT / "data/snowrecon_us_lidar_id_north.json"
DIR = OUT.with_suffix("")
CLAIMS = OUT.parent / "snowrecon_us_lidar_claims.json"
CARDS = ob.OUT / "id/lidar-north.json"
LANE = "LIDAR-ID-NORTH"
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


def north(v):
    county, state = v["area"].rsplit(", ", 1)
    assert state == "ID" and county
    return county in NORTH


def priority(v):
    return (not special(v), len(v["lots"]), -v["return_m"], key(v))


def groups():
    groups = []
    for entry in layouts("ID").values():
        v = entry["result"]
        if not north(v) or (v["tier"] != "pending_lidar" and not special(v)):
            continue
        lots = set(v["lots"])
        members = [v]
        for old in groups.copy():
            if v["area"] == old[1][0]["area"] and lots.intersection(old[0]):
                groups.remove(old)
                lots.update(old[0])
                members.extend(old[1])
        groups.append((lots, sorted(members, key=priority)))
    return sorted(groups, key=lambda g: priority(g[1][0]))


@lru_cache(None)
def past():
    refs = []
    for plan, commit in [
        (prior.PLAN, "92128c990c046baec3c6d1cf4b654475bd6f468b"),
        (west.PLAN, "90c0d7ae4f82a617ffe3ad0224b650bba3aa60c8"),
    ]:
        path = Path(str(plan).replace(".plan.json", ".json"))
        audit = {keyrow["id"]: keyrow for keyrow in read(path)["rows"]}
        for s in read(plan)["sites"]:
            if s["state"] == "ID" and s["id"] in audit:
                a = audit[s["id"]]
                if a["lidar_check"]["status"] != "no_lidar":
                    refs.append(
                        dict(
                            id=s["id"],
                            lots=s["parcels"],
                            commit=commit,
                            path=str(path.relative_to(ROOT)),
                            floor_m=a["floor_m"],
                            check=a["lidar_check"],
                            metrics=a["metrics"],
                        )
                    )
    path = OUT.parent / "snowrecon_us_lidar_pending_west.json"
    for a in read(path)["sites"]:
        if a["state"] == "ID":
            refs.append(
                dict(
                    id=a["source"]["id"],
                    lots=a["source"]["lots"],
                    commit=PENDING,
                    path=str(path.relative_to(ROOT)),
                    floor_m=a["floor_m"],
                    check=a["lidar_check"],
                    metrics=a.get("metrics"),
                )
            )
    return refs


def existing(v):
    if v["lidar_class"] in west.CLASSES[:2] or (v["tier"] == "discretion" and special(v) and v["lidar_class"] == "weakened"):
        return "card", None
    for x in reversed(past()):
        if set(x["lots"]) == set(v["lots"]) and x["floor_m"] == v["floor_m"]:
            return "copy", x
    return "fresh", None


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


@patch.object(prior, "LIMIT", LIMIT)
def gather(work, individual=False):
    meter = Meter()
    log = work / "meter"
    if log.exists():
        vars(meter).update(read(log))
    meter.charge(0)
    save(log, vars(meter))

    def collect(group):
        st = "ID"
        fresh = [
            v
            for v in group
            if existing(v)[0] == "fresh" and not (work / (key(v) + ".json")).exists()
        ]
        if not fresh:
            return
        uid = key(fresh[0])
        print(uid, len(fresh), flush=True)
        info = dict(catalog=west.rt.TNM)
        host = urlparse(
            read(ob.OUT / "sources.json")[
                next(
                    c
                    for c in ledger(st)["clusters"]
                    if c["key"] == layouts(st)[uid]["cluster"]
                )["source"]
            ]["url"]
        ).hostname
        try:
            shapes = []
            for v in fresh:
                r = get_geometry(st, v)
                save(work / (key(v) + ".shape"), r["geometry"])
                save(work / (key(v) + ".members"), r["parcel_shapes"])
                shapes.append(sh.geometry.shape(r["geometry"]))
            r = dict(fresh[0], geometry=sh.geometry.mapping(sh.union_all(shapes)))
            host = "tnmaccess.nationalmap.gov"
            info["products"] = urls = prior.catalog(r, meter)
            if not urls:
                info["reason"] = "empty TNM index"
            else:
                host = "prd-tnm.s3.amazonaws.com"
                with prior.gateway(meter) as register:
                    grid = prior.surface(
                        r, urls, register, info, buffer_m=24, private_only=True
                    )
                if isinstance(grid, str):
                    info["reason"] = grid
                else:
                    z, t = grid
                    # Each layout keeps its own footprint, even on one common site grid.
                    np.savez(
                        work / (uid + ".grid.npz"), z=z.astype("float32"), t=list(t)[:6]
                    )
        except prior.Budget:
            info["reason"] = "meter cap"
        except (OSError, requests.RequestException, ValueError, RuntimeError) as e:
            if "disk guard" in str(e):
                raise
            print(type(e).__name__, str(e)[:120], flush=True)
            info.update(
                reason="lookup or read failed", host=host, error=type(e).__name__
            )
        finally:
            with meter.lock:
                save(log, vars(meter))
        for v in fresh:
            save(work / (key(v) + ".json"), dict(info, window=uid))
        print(info.get("reason", "ok"), meter.used, flush=True)
        return info.get("reason") == "meter cap"

    with ThreadPoolExecutor(max_workers=4) as pool:
        for _, batch in groupby(
            (g for _, g in groups()), key=lambda g: priority(g[0])[:2]
        ):
            items = (
                [[v] for group in batch for v in group] if individual else list(batch)
            )
            for i in range(0, len(items), 4):
                if any(list(pool.map(collect, items[i : i + 4]))):
                    return


def retry_partial(work):
    for path in work.glob("*.json"):
        record = read(path)
        if (
            record.get("reason") == "incomplete coverage"
            and not path.with_suffix(".union").exists()
        ):
            path.rename(path.with_suffix(".union"))
    gather(work, individual=True)


def process(work):
    replay = None
    st = "ID"
    for v in (v for _, group in groups() for v in group):
        if existing(v)[0] != "fresh":
            continue
        uid = key(v)
        dest = work / (uid + ".measured")
        if dest.exists():
            replay = replay or read(dest)["replay"]
            continue
        path = work / (uid + ".json")
        if not path.exists():
            continue
        info = read(path)
        if "reason" in info:
            continue
        if shutil.disk_usage(work).free <= 5 * 2**30:
            raise RuntimeError("disk guard")
        name = info.get("window", uid)
        gridfile = work / (name + ".grid.npz" if "window" in info else name + ".npz")
        r = dict(
            v,
            geometry=read(work / (uid + ".shape")),
            return_15_25_m=v["return_m"],
            state=st,
        )
        with np.load(gridfile) as grid:
            z = grid["z"]
            assert (
                hashlib.sha256(z.astype("<f4").tobytes()).hexdigest() == info["sha256"]
            )
            t = west.rio.Affine(*grid["t"])
            epsg, p, _ = west.rt.project(r)
            assert epsg == info["epsg"]
            crop = (
                west.rio.windows.from_bounds(*p.buffer(12).bounds, t)
                .round_offsets()
                .round_lengths()
            )
            z = z[crop.toslices()].astype(float)
            t = west.rio.windows.transform(crop, t)
        m, proof = west.measure(r, z, t, replay is None, work)
        replay = replay or proof
        check = west.evaluate_site(r, m)
        print(
            uid, check["status"], m["return_m"], m["private_road"]["status"], flush=True
        )
        save(dest, dict(metrics=m, replay=proof))


def resolve(work, v):
    uid = key(v)
    kind, ref = existing(v)
    row = dict(
        id=uid,
        lots=v["lots"],
        area=v["area"],
        floor_m=v["floor_m"],
        tier=v["tier"],
        passed=v["passed"],
        tier_10m=v["tier_10m"],
        method=kind,
        commit=BASE,
        source=str((ob.OUT / "id/ledger.json.gz").relative_to(ROOT)),
        source_id=uid,
    )
    if kind == "card":
        card = next(
            c for c in read(ob.OUT / "id/layouts.json")["rows"] if key(c) == uid
        )
        assert card["lots"] == v["lots"] and card["floor_m"] == v["floor_m"]
        check = {
            k: card[k]
            for k in (
                "vertical_m",
                "return_m",
                "days",
                "steep_max_run_m",
                "cat_clear",
                "return_clear",
            )
        }
        check.update(status=card["lidar_class"])
        if card.get("shortfall"):
            check.update(shortfall=card["shortfall"])
        row.update(
            source=str((ob.OUT / "id/layouts.json").relative_to(ROOT)),
            dem=layouts("ID")[uid]["lidar_source"],
        )
    elif kind == "copy":
        assert ref["floor_m"] == v["floor_m"] and set(ref["lots"]) == set(v["lots"])
        row.update(commit=ref["commit"], source=ref["path"], source_id=ref["id"])
        check = dict(ref["check"])
        if ref["metrics"]:
            check.update(
                {
                    k: ref["metrics"][k]
                    for k in (
                        "vert_above_floor_m",
                        "return_m",
                        "days",
                        "steep_max_run_m",
                    )
                }
            )
        if check["status"] == "no_lidar" and check.get("reason") != "empty TNM index":
            row["prior_status"] = "no_lidar"
            check["status"] = "pending_retry"
    else:
        path = work / (uid + ".json")
        if not path.exists():
            assert any(
                read(f).get("reason") == "meter cap" for f in work.glob("*.json")
            ), uid
        dem = read(path) if path.exists() else dict(reason="meter cap")
        if path.with_suffix(".union").exists():
            dem["original_site_window_reason"] = read(path.with_suffix(".union"))[
                "reason"
            ]
        row.update(dem=dem)
        if dem.get("reason"):
            check = dict(
                status="no_lidar" if dem.get("products") == [] else "pending_retry",
                reason=dem["reason"],
            )
        else:
            row.update(read(work / (uid + ".measured")))
            check = west.evaluate_site(v, row["metrics"])
    status = check["status"]
    row.update(
        lidar_check=check,
        lidar_pass=status in west.CLASSES[:2],
        proposed_tier_under_standing_rules={
            "confirmed": "pass",
            "confirmed_with_steep_review": "steep terrain review",
            "weakened": "discretion",
            "fails_on_lidar": "fail",
            "no_lidar": v["tier_10m"],
            "pending_retry": "pending_lidar",
        }[status],
    )
    return row


def line(row):
    check = row["lidar_check"]
    if "metrics" in row:
        return (
            west.card(row)
            if row["lidar_pass"]
            else west.card(row) + " · " + row["metrics"]["private_road"]["status"]
        )
    status = check["status"]
    if status == "pending_retry":
        return "1 m lidar unresolved · " + check["reason"] + " · 10 m retained"
    if status == "no_lidar":
        return "No 1 m products in TNM · 10 m retained"
    text = f'1 m lidar · {status.replace("_"," ")} · {check["return_m"]} m return · {check["days"]:.2f} days'
    if check.get("shortfall"):
        text += f' · {-check["shortfall"]["margin"]} m short · discretion only'
    if row["method"] == "card" and not check.get("shortfall"):
        text += " · existing #325 check"
    return text + " · R0 unchanged"


def card(work, v, row):
    uid = key(v)
    m = row["metrics"]
    item = layouts("ID")[uid]
    c = next(c for c in ledger("ID")["clusters"] if c["key"] == item["cluster"])
    strips = [
        dict(parcel=i, **c["lots"][i]["strip"])
        for i in v["lots"]
        if c["lots"][i]["strip"]
    ]
    return dict(
        v,
        geometry=read(work / (uid + ".shape")),
        parcel_shapes=read(work / (uid + ".members")),
        cat_line=(m["cat"] or {}).get("polyline", []),
        descent=(m["return_line"] or {}).get("polyline", []),
        cat_clear=m["cat_steep_cells"] == 0,
        return_clear=m["return_steep_cells"] == 0,
        strips=strips,
        discretion_variants=[],
        lidar_class=row["lidar_check"]["status"],
        vertical_m=m["vert_above_floor_m"],
        return_m=m["return_m"],
        steep_max_run_m=m["steep_max_run_m"],
        days=m["days"],
        shortfall=row["lidar_check"].get("shortfall"),
        gates=m["gates"],
    )


def publish(work):
    DIR.mkdir(exist_ok=True)
    meter = dict(read(work / "meter"), limit=LIMIT, end=shutil.disk_usage(ROOT).free)
    assert meter["used"] <= LIMIT and min(meter["end"], meter["low"]) >= 5 * 2**30
    claims = {k: v for k, v in read(CLAIMS).items() if v["lane"] != LANE}
    counts = Counter()
    sites = {}
    rows = {}
    lines = {}
    cards = []
    handoff = []
    existing_review = []
    todo = []
    pass_lots = {
        lot
        for seed in ledger("ID")["seeds"]
        if seed["tier"] == "pass"
        for lot in seed["ids"]
    }
    originals = {key(v) for v in read(ob.OUT / "id/layouts.json")["rows"]}
    pass_lots.update(
        lot
        for v in read(ob.OUT / "id/layouts.json")["rows"]
        if v["tier"] == "pass"
        for lot in v["lots"]
    )
    for lots, group in groups():
        sitekey = "+".join(sorted(lots))
        for v in group:
            row = rows[key(v)] = resolve(work, v)
            row["site"] = sitekey
            lines[key(v)] = line(row)
            if row.get("dem", {}).get("reason") == "meter cap":
                todo.append(key(v))
        # Rank actual measured layouts, never apply a smaller footprint's
        # gate verdict to another layout with different boundaries.
        order = [
            "confirmed",
            "confirmed_with_steep_review",
            "weakened",
            "fails_on_lidar",
            "pending_retry",
            "no_lidar",
        ]
        best = min(
            group,
            key=lambda v: (
                order.index(rows[key(v)]["lidar_check"]["status"]),
                priority(v),
            ),
        )
        b = rows[key(best)]
        status = b["lidar_check"]["status"]
        for v in group:
            rows[key(v)].update(site_reference=b["id"], site_class=status)
        counts[status] += 1
        sites[sitekey] = dict(
            area=b["area"],
            members=[key(v) for v in group],
            reference=b["id"],
            measured_lots=b["lots"],
            status=status,
            source=b["source"],
            commit=b["commit"],
            source_id=b["source_id"],
        )
        related = [k for k in claims if set(k.split("+")) & lots]
        if related:
            sites[sitekey]["related_claims"] = related
        else:
            claims["+".join(sorted(b["lots"]))] = dict(
                lane=LANE, source=str(OUT.relative_to(ROOT)), id=b["id"], status=status
            )
        sites[sitekey]["published_pass_lots"] = sorted(lots & pass_lots)
        if b["lidar_pass"] and lots.isdisjoint(pass_lots):
            target = handoff if b["method"] == "fresh" else existing_review
            target.append(
                dict(
                    site=sitekey,
                    id=b["id"],
                    lots=b["lots"],
                    area=b["area"],
                    lat=best["lat"],
                    lon=best["lon"],
                    status=status,
                )
            )
        fresh = next((v for v in group if rows[key(v)].get("metrics")), None)
        for v in group:
            row = rows[key(v)]
            if (
                key(v) not in originals
                and row.get("metrics")
                and (
                    v is best
                    or (not b.get("metrics") and v is fresh)
                    or special(v)
                    or row["lidar_pass"]
                )
            ):
                cards.append(card(work, v, row))
    counts_by_layout = Counter(r["lidar_check"]["status"] for r in rows.values())
    checks = [r["replay"] for r in rows.values() if r.get("replay")]
    assert checks
    save(
        OUT,
        dict(
            diagnostic=True,
            base=BASE,
            source_m=1,
            grid_m=3,
            meter=meter,
            replay=checks,
            method=[
                "Shared lots define site membership. Only identical lot sets and R0 floors reuse a decision.",
                "A site is summarized by its strongest measured layout. Each layout retains its own result.",
                "Fresh checks count any >35° cell touched. Existing #325 cards retain their original sustained-cell checks and are not new confirmations.",
                "Only an empty TNM index establishes no lidar. Gaps or read failures remain unresolved.",
            ],
            sites=sites,
            rows=rows,
            counts=dict(
                sites=counts,
                layouts=counts_by_layout,
                pending=Counter(
                    r["lidar_check"]["status"]
                    for r in rows.values()
                    if r["tier"] == "pending_lidar"
                ),
            ),
            new_confirmed=handoff,
            previously_reported=existing_review,
        ),
    )
    save(
        DIR / "handoff_dd.json",
        dict(lane=LANE, sites=handoff, previously_reported=existing_review),
    )
    save(
        DIR / "plan.json",
        dict(
            order=list(rows),
            deferred=todo,
            retry={
                k: dict(
                    reason=r["lidar_check"]["reason"],
                    hosts=sorted(
                        {
                            urlparse(url).hostname
                            for url in r.get("dem", {}).get("products", [])
                        }
                        | ({r["dem"]["host"]} if "host" in r.get("dem", {}) else set())
                    ),
                    source=r["source"],
                )
                for k, r in rows.items()
                if r["lidar_check"]["status"] == "pending_retry"
            },
        ),
    )
    save(CARDS, dict(rows=cards, lines=lines))
    CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")
    print(counts, counts_by_layout, len(cards), handoff)


if __name__ == "__main__":
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    gather(work)
    retry_partial(work)
    process(work)
    publish(work)
