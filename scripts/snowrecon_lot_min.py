"""Run 113. Only strict subsets of audited parents, with local terrain and no network."""

import csv
import io
import socket
from collections import Counter
from contextlib import contextmanager
from itertools import combinations
from unittest.mock import patch
import shapely as sh
import snowrecon_lift_growth as growth
import snowrecon_backlog_105 as previous
import snowrecon_handoff_audit as audit
from snowrecon_lift_growth import fringe, b, c, inputs, require

ROOT = inputs.ROOT
POLICY = "scripts/snowrecon_lot_policy.json"
BOOK = "docs/snowrecon_candidate_book.json"
FILES = (
    BOOK,
    inputs.RESUME,
    inputs.NISEKO_SEARCH,
    inputs.FRINGE,
    inputs.BACKLOG_105,
    inputs.BACKLOG_106,
    inputs.VIEW_CLEAR,
)
REPORT = "docs/snowrecon_lot_min.json"
PACKET = "data/snowrecon_handoff_lot_min.csv"
# Reviewed snapshots with empty sites arrays. Run 110 now also has a live input stamp.
EMPTY = {
    "260": "07210683f671cd25b6e1cf2641c59478286c0202",
    "263": "43546561bfd7aa20d1d0c16580c80b3f82d7140c",
}
CAP = 60


def policy():
    return b.read(POLICY)


def label(count):
    rule = policy()
    return (
        f"not pitched (≥ {rule['pitch_max_lots'] + 1} lots, {' '.join(rule['source'].split()[:2])})"
        if count > rule["pitch_max_lots"]
        else ""
    )


@contextmanager
def offline():
    def deny(*args, **kwargs):
        raise RuntimeError("Run 113 is offline")

    with (
        patch.object(socket.socket, "connect", deny),
        patch.object(socket, "getaddrinfo", deny),
    ):
        yield


def seeds():
    found = {}
    for path in FILES:
        data = b.read(path)
        for s in data.get("groups", []) if path == BOOK else data["sites"]:
            if len(s["map"]["parcels"]) < 4:
                continue
            if s["id"] in found:
                require(
                    s["audit"]["hashes"] == found[s["id"]]["audit"]["hashes"]
                    and set(s["needs"]) == set(found[s["id"]]["needs"]),
                    "seed conflict",
                )
            else:
                found[s["id"]] = s
    return sorted(found.values(), key=lambda s: s["id"])


def parts(s):
    a = s["audit"]
    require(a["sha256"] in audit.MANIFEST and not a["errors"], "archive evidence")
    rows = [
        (
            sh.geometry.shape(p["geometry"]),
            {k: p[k] for k in ("所在", "地番")},
            a["sha256"],
        )
        for p in s["map"]["parcels"]
    ]
    require(
        a["status"] in inputs.PASSING
        and not a["fixes"]
        and [audit.digest(g) for g, _, _ in rows] == a["hashes"],
        "unaudited geometry",
    )
    return rows


def priority(s, geoms):
    path = s["map"].get("track") or s["map"].get("natural")
    paths = (
        [sh.geometry.shape(path)]
        if path
        else [
            sh.geometry.shape(f["geometry"])
            for f in s.get("layers", {}).get("features", [])
            if f["properties"]["layer"] == "returnPitch"
        ]
    )
    track = sh.union_all(paths)
    station = sh.Point(s["low"])
    return (
        {i for i, g in enumerate(geoms) if g.intersects(track)},
        {
            i
            for i, g in enumerate(geoms)
            if g.distance(station) <= min(x.distance(station) for x in geoms) + 1e-10
        },
    )


def candidates(s, rows, strips):
    geoms = [g for g, _, _ in rows]
    links = c.trim.components(list(range(len(rows))), geoms, strips)
    crs = b.core.local_crs(geoms[0])
    local = [b.core.to_metres(g, crs) for g in geoms]
    path, low = priority(s, geoms)
    for n in range(1, len(rows)):

        def key(ids):
            return (not low.intersection(ids), len(path.difference(ids)), ids)

        choices = []
        for ids in combinations(range(len(rows)), n):
            if len(list(c.trim.groups(set(ids), links))) != 1:
                continue
            if sh.union_all([local[i] for i in ids]).area >= 30000:
                choices.append(ids)
        yield n, sorted(choices, key=key)


def trial(s, base, idx, pistes, runner):
    runner.used.clear()
    runner.hashes.clear()
    runner.tested.clear()
    runner.sites.clear()
    runner.budget.missing.clear()
    row = dict(town=s["town"])
    with previous.historical_overlay():
        runner.test(row, base, idx, pistes)
    if runner.budget.missing:
        row.update(gate="dem1a_pending", missing=sorted(runner.budget.missing))
        return row, None
    if not runner.sites:
        return row, None
    (site,) = runner.sites
    if not set(site["needs"]) <= set(s["needs"]):
        row.update(gate="additional_decision", needs=site["needs"])
        return row, None
    return row, site


def search(s, rows, idx, pistes, runner):
    result = dict(
        id=s["id"],
        town=s["town"],
        original=len(rows),
        needs=s["needs"],
        sizes=[],
        trials=[],
    )
    for n, choices in candidates(s, rows, idx[-1]):
        result["sizes"].append(dict(size=n, eligible=len(choices)))
        for ids in choices:
            if len(result["trials"]) >= CAP:
                return finish(result, "cap")
            row, site = trial(s, [rows[i] for i in ids], idx, pistes, runner)
            result["trials"].append(dict(indices=ids, **row))
            if site:
                site.update(
                    id=s["id"], lot_count=n, reduced_from=len(rows), pitch=label(n)
                )
                return finish(dict(result, site=site), "reduced")
    return finish(result, "none")


