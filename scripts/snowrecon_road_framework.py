"""Match #403 approach segments to official road classes, independently of plowing."""

import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import snowrecon_county_roads as c
from shapely.geometry import LineString, shape
from shapely.ops import substring, transform, unary_union

a = c.a
OUT = c.OUT.parent / "road-framework"
INDEX = c.read(c.OUT / "sources.json")
KEYS = sorted({k for group in INDEX["sites"].values() for k in group})
MAPS = {
    "MSDI": (c.EXTRA["mt_roads"][0], "Ownership"),
    "LRI": (c.EXTRA["itd_local"][0], "LRI_Jurisdiction_Primary"),
    "NDOT": c.EXTRA["NDOT"],
    "NVinventory": (
        "https://gis.dot.nv.gov/arcgis/rest/services/Roads_StateMaintained/MapServer/0",
        "JurisdictionCode,RouteID",
    ),
    "UGRC": a.MAPS["utah"],
    "WYDOT": (c.w.LAYERS["WYDOT routes"][0], "MAINTAIN"),
    "MDT": a.MAPS["MDT"],
    "UDOT": a.MAPS["UDOT"],
    "Gallatin": (c.EXTRA["gallatin"][0], "MAINTENANCE"),
}
LAYERS = {
    "MT": ["MSDI", "MDT"],
    "ID": ["LRI"],
    "NV": ["NDOT", "NVinventory"],
    "UT": ["UGRC", "UDOT"],
    "WY": ["WYDOT"],
}


def context(d):
    w = d["winter_road_evidence"]
    path = (
        w.get("path")
        or d.get("winter")
        or d["winter_access"].get("path")
        or d["winter_access"]
    )
    lines = [LineString(s["line"]) for s in path["segments"]]
    state = c.COUNTIES[w["county_sources"][0]]
    names = LAYERS[state] + (["Gallatin"] if "Gallatin" in w["county_sources"] else [])
    return lines, names


def jobs():
    jobs = {}
    for k in KEYS:
        lines, names = context(c.read(c.filename(k)))
        if not lines:
            continue
        bounds = tuple(round(x, 6) for x in unary_union(lines).buffer(0.001).bounds)
        for name in names:
            jobs.setdefault((name, bounds), []).append(k)
    return jobs


def acquire(work):
    c.guard()
    a.MAPS.update(MAPS)

    def download(job):
        (name, bounds), keys = job
        p = work / (keys[0] + "." + name)
        if p.exists() and c.read(p)[0]["status"] == "checked":
            return
        c.guard()
        src, features = a.fetch((keys[0], name, bounds))
        c.save(p, [src, features])

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(download, jobs().items()))


RADIUS = 12
MIN_LENGTH = 60
MIN_SHARE = 0.85
COUNTY = {50: "Benewah", 90: "Bonner", 110: "Boundary", 400: "Shoshone"}


def classify(name, m):
    if name == "LRI":
        county = COUNTY.get(m.get("LRI_Jurisdiction_Primary"))
        if county:
            return county + " County"
    if name in ("MSDI", "Gallatin"):
        value = str(m.get("Ownership" if name == "MSDI" else "MAINTENANCE")).lower()
        if value in ("county", "state", "federal", "city", "private", "tribal"):
            return value
    if name == "NDOT" and m.get("DOT_DIST"):
        return "state maintenance"
    if name in ("MDT", "UDOT"):
        return "state"
    return "unknown"


def measure(line, layers):
    # Union before measuring so duplicate centerlines cannot inflate confidence.
    hits = []
    for (name, group), corridor in layers.items():
        length = line.intersection(corridor).length
        if length:
            hits.append((length, name, group))
    hits.sort(reverse=True)
    eligible = [
        h
        for h in hits
        if h[2] != "unknown" and h[0] >= max(MIN_LENGTH, MIN_SHARE * line.length)
    ]
    length, name, group = (eligible or hits or [(0, None, "unknown")])[0]
    reason = "no jurisdiction match at threshold"
    if eligible:
        if any(
            v != group and v != "unknown" and n >= MIN_LENGTH and n >= 0.2 * line.length
            for n, _, v in hits
        ):
            reason = "conflicting classes"
        else:
            reason = None
    return {
        "match_m": length,
        "share": min(1, length / line.length) if line.length else 0,
        "source": name,
        "jurisdiction": group if not reason else "unknown",
        "confidence": "high" if not reason else "insufficient",
        "reason": (
            "no jurisdiction class" if group == "unknown" and length else reason
        ),
    }


