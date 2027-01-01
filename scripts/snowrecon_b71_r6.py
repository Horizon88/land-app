"""Former ski area survey. No cadastral network client."""

from pathlib import Path
import gzip, hashlib, json, shutil, os
from snowrecon_b71_r6_scope import digest, SCOPE

T = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/b71r6"))
T.mkdir(exist_ok=True)


def read(p):
    return json.loads(Path(p).read_bytes())


def write(p, d):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


def guard():
    if shutil.disk_usage(T).free < 5.1 * 1024**3:
        raise RuntimeError("disk reserve")


def fetch():
    import requests

    for name in ("ski_areas", "lifts", "runs"):
        url = f"https://tiles.openskimap.org/geojson/{name}.geojson"
        p = T / name
        if p.with_suffix(".pin").exists():
            continue
        for attempt in range(2):
            guard()
            try:
                with requests.get(url, stream=True, timeout=90) as r:
                    if r.status_code in (401, 403):
                        raise PermissionError(url)
                    r.raise_for_status()
                    h = hashlib.sha256()
                    with gzip.open(p, "wb", compresslevel=2) as f:
                        for b in r.iter_content(262144):
                            guard()
                            f.write(b)
                            h.update(b)
                    pin = dict(
                        url=url,
                        date=r.headers.get("Date"),
                        modified=r.headers.get("Last-Modified"),
                        sha256=h.hexdigest(),
                    )
                    write(p.with_suffix(".pin"), pin)
                    print(pin, flush=True)
                    break
            except requests.RequestException:
                if attempt:
                    raise


import shapely as sh
from collections import Counter, defaultdict
from pyproj import Geod

GEOD = Geod(ellps="WGS84")


def stream(name):
    h = hashlib.sha256()
    with gzip.open(T / name) as f:
        for line in f:
            h.update(line)
            if not line.startswith(b'{"geometry"'):
                continue
            if name == "ski_areas" or b'"JP-' in line or b'"JP"' in line:
                yield json.loads(line.strip().rstrip(b","))
    assert h.hexdigest() == read(T / (name + ".pin"))["sha256"]


def inventory(runs=True):
    areas = {}
    for f in stream("ski_areas"):
        p = f["properties"]
        codes = [
            z["iso3166_2"][-2:] for z in p["places"] if (z.get("iso3166_2") or "").startswith("JP-")
        ]
        g = sh.geometry.shape(f["geometry"])
        if not codes:
            if 130.8 < g.centroid.x < 146 and 33.4 < g.centroid.y < 46:
                print("check", p["name"], g.centroid)
            continue
        areas[p["id"]] = dict(
            id=p["id"],
            name=p["name"],
            pref=codes[0],
            point=list(g.centroid.coords[0])[:2],
            status=p["status"],
            lifts=[],
            runs=[],
            geometry=f["geometry"],
            sites=p["websites"],
        )
    for name in ["lifts", "runs"] if runs else ["lifts"]:
        for f in stream(name):
            p = f["properties"]
            for ref in p["skiAreas"]:
                id = ref["properties"]["id"]
                if id not in areas:
                    continue
                x = areas[id]
                if name == "runs" and not selected(x):
                    continue
                g = sh.geometry.shape(f["geometry"])
                item = dict(
                    id=p["id"],
                    status=p.get("status"),
                    metres=GEOD.geometry_length(g) if g.geom_type == "LineString" else None,
                    geometry=f["geometry"],
                )
                if name == "lifts" and g.geom_type == "LineString" and g.has_z:
                    a, b = g.coords[0], g.coords[-1]
                    item.update(
                        vertical=abs(a[2] - b[2]), bottom=list(min((a, b), key=lambda row: row[2]))
                    )
                x[name].append(item)
    write(T / ("all" if runs else "partial"), list(areas.values()))
    print(Counter(x["pref"] for x in areas.values() if selected(x)))


def selected(x):
    return x["status"] in ("abandoned", "disused") or {l["status"] for l in x["lifts"]} == {"disused"}


def retrieve(url, p):
    import requests

    for attempt in range(2):
        guard()
        try:
            with requests.get(url, timeout=35, stream=True) as r:
                if r.status_code in (401, 403):
                    raise PermissionError(url)
                r.raise_for_status()
                with p.open("wb") as f:
                    for b in r.iter_content(262144):
                        guard()
                        f.write(b)
                return
        except requests.RequestException:
            if attempt:
                raise


