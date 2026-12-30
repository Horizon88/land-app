"""Inventory reported western sites outside earlier block components."""

import gzip, json, subprocess, csv
from collections import Counter, defaultdict
import snowrecon_owner_blocks_west as west
import snowrecon_fs_edge_corners as e

ROOT = e.ROOT
W = ROOT / ".west/gaps"
DOC = ROOT / "docs/snowrecon_us"
read = e.read
EXTRA = {
    "wa-south": ("906dce7554a4f396c8ce5a6ac4b9f161fad2b5f4", "wa-south.ledger"),
    "wa-north": ("27f0b7d91784f6f39cf2e94f04da9c5471159b13", "wa-north.ledger"),
    "id-counties": ("700aeb16beb0d1a4f10f6b60dd971c9938a58f0f", "id-counties/ledger"),
}
CLAIMS = ["f7fbdeeed088d137eff4a9786da1d30778d65c9d", "a3854d51b01383113575f7cc8c6ae17f9a5672aa"]


def pinned(ref, name):
    return subprocess.check_output(["git", "show", ref + ":" + name], cwd=ROOT)


BASE = "f199d60378cf13d9f690e889b0956f40ac4e34b7"
FINISH = "4ef4603c26e702070dfe953f1617853fd72856d9"
OUT = ROOT / "data/snowrecon_us_block_gaps.json"
SHARDS = DOC / "owner-blocks/gaps"


def previous():
    blocks = defaultdict(set)
    for b in read(e.ob.OUT)["blocks"]:
        blocks["MT"].update(b)
    with gzip.open(ROOT / "data/snowrecon_owner_windows.tsv.gz", "rt") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if int(r["component"]):
                blocks["MT"].add(r["parcel"])
    for f in west.OUT.glob("*/ledger.json.gz"):
        for c in json.loads(gzip.decompress(f.read_bytes()))["clusters"]:
            for b in c["blocks"]:
                blocks[f.parent.name.upper()].update(b)

    def add(st, raw):
        for a in json.loads(gzip.decompress(raw)):
            for b in a["blocks"]:
                blocks[st].update(k.split(":")[-1] for k in b["lots"])

    for f in (DOC / "fs-edge").glob("*.ledger.json.gz"):
        add(f.name[:2].upper(), f.read_bytes())
    for name, (ref, path) in EXTRA.items():
        add(name[:2].upper(), pinned(ref, "docs/snowrecon_us/fs-edge/" + path + ".json.gz"))
    claims = defaultdict(list)
    for ref in [BASE, *CLAIMS, FINISH, *(ref for ref, _ in EXTRA.values())]:
        for key in json.loads(pinned(ref, "data/snowrecon_us_lidar_claims.json")):
            claims[frozenset(key.split("+"))].append((ref, key))
    return blocks, claims


def inventory():
    blocks, sources = previous()
    claims = set(sources)
    result = []
    for path in west.audit.deck_files():
        d = read(path)
        if not isinstance(d, dict):
            continue
        for r in d.get("rows", []):
            tier = r.get("tier", r.get("calibration", {}).get("tier"))
            if tier not in ("pass", "discretion", "near", "steep_review", "pending_lidar"):
                continue
            st = r.get("area", "")[-2:]
            ids = [k.strip() for k in r.get("parcel", "").split("+")]
            if st == "CA":
                continue
            assert st in ["MT", "ID", "UT", "WY", "WA", "OR", "NV"] and all(ids)
            reason = (
                "block"
                if blocks[st].intersection(ids)
                else "claimed" if frozenset(ids) in claims else "gap"
            )
            result.append(
                dict(
                    state=st,
                    deck=str(path.relative_to(ROOT)),
                    id=r["snowrecon_id"],
                    tier=tier,
                    reason=reason,
                    lots=ids,
                    area=r["area"],
                    block_hits=sorted(blocks[st].intersection(ids)),
                    claim_key=next((key for _, key in sources.get(frozenset(ids), [])), None),
                    claim_refs=(
                        sorted({ref for ref, _ in sources.get(frozenset(ids), [])})
                        if reason == "claimed"
                        else []
                    ),
                )
            )
    return result


