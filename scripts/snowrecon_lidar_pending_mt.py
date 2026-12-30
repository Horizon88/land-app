"""Replay Montana pending sites. Work directory holds metered COG windows only."""

from collections import Counter
from functools import lru_cache
from pathlib import Path
import json
import shutil
import subprocess
import sys
from unittest.mock import patch

import fiona
import numpy as np
import shapely as sh
import requests

import snowrecon_lidar_west as west
from snowrecon_lidar_west import prior, read, ROOT

DIFF = "1dc9cba4ba87745ded275f7e06f468554eee413f"
OLD = "0952fe38f99fe5ac2d626d301ffeda2f6770e55e"
WINDOWS = "430a1586fb30ecd6110a8cc66c1ce06fef3dbffb"
BASE = "da8b92baeecb86ed18048d7e486e42fe531350aa"
OLD_FILE = "data/snowrecon_us_lidar_audit_mtwy.json"
WINDOW_FILE = "docs/snowrecon_us/owner-windows/layouts.json"
DATA = ROOT / "data"
OUT = DATA / "snowrecon_us_lidar_pending_mt.json"
CARDS = ROOT / "docs/snowrecon_us/lidar-pending-mt.json"
CLAIMS = DATA / "snowrecon_us_lidar_claims.json"
DD = DATA / "lidar-pending-mt/handoff_dd.json"
LANE = "LIDAR-PENDING-MT"
LIMIT = 2**31


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, allow_nan=False, indent=2, sort_keys=True) + "\n")


def pinned(commit, file):
    return json.loads(
        subprocess.check_output(["git", "show", commit + ":" + file], cwd=ROOT)
    )


def components(rows):
    groups = []
    for row in rows:
        lots = set(prior.lots(row))
        for other in groups.copy():
            if lots & other:
                groups.remove(other)
                lots.update(other)
        groups.append(lots)
    return sorted(map(sorted, groups), key=lambda x: (len(x), x))


def select():
    diff = pinned(DIFF, "data/snowrecon_us_standing_rules_diff.json")
    ids = set(diff["states"]["MT"]["pass_to_pending_lidar"])
    records = {}
    for f in sorted({diff["rows"][key]["source"] for key in ids}):
        for r in read(ROOT / f)["rows"]:
            key = r["snowrecon_id"]
            if key in ids:
                assert (
                    r["tier"] == "pass"
                    and r["passed"]
                    and diff["rows"][key]["source"] == f
                )
                records[key] = dict(r, source=f)
    assert set(records) == ids and len(ids) == 100
    return records


def previous(lots):
    matches = [
        r
        for r in read(ROOT / OLD_FILE)["rows"]
        if r["rule"] == "R0"
        and set(r["parcels"]) <= set(lots)
        and r["lidar_check"]["status"] != "no_lidar"
    ]
    assert len(matches) <= 1
    return matches[0] if matches else None


class Meter(west.Meter):
    def charge(self, n):
        if shutil.disk_usage(ROOT).free < 5 * 2**30:
            raise RuntimeError("5 GiB guard")
        super().charge(n)