def municipalities(src="partial", dst="towns"):
    import zipfile, pyogrio.raw

    rows = [x for x in read(T / src) if selected(x) and x["pref"] <= "35"]
    result = {}
    pins = {}
    for pref in sorted({x["pref"] for x in rows}):
        name = f"N03-20260101_{pref}_GML.zip"
        url = "https://nlftp.mlit.go.jp/ksj/gml/data/N03/N03-2026/" + name
        root = Path.home() / ".cache/snowrecon"
        p = next(
            (
                d / name
                for d in [root / "closed", root / "preserved-pr197-scan/ci-home"]
                if (d / name).is_file()
            ),
            T / name,
        )
        if not p.exists():
            retrieve(url, p)
        pins[pref] = dict(url=url, sha256=digest(p.read_bytes()))
        with zipfile.ZipFile(p) as z:
            shp = next(k for k in z.namelist() if k.endswith(".shp"))
        info, _, wkb, cols = pyogrio.raw.read(
            "/vsizip/" + str(p.resolve()) + "/" + shp, columns=["N03_004", "N03_007"]
        )
        gs = sh.from_wkb(wkb)
        tree = sh.STRtree(gs)
        for x in rows:
            if x["pref"] != pref:
                continue
            g = sh.geometry.shape(x["geometry"])
            hits = tree.query(g, predicate="intersects")
            result[x["id"]] = {cols[1][i]: cols[0][i] for i in hits if cols[1][i]}
            if not result[x["id"]]:
                print("missing", x["name"])
        write(T / dst, dict(pins=pins, byId=result))
        print(pref, len(result), flush=True)
        if p.parent == T:
            p.unlink()


def verify():
    import snowrecon_honshu_closed as c

    pins = c.archives()
    pins.update(c.read(c.PINS)["moj"])
    for p in read("scripts/snowrecon_moj2026.json"):
        pins[Path(p["url"]).name[:5]] = p
    cache = {Path(p).name: Path(p) for p in (T / "zips").read_text().splitlines()}
    report = {}
    for code, v in sorted(pins.items()):
        name = Path(v["url"]).name
        p = cache.get(name)
        row = report[code] = dict(
            archive=name, sha256=v.get("sha256"), size=v.get("bytes"), status="not cached"
        )
        if not p or not v.get("sha256"):
            continue
        if not v.get("bytes"):
            row["status"] = "no pinned size"
            continue
        if p.stat().st_size != v["bytes"]:
            row["status"] = "size mismatch"
            continue
        with p.open("rb") as f:
            h = hashlib.sha256()
            for b in iter(lambda: f.read(1024**2), b""):
                h.update(b)
        row["status"] = "verified" if h.hexdigest() == v["sha256"] else "digest mismatch"
    write(T / "archive", report)
    print(Counter(v["status"] for v in report.values()))


def correction():
    # Two border points have a different municipality from their OSM place.
    d = read(T / "towns")
    for code, pref in [("3171e2fa", "29"), ("aba890b4", "15")]:
        x = next(v for v in read(T / "all") if v["id"].startswith(code))
        x["pref"] = pref
        write(T / "single", [x])
        municipalities("single", "repair")
        r = read(T / "repair")
        assert r["pins"][pref] == d["pins"][pref] and r["byId"][x["id"]]
        d["byId"].update(r["byId"])
    write(T / "fixed", d)


CENSUS = "docs/snowrecon_b71_r6_census.json"