def start():
    west.WORK = W
    W.mkdir(exist_ok=True)
    e.save(W / "disk", west.guard())
    rows = inventory()
    e.save(W / "inventory", rows)
    seeds = []
    for r in rows:
        if r["reason"] != "gap" or r["state"] == "MT":
            continue
        row = next(v for v in read(ROOT / r["deck"])["rows"] if v["snowrecon_id"] == r["id"])
        seeds.append(
            dict(
                r,
                county=r["area"][:-4].split(" · ")[-1],
                ids=r["lots"],
                floor=row["floor_m"],
                lat=row["lat"],
                lon=row["lon"],
            )
        )
    e.save(W / "seeds", seeds)
    west.locate()
    west.rings()
    west.land()


def madison():
    e.ob.WORK = W
    for r in read(W / "inventory"):
        if r["state"] == "MT" and r["reason"] == "gap":
            e.ob.discover(dict(r, file=r["deck"], parcels=r["lots"]))


def width(job):
    k = west.keyname(job)
    lots = read(W / (k + ".lots"))
    root = job[2][0]
    if lots[root]["reason"]:
        return
    p = west.sh.geometry.shape(lots[root]["geometry"])
    parts = [
        q
        for a, q in west.raw(
            e.ob.mt.west.PAD, ["Own_Type"], "Own_Type <> 'PVT' OR Own_Type IS NULL", p.bounds
        )
    ]
    cut = p.intersection(west.sh.union_all(parts))
    project = west.projector(p.centroid.x)[0]
    _, evidence = e.rules.public_overlap_ok(
        west.transform(project, p), west.transform(project, cut), 5, None
    )
    print(k, evidence, flush=True)
    e.save(W / (k + ".width"), evidence)


def widths():
    west.WORK = W
    with west.ThreadPoolExecutor(4) as pool:
        list(pool.map(width, west.clusters()))


def base(r):
    return next(v for v in read(ROOT / r["deck"])["rows"] if v["snowrecon_id"] == r["id"])


def screen_mt(r):
    o = e.ob
    o.WORK = W
    blocks, geoms, conflicts = o.read(r)
    tree = o.roads(geoms)
    prop = {
        k: (e.transform(e.xy, e.transform(o.mt.inverse, p)), o.road(p, tree)) for k, p in geoms.items()
    }
    e.W = W
    e.save(W / "mt/roots.land", [dict(shape=prop[k][0].wkb_hex) for block in blocks for k in block])
    e.ground()
    e.mosaics.cache_clear()
    original = base(r)
    rows = []
    graph = o.edges(geoms)
    for block in blocks:
        local = {k: graph[k].intersection(block) for k in block}
        for ids in o.groups(local, set(local) & set(r["lots"])):
            d = e.site("mt", dict(cell=r["id"], floor_m=original["floor_m"]), ids, prop)
            if d["tier"] != "fail":
                raise RuntimeError(
                    "New eligible layout needs claim, lidar and travel review before publication"
                )
            # Shared 10 m evaluator also returns an internal provisional lidar label.
            d.pop("check", None)
            d.pop("snowrecon_id", None)
            rows.append(
                dict(
                    d,
                    resolution_m=10,
                    lot_count_delta=len(ids) - len(r["lots"]),
                    road_delta_m=d["road_m"] - original["road_m"],
                    return_delta_m=(
                        None if d.get("return_m") is None else d["return_m"] - original["return_15_25_m"]
                    ),
                )
            )
    return dict(
        blocks=blocks,
        neighbors={k: sorted(graph[k]) for k in r["lots"]},
        layouts=rows,
        conflicts=conflicts,
    )


def prior_lidar():
    # Never borrow a verdict from the representative of another layout.
    prior = {}
    for r in read(ROOT / "data/snowrecon_us_lidar_west.json")["rows"]:
        if not r.get("metrics"):
            continue
        prior[r["id"]] = dict(
            source="data/snowrecon_us_lidar_west.json",
            status=r["lidar_check"]["status"],
            return_m=r["metrics"].get("return_m"),
        )
    evidence = json.loads(pinned(FINISH, "data/snowrecon_us_evidence_gaps.json"))
    for site in evidence["sites"]:
        d = site.get("lidar")
        if d and d.get("metrics"):
            prior[site["id"]] = dict(
                source=FINISH + ":data/snowrecon_us_evidence_gaps.json",
                status=d["status"],
                return_m=d["metrics"].get("return_m"),
            )
    return prior


