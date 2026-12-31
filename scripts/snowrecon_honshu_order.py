"""Display-only Honshu order. Fetch the pinned world extract once, then rebuild offline."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import urllib.request
from collections import defaultdict, Counter

import shapely as sh
from shapely.geometry import shape
import snowrecon_inputs as inputs

URL = "https://tiles.openskimap.org/geojson/ski_areas.geojson"
PIN = "78b31b493ef19e989b8abe636200c9fbbb5afc99c92db530e4ac6ea3fd28c7f9"
CACHE = Path.home() / ".cache/snowrecon/openskimap" / (PIN + ".geojson")
EDGE = "docs/snowrecon_honshu_edge.json"
DECKS = "data/snowrecon_decks.json"


def extract(path, offline):
    if path.exists():
        raw = path.read_bytes()
    elif offline:
        raise FileNotFoundError(f"Supply the pinned OpenSkiMap file at {path}")
    else:
        with urllib.request.urlopen(URL, timeout=90) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("OpenSkiMap snapshot changed. Review before updating the pin.")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return json.loads(raw)["features"]


def operating(props):
    """Never use a lift's status to decide if its surrounding area operates."""
    if any(
        props.get(k) == "yes" or props.get(k + ":landuse") == "winter_sports"
        for k in ("disused", "abandoned")
    ):
        return False
    if "status" in props:
        return props["status"] == "operating"
    return props.get("landuse") == "winter_sports"


def area_index(features):
    shapes = []
    records = []
    for f in features:
        g = f["geometry"]
        p = f["properties"]
        if not g or g["type"] not in ("Polygon", "MultiPolygon") or not operating(p):
            continue
        shapes.append(sh.make_valid(shape(g)))
        records.append(p)
    return sh.STRtree(shapes), records


def containing(index, marker, footprint):
    tree, records = index
    for i in sorted(
        tree.query(marker, predicate="covered_by").tolist()
        + tree.query(footprint, predicate="covered_by").tolist()
    ):
        p = records[i]
        names = (p.get("name") or "").split(", ")
        ja = next((n for n in names if re.search("[ぁ-ヿ一-鿿]", n)), None)
        en = p.get("name:en") or next((n for n in names if n and not re.search("[ぁ-ヿ一-鿿]", n)), None)
        osm = next((s["id"] for s in p.get("sources", []) if s["type"] == "openstreetmap"), None)
        # The brief uses the local name without the regional prefix on the
        # warning line. Keep the complete source label for the tooltip.
        short = ja.removeprefix("信州松本 ") if ja and osm == "way/1201230619" else None
        mapped = "status" not in p
        return dict(
            name_ja=ja,
            short_ja=short,
            name_en=en,
            osm_id=osm,
            openskimap_id=p.get("id"),
            status="mapped (OSM), operation unverified" if mapped else p["status"],
            source="OSM" if mapped else "OpenSkiMap",
            contains="marker" if tree.geometries[i].covers(marker) else "footprint",
        )


def classify(tier, forest, resort):
    fails = []
    for key, gate in (("kokuyu_pct", "national forest"), ("hoan_pct", "protection forest")):
        if forest and forest[key] > 0:
            fails.append(dict(gate=gate, value=forest[key], source=inputs.FOREST + "#" + key))
    if resort:
        fails.append(dict(gate="ski area", value=resort["status"], source=resort["source"] + "#status"))
    if fails:
        return 3, fails
    if tier == "pass":
        return 0, []
    if tier in ("discretion", "boundary_review"):
        return 1, []
    if not forest or forest["base_clear"] != "unverified":
        raise ValueError("Unclassified Honshu row")
    return 2, []


def build(features):
    def read(path):
        return json.loads((inputs.ROOT / path).read_bytes())

    index = area_index(features)
    cards = [r for r in read(DECKS)["cards"] if r["deck"] == "honshu"]
    edge = read(EDGE)["card"]
    outlines = {f["properties"]["id"]: f["geometry"] for f in read(inputs.PLOTS)["features"]}
    forest = read(inputs.FOREST)
    tiers = defaultdict(set)
    for row in read(inputs.HONSHU_LEDGER)["rows"]:
        if row["site"]:
            tiers[row["site"]].add(row["tier"])
    facts = read("data/snowrecon_story_facts_jp.json")["plots"]
    records = {}
    for r in [edge, *sorted(cards, key=lambda x: x["deck_rank"])]:
        if r is edge:
            pid = r["id"]
            point = sh.Point(r["cut"]["low"])
            g = sh.union_all([shape(p["geometry"]) for p in r["lots"]])
            tier = r["tier"]
            reason = "Terrain pass on registry hold · Honshu uses gates only, no score model"
            lift = None
        else:
            pid = r["snowrecon_id"]
            point = sh.Point(r["lon"], r["lat"])
            g = shape(outlines[pid])
            # Parcel alternatives cannot confer a passing tier on an OSM footprint.
            if tiers[pid] - {"fail"}:
                raise ValueError(f"Reconcile new parcel tier for {pid}")
            tier = r.get("tier")
            reason = r["t"] + " · Honshu inventory has no score model (gates only)"
            lift = "disused" if "disused lifts" in r["desc"] else "unknown"
        resort = containing(index, point, g)
        override = None
        if pid in ("HON-013", "HON-018"):
            use = facts[pid]["current_use"]
            if use["value"] not in ("suspended", "closed") or not any(
                s["kind"] in ("operator", "municipal", "news") for s in use["sources"]
            ):
                raise ValueError("Check status evidence for " + pid)
            override = dict(status=use["value"], as_of=use["as_of"], sources=use["sources"])
        cls, fails = classify(tier, None if r is edge else forest[pid], None if override else resort)
        records[pid] = {
            "class": cls,
            "fails": fails,
            "unscored_reason": reason,
            "operating_resort": resort,
            "lift_status": lift,
        }
        if override:
            records[pid]["verified_status"] = override
    if len(records) != len(cards) + 1:
        raise ValueError("Duplicate Honshu ID")
    for n, pid in enumerate(sorted(records, key=lambda k: (k == "HON-010", records[k]["class"])), 1):
        records[pid]["order"] = n
    return inputs.stamped(inputs.HONSHU_ORDER, dict(source=dict(url=URL, sha256=PIN), cards=records))


def encode(d):
    return (
        json.dumps(d, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--source", type=Path, default=CACHE)
    args = ap.parse_args()
    report = build(extract(args.source, args.offline))
    (inputs.ROOT / inputs.HONSHU_ORDER).write_text(encode(report))
    print("Honshu", Counter(r["class"] for r in report["cards"].values()))