def finish(result, status):
    for size in result["sizes"]:
        size["gates"] = dict(
            Counter(
                t["gate"] for t in result["trials"] if len(t["indices"]) == size["size"]
            )
        )
    missing = sorted({k for t in result["trials"] for k in t.get("missing", [])})
    if missing:
        result["missing"] = missing
        if status != "reduced":
            status = "dem1a_pending"
    result["status"] = status
    return result


class CachedBudget(growth.LocalBudget):
    # Cat and station windows can extend outside the parent tile footprint.
    def reserve(self, keys, count=1):
        for x, y in sorted(keys):
            key = f"17/{x}/{y}"
            if key not in self.verified:
                path = growth.native_path(key)
                if path.is_file() and path.stat().st_size:
                    self.verified[key] = growth.digest(path)
        self.tiles = len(self.verified)
        return super().reserve(keys, count)


def measure():
    growth.space()
    cohort = seeds()
    bases = {s["id"]: parts(s) for s in cohort}
    towns = {
        s["town"]: dict(region="Shiribeshi", registry=s["lane"] == "verify-doyu")
        for s in cohort
    }
    keys = {k for rows in bases.values() for k in growth.keys(growth.shape(rows))}
    pins = {
        k: growth.digest(growth.native_path(k))
        for k in sorted(keys)
        if growth.native_path(k).is_file() and growth.native_path(k).stat().st_size
    }
    # Run 113 permits no requests, including preflight. Decode three local controls.
    for key in sorted(pins)[:3]:
        require(
            b.core.read_tile(growth.native_path(key), japan=True) is not None,
            "cached control",
        )
    print(len(cohort), "groups", len(pins), "native tiles", flush=True)
    mask = sh.union_all(
        [growth.shape(rows).envelope.buffer(0.03) for rows in bases.values()]
    )
    sh.prepare(mask)
    roads = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: roads(mask=mask)):
        idx = b.layers(mask)
    pistes = b.ski_index()
    (_, rdcl), road_pins = growth.road_index(idx[4])
    with patch.object(fringe, "claimed", lambda: (set(), set())):
        runner = fringe.Search(towns, {})
    runner.budget = CachedBudget(pins)
    results = []
    with (
        patch.object(b.lidar, "load", growth.offline_loader(pins)),
        patch.object(b.scan, "gsi_road_index", lambda *a, **kw: rdcl),
    ):
        for s in cohort:
            growth.space()
            rows = bases[s["id"]]
            missing = sorted(set(growth.keys(growth.shape(rows))) - pins.keys())
            if missing:
                r = dict(
                    id=s["id"],
                    town=s["town"],
                    original=len(rows),
                    needs=s["needs"],
                    status="dem1a_pending",
                    missing=missing,
                    sizes=[],
                    trials=[],
                )
            else:
                r = search(s, rows, idx, pistes, runner)
            print(
                s["id"][:16],
                r["status"],
                len(r["trials"]),
                r.get("site", {}).get("lot_count"),
                flush=True,
            )
            results.append(r)
    add_overlaps(results)
    return dict(
        rows=results, native=pins, roads=road_pins, empty_sources=EMPTY, policy=policy()
    )


def add_overlaps(results):
    # Growth candidates can still share land with an earlier group.
    lots = {}
    for path in FILES:
        data = b.read(path)
        for s in data.get("groups", []) if path == BOOK else data["sites"]:
            lots[s["id"]] = set(s["audit"]["hashes"])
    for r in results:
        if "site" in r:
            lots[r["id"]] = set(r["site"]["audit"]["hashes"])
    for r in results:
        if "site" in r:
            r["site"]["shares_lots_with"] = sorted(
                k
                for k, hashes in lots.items()
                if k != r["id"] and hashes & lots[r["id"]]
            )


def deck(pid):
    for prefix, tab in [
        ("R108-", "backlog-105"),
        ("R109-", "backlog-106"),
        ("R99-", "fringe"),
    ]:
        if pid.startswith(prefix):
            return tab
    return "top-picks"


def packet(data):
    out = io.StringIO()
    csvout = csv.writer(out, lineterminator="\n")
    csvout.writerow(
        "lot_count group reduced_from town 所在 地番 area_m2 lane tier needs G02-12_cm G02-22_cm audit pitch shares_lots_with map_link".split()
    )
    for site in sorted(
        [r["site"] for r in data["rows"] if "site" in r], key=lambda s: s["lot_count"]
    ):
        require(
            site["audit"]["status"] in inputs.PASSING
            and not site["audit"]["fixes"]
            and not site["audit"]["errors"],
            "audit required",
        )
        if label(site["lot_count"]):
            continue
        for p in site["map"]["parcels"]:
            csvout.writerow(
                [
                    site["lot_count"],
                    site["id"],
                    site["reduced_from"],
                    site["town"],
                    p["所在"],
                    p["地番"],
                    p["area_m2"],
                    site["lane"],
                    site["tier"],
                    "+".join(site["needs"]),
                    site["snow"]["G02-12"]["cm"],
                    site["snow"]["G02-22"]["cm"],
                    site["audit"]["status"],
                    site["pitch"],
                    "|".join(site["shares_lots_with"]),
                    "https://raw.githack.com/Horizon88/land-app/main/docs/index.html?plot="
                    + site["id"]
                    + "#snowrecon-"
                    + deck(site["id"]),
                ]
            )
    return out.getvalue()


def publish(data):
    (ROOT / PACKET).write_text(packet(data))
    (ROOT / REPORT).write_text(fringe.encode(inputs.stamped(REPORT, data)))
    print(
        Counter(r["status"] for r in data["rows"]), len(data["native"]), "cached tiles"
    )


if __name__ == "__main__":
    with offline():
        publish(measure())