def diagnose_west(job, roots):
    key = west.keyname(job)
    parcels, land, lots, graph, blocks = west.dataset(job)
    allow = read(west.OUT / "sources.json")[job[0]]["allow_in_memory"]
    neighbors = {}
    exclusions = {}
    for root in roots:
        neighbors[root] = [
            dict(
                parcel=pid,
                same_owner=same if allow else None,
                exclusion=parcels[pid]["reason"] or land.get(pid, {}).get("reason"),
            )
            for pid, same in sorted(parcels[root]["adjacency"].items())
        ]
        exclusions[root] = parcels[root]["reason"] or land.get(root, {}).get("reason")
    if blocks or len(set(exclusions.values())) != 1 or not all(exclusions.values()):
        raise RuntimeError("Eligibility changed, route new blocks before publishing")
    reason = exclusions[roots[0]]
    boundary = None
    if reason == "boundary review":
        assert roots == job[2] and len(roots) == 1
        strip = land[roots[0]]["strip"]
        measurement = read(W / (key + ".width"))
        width = measurement["max_width_m"]
        if width <= 5:
            raise RuntimeError("Recheck narrow strip and private class")
        boundary = dict(strip, width_m=width, over_limit_m=width - 5)
    return dict(
        adapter=job[0],
        basis="same_owner" if allow else west.BASIS,
        prior_gap=reason,
        neighbors=neighbors,
        exclusions=exclusions,
        boundary=boundary,
        blocks=blocks,
        layouts=[],
        outcome="block_no_better",
        comparison="Source exclusion before terrain. No eligible layout containing these roots.",
    )


def publish():
    west.WORK = W
    inventory_rows = read(W / "inventory")
    prior = prior_lidar()
    jobs = {pid: j for j in west.clusters() for pid in j[2]}
    results = []
    for r in inventory_rows:
        if r["reason"] != "gap":
            continue
        original = base(r)
        if r["state"] == "MT":
            details = screen_mt(r)
            assert all(len(b) == 1 for b in details["blocks"])
            details.update(
                adapter="MT DNRC",
                basis="same_owner",
                prior_gap="No shared component in the Montana ledgers. The seed lots have different comparison values.",
                outcome="no_same_owner_neighbours",
                comparison="All single-lot alternatives failed R0. No eligible improvement.",
            )
        else:
            job = jobs[r["lots"][0]]
            assert all(jobs[k] == job for k in r["lots"])
            details = diagnose_west(job, r["lots"])
        original_metrics = {
            k: original[k]
            for k in ("road_m", "return_15_25_m", "floor_m", "vert_above_snowline_m", "steep_sustained")
        }
        evidence = prior.get(r["id"])
        rank = (
            1
            if evidence and evidence["status"].startswith("confirmed")
            else 2 if r["tier"] in ("near", "discretion") else 3
        )
        results.append(
            dict(r, original=original_metrics, previous_lidar=evidence, priority=rank, **details)
        )
    results.sort(key=lambda r: (r["priority"], len(r["lots"]), r["id"]))
    states = {}
    for st in sorted({r["state"] for r in inventory_rows}):
        sites = [r for r in results if r["state"] == st]
        states[st] = dict(
            reported=Counter(r["reason"] for r in inventory_rows if r["state"] == st),
            outcomes=Counter(r["outcome"] for r in sites),
            block_improvement=0,
            new_site=0,
        )
        e.save(SHARDS / (st.lower() + ".json"), dict(rows=[]))
    report = dict(
        base=BASE,
        forest_edge=EXTRA,
        follow_claims=CLAIMS,
        evidence=FINISH,
        scope="Published R0 rows screened by parcel ID. A nonzero component is required in the Montana window ledger. Only an exact lot-set claim excludes the layout. No R2 or California expansion.",
        verdict="No eligible improvement. One Idaho root exceeds the 5 m overlap limit, four have a public or tribal classification, and all separate Montana lots fail R0 individually.",
        states=states,
        inventory=inventory_rows,
        candidates=results,
        benchmark=e.benchmark(),
        disk=dict(before=read(W / "disk"), after=west.guard()),
        lidar=dict(used=0, limit=e.LIMIT, claims=[], reason="No eligible passing layout"),
    )
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


if __name__ == "__main__":
    start()
    madison()
    widths()
    publish()
