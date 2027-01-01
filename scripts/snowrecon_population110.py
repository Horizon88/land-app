"""Inventory Montana native measurements published or revisited from #439 to #689."""

from pathlib import Path
from collections import Counter
import json, re, subprocess

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/snowrecon_us"
D = DOC / "report-ready/mt96"


def read(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.write_text(json.dumps(x, separators=(",", ":"), allow_nan=False) + "\n")


pattern = re.compile(r"\d{17}(?:\+\d{17})*")


def parcel(v):
    if isinstance(v, list) and all(isinstance(i, str) for i in v):
        v = "+".join(v)
    if isinstance(v, str) and pattern.fullmatch(v):
        return "+".join(sorted(v.split("+")))


def num(*values):
    return next((x for x in values if type(x) in (int, float)), None)


def records(v, scope=None, path="", hold=None):
    if isinstance(v, list):
        for n, x in enumerate(v):
            if isinstance(x, dict):
                yield from records(x, scope, path + "/" + str(n), hold)
    if not isinstance(v, dict):
        return
    k = (
        parcel(v.get("lots"))
        or parcel(v.get("parcel"))
        or parcel(v.get("parcels"))
        or scope
    )
    if v.get("state", "MT") not in ("MT", None):
        return
    fit = v.get("fit") or v.get("refit") or {}
    if type(fit) == dict and fit.get("status") == "floor_near_miss":
        hold = "floor_near_miss"
    if v.get("terrain_source") in ("snowrecon_terrain.json", "panhandle/index.json"):
        hold = "prior coarse comparison"
    for prop in ("land", "rule10", "badge", "reason", "grouping", "status"):
        value = v.get(prop)
        if type(value) == str:
            for flag in (
                "resort or club land",
                "ownership_unverified",
                "contact_only",
                "multi_owner",
                "floor_near_miss",
            ):
                if flag in value:
                    hold = flag
    if k and v.get("state", "MT") in ("MT", None):
        m = v.get("gates") or {}
        if isinstance(m, dict):

            def gate(i):
                g = m.get(i)
                return num(g.get("value")) if type(g) == dict else None

            drop = num(v.get("return_m"), gate("intermediate"))
            vertical = num(v.get("vertical_m"), v.get("above_floor_m"), gate("floor"))
            relief = num(v.get("relief_m"), gate("vertical"))
            road = num(
                v.get("base_road_m"), v.get("base_road_gap_m"), v.get("base_gap_m")
            )
            if (
                drop is not None
                and (vertical is not None or relief is not None)
                and not v.get("missing")
                and not v.get("missing_cells")
            ):
                line = v.get("return_line") or v.get("descent") or {}
                if type(line) != dict:
                    line = {}
                stop = (line.get("polyline") or [None])[-1]
                link = v.get("road_link") or {}
                path_m = (
                    link.get("distance_m")
                    if isinstance(link, dict) and link.get("connected")
                    else None
                )
                yield k, dict(
                    stop=stop,
                    hold=hold,
                    track_m=path_m,
                    return_m=drop,
                    vertical_m=vertical,
                    relief_m=relief,
                    base_m=road,
                    parcel_m=num(v.get("road_m"), gate("road")),
                    days=num(v.get("days"), gate("capacity")),
                    path=path,
                )
    for name, x in v.items():
        if type(x) in (dict, list) and name not in (
            "polyline",
            "line",
            "geometry",
            "coordinates",
            "windows",
            "stations",
            "paths",
            "links",
            "routes",
            "gates",
            "prior",
            "comparison_only",
        ):
            yield from records(x, parcel(name) or k, path + "/" + name, hold)


def scan():
    inputs = subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            "bb3c045df^",
            "de760d804",
            "--",
            "docs/snowrecon_us",
            "data/snowrecon_us*",
        ],
        cwd=ROOT,
        text=True,
    ).splitlines()
    groups = {}
    for name in inputs:
        if not name.endswith(".json") or not (ROOT / name).exists():
            continue
        blob = (ROOT / name).read_bytes()
        if not re.search(rb"\d{17}", blob) or not re.search(
            b'"(intermediate|return_m)"', blob
        ):
            continue
        rows = list(records(json.loads(blob)))
        if rows:
            groups[name] = rows
    return groups


