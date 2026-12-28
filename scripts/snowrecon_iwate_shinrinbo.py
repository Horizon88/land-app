"""Run 85. Measure Iwate register coverage before any Honshu land screening."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import unicodedata
import zipfile

import numpy as np
import pyogrio.raw
import shapely as sh

import snowrecon_inputs as inputs
import snowrecon_parcels_src as src
import snowrecon_tohoku as t
from snowrecon_batch import core, read

CACHE = Path(os.environ.get("SNOWRECON_IWATE_CACHE", "/tmp/snowrecon-iwate"))
MANIFEST = "scripts/snowrecon_moj2026.json"
TERMS = ("terms.pdf", "pdl", "_open_code.docx")


def fetch(name, pin):
    path = CACHE / name
    if not path.exists():
        raw = subprocess.check_output(["curl", "-fsSL", "--retry", "2", pin["url"]])
        if hashlib.sha256(raw).hexdigest() != pin["sha256"]:
            raise ValueError("changed source " + name)
        path.write_bytes(raw)
    if hashlib.sha256(path.read_bytes()).hexdigest() != pin["sha256"]:
        raise ValueError("unverified source " + name)
    return path


def key(place, number):
    place, number = [unicodedata.normalize("NFKC", s).strip() for s in (place, number)]
    place = re.sub("^大字", "", place)
    number = re.sub("[の‐−ー]", "-", number)
    if place and re.fullmatch(r"[0-9]+(?:-[0-9]+)*", number):
        return place, number


def flags(parts):
    """Iwate §§6, 31. Sharing records describe the contract type only."""
    pref = hoan = False
    for forest, land, contract, h1, h2 in parts:
        if (any(v and not re.fullmatch("0[1-9]|1[0-5]", v) for v in (forest, land))
                or contract not in ("", "1", "2")
                or any(v and not re.fullmatch("1[1-9]|2[0-7]", v) for v in (h1, h2))):
            raise ValueError("unrecognised register code")
        pref |= bool({forest, land} & {"04", "13"})
        hoan |= bool(h1 or h2)
    return pref, hoan


def disposition(pref, hoan, restricted, outside, explained):
    """Only applicable after independent municipal and spatial validation."""
    if pref or hoan or restricted:
        return "blocked"
    return "clear" if outside or explained else "registry"


def enough(joined, total):
    return 0 < total and 9 * total <= 10 * joined <= 10 * total


def register(path):
    index = defaultdict(list)
    with path.open("rb") as raw:
        encoding = "utf-8-sig" if raw.peek(3).startswith(b"\xef\xbb\xbf") else "cp932"
        for r in csv.DictReader(io.TextIOWrapper(raw, encoding=encoding)):
            # Each cell can name a separate lot, including its own branch number.
            keys = {key(r["大字（漢字）"], n) for j in "１２３"
                    for n in unicodedata.normalize("NFKC", r["地番＿"+j]).split(",")}
            fields = (r[k].strip() for k in ("森林所有形態", "土地所有形態", "分収林", "保安林＿１", "保安林＿２"))
            evidence = (*flags([fields]), (int(r["林班"]), int(r["小班"])))
            for ref in keys - {None}:
                index[ref].append(evidence)
    return index


def census(pin):
    name = Path(pin["url"]).name
    path = fetch(name, pin)
    total = public = 0
    lots = []
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():
            if not member.lower().endswith(".zip"):
                continue
            with zipfile.ZipFile(io.BytesIO(archive.read(member))) as unit:
                for sheet in unit.namelist():
                    if not sheet.lower().endswith(".xml"):
                        continue
                    xml = unit.read(sheet)
                    count = xml.count("<筆 ".encode())
                    total += count
                    crs = re.search("<座標系>(.*?)</座標系>".encode(), xml)[1].decode()
                    if crs == "任意座標系":
                        continue
                    if not re.fullmatch(r"公共座標\d+系", crs):
                        raise ValueError("unknown coordinate system")
                    public += count
                    lots.extend((g, r["所在"], r["地番"]) for g, r in src.polygons(io.BytesIO(xml), labels=True))
    if not total or len(lots) != public:
        raise ValueError("incomplete MOJ census")
    return name[:5], total, lots


def layer(pref, number):
    archive = t.checked(f"A13-15_{pref}_GML.zip")
    with zipfile.ZipFile(archive) as z:
        name, = [n for n in z.namelist() if n.endswith(number+".shp")]
    raw = pyogrio.raw.read(f"/vsizip/{archive.resolve()}/{name}", columns=[])[2]
    parts = sh.get_parts(sh.from_wkb(raw))
    sh.prepare(parts)
    return sh.STRtree(parts)


def intersects(tree, lots):
    # Use all intersections, including edges, in the municipal denominator.
    found = np.zeros(len(lots), bool)
    for start in range(0, len(lots), 2000):
        i, k = tree.query(lots[start:start+2000])
        hit = sh.intersects(tree.geometries[k], lots[start+i])
        found[start+i[hit]] = True
    return found


def overlap(path, sample):
    """Fraction of the whole lot covered by its linked 林班/小班 union in zone 10."""
    if not sample:
        return []
    encoding = "utf8" if path.stem in ("八幡平市", "葛巻町") else "cp932"
    meta, _, geoms, fields = pyogrio.raw.read(f"/vsizip/{path.resolve()}", encoding=encoding,
                                           columns=["林班", "小班"])
    columns = dict(zip(meta["fields"], fields))
    needed = set().union(*(refs for _, refs in sample))
    blocks = defaultdict(list)
    for x, y, raw in zip(columns["林班"], columns["小班"], geoms):
        ref = int(x), int(y)
        if ref in needed:
            blocks[ref].append(sh.from_wkb(raw).buffer(0))
    scores = []
    for g, refs in sample:
        lot = core.to_metres(g, 6678)
        union = sh.union_all([part for k in sorted(refs) for part in blocks[k]])
        scores.append(lot.intersection(union).area / lot.area)
    return scores


def leads():
    cards = read("data/snowrecon_decks.json")["cards"]
    ids = {r["snowrecon_id"] for r in cards if r["deck"] == "honshu" and r["morioka_km"] <= 80}
    return {f["properties"]["id"]: sh.geometry.shape(f["geometry"])
            for f in read(inputs.PLOTS)["features"] if f["properties"]["id"] in ids}


def overlay(g, national, protected, rows):
    # Display unclassified public geometry only. Never release a failed join.
    features = []
    for kind, tree in (("08", national), ("10", protected)):
        for i in sorted(tree.query(g)):
            part = sh.clip_by_rect(tree.geometries[i], *g.bounds).buffer(0).intersection(g)
            if part.area:
                features.append(dict(kind=kind, geometry=sh.geometry.mapping(part)))
    for lot, _, number in rows:
        if lot.intersects(g) and re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", number):
            features.append(dict(kind="lot", geometry=sh.geometry.mapping(lot), 地番=number))
    return features


def snow(boundary, lots):
    cells = t.snow_cells(boundary)
    depth = t.climate.load_mesh(set(cells), t.climate.mesh()["sha256"])
    fit = read("data/snowrecon_snowline.json")["regions"]["Tohoku"]
    out = {}
    tree = sh.STRtree(lots)
    for version, threshold in [("v1", fit["mesh_cm_star"]), ("v2", fit["floor_v2"]["threshold"])]:
        passing = [g for code,g in cells.items() if depth[code] >= threshold]
        out[version] = dict(cells=len(passing), lots=len(set(tree.query(passing, predicate="intersects")[1]))
                            if passing else 0)
    return out


def measure(rows, boundary, name, sources, forest, protected):
    lots = np.array([g for g, _, _ in rows])
    snow_counts = snow(boundary, lots)
    index = register(fetch(name+".csv", sources[name+".csv"]))
    plan = intersects(forest, lots)
    hoan = intersects(protected, lots)
    refs = [key(place, number) for _, place, number in rows]
    counts = Counter(refs)
    joined = agreement = 0
    sample = []
    for i in np.flatnonzero(plan):
        ref = refs[i]
        if ref not in index or counts[ref] != 1:
            continue
        matches = index[ref]
        joined += 1
        agreement += int(any(h for _, h, _ in matches) == hoan[i])
        digest = hashlib.sha256(sh.to_wkb(sh.normalize(lots[i]), byte_order=1)).hexdigest()
        sample.append((digest, lots[i], {k for _, _, k in matches}))
    selected = [(g, keys) for _,g,keys in sorted(sample, key=lambda s:s[0])[:20]]
    scores = overlap(fetch(name+".zip", sources[name+".zip"]), selected)
    return dict(snow=snow_counts, plan=int(plan.sum()), joined=joined, agreement=agreement,
                sample=len(scores), overlap=sum(s >= .5 for s in scores))


def build():
    sources = read(inputs.IWATE_SOURCES)
    if CACHE.resolve().is_relative_to(inputs.ROOT.resolve()):
        raise ValueError("use an external cache")
    CACHE.mkdir(parents=True, exist_ok=True)
    for name in TERMS:
        fetch(name, sources[name])
    pins = [p for p in read(MANIFEST) if Path(p["url"]).name.startswith("03")]
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = pool.map(census, pins)
        return screen(results, sources)


def screen(results, sources):
    boundaries = {}
    with zipfile.ZipFile(t.checked("N03_03.zip")) as z:
        units = json.loads(z.read("N03-20260101_03.geojson"))["features"]
    for f in units:
        p = f["properties"]
        boundaries.setdefault(p["N03_007"], (p["N03_004"], []))[1].append(sh.make_valid(sh.geometry.shape(f["geometry"])))
    forest, protected = layer("03", "09"), layer("03", "10")
    towns, sites = {}, {}
    for code, total, rows in results:
        name, parts = boundaries[code]
        boundary = sh.union_all(parts)
        stem, = [Path(k).stem for k in sources if k.startswith(name) and k.endswith(".csv")]
        metrics = measure(rows, boundary, stem, sources, forest, protected)
        if enough(metrics["joined"], metrics["plan"]):
            raise ValueError("coverage changed, review spatial validation before any use")
        towns[code] = dict(name=name, total=total, public=len(rows), **metrics)
        print(code, towns[code], flush=True)
        for pid, g in leads().items():
            if boundary.covers(g):
                sites[pid] = dict(code=code, features=overlay(g, layer("03","08"), protected, rows))
    for pid,g in leads().items():
        if pid not in sites:
            akita = {k:h for k,h in t.towns().items() if k.startswith("05") and h.covers(g)}
            code, = akita
            sites[pid] = dict(code=code, features=overlay(g, layer("05","08"), layer("05","10"), []))
    return towns, sites


def write(towns, sites):
    for path, product in [(inputs.IWATE, dict(towns=towns)),
                          (inputs.IWATE_MAP, dict(towns=towns, sites=sites))]:
        (inputs.ROOT / path).write_text(json.dumps(inputs.stamped(path, product), ensure_ascii=False,
                                                 allow_nan=False, separators=(",", ":"))+"\n")


def validate():
    towns = inputs.cached_payload(inputs.IWATE)["towns"]
    display = inputs.cached_payload(inputs.IWATE_MAP)
    shapes = leads()
    if display["towns"] != towns or display["sites"].keys() != shapes.keys():
        raise ValueError("Iwate coverage mismatch")
    expected = {Path(p["url"]).name[:5] for p in read(MANIFEST) if Path(p["url"]).name.startswith("03")}
    if expected != towns.keys():
        raise ValueError("incomplete municipality set")
    for r in towns.values():
        if not (0 <= r["agreement"] <= r["joined"] <= r["plan"] <= r["public"] <= r["total"]
                and 0 <= r["overlap"] <= r["sample"] == min(20, r["joined"])
                and not enough(r["joined"], r["plan"])):
            raise ValueError("invalid Iwate hold")
    for pid, site in display["sites"].items():
        for feature in site["features"]:
            g = sh.geometry.shape(feature["geometry"])
            if (g.is_empty or not g.is_valid or not g.intersects(shapes[pid])
                    or feature["kind"] not in ("lot", "08", "10")
                    or (feature["kind"] == "lot" and site["code"] not in towns)):
                raise ValueError("invalid site context")
    return display


def holds(ids):
    report = validate()
    for pid in ids:
        site = report["sites"][pid]
        town = report["towns"].get(site["code"])
        reason = (f'{town["name"]} {town["joined"]}/{town["plan"]} below 90%' if town
                  else "outside Iwate")
        print(pid, reason, "· verify via registry")
    print("No eligible municipalities. No terrain runs or new HB-H plots.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("licence", "codes", "join", "validate"):
        parser.add_argument("--"+arg, action="store_true")
    args = parser.parse_args()
    if args.join:
        if not (args.licence and args.codes and args.validate):
            parser.error("use --licence --codes --join --validate")
        write(*build())
    elif args.licence or args.codes:
        parser.error("source checks run together with --join --validate")
    if args.validate:
        holds(leads())
    else:
        parser.error("specify --validate")


if __name__ == "__main__":
    main()
