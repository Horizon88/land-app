"""Run 83. Falsification study only. No forest gate reads these measurements."""

import argparse
from collections import defaultdict
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pyogrio.raw
import shapely as sh

import snowrecon_core as core
from snowrecon_inputs import MINYURIN, MINYURIN_SOURCES, ROOT, stamped
from snowrecon_japan import CACHE, LISTED, TABLE, N03

ZONES = {"03": ("後志", 2453), "04": ("胆振", 2454), "08": ("上川", 2454)}
TARGETS = set("ニセコ町 倶知安町 真狩村 喜茂別町 京極町 蘭越町 豊浦町 南富良野町".split())
WORK = Path(os.getenv("MINYURIN_CACHE", "/tmp/r83"))
A13 = CACHE / "A13-15_01_GML.zip"
OUT = ROOT / "docs/evidence/run83"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source(key):
    url, pin = MINYURIN_SOURCES[key]
    path = WORK / (key + ".zip" if key in ZONES else key)
    if not path.exists():
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", str(path)], check=True)
    if digest(path.read_bytes()) != pin:
        raise ValueError("source mismatch " + key)
    return zipfile.ZipFile(path)


def cells(z, n, columns):
    strings = ["".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    for _, row in ET.iterparse(z.open("xl/worksheets/sheet%d.xml" % n), events=("end",)):
        if not row.tag.endswith("}row"):
            continue
        out = {}
        for cell in row:
            col = cell.get("r", "").rstrip("0123456789")
            if col not in columns:
                continue
            v = cell.findtext("{*}v")
            if v:
                out[col] = strings[int(v)] if cell.get("t") == "s" else v
        yield out
        row.clear()


def official():
    result = {}
    for row in cells(source("stats.xlsx"), 11, "ACDLNO"):
        for a, b, c in ("ACD", "LNO"):
            town = "".join(row.get(a, "").split())
            if "".join(row.get(b, "").split()) == "道有林" and town.endswith(("村", "町", "市")):
                if town in result and town in TARGETS:
                    raise ValueError(town)
                result[town] = round(float(row[c]), 2)
    return result


def designated(row):
    return any(11 <= int(row.get(c, "0")) <= 27 for c in "IJKLMN")


def subunits(zone):
    z = source(zone)
    for ext in ("shp", "shx", "prj", "dbf"):
        (name,) = [n for n in z.namelist() if n.endswith("_s." + ext)]
        (WORK / (zone + "." + ext)).write_bytes(z.read(name))
    meta, _, wkb, (keys,) = pyogrio.raw.read(
        WORK / (zone + ".shp"), columns=["KEYCODE"], encoding="CP932"
    )
    if meta["crs"] != "EPSG:" + str(ZONES[zone][1]):
        raise ValueError("projection")
    (name,) = [
        n for n in z.namelist() if n.encode("cp437").decode("cp932").endswith("森林簿データ.xlsx")
    ]
    cols = "IJKLMN"
    rows = cells(zipfile.ZipFile(io.BytesIO(z.read(name))), 1, "A" + cols)
    head = next(rows)
    if head["A"] != "KEYCODE" or not all(head[c].startswith("森林種類") for c in cols):
        raise ValueError(head.keys())
    flags = {}
    for row in rows:
        if "A" in row:
            flags[row["A"]] = flags.get(row["A"], False) or designated(row)
    stats = dict(
        shapes=len(keys),
        unmatched_shapes=sum(k not in flags for k in keys),
        unmatched_keys=len(flags.keys() - set(keys)),
    )
    print(zone, stats, flush=True)
    return sh.STRtree(sh.from_wkb(wkb)), np.array([flags.get(k, False) for k in keys]), stats


def towns(region):
    groups = defaultdict(list)
    with zipfile.ZipFile(N03) as z:
        for f in json.loads(z.read("N03-20260101_01.geojson"))["features"]:
            p = f["properties"]
            if (p["N03_002"] or "").removesuffix("振興局").removesuffix("総合") == region and p[
                "N03_004"
            ]:
                groups[p["N03_004"]].append(sh.geometry.shape(f["geometry"]))
    return {k: sh.union_all(v) for k, v in groups.items()}


def layer(code, bounds):
    pieces = []
    for name in zipfile.ZipFile(A13).namelist():
        if name.endswith(code + ".shp"):
            raw = pyogrio.raw.read(
                "/vsizip/" + str(A13.resolve()) + "/" + name, columns=[], bbox=bounds
            )[2]
            pieces.extend(sh.get_parts(sh.from_wkb(raw)))
    return sh.STRtree(pieces)


def clean(parts):
    bad = ~sh.is_valid(parts)
    parts[bad] = sh.buffer(parts[bad], 0)
    return sh.union_all(parts)


def clip(tree, geo, mask, epsg):
    raw = tree.geometries[tree.query(geo)]
    # Window with margin before topology repair, then exact municipal clip.
    part = sh.clip_by_rect(raw, *geo.envelope.buffer(0.001).bounds)
    return clean(core.to_metres(part, epsg, 4612)).intersection(mask)


def uncovered(plan, inventory):
    return plan.difference(inventory.buffer(15))


def presence(listed, area, holes, largest):
    # Use the same 5 ha patch threshold to define coherent presence.
    return largest > 5 if listed else holes <= 0.01 * area and largest <= 5


def measure(zone):
    region, epsg = ZONES[zone]
    stats = official()
    tree, flags, join = subunits(zone)
    areas = towns(region)
    bounds = tuple(sh.total_bounds(list(areas.values())))
    plan, protection = [layer(c, bounds) for c in ("09", "10")]
    rows = []
    for town, geo in sorted(areas.items()):
        mask = core.to_metres(geo, epsg, 6668)
        idx = tree.query(mask.envelope.buffer(20), predicate="intersects")
        private = clean(tree.geometries[idx])
        hoan = clean(tree.geometries[idx[flags[idx]]]).intersection(mask)
        a = clip(plan, geo, mask, epsg)
        b = clip(protection, geo, mask, epsg)
        holes = uncovered(a, private)
        patches = [p for p in sh.get_parts(holes) if p.area > 0]
        largest = max((p.area for p in patches), default=0) / 1e4
        listed = (region, town) in LISTED
        ha = holes.area / 1e4
        official_ha = stats[town]
        ratio = ha / official_ha if official_ha else None
        both = hoan.intersection(b).area
        row = dict(
            zone=zone,
            town=town,
            listed=listed,
            plan_ha=a.area / 1e4,
            subunit_ha=private.intersection(mask).area / 1e4,
            h_ha=ha,
            largest_ha=largest,
            patches=len(patches),
            patch_sha256=digest(sh.normalize(holes).wkb),
            official_ha=official_ha,
            ratio=ratio,
            test_a=presence(listed, a.area / 1e4, ha, largest),
            test_b=(ratio is not None and 0.8 <= ratio <= 1.2) if town in TARGETS else None,
            code_ha=hoan.area / 1e4,
            a13_10_ha=b.area / 1e4,
            both_ha=both / 1e4,
        )
        print(town, round(ha, 2), round(largest, 2), row["test_a"], row["test_b"], flush=True)
        (WORK / (town + ".wkb")).write_bytes(holes.wkb)
        rows.append({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
    (WORK / (zone + ".json")).write_text(json.dumps(dict(join=join, rows=rows), ensure_ascii=False))


def results(rows):
    if {r["town"] for r in rows if r["test_b"] is not None} != TARGETS or not all(
        r["listed"] for r in rows if r["town"] in TARGETS
    ):
        raise ValueError("incomplete area controls")
    return dict(
        test_a=all(r["test_a"] for r in rows),
        test_b=all(r["test_b"] for r in rows if r["town"] in TARGETS),
        code_ha=sum(r["code_ha"] for r in rows),
        a13_10_ha=sum(r["a13_10_ha"] for r in rows),
        both_ha=sum(r["both_ha"] for r in rows),
    )


def gap(row):
    holes = sh.from_wkb((WORK / (row["town"] + ".wkb")).read_bytes())
    if digest(sh.normalize(holes).wkb) != row["patch_sha256"]:
        raise ValueError("patch mismatch")
    return holes


def aerial(row):
    from PIL import Image, ImageDraw
    from concurrent.futures import ThreadPoolExecutor
    from snowrecon_aerial import gsi_tile

    epsg = ZONES[row["zone"]][1]
    geom = max(sh.get_parts(gap(row)), key=lambda g: g.area)
    # Fit the full largest patch with a margin around its bounding box.
    world = core.from_metres(geom, epsg)
    west, south, east, north = world.bounds
    for zoom in range(17, 8, -1):
        x, y = core.tile_xy(north, west, zoom)
        xx, yy = core.tile_xy(south, east, zoom)
        if max(xx - x, yy - y) < 3.4:
            break
    left, top = round((x + xx) * 128) - 512, round((y + yy) * 128) - 512
    coords = [
        (i, j)
        for i in range(left // 256, (left + 1023) // 256 + 1)
        for j in range(top // 256, (top + 1023) // 256 + 1)
    ]
    image = Image.new("RGB", (1024, 1024))
    with ThreadPoolExecutor(6) as pool:
        for (i, j), tile in zip(coords, pool.map(lambda ij: gsi_tile(zoom, *ij), coords)):
            if tile is None:
                raise ValueError(("GSI tile unavailable", zoom, i, j))
            image.paste(tile, (i * 256 - left, j * 256 - top))
    mask = Image.new("L", image.size)
    draw = ImageDraw.Draw(mask)
    for ring in (world.exterior, *world.interiors):
        points = [
            (x * 256 - left, y * 256 - top)
            for x, y in (core.tile_xy(lat, lon, zoom) for lon, lat in ring.coords)
        ]
        draw.polygon(points, fill=77 if ring == world.exterior else 0, outline=255, width=3)
    image.paste((255, 200, 34), mask=mask)
    image.save(OUT / (row["town"] + ".jpg"), quality=81)


def registry_only(rows, plots, policy):
    """Batch complete, XML-replayed assemblies held only by the registry gate."""
    from snowrecon_batch import verify_archive
    from snowrecon_inputs import parcel_refs, ready

    eligible = {r["town"]: r for r in rows if r["listed"] and r["town"] in TARGETS}
    archives = defaultdict(list)
    for pid, plot in plots.items():
        town = plot["municipality"]
        if town not in eligible or plot.get("handoff_lane") != "verify-doyu":
            continue
        if (
            plot.get("base_clear") != "unverified"
            or plot.get("terrain_basis") != "dem1a"
            or plot.get("kokuyu_pct", 0) != 0
            or plot.get("hoan_pct", 0) != 0
        ):
            continue
        # Counterfactual only. Leave the underlying assembly and policy untouched.
        if not ready(dict(plot, handoff_lane=None, base_clear=True), policy):
            continue
        if not parcel_refs(plot) or len(parcel_refs(plot)) != len(plot["parcel_geometries"]):
            raise ValueError("incomplete parcel assembly")
        archives[plot["chiban_source"]].append((pid, plot))

    packet = []
    for archive, group in archives.items():
        verify_archive((archive, [plot for _, plot in group]))
        for pid, plot in group:
            row = eligible[plot["municipality"]]
            # HB summaries can omit percentages. Check the complete MOJ
            # surface directly against both authoritative veto layers.
            outline = sh.union_all([sh.geometry.shape(g) for g in plot["parcel_geometries"]])
            epsg = ZONES[row["zone"]][1]
            mask = core.to_metres(outline, epsg, 6668)
            if any(
                clip(layer(code, outline.bounds), outline, mask, epsg).area > 0 for code in ("08", "10")
            ):
                continue
            holes = gap(row)
            for ref, geom in zip(parcel_refs(plot), plot["parcel_geometries"]):
                lot = core.to_metres(sh.geometry.shape(geom), ZONES[row["zone"]][1], 6668)
                packet.append(
                    [
                        pid,
                        row["town"],
                        ref["所在"],
                        ref["地番"],
                        round(lot.intersection(holes).area, 2),
                        "unverified",
                    ]
                )
    return packet


def lookup(rows):
    import csv
    from snowrecon_forest import registry_review
    from snowrecon_inputs import BATCH, cached_payload, load_policy

    batch = cached_payload(BATCH)
    policy = load_policy()
    packet = registry_only(rows, batch["plots"], policy)
    with (OUT / "registry.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["plot", "municipality", "所在", "地番", "h_overlap_m2", "status"])
        writer.writerows(packet)
    lead, lots = registry_review()
    (row,) = [r for r in rows if r["town"] == lead["town"] and r["listed"]]
    holes = gap(row)
    with (OUT / "conditional.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["municipality", "所在", "地番", "role", "h_overlap_m2", "status"])
        for role, key, geom, _ in lots:
            plot = core.to_metres(geom, ZONES[row["zone"]][1], 6668)
            writer.writerow(
                [
                    lead["town"],
                    *key,
                    role,
                    round(plot.intersection(holes).area, 2),
                    "unverified / graded policy pending",
                ]
            )
    return len(lots), len(packet)


def publish():
    OUT.mkdir(exist_ok=True, parents=True)
    zones = {z: json.loads((WORK / (z + ".json")).read_bytes()) for z in ZONES}
    rows = [r for z in zones.values() for r in z["rows"]]
    verdict = results(rows)
    print(verdict, flush=True)
    if verdict["test_a"] and verdict["test_b"]:
        raise ValueError("calibration changed, review before publishing")
    print("STOP: no eligibility preview. Registry checks only.", flush=True)
    count, registry = lookup(rows)
    photos = []
    for z in ZONES:
        for listed in (False, True):
            r = max(
                (
                    r
                    for r in rows
                    if r["zone"] == z and ((r["town"] in TARGETS) if listed else not r["listed"])
                ),
                key=lambda r: r["largest_ha"],
            )
            photos.append(r["town"])
            aerial(r)
    report = dict(
        rows=rows,
        joins={k: v["join"] for k, v in zones.items()},
        sources={k: v[1] for k, v in MINYURIN_SOURCES.items()},
        summary=verdict,
        photos=photos,
        conditional_lots=count,
        registry_lots=registry,
    )
    (ROOT / MINYURIN).write_text(
        json.dumps(stamped(MINYURIN, report), indent=2, ensure_ascii=False) + "\n"
    )
    page(report)


def main():
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibrate", required=True, action="store_true")
    parser.add_argument("--zones", choices=[",".join(ZONES)], required=True)
    parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    pins = json.loads((ROOT / "data/snowrecon_permits.json").read_bytes())["_sources"]
    if digest(N03.read_bytes()) != TABLE["n03"]["sha256"] or digest(A13.read_bytes()) != pins[A13.name]:
        raise ValueError("unreviewed N03 or A13")
    source("stats.xlsx").close()
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(measure, ZONES))
    publish()


def page(report):
    rows = report["rows"]
    summary = report["summary"]
    failures = sum(not r["test_a"] for r in rows if not r["listed"])
    controls = sum(not r["listed"] for r in rows)
    content = []
    for r in sorted(rows, key=lambda r: r["town"] not in TARGETS):
        fields = [ZONES[r["zone"]][0], r["town"], "yes" if r["listed"] else "no"]
        fields.extend(
            f"{r[k]:,.2f}" for k in ("plan_ha", "subunit_ha", "h_ha", "largest_ha", "official_ha")
        )
        fields.extend(
            [
                "—" if r["ratio"] is None else f"{r['ratio']:.3f}",
                "pass" if r["test_a"] else "fail",
                "—" if r["test_b"] is None else "pass" if r["test_b"] else "fail",
            ]
        )
        fields.extend(f"{r[k]:,.2f}" for k in ("code_ha", "a13_10_ha", "both_ha"))
        content.append("<tr>" + "".join(f"<td>{v}</td>" for v in fields) + "</tr>")
    pics = []
    for town in report["photos"]:
        r = next(r for r in rows if r["town"] == town)
        pics.append(
            f"""<figure><img src="{town}.jpg" alt="Largest gap in {town}" loading="lazy">
  <figcaption>{town} · {'listed' if r['listed'] else 'unlisted'} · {r['largest_ha']:,.2f} ha</figcaption></figure>"""
        )
    (OUT / "index.html").write_text(
        f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hokkaido forest coverage · Run 83</title>
<style>
body{{font:16px/1.55 system-ui;color:#142e35;background:#f5f7f5;margin:auto;max-width:1140px;padding:4vw}}
h1{{line-height:1.12;font-size:clamp(2rem,5vw,3.6rem);max-width:20em}}p{{max-width:72ch}}a{{color:#086259}}
section{{overflow:auto;max-height:65vh}}table{{border-spacing:0;font-size:14px;background:white;white-space:nowrap}}
td,th{{padding:8px;text-align:right;border-bottom:1px solid #dee9e8}}th{{background:#13443f;color:white;position:sticky;top:0}}
td:nth-child(2){{position:sticky;left:0;background:#e3efeb}}article{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:1em}}
figure{{margin:0}}img{{width:100%;aspect-ratio:1}}figcaption{{font-weight:600}}
</style>
<a href="../../index.html#snowrecon-hokkaido-batch">← SnowRecon</a> / RUN 83
<h1>Keep the 道有林 registry check</h1>
<p>2014 民有林 coverage leaves large gaps even in towns without prefectural forest. No new basis or preview plots. The existing policy stays in force.</p>
<h2>道有林 check only</h2>
<p><a href="registry.csv">Current HB packet</a> · {report['registry_lots']} lots needing just this check. The <a href="conditional.csv">conditional 蘭越町 packet</a> contains {report['conditional_lots']} complete 2026 MOJ lots. Graded return approval is also pending. A zero overlap cannot clear a lot. Keep registry replies private.</p>
<h2>Calibration · hectares</h2>
<p>H is the part of unsimplified A13-15 layer 09 outside the local 2014 union expanded by 15 m. Measurements use 2026 N03 boundaries and each region’s projected CRS.</p>
<p><b>A · Failed.</b> {failures} of {controls} unlisted towns exceeded 1% of layer 09 or had a gap over 5 ha. Listed towns require a patch over 5 ha.
<b>B · {'Passed' if summary['test_b'] else 'Failed'}.</b> Compare H / official 道有林 area on 1 April 2025 to 0.80–1.20 for the first eight towns. A dash means zero denominator or outside test scope.</p>
<p><b>C · Designation overlap.</b> {summary['both_ha']/summary['code_ha']:.1%} of coded area (11–27) overlaps A13 layer 10. Layer 10 includes land outside the inventory and remains authoritative.</p>
<section tabindex="0"><table><thead><tr>{''.join('<th>'+k+'</th>' for k in ['Region','Town','Listed','09','2014','H','Max H','Official','Ratio','A','B','Codes','10','Both'])}</tr></thead>
<tbody>{''.join(content)}</tbody></table></section>
<h2>Largest gaps</h2>
<p>Gold marks the largest patch among unlisted towns and among the eight targets in each region. North is up. Scale varies by patch.</p>
<article>{''.join(pics)}</article>
<p>Modified from <a href="https://maps.gsi.go.jp/development/ichiran.html">GSI seamless photos</a>, MLIT A13 and N03, and
<a href="https://www.geospatial.jp/ckan/dataset/2014minyurinshp">北海道水産林務部 民有林小班区画及び森林資源データ (2014)</a> (CC BY).
<a href="https://www.pref.hokkaido.lg.jp/sr/sum/kcs/rin-toukei/06rtk.html">北海道林業統計, table 7</a>.</p></html>
"""
    )

    from snowrecon_dossiers import install
    install(OUT / "index.html")


if __name__ == "__main__":
    main()
