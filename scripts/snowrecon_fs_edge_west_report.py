"""Audit and publication for the OR/NV/UT forest edge shards."""

import gzip, re, subprocess, json, sys
from collections import Counter
import snowrecon_fs_edge_ornvut as d
from snowrecon_fs_edge_ornvut import e, W, ROOT, DATA, read, save, guard
from unittest.mock import patch

OUT = e.OUT
STATES = ("ut", "or", "nv")
STACK = [
    "a578080fe4c971b2649bc3242208c6304d54a3fb",
    "c3bef96bb697f497289b53f0938feb0d4a154a88",
    "1b6d57b3348b994b00b1dac6a26fd9629d0bb5a4",
]


def candidates():
    for st in STATES:
        for f in sorted((W / st).glob("*.run")):
            for b in read(
                f.with_suffix(".expanded") if f.with_suffix(".expanded").exists() else f
            ):
                for uid in b.get("ids", []):
                    yield read(W / "sites" / (uid + ".json"))


def known():
    lots = {k.split(":", 1)[1] for r in candidates() for k in r["lots"]}
    hits = {}

    def scan(name, blob):
        for x in set(re.findall(rb"[A-Za-z0-9_.-]+", blob)):
            k = x.decode()
            if k in lots:
                hits.setdefault(k, name)

    # IDs in the Linn adapter can include fixed-width spaces.
    spaced = {v for v in lots if " " in v}
    for f in (
        sorted((ROOT / "docs").glob("snowrecon*/**/*.json"))
        + sorted((ROOT / "docs").glob("snowrecon*.json"))
        + sorted((ROOT / "data").glob("snowrecon_us_lidar*.json"))
    ):
        if OUT in f.parents or "masks" in f.parts:
            continue
        data = f.read_bytes()
        if f.name == "snowrecon_us_lidar_claims.json":
            data = json.dumps(
                {
                    k: v
                    for k, v in json.loads(data).items()
                    if v["lane"] != "FS-EDGE-ORNVUT"
                }
            ).encode()
        scan(str(f.relative_to(ROOT)), data)
        for v in spaced:
            if v.encode() in data:
                hits.setdefault(v, str(f.relative_to(ROOT)))
    for commit in STACK:
        paths = ["data/snowrecon_us_lidar_claims.json"]
        if commit == STACK[0]:
            paths += [
                "docs/snowrecon_us/owner-blocks/west/" + s + "/layouts.json"
                for s in STATES
            ]
        if commit == STACK[1]:
            paths += ["data/snowrecon_us_lidar_blocks_wywaut.json"]
        if commit == STACK[2]:
            paths += ["data/snowrecon_us_lidar_id_south_nv.json"]
        for f in paths:
            name = commit + ":" + f
            scan(name, subprocess.check_output(["git", "show", name], cwd=ROOT))
    save(W / "prior", hits)
    print(len(lots), "lots", len(hits), "known", flush=True)


def batches():
    prior = read(W / "prior")
    existing = {
        uid
        for f in W.glob("*.source")
        for uid in read(f)["layouts"]
        if (W / (uid + ".result")).exists()
    }
    rows = [
        r
        for r in candidates()
        if r["snowrecon_id"] not in existing
        and not any(k.split(":", 1)[1] in prior for k in r["lots"])
        and r["tier"] in ("pass", "steep_review", "discretion")
    ]
    print(len(rows), "eligible for lidar", flush=True)
    # Process discretion separately so no tier is rewritten to schedule a measurement.
    for r in rows:
        if r["tier"] == "discretion":
            yield [r]
    with patch.object(e, "catalog_rows", lambda: rows):
        yield from e.windows()


def parcel_id(s):
    # Include short hyphenated Summit IDs. Withhold narrative or placeholder labels.
    return bool(
        re.fullmatch(r"[0-9]{2}S[0-9]{2}E[0-9]{2}  [0-9]{5}", s)
        or (re.fullmatch(r"[A-Za-z0-9_.-]{2,55}", s) and re.search(r"[0-9]", s))
    )


def adapt(path):
    x = read(path)
    if path.suffix in (".run", ".expanded"):
        return [b.get("ids", []) for b in x]
    if path.suffix == ".blocks":
        routed = read(
            path.with_suffix(
                ".expanded" if path.with_suffix(".expanded").exists() else ".run"
            )
        )
        roots = Counter(
            d.key(v)
            for v in read(path.with_suffix(".high"))
            if v["outcome"] == "high_corner"
        )
        for b, v in zip(x, routed):
            b["enumerated"] = v.get("counts", {})
            if b.get("reason") == "duplicate_id":
                b["roots"] = [k for k in b["roots"] for _ in range(roots[k])]
    return x


def outcome(uid, b, refs, prior):
    row = resolve(uid, b, refs, prior)
    if row.get("window") == "prior deck":
        row.update(tier="known_site_variant", lidar_class="excluded before lidar")
        row.pop("window")
    return row


resolve = e.resolve


