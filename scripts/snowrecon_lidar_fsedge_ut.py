"""Utah forest-edge verification. No change to the original decisions."""

import gzip, json, sys, hashlib
from datetime import date
from itertools import combinations
from unittest.mock import patch
import snowrecon_fs_edge_ornvut as d
from snowrecon_fs_edge_ornvut import (
    e,
    sh,
    transform,
    xy,
    ll,
    read,
    save,
    guard,
    W,
    ROOT,
)
import snowrecon_dd_west as dd
from snowrecon_fs_edge_corners import west, np, rio

CARDS = e.OUT / "ut.json"
OUT = ROOT / "data/snowrecon_us_lidar_fsedge_ut.json"
PLAN = d.DATA / "plan.json"
DATE = date.today().isoformat()


def prepare():
    guard()
    W.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(read(CARDS)["rows"]):
        uid = r["snowrecon_id"]
        cfg = dict(r, return_15_25_m=r["return_10m"], state="UT")
        e.roadfile(
            {"Rich": "49033", "Wasatch": "49051", "Cache": "49005"}[
                r["area"].split(",")[0]
            ]
        )
        path = W / (uid + ".inputs")
        if not path.exists():
            adjacent, info = neighbors(r)
            save(path, dict(row=cfg, adjacent=adjacent, inventory=info))
        job = read(path)
        if i == 0:
            # Reproduce the exact grid for the published routes; the measured decision is reused.
            e.lidar(lambda: [[cfg]])
        else:
            additions = [
                dict(cfg, geometry=g, snowrecon_id=uid + "-" + k)
                for k, g in job["adjacent"].items()
            ]
            e.lidar(lambda: [[cfg, *additions]])


def neighbors(r):
    county = r["area"].split(",")[0]
    geom = sh.geometry.shape(r["geometry"])
    args = dict(
        inSR=4326,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, geom.buffer(0.0002).bounds)),
    )
    batch = d.inventory("ut", county, args)
    rows = list(v for v, _ in d.parcel("ut", county, batch["ids"]))
    shapes = {}
    raw = {}
    for j, v in enumerate(rows):
        if v["geometry"]:
            shapes[j] = e.polygon(sh.geometry.shape(v["geometry"]))
            raw[j] = v
    graph = e.ob.edges(shapes)
    roots = {j for j, v in raw.items() if d.key(v) in r["lots"]}
    assert len(roots) == len(r["lots"])
    ring = set().union(*(graph[j] for j in roots)) - roots
    info = dict(
        source=d.source("ut", county)[0],
        date=DATE,
        fields=d.source("ut", county)[1],
        count=batch["count"],
        received=len(rows),
        adjoining=[],
    )
    eligible = {}
    for j in sorted(ring):
        v = raw[j]
        k = d.key(v)
        x = d.inspect(v, d.layers("ut"))
        if "shape" in x:
            if sum(d.key(y) == k for y in rows) > 1:
                x["outcome"] = "duplicate_id"
            else:
                eligible[k] = sh.geometry.mapping(
                    transform(ll, sh.from_wkb(x["shape"]))
                )
                x["outcome"] = "adjoining_private"
        info["adjoining"].append(
            {a: b for a, b in x.items() if a not in ("shape", "basis")}
        )
    print(county, len(roots), len(ring), len(eligible), flush=True)
    return eligible, info


def load_grid(uid):
    info = read(W / (uid + ".source"))
    with np.load(W / (uid + ".npz")) as src:
        z = src["z"]
        t = e.Affine(*src["t"])
    assert hashlib.sha256(z.astype("<f4").tobytes()).hexdigest() == info["sha256"]
    assert info["tiles"] and all(v["cog"] for v in info["tiles"])
    return z, t


def crop(r, z, t):
    _, poly, _ = west.rt.project(r)
    w = (
        rio.windows.from_bounds(*poly.buffer(10).bounds, t)
        .round_offsets()
        .round_lengths()
    )
    return z[w.toslices()].astype(float), rio.windows.transform(w, t)


def classify(r, m, z, t):
    v = e.verdict(r, m, z, t)
    if v["tier"] == "steep_review":
        assert (
            m["cat"]
            and m["return_line"]
            and m["cat_steep_cells"] == m["return_steep_cells"] == 0
        )
        assert v["check"]["penalty_points"] > 0
    return dict(
        proposed_tier=v["tier"],
        lidar_class=v["check"]["status"],
        binding_gate=v["binding_gate"],
        margin=v["margin"],
        check=v["check"],
    )


def pending(info, alternative=None):
    if alternative:
        return dict(
            proposed_tier="pending_lidar",
            lidar_class="pending_lidar",
            alt_lidar_available=alternative,
            reason="UGRC only, not measured",
        )
    return dict(
        proposed_tier="pending_retry",
        lidar_class="pending_retry",
        host=info["host"],
        reason=info["reason"],
    )