def publish(work):
    OUT.mkdir(exist_ok=True)
    receipts = {}
    inputs = defaultdict(dict)
    for (name, bounds), keys in jobs().items():
        ref = keys[0] + "." + name
        src, features = c.read(work / ref)
        assert src["status"] == "checked" and src["query"]["geometry"] == ",".join(
            map(str, bounds)
        )
        src["missing_geometry"] = sum(not f.get("geometry") for f in features)
        receipts[ref] = src
        for key in keys:
            inputs[key][name] = (ref, features)
    stats = defaultdict(Counter)
    cards = c.read(c.OUT / "cards.json")
    old = c.read(a.INDEX)
    for key in KEYS:
        p = c.filename(key)
        baseline = c.pinned(
            "826d6ca01cc3dde7ac47e2e9ea267a09a13543b4", p.relative_to(c.ROOT)
        )
        d = c.read(p)
        d["winter_road_evidence"] = baseline["winter_road_evidence"]
        w = d["winter_road_evidence"]
        state = c.COUNTIES[w["county_sources"][0]]
        lines, _names = context(d)
        layers = defaultdict(list)
        if lines:
            fwd, _ = a.proj(int((lines[0].coords[0][0] + 180) // 6) + 32601)
            lines = [transform(fwd, line) for line in lines]
            vicinity = unary_union(lines).buffer(30)
            for name, (ref, features) in inputs[key].items():
                for feat in features:
                    if not feat.get("geometry"):
                        continue
                    geom = transform(fwd, shape(feat["geometry"]))
                    if geom.intersects(vicinity):
                        layers[name, classify(name, feat["properties"])].append(
                            geom.buffer(RADIUS)
                        )
        masks = {k: unary_union(v) for k, v in layers.items()}
        w["framework_queries"] = {name: v[0] for name, v in inputs[key].items()}
        for s in w["segments"]:
            if s["winter"] != "unknown":
                continue
            stats[state]["before"] += 1
            if "path_index" not in s:
                result = {
                    "match_m": 0,
                    "share": 0,
                    "source": None,
                    "jurisdiction": "unknown",
                    "confidence": "insufficient",
                    "reason": "no alignment",
                }
            else:
                line = substring(
                    lines[s["path_index"]],
                    s["start_fraction"],
                    s["end_fraction"],
                    normalized=True,
                )
                result = measure(line, masks)
            s["framework"] = result
            group = result["jurisdiction"]
            if group != "unknown":
                stats[state]["matched"] += 1
                if s["jurisdiction"] == "unknown":
                    s["jurisdiction"] = group
                result["winter_check"] = (
                    "county service not verified on alignment; see draft"
                    if group.lower().endswith("county")
                    else "MVUM unavailable; federal class does not establish USFS control"
                    if group == "federal"
                    else "no verified winter assignment"
                )
                if result["source"] == "NDOT":
                    result["winter_check"] = (
                        "NDOT state maintenance only; no winter assignment layer found"
                    )
                if result["source"] == "UDOT":
                    result["winter_check"] = (
                        "UDOT priority only; verify seasonal gates before crediting plowing"
                    )
            stats[state][s["winter"]] += 1
        w["status"] = a.weakest(w["segments"])
        d["legal_access"]["status"] = c.verdict(w["segments"])
        w["unknown_km"] = (
            sum(s["length_m"] for s in w["segments"] if s["winter"] == "unknown") / 1000
        )
        pretty = p.read_text().startswith("{\n")
        p.write_text(
            json.dumps(
                d,
                ensure_ascii=False,
                indent=2 if pretty else None,
                separators=None if pretty else (",", ":"),
                allow_nan=False,
            )
            + "\n"
        )
        if key in cards:
            cards[key] = a.card(key, d) + " · County inquiry drafted"
        else:
            old[key] = a.card(key, d)
    c.save(OUT / "queries.json", receipts)
    c.save(c.OUT / "cards.json", cards)
    c.save(a.INDEX, old)
    print(dict(stats))


if __name__ == "__main__":
    work = Path(sys.argv[2])
    work.mkdir(exist_ok=True)
    {"publish": publish, "fetch": acquire}[sys.argv[1]](work)
