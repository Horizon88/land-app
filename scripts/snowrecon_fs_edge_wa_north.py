"""Washington north adapter for the shared forest-edge engine."""

import sys
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import gzip, json
import fiona, shapely as sh, pyogrio
from shapely.ops import transform

import snowrecon_fs_edge_ornvut as d
from snowrecon_fs_edge_ornvut import e, read, save, guard, xy
import snowrecon_fs_edge_west_report as report

ROOT = Path(__file__).resolve().parents[1]
W = ROOT / ".west/wan"
PIN = "e35145b139f86d30dc0355535df13ad2cbaf4db7"
ST = "wa"
DATA = ROOT / "data/snowrecon_fs_edge_wa_north"
URL = "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0"
FIELDS = "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(e.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["COUNTYFP"]: (
                f.properties["NAME"],
                transform(xy, sh.geometry.shape(f.geometry)),
            )
            for f in src
            if f.properties["STATEFP"] == "53"
        }


def grid(st):
    rows = read(ROOT / "docs/snowrecon_us/pnw-sweep/fits.json")["rows"]
    for r in sorted(rows, key=lambda r: r["se_m"] or 1e9):
        if r["lat"] < 47 or not r["inside"] or r["floor_m"] is None:
            continue
        yield dict(r, bounds=d.pnw.sweep.bounds(r), counties=["WA"], model="R0")


