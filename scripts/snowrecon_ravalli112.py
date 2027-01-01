"""Ravalli 51 public evidence. Identities and page contents never leave memory."""

from pathlib import Path
import json, sys, hashlib
from datetime import datetime, timezone
from bs4 import BeautifulSoup
import snowrecon_mtaccess111 as access
import snowrecon_mtsite111 as site
from snowrecon_mtqueue111 import (
    D as prior,
    read,
    save,
    base,
    r,
    sh,
    edge,
    transform,
    patch,
    Q,
    shapes,
    b,
    f,
)

D = prior.parent / "report-ready/ravalli"
W = base.meter.ROOT / ".west/ravalli112"
ids = site.ids
p = sh.union_all(list(site.polys.values()))
xy, inv = site.approach.a.proj(32611)


def stage(name):
    with patch.multiple(access, D=D, W=W):
        return access.stage(name)


def clean(name):
    with patch.multiple(access, D=D, W=W):
        access.clean(name)


def get(label, url, params=None):
    blob = base.meter.fetch(label, url, params)
    print(label, r.log["requests"][-1].get("http"), flush=True)
    return blob


def search(q):
    raw = get(
        q, "https://www.arcgis.com/sharing/rest/search", dict(q=q, f="json", num=50)
    )
    return (
        [(v["title"], v["url"]) for v in json.loads(raw)["results"] if v.get("url")]
        if raw
        else []
    )


def control():
    with patch.multiple(site, D=D, stage=stage, clean=clean):
        site.resort()


def maps():
    local = Path.home() / ".cache/snowrecon"
    digest = read(r.idaho.b.OUT / "audit.json")["pins"]["ski_areas"]
    footprint = transform(xy, transform(edge.ll, p))
    out = {}
    for k in ["ski_areas", "lifts", "runs"]:
        path = (
            local / "openskimap" / (digest + ".geojson")
            if k == "ski_areas"
            else local / "honshu-retry" / (k + ".geojson")
        )
        distances = []
        sha = hashlib.sha256()
        with path.open("rb") as src:
            for line in src:
                sha.update(line)
                if not line.startswith(b'{"geometry"') or not any(
                    x in line for x in (b"-113.", b"-114.", b"-115.")
                ):
                    continue
                item = json.loads(line.rstrip(b",\r\n"))
                if (
                    item["properties"].get("status") != "operating"
                    or not item["geometry"]
                ):
                    continue
                g = sh.force_2d(sh.geometry.shape(item["geometry"]))
                if not g.intersects(sh.box(-115, 45, -113, 47)):
                    continue
                dist = footprint.distance(transform(xy, sh.make_valid(g)))
                distances.append(dist)
                if dist <= 25000:
                    print(k, dist, item["properties"].get("name"))
        out[k] = dict(
            sha256=sha.hexdigest(),
            within25=sum(d <= 25000 for d in distances),
            nearest_in_window_m=min(distances, default=None),
            url="https://tiles.openskimap.org/geojson/" + k + ".geojson",
        )
        print(out[k], flush=True)
    save(D / "ski.json", out)


def permits():
    stage("permits")
    for query in [
        '"ski" AND "special use" AND "forest service" type:"Feature Service"',
        '"special uses" AND "USFS" type:"Feature Service"',
        'Ravalli County roads type:"Feature Service"',
    ]:
        print(search(query)[:6])
    clean("permits")


county = "https://services2.arcgis.com/5nOJDDRnnsbCKWWP/arcgis/rest/services/"


def como():
    stage("como")
    ref = next(
        x
        for x in read(
            Path.home()
            / ".cache/snowrecon/openskimap"
            / (read(D / "ski.json")["ski_areas"]["sha256"] + ".geojson")
        )["features"]
        if x["properties"].get("name") == "Lake Como"
    )
    url = ref["properties"]["websites"][0]
    page = get("Nordic map", url)
    soup = BeautifulSoup(page or b"", "html.parser")
    print(
        soup.get_text(" ", strip=True)[:470],
        [x["href"] for x in soup.select("a[href]") if "map" in x["href"]][:5],
    )
    pt = ref["geometry"]["coordinates"]
    hits = get(
        "Nordic point",
        access.c.url,
        dict(
            geometry=",".join(map(str, pt)),
            geometryType="esriGeometryPoint",
            spatialRel="esriSpatialRelIntersects",
            inSR=4326,
            f="json",
            outFields="PARCELID,PropType",
            returnGeometry="false",
        ),
    )
    rows = json.loads(hits)["features"] if hits else []
    subject = access.lookup(ids[0])[0]
    controls = []
    for x in rows:
        a = x["attributes"]
        rec = access.lookup(a["PARCELID"])
        controls.append(
            dict(
                kind=a["PropType"],
                entity=rec[0][0] == subject[0] if rec and rec[0][0] else None,
                mail=rec[0][1] == subject[1] if rec and rec[0][1] else None,
            )
        )
    result = dict(
        point=pt,
        controls=controls,
        club=subject[0] == r.idaho.norm("Bitterroot Cross Country Ski Club"),
        url=url,
        page=bool(page),
    )
    print(result)
    save(D / "como.json", result)
    for k, url in [
        ("county", "Roads_Publicly_Maintained"),
        ("roads", "Roads"),
        ("MT", None),
    ]:
        u = county + url + "/FeatureServer/0" if url else r.c.maps()["mtlegacy"][0]
        raw = get(k, u, dict(f="json"))
        if raw:
            j = json.loads(raw)
            print(k, j.get("name"), [x["name"] for x in j.get("fields", [])][:55])
    print(search('owner:USFS AND "ski areas" type:"Feature Service"')[:3])
    clean("como")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
