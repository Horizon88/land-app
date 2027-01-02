"""Offline scheduling by mesh. No parcel search, archive client or site verdict."""

import gzip, subprocess, sys
from collections import defaultdict
import shapely as sh
from pyproj import Geod
from snowrecon_r172 import DOC, inp
from snowrecon_r179_terrain import (
    bounds,
    data,
    Path,
    T,
    CACHE,
    json,
    hashlib,
    math,
    guard,
)

LANE = "4186e9a9180790c4b53e541d4d24b56c63e6d0db"
FLOOR = 159.41


def scope(codes):
    raw = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r27_census.json.gz"]
    )
    other = json.loads(gzip.decompress(raw))["towns"]
    assert all(k.startswith("01") for k in codes)
    assert not codes.intersection(other) and all(not k.startswith("01") for k in other)
    return dict(head=LANE, sha256=hashlib.sha256(raw).hexdigest(), intersection=0)


def cache():
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((CACHE / "moj").glob("*.zip"))
    }


def views():
    # Use only historical observations tied to an explicit location.
    def scan(obj):
        if isinstance(obj, list):
            for x in obj:
                yield from scan(x)
        elif isinstance(obj, dict):
            v = obj.get("view")
            if isinstance(v, dict) and isinstance(v.get("clear"), list):
                point = v.get("point") or obj.get("point")
                if (
                    isinstance(point, list)
                    and len(point) >= 2
                    and all(isinstance(y, (float, int)) for y in point[:2])
                ):
                    yield (point[:2], v["clear"])
            for x in obj.values():
                yield from scan(x)

    observations = defaultdict(dict)
    for n in [
        144,
        145,
        148,
        149,
        150,
        "151_census",
        152,
        153,
        "153_census",
        154,
        155,
        156,
        159,
        160,
        161,
        162,
        "162_ledger",
        163,
        164,
        "174_ledger",
        "176_plan",
    ]:
        root = (
            json.load(gzip.open(DOC / f"snowrecon_r{n}.json.gz"))["views"]
            if n in ("174_ledger", "176_plan")
            else data(f"r{n}")
        )
        for pt, clear in scan(root):
            x = int((pt[0] - 100) * 80)
            y = int(pt[1] * 120)
            code = f"{y//80:02}{x//80:02}{y//10%8}{x//10%8}{y%10}{x%10}"
            observations[code][tuple(pt)] = dict(point=pt, clear=clear, run=n)
    return observations


def area(values):
    return math.fsum(values)


def build():
    guard()
    original = cache()
    source = data("r168")
    manifest = {
        p["url"].split("/")[-1]: p
        for p in json.loads(Path("scripts/snowrecon_moj2026.json").read_bytes())
    }
    towns = data("r167_census")["towns"]
    rehearsal = data("r172")["rehearsal"]["expected"]
    first = min(rehearsal, key=lambda name: rehearsal[name]["size"])
    assert (
        first == "01404-4334-2026.zip"
        and manifest[first]["sha256"] == rehearsal[first]["sha256"]
    )
    centers = {
        k: x["point"]
        for k, x in data("sapporo_verified")["lifts"].items()
        if k in ("niseko", "rusutsu", "furano")
    }
    sightings = views()
    distances = Geod(ellps="WGS84")
    cells = {}
    pins = {}
    rows = []
    rank = []
    skip = []
    for r in source["rows"]:
        file = r["file"]
        code = file[:5]
        town = towns[code]["town"]
        assert (
            town == r["town"]
            and r["sha256"] == manifest[file]["sha256"] == towns[code]["pin"]
        )
        assert file not in original
        if not r["liveHa"]:
            skip.append(
                dict(
                    town=town,
                    code=code,
                    ha=0,
                    reason="no live corridor area in Run 168",
                )
            )
            continue
        live = sh.geometry.shape(r["live"])
        parts = []
        for c, (snow, ha) in sorted(r["cells"].items()):
            if (snow or 0) < FLOOR or not ha:
                continue
            g = sh.box(*bounds(c))
            if c not in cells:
                rec = json.loads((T / (c + ".json")).read_bytes())
                for k, v in rec.get("pins", {}).items():
                    assert pins.setdefault(k, v) == v
                if "pins" in rec:
                    rec["keys"] = sorted(rec.pop("pins"))
                km, name = min(
                    (distances.inv(g.centroid.x, g.centroid.y, *pt)[2] / 1000, name)
                    for name, pt in centers.items()
                )
                points = list(sightings[c].values())
                rec.update(nearest=name, km=km, band=int(km // 10), view=points or None)
                cells[c] = rec
            rec = cells[c]
            clipped = sh.union_all(
                [a for a in sh.get_parts(live.intersection(g)) if a.area > 0]
            )
            part = max(sh.get_parts(clipped), key=lambda a: a.area)
            assert part.area > 0
            both = rec.get("lift", {}).get("met") and rec["descent"]["met"]
            row = dict(
                id=f"R179-{code}-{c}",
                code=code,
                town=town,
                mesh=c,
                point=list(part.representative_point().coords[0]),
                geometry=sh.geometry.mapping(clipped),
                snow=snow,
                ha=ha,
                both=both,
                weighted=ha / (1 + rec["band"]) if both else 0,
            )
            parts.append(row)
        assert abs(area(x["ha"] for x in parts) - r["liveHa"]) < 1e-8
        rows.extend(parts)
        rank.append(
            dict(
                code=code,
                town=town,
                file=file,
                sha256=r["sha256"],
                ha=r["liveHa"],
                both=(
                    r["liveHa"]
                    if all(x["both"] for x in parts)
                    else area(x["ha"] for x in parts if x["both"])
                ),
                weighted=area(x["weighted"] for x in parts),
            )
        )
    rank.sort(
        key=lambda x: (
            x["code"] != "01397",
            -x["weighted"],
            -x["both"],
            -x["ha"],
            x["code"],
        )
    )
    codes = [x["code"] for x in rank]
    rows.sort(
        key=lambda x: (
            codes.index(x["code"]),
            not x["both"],
            cells[x["mesh"]]["band"],
            -x["ha"],
            x["mesh"],
        )
    )
    assert len(codes) == 7 and original == cache()
    out = dict(
        rows=rows,
        cells=cells,
        pins=dict(sorted(pins.items())),
        rank=rank,
        excluded=skip,
        liveHa=source["totalHa"],
        bothHa=area(x["both"] for x in rank),
        scope=scope(set(codes)),
        control=dict(file=first, town=towns[first[:5]]["town"], **rehearsal[first]),
        restore="not run: gate closed",
        census="not run: gate closed",
        downloads=0,
        searches=0,
        verdicts=0,
    )
    (DOC / "snowrecon_r179.json").write_text(
        json.dumps(
            inp.stamped(inp.R179, out),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )
    print(
        len(rows),
        len(cells),
        len(pins),
        out["bothHa"],
        sum(bool(v["view"]) for v in cells.values()),
    )
    for r in rank:
        print(r["code"], r["town"], r["ha"], r["both"], r["weighted"])


if __name__ == "__main__":
    build()