@lru_cache(None)
def layers(st):
    guard()
    z = e.mt.CACHE / "wa-west/WA.zip"
    meta, _, geoms, cols = pyogrio.raw.read(
        f"/vsizip/{z}/PADUS4_0_StateWA.gdb",
        layer="PADUS4_0Fee_State_WA",
        columns=["Own_Type", "Mang_Name"],
    )
    assert "102039" in str(meta["crs"]) or "5070" in str(meta["crs"])
    fields = dict(zip(meta["fields"], cols))
    g = sh.from_wkb(geoms)
    with fiona.open("zip://" + str(e.mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribe = sh.STRtree(
            [
                transform(xy, sh.geometry.shape(f.geometry))
                for f in src.filter(bbox=(-125, 46, -116, 50))
            ]
        )
    return (
        sh.STRtree(sh.get_parts(g[fields["Own_Type"] != "PVT"])),
        sh.STRtree(sh.get_parts(g[fields["Mang_Name"] == "USFS"])),
        tribe,
    )


def prepare():
    _, forest, _ = layers(ST)
    wa = sh.union_all([g for c, g in counties().values()])
    for st, a, c in d.tasks(ST):
        box = d.box(a)
        g = e.clip(forest, box.buffer(200).envelope)
        edge = (
            g.boundary.intersection(box).intersection(wa) if g.area else sh.LineString()
        )
        path = d.base(st, a, c).with_suffix(".wkb")
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(edge.wkb)
        print(a["cell"], edge.length, flush=True)


def county(code, g):
    key = str(code).strip().zfill(3)
    names = counties()
    if key in names and names[key][1].intersects(g):
        return names[key][0]
    return max(names.values(), key=lambda pair: pair[1].intersection(g).area)[0]


def parcel(st, c, ids, compare=False):
    for i in range(0, len(ids), 100):
        part = ids[i : i + 100]
        rows = d.query(
            st,
            c,
            f="geojson",
            objectIds=",".join(map(str, part)),
            outFields=FIELDS,
            outSR=4326,
            geometryPrecision=9,
        )["features"]
        assert sorted(r["properties"]["OBJECTID"] for r in rows) == sorted(part)
        for f in rows:
            v = f["properties"]
            assert set(v) == set(FIELDS.split(","))
            geo = f["geometry"]
            name = (
                county(v["COUNTY_NM"], e.polygon(transform(xy, sh.geometry.shape(geo))))
                if geo
                else "unknown"
            )
            yield dict(
                pid=str(v["ORIG_PARCEL_ID"] or "").strip(),
                county=name,
                geometry=geo,
                public=False,
                private=False,
                comparable=True,
                basis=d.NO,
            ), ()


def configure():
    W.mkdir(parents=True, exist_ok=True)
    d.W = e.W = report.W = W
    d.grid = grid
    d.layers = layers
    d.source = lambda st, c: (URL, FIELDS, [])
    d.parcel = parcel
    report.STATES = (ST,)
    report.DATA = DATA
    report.STACK = []


def identify_prior():
    # #347 scans published decks. Include the integrated forest ledgers too,
    # and ignore reservations written by a previous run of this lane.
    report.known()
    prior = read(W / "prior")
    claims = read(ROOT / "data/snowrecon_us_lidar_claims.json")
    own = {
        pid
        for k, v in claims.items()
        if v["lane"] == "FS-EDGE-WA-NORTH"
        for pid in k.split("+")
    }
    hits = {
        k: v
        for k, v in prior.items()
        if k not in own or not v.endswith("snowrecon_us_lidar_claims.json")
    }
    lots = {k.split(":")[1] for r in report.candidates() for k in r["lots"]}
    for file in sorted(e.OUT.rglob("*.json*")):
        if file.name.startswith("wa-north") or not file.is_file():
            continue
        payload = (
            gzip.decompress(file.read_bytes())
            if file.suffix == ".gz"
            else file.read_bytes()
        )
        for pid in lots:
            if pid.encode() in payload:
                hits.setdefault(pid, str(file.relative_to(ROOT)))
    save(W / "prior", hits)


def publish():
    prior = read(W / "prior")
    sources = {p.stem: read(p) for p in W.glob("*.source")}
    refs = {
        uid: (key, source)
        for key, source in sources.items()
        for uid in source["layouts"]
    }
    for r in report.candidates():
        if (
            r["tier"] in ("pass", "steep_review", "discretion")
            and r["snowrecon_id"] not in refs
        ):
            assert any(k.split(":")[1] in prior for k in r["lots"])
            refs[r["snowrecon_id"]] = ("prior deck", dict(reason="known layout"))
    out = e.OUT
    with patch.object(e, "OUT", W), patch.object(report, "OUT", W):
        cards, summary = report.state(ST, refs, prior)
    assert not summary["unscanned"]
    entries = json.loads(gzip.decompress((W / "wa.ledger.json.gz").read_bytes()))
    for entry in entries:
        p = W / ST / entry["fit"]["cell"]
        for block in entry["blocks"]:
            block["basis"] = d.NO
        if p.with_suffix(".rings").exists():
            rings = read(p.with_suffix(".rings"))
            for v in rings["excluded"]:
                if "outcome" not in v:
                    pid = v["pid"]
                    assert report.parcel_id(pid)
                    where = f"ORIG_PARCEL_ID='{pid}'"
                    records = d.query(
                        ST, "WA", where=where, outFields=FIELDS, returnGeometry="false"
                    )["features"]
                    count = d.query(ST, "WA", where=where, returnCountOnly="true")[
                        "count"
                    ]
                    assert count == len(records) and count > 1
                    v.update(outcome="duplicate_id", matching_records=count)
            entry["neighbors"] = dict(
                unique=rings["unique"],
                excluded=[e.compact(v) for v in rings["excluded"]],
            )
        for row in entry["layouts"]:
            if row["lidar_class"] == "fails_on_lidar" and row.get("check") == dict(
                status="fails_on_lidar"
            ):
                row["metrics_scope"] = (
                    "Lidar return only. Other measurements from 10 m."
                )
    out.mkdir(exist_ok=True, parents=True)
    (out / "wa-north.ledger.json.gz").write_bytes(
        gzip.compress(
            json.dumps(entries, separators=(",", ":"), allow_nan=False).encode(),
            mtime=0,
        )
    )
    for card in cards:
        if card["tier"] == "pending_lidar" and card["tier_10m"] == "steep_review":
            original = read(W / "sites" / (card["snowrecon_id"] + ".json"))
            card["check"].update(
                steep_review=True, penalty_points=original["check"]["penalty_points"]
            )
            card[
                "reason"
            ] += f" · {card['missing_cells']} missing analysis cells after retry"
    save(out / "wa-north.json", dict(rows=cards))
    save(
        DATA / "report.json",
        dict(
            state="WA",
            centroid_min_lat=47,
            engine=PIN,
            benchmark=e.benchmark(),
            sources=sources,
            **summary,
            disk=dict(preflight_bytes=read(W / "start"), end_bytes=guard()),
            lidar=dict(read(W / "meter"), limit=e.LIMIT),
        ),
    )
    save(
        DATA / "handoff_dd.json",
        dict(
            sites=[
                dict(
                    id=r["snowrecon_id"],
                    lots=r["lots"],
                    owner_type="unknown",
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
    layouts = [r for entry in entries for r in entry["layouts"]]
    measured = {
        r["snowrecon_id"]: dict(
            lots=r["lots"], window=r["window"], status=r["lidar_class"]
        )
        for r in layouts
        if (W / (r["snowrecon_id"] + ".result")).exists()
    }
    save(
        DATA / "plan.json",
        dict(
            remaining_cells=[],
            measured=measured,
            retry=[
                dict(
                    id=r["snowrecon_id"],
                    reason=r["reason"],
                    missing_cells=r.get("missing_cells"),
                )
                for r in layouts
                if r["tier"] == "pending_lidar"
            ],
        ),
    )
    registry = ROOT / "data/snowrecon_us_lidar_claims.json"
    claims = {
        k: v for k, v in read(registry).items() if v["lane"] != "FS-EDGE-WA-NORTH"
    }
    reserved = {pid for key in claims for pid in key.split("+")}
    for uid, item in sorted(
        measured.items(), key=lambda pair: (len(pair[1]["lots"]), pair[0])
    ):
        lots = {k.split(":")[1] for k in item["lots"]}
        if not reserved & lots:
            claims["+".join(sorted(lots))] = dict(
                lane="FS-EDGE-WA-NORTH",
                id=uid,
                source=str((DATA / "plan.json").relative_to(ROOT)),
                status=item["status"],
            )
            reserved.update(lots)
    registry.write_text(json.dumps(claims, indent=2) + "\n")
    save(
        out / "wa-north-access.json",
        e.travel.build(
            e.travel_inputs(),
            [
                (
                    "fs-edge",
                    [
                        (r["snowrecon_id"], r["lat"], r["lon"], r["geometry"])
                        for r in cards
                    ],
                )
            ],
        ),
    )


def main(commands):
    configure()
    for cmd in commands:
        guard()
        if cmd == "prep":
            save(W / "start", guard())
            print(e.benchmark(), flush=True)
            prepare()
        elif cmd == "publish":
            publish()
        elif cmd == "run":
            counties()
            d.jobs(ST, d.run)
        elif cmd == "lidar":
            identify_prior()
            all_rows = list(report.candidates())
            existing = {uid for f in W.glob("*.source") for uid in read(f)["layouts"]}
            with patch.object(
                report,
                "candidates",
                lambda: (r for r in all_rows if r["snowrecon_id"] not in existing),
            ):
                batches = list(report.batches())
            e.lidar(lambda: batches)

            def replay():
                for f in sorted(W.glob("*.source")):
                    ids = read(f)["layouts"]
                    if any(not (W / (uid + ".result")).exists() for uid in ids):
                        yield [read(W / "sites" / (uid + ".json")) for uid in ids]

            e.process(replay)
            e.retry_gaps()
        elif cmd == "retry":
            e.retry_gaps()
        elif cmd == "rings":
            layers(ST)
            counties()
            d.jobs(ST, d.rings)
        elif cmd in ("routes", "expand"):
            e.mosaics()
            d.counties()
            with patch.object(e, "counties", d.counties), ThreadPoolExecutor(3) as pool:
                list(
                    pool.map(
                        lambda t: d.routes(*t, expanded=cmd == "expand"), d.tasks(ST)
                    )
                )
        else:
            d.main(ST, [cmd])


if __name__ == "__main__":
    main(sys.argv[1:])
