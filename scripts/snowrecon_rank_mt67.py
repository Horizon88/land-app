"""Exact-layout Meagher recovery and Montana ranks 411–480."""

import sys
from unittest.mock import patch
import snowrecon_rank_mt65 as p
from snowrecon_rank_mt65 import m, old, n, b, rb, e, sh, transform, save, read, prev

W = e.ROOT / ".west/r67"
OUT = e.D / "snowrecon_us_rank_mt67"
CARD = e.DOC / "rank-mt67.json"
RANKS = (411, 414, 415, 416, 417, 418, 419, 448, 465, 473, 479, 480)
C = read(p.OUT / "294.json")
D = W / "294"


def init():
    rb.W = b.W = e.WORK = p.W = W
    p.init()
    m.RANKS = RANKS
    OUT.mkdir(exist_ok=True)


def root():
    return [dict(rank=294, id=C["id"], lots=C["roots"])]


def collect():
    with patch.object(p, "sites", root):
        p.collect()
        assert set(read(D / "geo")) == set(C["details"])
        p.land()


def grid():
    assert set(read(W / "refits")) == set(C["layouts"])
    save(W / "294.json", [v["url"] for v in C["grid"]["windows"]])
    with patch.object(p, "sites", root):
        p.grid()
    grid_data = read(D / "block.info")
    assert all(
        grid_data[k] == C["grid"][k]
        for k in ("sha256", "bounds", "epsg", "windows", "missing")
    )


def decks():
    idx = p.decks()
    idx.update({r["snowrecon_id"]: r for r in read(e.DOC / "wave2/plots.json")["rows"]})
    return idx


def floors():
    idx = decks()
    with patch.object(p, "decks", lambda: idx):
        p.floors()


def footprints(z, t):
    with patch.object(b, "W", D), patch.object(prev, "W", D), patch.object(
        prev, "U", C["roots"][0]
    ):
        geo = b.geometry()
        return prev.private(D, geo, z, t)


def refit(geo):
    fits = {}
    layers = {i: read(W / (i + ".sources")) for i in geo}
    assert layers == C["layers"]
    for key, r in C["layouts"].items():
        ids = r["lots"]
        assert n.key(ids) == key and 1 <= len(ids) <= 5
        assert all(m.permitted(layers[i]) for i in ids)
        assert b.connection(ids, geo)["connected"]
        f = old.fit(sh.union_all([geo[i] for i in ids]))
        m.require_floor(f)
        assert f == r["fit"], key
        fits[key] = f
    return fits


def prepare():
    # Same public clip as prev.private, without allocating terrain before R0.
    with patch.object(b, "W", D):
        full = b.geometry()
    entries = (
        [x["geometry"] for x in read(D / "pad")]
        + [read(D / "surface"), read(D / "usfs")]
        + [x["geometry"] for x in read(D / "state")]
    )
    public = sh.union_all([sh.geometry.shape(v) for v in entries])
    geo = {i: q.difference(public) for i, q in full.items()}
    save(W / "refits", refit(geo))


def peak(q, z, t):
    import numpy as np

    fwd = n.w.projector(q.centroid.x)[0]
    inside = m.nw.a.geometry_mask([transform(fwd, q)], z.shape, t, invert=True)
    cells = z[inside]
    assert len(cells) and np.isfinite(cells).all()
    return float(cells.max())


def targets():
    import hashlib

    z, t = m.raster(D)
    assert hashlib.sha256(z.tobytes()).hexdigest() == C["grid"]["sha256"]
    geo, details = footprints(z, t)
    assert details == C["details"]
    assert read(W / "294.ledger") == C["ledger"]
    fits = read(W / "refits")
    assert refit(geo) == fits
    maxima = {i: peak(q, z, t) for i, q in geo.items()}
    top = max(maxima[i] for i in C["roots"])
    lots = {}
    for i, v in maxima.items():
        delta = v - top
        lots[i] = dict(
            highest_m=v,
            delta_m=delta,
            **details[i],
            addition=i not in C["roots"]
            and (delta >= 6.80 or details[i]["high"] is not None),
        )
    save(W / "peaks", lots)
    print(lots, flush=True)
    return geo, lots