def measure(r, z, t, replay=False):
    guard()
    z, t = crop(r, z, t)
    # The regression compares the original route before the shared safety
    # reroute. Preserve that input alongside the final route for independent replay.
    original = west.prior.shared_replay

    def capture(row, grid, affine, metrics):
        check = original(row, grid, affine, metrics)
        return dict(check, original_cat=metrics["cat"])

    with patch.object(west.prior, "shared_replay", capture):
        m, proof = west.measure(r, z, t, replay, W)
    return dict(**classify(r, m, z, t), metrics=m, proof=proof)


def prior_rows():
    with gzip.open(e.OUT / "ut.ledger.json.gz") as f:
        return {
            tuple(sorted(v["lots"])): v
            for a in json.load(f)
            for v in a["layouts"]
            if v.get("window")
        }


def run():
    measured = prior_rows()
    for i, card in enumerate(read(CARDS)["rows"]):
        uid = card["snowrecon_id"]
        job = read(W / (uid + ".inputs"))
        r = job["row"]
        info = read(W / (uid + ".source"))
        if info.get("reason"):
            print(uid, info["reason"])
            continue
        if info.get("alt_lidar_available"):
            continue
        z, t = load_grid(uid)
        out = W / (uid + ".audit")
        if not out.exists() or (i == 0 and "original_cat" not in read(out)["proof"]):
            v = measure(r, z, t, i == 0)
            m = v["metrics"]
            if i == 0:
                original = read(d.DATA / "report.json")["sources"][uid]
                assert original["sha256"] == info["sha256"]
                assert (
                    m["return_m"] == card["return_m"]
                    and np.array_equal(m["cat"]["polyline"], card["cat_line"])
                    and np.array_equal(m["return_line"]["polyline"], card["descent"])
                )
                v["verified_existing"] = uid
            save(out, v)
            print(uid, v["proposed_tier"], m["return_m"], m["days"], flush=True)
        if i == 0:
            continue
        for n in range(1, min(2, 5 - len(r["lots"])) + 1):
            for extra in combinations(sorted(job["adjacent"]), n):
                lots = tuple(sorted([*r["lots"], *extra]))
                key = e.bid("ut", lots)
                path = W / (key + ".extension")
                if path.exists():
                    continue
                if lots in measured:
                    prior = measured[lots]
                    save(
                        path,
                        dict(
                            parent=uid,
                            lots=lots,
                            prior=prior["snowrecon_id"],
                            proposed_tier=prior["tier"],
                            return_m=prior["return_m"],
                            binding_gate=prior["binding_gate"],
                            margin=prior["margin"],
                        ),
                    )
                    continue
                geom = sh.union_all(
                    [
                        sh.geometry.shape(r["geometry"]),
                        *[sh.geometry.shape(job["adjacent"][k]) for k in extra],
                    ]
                )
                # The original footprint already intersects a TIGER road.
                assert r["road_m"] == 0
                q = dict(
                    r, snowrecon_id=key, lots=lots, geometry=sh.geometry.mapping(geom)
                )
                v = measure(q, z, t)
                m = v.pop("metrics")
                save(
                    path,
                    dict(
                        parent=uid,
                        lots=lots,
                        **v,
                        return_m=m["return_m"],
                        vertical_m=m["vert_above_floor_m"],
                        days=m["days"],
                        road=m["private_road"]["status"],
                        steep_max_run_m=m["steep_max_run_m"],
                        cat_hits=m["cat_steep_cells"],
                        return_hits=m["return_steep_cells"],
                    ),
                )
                print(
                    key, extra, v["proposed_tier"], m["return_m"], m["days"], flush=True
                )


def baseline():
    card = read(CARDS)["rows"][0]
    p = sh.union_all(
        [transform(xy, sh.geometry.shape(g)) for g in card["parcel_shapes"]]
    )
    save(W / "baseline/rich.land", [dict(shape=p.wkb_hex)])
    e.ground()
    z, t, *_ = e.window(p, card)
    m, _ = west.measure(card, z, t, False, W)
    print(m["return_m"], card["return_10m"])
    assert m["return_m"] == card["return_10m"]
    save(W / "coarse", m)


def diligence():
    for card in read(CARDS)["rows"]:
        uid = card["snowrecon_id"]
        r = dict(card, id=uid, state="UT")
        job = read(W / (uid + ".inputs"))
        with patch.object(dd, "WORK", W):
            evidence = dict(
                date=dd.TODAY,
                owner_type="unknown",
                own_type="private",
                class_source=job["inventory"]["source"],
                land_swap="unknown",
                deed_limits="unknown",
                winter_access="unknown",
                sale_status="unknown",
                easement_rights="unknown",
                easement_map=dd.pad(r),
            )
            if (W / (uid + ".audit")).exists() and read(W / (uid + ".audit"))[
                "lidar_class"
            ].startswith("confirmed"):
                evidence["exchanges"] = [
                    dd.spatial(r, k, dd.SITLA + k + suffix, 10000)
                    for k, suffix in [
                        ("Dingell", "/FeatureServer/0"),
                        ("Recreation", "/MapServer/0"),
                    ]
                ]
                winter = dd.spatial(r, "UDOT", dd.UDOT, 30000)
                save(W / (uid + ".UDOT"), winter)
                if winter.get("geometry"):
                    with patch.object(dd, "sites", lambda: [r]):
                        dd.fetch_roads()
                evidence["winter_road"] = dd.plow(r)
            save(W / (uid + ".dd"), evidence)
            print(uid, len(evidence["easement_map"]["features"]), flush=True)