def acquire(work, rows):
    work.mkdir(exist_ok=True, parents=True)
    meter = Meter()
    log = work / "meter.json"
    if log.exists():
        d = read(log)
        meter.used, meter.low, meter.start = d["used"], d["low"], d["start"]
    meter.charge(0)
    for lots in components(rows.values()):
        if previous(lots):
            continue
        r = min(
            (r for r in rows.values() if set(prior.lots(r)) <= set(lots)),
            key=lambda x: (len(prior.lots(x)), x["snowrecon_id"]),
        )
        assert len(prior.lots(r)) <= 5
        key = r["snowrecon_id"]
        path = work / (key + ".json")
        if path.exists():
            continue
        info = dict(id=key)
        try:
            with patch.object(prior, "LIMIT", LIMIT):
                urls = prior.catalog(r, meter)
                print(key, len(urls), "products", flush=True)
                with prior.gateway(meter) as register:
                    grid = prior.surface(
                        r, urls, register, info, buffer_m=24, private_only=True
                    )
            if isinstance(grid, str):
                info["reason"] = grid
            else:
                z, t = grid
                np.savez(work / (key + ".npz"), z=z, t=list(t)[:6])
        except prior.Budget:
            save(
                OUT.with_suffix(".plan.json"), dict(remaining=[key], reason="meter cap")
            )
            info["reason"] = "meter cap"
        except (OSError, requests.RequestException) as e:
            print(repr(e), flush=True)
            info.update(
                reason="pending_retry",
                host=(
                    "prd-tnm.s3.amazonaws.com"
                    if "tiles" in info
                    else "tnmaccess.nationalmap.gov"
                ),
            )
        finally:
            save(log, dict(**vars(meter), limit=LIMIT))
        save(path, info)
        print(key, info.get("reason", "ok"), vars(meter), flush=True)


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(west.rt.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return [
            (f.properties["GEOID"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == "30"
        ]


def regression(old):
    """Recheck the #302 same-grid #291 control and replay retained gates."""
    c = old["lidar_check"]
    g = c["gates"]
    metrics = dict(
        relief_m=g["vertical"]["value"],
        vert_above_floor_m=c["vertical_m"],
        reachable_vertical_m=c["reachable_vertical_m"],
        reachable_ski_ac=c["reachable_ac"],
        cat=c["cat"],
        return_line=c["return_line"],
        return_m=c["return_m"],
        steep_max_run_m=c["steep_max_run_m"],
        cat_steep_cells=None,
        return_steep_cells=None,
    )
    replay = west.evaluate_site(dict(road_m=g["road"]["value"]), metrics)
    assert metrics["gates"] == g and replay["status"] == c["status"]
    return replay


TIERS = {
    "confirmed": "pass",
    "confirmed_with_steep_review": "pass",
    "weakened": "discretion",
    "fails_on_lidar": "fail",
    "no_lidar": "pending_lidar",
    "pending_retry": "pending_lidar",
}


def resolve(work, rows, members, lots):
    old = previous(lots)
    if old:
        c = old["lidar_check"]
        check = regression(old)
        check.update(
            vertical_m=c["vertical_m"],
            return_m=c["return_m"],
            days=c["days"],
            steep_max_run_m=c["steep_max_run_m"],
        )
        return dict(
            source=OLD_FILE,
            commit=OLD,
            measured_id=old["id"],
            measured_lots=old["parcels"],
            floor_m=old["floor_m"],
            lidar_check=check,
        )
    key = min(members, key=lambda k: (len(prior.lots(rows[k])), k))
    r = rows[key]
    meta = read(work / (key + ".json"))
    assert meta["id"] == key
    site = dict(
        source=r["source"],
        commit=BASE,
        measured_id=key,
        measured_lots=prior.lots(r),
        floor_m=r["floor_m"],
        dem=meta,
    )
    if "reason" in meta:
        status = (
            "pending_retry"
            if meta["reason"] in ("pending_retry", "meter cap")
            else "no_lidar"
        )
        site["lidar_check"] = dict(status=status, reason=meta["reason"])
    else:
        with np.load(work / (key + ".npz")) as grid, patch.object(
            west, "counties", counties
        ):
            v, proof = west.measure(
                r, grid["z"], west.rio.Affine(*grid["t"]), True, work
            )
        check = west.evaluate_site(r, v)
        check.update(
            vertical_m=v["vert_above_floor_m"],
            return_m=v["return_m"],
            days=v["days"],
            steep_max_run_m=v["steep_max_run_m"],
        )
        site.update(metrics=v, replay=proof, lidar_check=check)
    return site


def card(site):
    c = site["lidar_check"]
    status = c["status"]
    parts = [
        "Site reference only · R0 unchanged",
        "Site lidar · "
        + dict(
            confirmed="confirmed",
            confirmed_with_steep_review="Steep terrain review",
            weakened="discretion only",
            fails_on_lidar="fails on lidar",
            no_lidar="no usable lidar",
            pending_retry="pending retry",
        )[status],
        "Reference lots " + " + ".join(site["measured_lots"]),
    ]
    if status in ("no_lidar", "pending_retry"):
        parts += [c["reason"], "10 m retained"]
    else:
        parts += [
            f'{c["vertical_m"]} m above floor',
            f'{c["return_m"]} m return',
            f'{c["days"]:.2f} days',
        ]
        for k, v in sorted(
            c["misses"].items(), key=lambda item: item[0] != "intermediate"
        ):
            gate = {"intermediate": "return", "floor": "above floor"}.get(k, k)
            unit = "days" if k == "capacity" else "m"
            parts.append(
                f"{gate} {abs(v)} {unit} short"
                if k != "transport"
                else "cat route failed"
            )
    if site.get("outside_comparisons"):
        parts.append("Different lot combination in #318 requires steep terrain review")

    return " · ".join(parts)


def layout_evidence(row, site):
    """A shared parcel links layouts for navigation, never for gate inference."""
    lots = set(prior.lots(row))
    measured = set(site["measured_lots"])
    if lots == measured:
        relation = "exact"
    elif lots > measured:
        relation = "contains"
    elif lots.isdisjoint(measured):
        relation = "disjoint"
    else:
        relation = "overlaps"
    exact = relation == "exact"
    return dict(
        reference_relation=relation,
        lidar_check={
            "status": site["lidar_check"]["status"] if exact else "reference_only"
        },
        lidar_pass=site["lidar_pass"] if exact else None,
        proposed_tier_under_standing_rules=(
            site["proposed_tier_under_standing_rules"] if exact else "unverified"
        ),
    )


def publish(work, rows):
    audit = read(ROOT / OLD_FILE)["rows"]
    control = next(x for x in audit if x["lidar_check"].get("same_grid_regression"))
    proof = control["lidar_check"]["same_grid_regression"]
    regression(control)
    for k in ("return_m", "vertical_m"):
        assert control["lidar_check"][k] == proof[k]
    assert control["lidar_check"]["steep_max_run_m"] == proof["steep_m"]
    windows = pinned(WINDOWS, WINDOW_FILE)["rows"]
    claims = read(CLAIMS) if CLAIMS.exists() else {}
    claims = {k: v for k, v in claims.items() if v["lane"] != LANE}
    sites = {}
    layouts = {}
    cards = {}
    new = []
    confirmed = {
        lot
        for x in audit
        if x["lidar_check"]["status"] == "confirmed"
        for lot in x["parcels"]
    }
    for lots in components(rows.values()):
        key = "+".join(lots)
        members = sorted(k for k, r in rows.items() if set(prior.lots(r)) <= set(lots))
        site = resolve(work, rows, members, lots)
        site.update(area=rows[members[0]]["area"], members=members)
        # #318's intersecting pair reaches outside this component. Never
        # substitute a different footprint or its verdict for the R0 site.
        for layout in windows:
            other = set(prior.lots(layout))
            if other.intersection(lots):
                assert other.difference(lots)
                site.setdefault("outside_comparisons", []).append(
                    dict(
                        commit=WINDOWS,
                        source=WINDOW_FILE,
                        id=layout["snowrecon_id"],
                        lots=sorted(other),
                        tier=layout["tier"],
                    )
                )
        status = site["lidar_check"]["status"]
        site.update(
            lidar_pass=TIERS[status] == "pass",
            proposed_tier_under_standing_rules=TIERS[status],
        )
        if site["lidar_pass"] and confirmed.isdisjoint(lots):
            new.append(
                dict(site=key, id=site["measured_id"], lots=site["measured_lots"])
            )
        sites[key] = site
        measured = set(site["measured_lots"])
        assert not any(measured & set(other.split("+")) for other in claims)
        claims["+".join(sorted(measured))] = dict(
            lane=LANE,
            source=str(OUT.relative_to(ROOT)),
            id=site["measured_id"],
            status=status,
        )
        for k in members:
            r = rows[k]
            layouts[k] = dict(
                site=key,
                source=r["source"],
                tier=r["tier"],
                passed=r["passed"],
                **layout_evidence(r, site),
            )
            cards[k] = card(site)
    meter = read(work / "meter.json")
    meter["end"] = shutil.disk_usage(ROOT).free
    assert meter["used"] <= LIMIT and min(meter["low"], meter["end"]) >= 5 * 2**30
    assert len(layouts) == len(rows)
    save(
        OUT,
        dict(
            diagnostic=True,
            base=BASE,
            pending_commit=DIFF,
            source_m=1,
            grid_m=3,
            method=[
                "Sites are transitive components of pending Montana layouts sharing a parcel. Keys describe membership, not a single ski footprint.",
                "Only an exact match to the reference lots receives its lidar result. All other layouts remain unverified with a null lidar_pass. Claims identify only the reference footprint.",
                "Keep other footprints separate. Retry incomplete coverage on the fewest-lot pending layout. Do not fill elevation gaps or change R0.",
            ],
            meter=meter,
            regression=dict(id=control["id"], **proof),
            sites=sites,
            rows=layouts,
            counts={
                kind: Counter(x["lidar_check"]["status"] for x in records.values())
                for kind, records in [("sites", sites), ("layouts", layouts)]
            },
            new_confirmed=new,
        ),
    )
    save(CLAIMS, claims)
    save(DD, dict(lane=LANE, sites=new))
    save(CARDS, cards)
    print(read(OUT)["counts"])


if __name__ == "__main__":
    work = Path(sys.argv[1])
    rows = select()
    acquire(work, rows)
    publish(work, rows)