def measure():
    from concurrent.futures import ProcessPoolExecutor

    geo, lots = targets()
    with patch.object(b, "W", D):
        full = b.geometry()
    roads = n.roads(sh.union_all(list(full.values())), full[C["roots"][0]].centroid.x)
    tasks = []
    prior_screen = read(p.OUT / "screen.json")
    for key, r in C["layouts"].items():
        ids = r["lots"]
        assert prev.screened(ids, prior_screen, prior_screen["cadastral"])
        if any(lots[i]["addition"] for i in ids) or set(C["roots"]) <= set(ids):
            tasks.append(("294", key, sh.union_all([geo[i] for i in ids]), roads))
    with ProcessPoolExecutor(3) as workers:
        list(workers.map(p.work, tasks))
    print("remeasured", len(tasks))


def screen():
    import snowrecon_mt59_screen as cad

    ids = next(s["lots"] for s in m.sites() if s["rank"] == 473)
    cad.W = W
    geo = dict.fromkeys(ids)
    save(W / "geo", geo)
    save(W / "blocks", {"w2": dict(geo=geo)})
    if not (W / "areas").exists():
        cad.polygons()
    if not (W / "match").exists():
        cad.run()
    save(W / "r135-0.ledger", {i: dict(block=True) for i in ids})
    m.flags()
    prev.maps()
    if not (W / "rule10").exists():
        prev.rule10()


def recovery():
    lots = read(W / "peaks")
    fits = read(W / "refits")
    rows = {}
    for key, r in C["layouts"].items():
        ids = r["lots"]
        added = sorted(set(ids) - set(C["roots"]))
        rerun = any(lots[i]["addition"] for i in ids) or set(C["roots"]) <= set(ids)
        if rerun:
            check = read(D / (key + ".result"))
            for field in check:
                if field != "fit":
                    assert check[field] == r[field], (key, field)
            assert check["fit"]["floor_m"] == fits[key]["floor_m"]
        row = {
            k: r[k]
            for k in (
                "lots",
                "return_m",
                "vertical_m",
                "road_m",
                "days",
                "steep_pct",
                "steep_max_run_m",
                "exposure",
                "getting_there_km",
                "assessment",
                "gates",
            )
        }
        row.update(
            added=added,
            refit=fits[key],
            remeasured=rerun,
            short_m=150 - r["vertical_m"],
            routes={
                name: dict(clear=v["clear"], length_m=(v["line"] or {}).get("length_m"))
                for name, v in r["routes"].items()
                if name in ("cat", "return")
            },
        )
        rows[key] = row
    peak = max(v["vertical_m"] for v in rows.values())
    assert peak < 145 and all(v["assessment"] == "fail" for v in rows.values())
    audit = dict(
        id=C["id"],
        root=C["root"],
        source="data/snowrecon_us_rank_mt65/294.json",
        grid=read(D / "block.info"),
        lots=lots,
        layouts=rows,
        closest_m=peak,
        outcome="no_same_owner_vertical_recovery",
        claim=False,
        promote=False,
    )
    save(OUT / "recovery.json", audit)
    lines = [
        f"Meagher · No same-owner vertical recovery. All {len(rows)} exact footprints refitted. Best {peak} m, short by {150-peak} m. No discretion."
    ]
    for i, v in lots.items():
        if i in C["roots"]:
            continue
        h = v["high"]
        note = (
            f"Forest-edge high {h['elevation_m']} m at {h['distance_m']} m from forest."
            if h
            else f"Nearest forest {v['forest_m']} m."
        )
        lines.append(
            f"{i} · highest 1 m cell {v['highest_m']} m ({v['delta_m']:+} m against existing peak). {note}"
        )
        key = n.key([*C["roots"], i])
        r = rows[key]
        lines.append(
            f"With all four original lots · own R0 floor {r['refit']['floor_m']} m."
        )
        lines.extend(prev.describe(key, C["layouts"][key]))
    return lines