def census():
    from xml.etree import ElementTree as ET
    from snowrecon_hok_b71_r2_measure import views, local

    a = read(T / "all")
    towns = read(T / "fixed")
    archives = read(T / "archive")
    search = read(T / "evidence")
    centres = read("docs/snowrecon_hok_b71_census.json")["centres"]
    records = []
    eyes = []
    decisions = {
        "Ashibetsu": (
            "operating or reopened",
            "press0",
            1,
            "Reopening reported after the 2017 closure. Operating lifts remain mapped.",
        ),
        "Iizuna Kogen": (
            "closed, evidenced",
            "press144",
            3,
            "The former ski site was repurposed for snow play.",
        ),
        "Snova Hashima": (
            "closed, evidenced",
            "press174",
            0,
            "Indoor slope closure announced due to declining use and ageing facilities.",
        ),
        "Kunimidake": (
            "closed, evidenced",
            "press180",
            0,
            "Regional press reports operations ended in 2019. Mapped lift tags conflict.",
        ),
        "Swiss Village": (
            "operating or reopened",
            "press186",
            37,
            "Reopening for sledding and snow play reported.",
        ),
        "Nasu Onsen": (
            "closed per OSM only",
            "press66",
            6,
            "Suspension reported. Permanent closure and club use unverified.",
        ),
        "Yanaba": (
            "closed, evidenced",
            "press156",
            0,
            "Railway reporting links station removal to closure.",
        ),
        "Akasawa": (
            "closed per OSM only",
            "press78",
            13,
            "Closure planned. Subsequent activity unconfirmed.",
        ),
    }
    for x in a:
        if not selected(x) or x["pref"] > "35":
            continue
        i = x["id"]
        x.pop("sites")
        x["towns"] = towns["byId"][i]
        assert x["towns"]
        x["osmPref"] = x["pref"]
        x["pref"] = next(iter(x["towns"]))[:2]
        x["sources"] = [k for k, v in search.items() if i in v["ids"]]
        assert x["sources"]
        x["classification"] = "closed per OSM only"
        x["note"] = "No confirmation of permanent closure or absence of club use."
        if x["status"] == "operating":
            x.update(
                classification="operating or reopened",
                note="OpenSkiMap area operating despite all lifts marked disused.",
            )
        for token, (label, k, j, note) in decisions.items():
            if token not in x["name"]:
                continue
            assert k in x["sources"]
            item = ET.parse(T / k).findall(".//item")[j]
            x.update(
                classification=label,
                note=note,
                citation=dict(
                    publisher=item.findtext("source"),
                    date=item.findtext("pubDate"),
                    link=item.findtext("link"),
                ),
            )
        x["conflicts"] = sum(v["status"] == "operating" for v in x["lifts"] + x["runs"])
        x["archives"] = {
            k: archives.get(k, dict(status="no manifest entry"))["status"] for k in x["towns"]
        }
        x["outcome"] = (
            "not a lead: resort or club land"
            if x["classification"] in ("operating or reopened", "club-run")
            else "queued" if "verified" in x["archives"].values() else "no archive (G空間 closed)"
        )
        x["distances"] = {k: GEOD.inv(*v, *x["point"])[2] / 1000 for k, v in centres.items()}
        x["band"] = (
            int(min(x["distances"].values()) // 10)
            if x["pref"] == "01"
            else 100 if x["pref"] in ("02", "03", "05") else 101
        )
        x["vertical"] = max((l["vertical"] for l in x["lifts"] if "vertical" in l), default=None)
        x["view"] = None
        if x["pref"] == "01" and x["vertical"] is not None:
            pt = max(x["lifts"], key=lambda l: l.get("vertical", -1))["bottom"]
            if 140 < pt[0] < 143 and 42 < pt[1] < 44:
                eyes.append(dict(id=i, base=list(local(sh.Point(pt[:2])).coords[0]), z=pt[2]))
        records.append(x)
    write(T / "triples", eyes)
    views()
    for v in read(T / "ranked"):
        next(x for x in records if x["id"] == v["id"])["view"] = v["view"]
    records.sort(
        key=lambda x: (x["band"], -(x["vertical"] or 0), not (x["view"] or {}).get("clear"), x["id"])
    )
    summary = {
        p: Counter(x["classification"] for x in records if x["pref"] == p)
        for p in sorted({x["pref"] for x in records})
    }
    ops = [
        dict(id=x["id"], name=x["name"], geometry=x["geometry"])
        for x in a
        if x["status"] == "operating" and x["pref"] <= "35"
    ]
    write(T / "ops", ops)
    data = dict(
        scope=digest(SCOPE.read_bytes()),
        sources=[read(T / (n + ".pin")) for n in ("ski_areas", "lifts", "runs")],
        boundaries=towns["pins"],
        archive=archives,
        search=search,
        summary=summary,
        seeds=records,
    )
    write(CENSUS, data)
    print(
        len(records),
        Counter(x["classification"] for x in records),
        Counter(x["outcome"] for x in records),
    )