def delta(now, base):
    return {
        k: now[k] - base[k]
        for k in [
            "return_m",
            "vert_above_floor_m",
            "relief_m",
            "steep_max_run_m",
            "days",
        ]
    }


def publish():
    guard()
    deck = read(CARDS)
    rows = []
    access = read(e.OUT / "ornvut-access.json")
    for i, card in enumerate(deck["rows"]):
        uid = card["snowrecon_id"]
        job = read(W / (uid + ".inputs"))
        r = job["row"]
        info = read(W / (uid + ".source"))
        evidence = read(W / (uid + ".dd"))
        assert uid in access["plots"] and len(access["plots"][uid]) == 22
        extensions = [
            x for f in sorted(W.glob("*.extension")) if (x := read(f))["parent"] == uid
        ]
        base = (
            read(W / "coarse")
            if i == 0
            else dict(r, vert_above_floor_m=r["vertical_m"])
        )
        fields = [
            "return_m",
            "vert_above_floor_m",
            "relief_m",
            "steep_max_run_m",
            "days",
        ]
        row = dict(
            id=uid,
            lots=r["lots"],
            floor_m=r["floor_m"],
            source=info,
            coarse={k: base[k] for k in fields},
            access="docs/snowrecon_us/fs-edge/ornvut-access.json",
            diligence=evidence,
            neighbors=job["inventory"],
            eligible=sorted(job["adjacent"]),
            extensions=extensions,
        )
        if info.get("reason") or info.get("alt_lidar_available"):
            row.update(pending(info, info.get("alt_lidar_available")))
            card.update(
                lidar_audit=[row["proposed_tier"] + " · " + row["reason"]],
                owner_type="unknown",
                own_type="private",
            )
        else:
            result = read(W / (uid + ".audit"))
            m = result["metrics"]
            row.update(**result, delta=delta(m, base))
            road = m["private_road"]
            lines = [
                f"1 m lidar · {row['lidar_class'].replace('_',' ')} · proposed {row['proposed_tier'].replace('_',' ')}",
                f"Above floor {m['vert_above_floor_m']} m · return {m['return_m']} m",
                f"Reachable capacity {m['days']} days · longest steep run {m['steep_max_run_m']} m",
                f"Cat and descent · {m['cat_steep_cells']} and {m['return_steep_cells']} steep cells",
                f"Private route to road cell {road['distance_m']} m · final gap {road['last_gap_m']} m",
            ]
            if row.get("binding_gate") == "intermediate":
                lines.insert(
                    2,
                    f"Return { -row['margin']} m below {m['gates']['intermediate']['threshold']} m",
                )
            if i == 0:
                w = evidence["winter_road"]
                lines.append(
                    f"UDOT winter route · {w['unverified_m']} m of approach unverified"
                )
            elif extensions:
                best = max(x["return_m"] for x in extensions)
                lines.append(
                    f"{len(extensions)} adjoining layouts · best return {best} m · {e.us.CFG['minimum_return_m']-best} m short"
                )
            else:
                lines.append("No eligible shared-edge neighbor in the county layer")
            lines.append(
                "PAD-US 4.0 · "
                + str(len(evidence["easement_map"]["features"]))
                + " mapped easement intersections · rights unverified"
            )
            card.update(lidar_audit=lines, owner_type="unknown", own_type="private")
        rows.append(row)
    meter = read(W / "meter")
    assert meter["used"] <= e.LIMIT
    save(
        OUT,
        dict(
            date=DATE,
            rows=rows,
            meter=dict(meter, limit=e.LIMIT, end=guard()),
            analysis_grid_m=3,
        ),
    )
    save(CARDS, deck)
    reserve(rows)


def reserve(rows):
    path = ROOT / "data/snowrecon_us_lidar_claims.json"
    claims = read(path)
    # Prefer exact base-card reservations. Preserve the previous measured record
    # in the #347 plan, with its original ID and evidence.
    for row in rows:
        if "metrics" not in row or row.get("verified_existing"):
            continue
        lots = {k.split(":")[1] for k in row["lots"]}
        key = "+".join(sorted(lots))
        for old, claim in list(claims.items()):
            if old == key and claim["id"] == row["id"]:
                continue
            if lots & set(old.split("+")):
                assert (
                    claim["lane"] == "FS-EDGE-ORNVUT"
                    and claim["id"] in read(PLAN)["measured"]
                )
                del claims[old]
        claims[key] = dict(
            lane="LIDAR-FSEDGE-UT",
            id=row["id"],
            source=str(OUT.relative_to(ROOT)),
            status=row["lidar_class"],
        )
    path.write_text(json.dumps(claims, indent=2) + "\n")


if __name__ == "__main__":
    for cmd in sys.argv[1:]:
        {
            "prepare": prepare,
            "run": run,
            "baseline": baseline,
            "dd": diligence,
            "publish": publish,
        }[cmd]()