def grounds(v):
    reasons = []
    if 120 <= v["return_m"] <= 150:
        reasons.append("return")
    for key in ["vertical_m", "relief_m"]:
        if 130 <= (v[key] or 0) <= 170:
            reasons.append(key)
    if (
        v["return_m"] >= 150
        and 1000 < (v["base_m"] or 0) <= 2500
        and (v["vertical_m"] or 0) >= 150
        and (v["relief_m"] or 0) >= 150
        and (v["days"] or 0) >= 3
    ):
        reasons.append("road screen")
    return reasons


def population(groups):
    from snowrecon_report110 import sh, f, transform

    mt = set(read(D / "record.json"))
    layouts = {}
    cache = {}
    for src, rows in groups.items():
        for k, v in rows:
            stop = v.pop("stop", None)
            if stop and v["base_m"] is None and v["return_m"] >= 150:
                ll = tuple(stop)
                if ll not in cache:
                    p = sh.Point(ll)
                    roads = f.n.roads(p, p.x)
                    cache[ll] = (
                        None
                        if roads is None
                        else transform(f.n.w.projector(p.x)[0], p).distance(roads)
                    )
                v["base_m"] = cache[ll]
            layouts.setdefault(k, []).append(dict(v, source=src))
    # Recover conservative endpoint bounds only from an identical parcel set and drop.
    source = "data/snowrecon_us_neighbour_evidence/layouts.json"
    old = read(ROOT / source)
    for k, values in layouts.items():
        for v in values:
            if v["track_m"] is not None or v["base_m"] is not None:
                continue
            for floor, item in old.get(k, {}).get("fits", {}).items():
                link = item.get("road_link") or {}
                if item.get("return_m") == v["return_m"] and link.get("connected"):
                    v.update(
                        track_m=link["distance_m"],
                        track_ref=source + "#" + k + "/" + floor,
                    )
                    break
    stops = {
        "+".join(sorted(x["lots"])): x
        for name in ("madison", "meagher")
        for x in read(D / name / "stops.json").values()
    }
    assert len(stops) == 15
    out = {}
    for k, values in sorted(layouts.items()):
        county = {
            "49": "Park · excluded region",
            "40": "Sweet Grass benchmark area",
            "56": "Lincoln",
            "10": "Carbon",
        }.get(k[:2])
        if set(k.split("+")) & mt:
            county = "MT96 separate control"
        evidence = [v for v in values if not v["hold"]]
        near = [v for v in evidence if grounds(v)]
        if county:
            reason = county
        elif not evidence:
            reason = values[0]["hold"]
        elif k in stops:
            assert near
            reason = "enumerated"
        elif near:
            reason = "pending · 15-layout limit"
        elif any(
            v["return_m"] >= 150
            and (v["vertical_m"] or 0) >= 150
            and (v["days"] or 0) >= 3
            and v["track_m"] is not None
            and v["track_m"] + 3 / 2**0.5 <= 1000
            for v in evidence
        ) and not any(v["base_m"] is not None for v in evidence):
            reason = "in reach by path upper bound"
        elif any(
            v["return_m"] >= 150
            and (v["vertical_m"] or 0) >= 150
            and (v["days"] or 0) >= 3
            for v in evidence
        ) and not any(v["base_m"] is not None for v in evidence):
            reason = "unresolved · endpoint not published"
        else:
            reason = "outside bands or additional failures"
        for v in values:
            v["bands"] = grounds(v)
            v["return_delta_m"] = v["return_m"] - 150
        out[k] = dict(status=reason, measurements=values)
    assert set(stops) <= set(out)
    print(Counter(v["status"] for v in out.values()))
    save(D / "inventory.json", out)


if __name__ == "__main__":
    population(scan())