def publish():
    cards = {C["id"]: recovery()}
    rank = read(W / "ranks")
    sites = m.sites()
    save(
        OUT / "ranking.json",
        dict(
            sha=rank["sha"],
            sites=sites,
            prior=[
                s
                for s in rank["sites"]
                if s["rank"] in (107, 242, 285, 398, 338, 357, 450, 463, 471)
            ],
        ),
    )
    fits = read(W / "fits")
    access = read(e.ROOT / "docs/snowrecon_access.json")
    idx = decks()
    rows = {}
    screen = dict(
        cadastral=read(W / "match"), flags=read(W / "flags"), **read(W / "rule10")
    )
    save(OUT / "screen.json", screen)
    for s in sites:
        uid = s["id"]
        f = fits[uid]
        assert f["floor_m"] is None and f["n"] < 6
        travel = n.travel(access, uid)
        ret = idx[uid]["return_15_25_m"]
        src = (
            "wave2/plots"
            if s["rank"] == 473
            else ("swmt/index" if s["tab"] == "swmt" else "panhandle/index")
        )
        row = rows[uid] = dict(
            **s,
            fit=f,
            getting_there_km=travel,
            outcome="no_R0_floor",
            vertical_m=None,
            days=None,
            claim=False,
            promote=False,
            prior=dict(
                lots=s["lots"],
                return_m=ret,
                source="docs/snowrecon_us/" + src + ".json",
            ),
        )
        lines = cards[uid] = [
            f"Rank {s['rank']} · unverified. R0 has {f['n']} stations and r² {f['r2']}. At least six stations and r² ≥ 0.4 required. Floor, supported vertical and capacity unknown.",
            f"Prior terrain only · {ret} m return ({ret-150:+} m against 150 m). No new lidar.",
            m.distances(travel),
        ]
        if len(s["lots"]) > 5:
            lines.append(
                f"Original {len(s['lots'])}-lot footprint for station count only. Exceeds the five-lot layout limit."
            )
        if s["tab"] == "swmt":
            lines.append(
                "Earlier SWMT ranks 107, 242, 285 and 398 share no lot. No prior layout result transferred."
            )
        if s["rank"] == 473:
            lines.extend(screen_lines(screen, s["lots"]))
    save(OUT / "sites.json", rows)
    save(CARD, cards)
    save(
        OUT / "sources.json",
        dict(
            start_free=read(W / "start"),
            end_free=rb.disk(),
            df_free_bytes=list(map(int, (W / "disk").read_text().split())),
            bytes_reserved=read(W / "bytes"),
            limit=n.LIMIT,
            dnrc=b.URL,
            pad=b.PAD,
            state=b.STATE,
            sma=m.top.SMA,
        ),
    )


def screen_lines(screen, ids):
    lines = [
        "Earlier Gallatin W2 ranks 338 and 357 each had five stations and unresolved affiliation. No common lots with 473.",
        "Operating land review · compared with Yellowstone Club and mapped operating parcels. Official boundaries, development affiliations and subdivision status unresolved. No promotion."
    ]
    for i in ids:
        a = screen["cadastral"]["lots"][i]
        v = screen["lots"][i]
        osm = v["openskimap"]
        flags = screen["flags"][i]
        lines.append(
            f"{i} · cadastral {a['match']}, inside reference {a['inside']}. IRS {v['irs_eo']}. Mapped operating feature {osm['nearest_m']} m away, inside {osm['inside']}. Improvement flag {flags['improved']}, high-value flag {flags['high_value']}."
        )
    return lines


if __name__ == "__mp_main__":
    rb.W = b.W = e.WORK = p.W = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
