from control116 import *
from bs4 import BeautifulSoup
import snowrecon_sale_title as sale
from snowrecon_top_leads import UT_CE, ce
from snowrecon_canopy109 import TCC
from maps112 import WEB
from urllib.parse import urljoin


def pages():
    out = []
    for kind, u in [
        ("sale", "https://www.landwatch.com/utah-land-for-sale/weber-county"),
        ("sale", "https://www.land.com/Weber-County-UT/all-land/"),
        ("sale", "https://www.landsearch.com/properties/weber-county-ut"),
        ("sale", "https://www.landandfarm.com/search/utah/weber-county-land-for-sale/"),
        ("county", "https://www.webercountyutah.gov/roads/"),
        ("forecast", "https://utahavalanchecenter.org/forecast/ogden"),
        ("patent", sale.GLO),
    ]:
        v = dict(kind=kind, url=u, day=str(date.today()))
        try:
            r = fetch(u)
            v["status"] = r.status_code
            if r.status_code == 200:
                html = BeautifulSoup(r.content, "html.parser")
                text = html.get_text(" ", strip=True)
                v.update(
                    chars=len(text),
                    id_hits=[
                        i
                        for i in triple
                        if re.search(i[:2] + "-?" + i[2:5] + "-?" + i[5:], text)
                    ],
                    snow_links=sum(
                        bool(re.search("snow|winter|plow", a.get_text(), re.I))
                        for a in html.select("a[href]")
                    ),
                    challenge=bool(
                        re.search(
                            "captcha|verify you are human|access denied", text, re.I
                        )
                    ),
                )
        except Exception as e:
            v.update(error=error(e))
        out.append(v)
        put("pages", out)


def zones(p):
    u = "https://api.avalanche.org/v2/public/products/map-layer"
    v = dict(url=u)
    try:
        fs = fetch(u).json()["features"]
        rows = []
        for f in fs:
            a = f["properties"]
            if "UAC" not in str(a.get("center_id")):
                continue
            q = transform(
                s.project(4326, 32612), sh.make_valid(sh.geometry.shape(f["geometry"]))
            )
            rows.append(
                dict(
                    zone=a.get("name"),
                    distance_m=p.distance(q),
                    area_m2=p.intersection(q).area,
                )
            )
        v.update(zones=rows, site_m2=p.area)
    except Exception as ex:
        v["error"] = error(ex)
    put("zones", v)


def layers(lots):
    p = sh.union_all(list(lots.values()))
    line = sh.LineString(prior("cards")[0]["stop"]["connector"])
    out = {}
    for k, u, where in [
        ("USFS", sale.FS, "UPPER(Name) LIKE '%EXCHANG%'"),
        ("BLM acquisition", sale.MLRS, "1=1"),
        ("BLM historic", sale.HIST, "1=1"),
        ("NCED", ce.NCED, "1=1"),
        ("UGRC", UT_CE, "1=1"),
        ("county agreements", DA, "1=1"),
        ("UDOT", prior("chosen-layers")["UDOT"]["url"], "1=1"),
        (
            "permit",
            "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer/1",
            "1=1",
        ),
        ("footprints", fl.MS, "1=1"),
    ]:
        u = u.removesuffix("/query")
        v = out[k] = dict(url=u)
        try:
            oid = next(
                f["name"]
                for f in fetch(u, params={"f": "json"}).json()["fields"]
                if f["type"] == "esriFieldTypeOID"
            )
            fs = shapes(
                u,
                p.buffer(60000) if k == "permit" else p.union(line).buffer(30),
                oid,
                where,
            )
            q = sh.union_all([g for _, g in fs])
            v.update(
                features=len(fs),
                closest_m=None if q.is_empty else q.distance(p),
                lot_m2={i: g.intersection(q).area for i, g in lots.items()},
                connector_m=line.intersection(q).length,
            )
            write(W / ("layer-" + k), q.wkb_hex)
        except Exception as ex:
            v.update(error=error(ex))
        put("layers", out)


def trees(p):
    box = p.buffer(100).bounds
    params = dict(
        bbox=",".join(map(str, box)),
        bboxSR=32612,
        imageSR=32612,
        size=",".join(str(round((box[i + 2] - box[i]) / 30)) for i in (0, 1)),
        format="tiff",
        pixelType="U8",
        interpolation="RSP_NearestNeighbor",
        time="1719792000000",
        renderingRule=json.dumps(dict(rasterFunction="None")),
        f="image",
    )
    v = dict(source=TCC, time=params["time"])
    try:
        blob = fetch(TCC + "/exportImage", params=params).content
        v["available"] = blob[:2] in (b"II", b"MM")
        if v["available"]:
            (W / "tree.tif").write_bytes(blob)
    except Exception as e:
        v["error"] = error(e)
    put("tree", v)


if __name__ == "__main__":
    lots = {i: sh.from_wkb(read(W / "kept")[i]) for i in triple}
    p = sh.union_all(list(lots.values()))
    with patch.object(edges.requests, "request", guard), ThreadPoolExecutor(3) as pool:
        for f in [
            pool.submit(pages),
            pool.submit(zones, p),
            pool.submit(trees, p),
            pool.submit(layers, lots),
        ]:
            f.result()