def state(st, refs, prior):
    cells = []
    unknown = []
    skips = []
    for a in d.grid(st):
        if a["floor_m"] is None:
            unknown.append(dict(a, reason="no_r0_floor"))
            continue
        for c in a["counties"]:
            p = d.base(st, a, c)
            if not p.with_suffix(".run").exists():
                skips.append(dict(cell=a["cell"], county=c, reason="incomplete run"))
                continue
            config = dict(a, cell=p.name, source_cell=a["cell"], county=c)
            if c != "Sherman":
                config.update(
                    block_basis=d.basis(st, c),
                    source=d.source(st, c)[0],
                    fields=d.source(st, c)[1],
                )
            if p.with_suffix(".rings").exists():
                config.update(adjoining=read(p.with_suffix(".rings"))["counts"])
            cells.append(config)
    with patch.object(e, "RANK", e.RANK + ["known_site_variant"]), patch.object(
        e, "resolve", outcome
    ), patch.object(e, "box", d.box), patch.object(
        e, "cells", lambda s: cells
    ), patch.object(
        e, "read", adapt
    ), patch.object(
        e, "valid_id", parcel_id
    ):
        cards, report = e.assemble(st, refs, prior)
    for v in cards:
        c = v["lots"][0].split(":")[0]
        v.update(
            block_basis=d.basis(st, c),
            same_owner=d.basis(st, c) == "same_owner",
            owner_type="private" if st == "ut" else "unknown",
        )
        if v["tier"] == "pending_lidar" and st == "ut":
            v["alt_lidar_available"] = "unknown"
        print(
            v["snowrecon_id"],
            v["tier"],
            v["parcel"],
            v["lat"],
            v["lon"],
            v["return_m"],
            flush=True,
        )
    save(OUT / (st + ".json"), dict(rows=sorted(cards, key=e.rank)))
    report.update(unverified_floor=unknown, unscanned=skips)
    return cards, report


def publish():
    guard()
    OUT.mkdir(exist_ok=True, parents=True)
    prior = read(W / "prior")
    sources = {p.stem: read(p) for p in sorted(W.glob("*.source"))}
    refs = {uid: (name, s) for name, s in sources.items() for uid in s["layouts"]}
    for r in candidates():
        if (
            r["tier"] in ("pass", "steep_review", "discretion")
            and r["snowrecon_id"] not in refs
        ):
            assert any(k.split(":")[1] in prior for k in r["lots"])
            refs[r["snowrecon_id"]] = (
                "prior deck",
                dict(reason="known site variant, excluded before lidar"),
            )
    cards = []
    states = {}
    for st in STATES:
        rows, states[st] = state(st, refs, prior)
        cards.extend(rows)
    meter = read(W / "meter")
    save(
        DATA / "report.json",
        dict(
            states=states,
            benchmark=e.benchmark(),
            related=STACK,
            sources=sources,
            disk=dict(preflight_gib=read(W / "west-start") / 2**30, end_bytes=guard()),
            lidar=dict(meter, limit=e.LIMIT),
        ),
    )
    save(
        DATA / "plan.json",
        dict(
            remaining_cells=[x for s in states.values() for x in s["unscanned"]],
            retry=[r["snowrecon_id"] for r in cards if r["tier"] == "pending_lidar"],
        ),
    )
    save(
        DATA / "handoff_dd.json",
        dict(
            sites=[
                dict(
                    id=r["snowrecon_id"],
                    lots=r["lots"],
                    owner_type=r["owner_type"],
                    land_swap="unknown",
                    deed_limits="unknown",
                    easement_map="unknown",
                    winter_road="unknown",
                    sale_status="unknown",
                )
                for r in cards
            ]
        ),
    )
    access = e.travel.build(
        e.travel_inputs(),
        [
            (
                "fs-edge",
                [(v["snowrecon_id"], v["lat"], v["lon"], v["geometry"]) for v in cards],
            )
        ],
    )
    save(OUT / "ornvut-access.json", access)
    publish_claims()


def publish_claims():
    """Index exact measured layouts while keeping shared parcel reservations disjoint."""
    claims = ROOT / "data/snowrecon_us_lidar_claims.json"
    lane = "FS-EDGE-ORNVUT"
    db = {k: v for k, v in read(claims).items() if v["lane"] != lane}
    reserved = {pid for key in db for pid in key.split("+")}
    layouts = []
    for st in STATES:
        with gzip.open(OUT / (st + ".ledger.json.gz")) as stream:
            layouts.extend(r for a in json.load(stream) for r in a["layouts"])
    measured = {}
    for row in layouts:
        if row["lidar_class"] not in ("confirmed", "confirmed_with_steep_review",
                                      "weakened", "fails_on_lidar"):
            continue
        assert row.get("window")
        measured[row["snowrecon_id"]] = dict(lots=row["lots"], status=row["lidar_class"],
                                              window=row["window"])
    # A measured footprint can overlap a stronger or smaller layout. Keep that
    # evidence in the plan without reserving a synthetic union in the registry.
    for row in sorted(layouts, key=lambda r: (e.RANK.index(r["tier"]), len(r["lots"]), r["snowrecon_id"])
                      if r["snowrecon_id"] in measured else (len(e.RANK),)):
        uid = row["snowrecon_id"]
        if uid not in measured:
            continue
        lots = {k.split(":", 1)[1] for k in row["lots"]}
        if reserved & lots:
            continue
        reserved.update(lots)
        db["+".join(sorted(lots))] = dict(lane=lane, id=uid,
            source=str((DATA / "plan.json").relative_to(ROOT)), status=row["lidar_class"])
    claims.write_text(json.dumps(db, indent=2) + "\n")
    plan = read(DATA / "plan.json")
    covered = {lot for v in measured.values() for lot in v["lots"]}
    plan["measured"] = measured
    plan["pending"] = [
        dict(id=r["snowrecon_id"], lots=r["lots"], status="pending_lidar",
             reason="Exact layout unmeasured. 10 m screen: " + r["tier_10m"] +
                    " on " + str(r["binding_gate"]))
        for r in layouts if r["snowrecon_id"] not in measured and set(r["lots"]) <= covered
    ]
    save(DATA / "plan.json", plan)


if __name__ == "__main__":
    for cmd in sys.argv[1:]:
        if cmd == "claims":
            publish_claims()
        elif cmd == "known":
            known()
        elif cmd == "lidar":
            e.lidar(batches)
        elif cmd == "process":
            e.process(batches)
        elif cmd == "publish":
            publish()
