from ruby92 import *
import snowrecon_sale_title as sale
import diligence81 as d
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
import gzip, datetime


def records():
    urls = dict(
        glo=sale.GLO,
        county="https://www.elkocountynv.net/departments/roads/index.php",
        ndot="https://www.dot.nv.gov/travel-info/maps/county-maps",
        mvum="https://data.fs.usda.gov/geodata/edw/edw_resources/shp/S_USA.MVUMRoad.zip",
        zone="https://elko-search.gsacorp.io/parcel/" + key.split("|")[-1].zfill(9),
        planning="https://www.elkocountynv.net/departments/planning_and_zoning/index.php",
    )

    def check(k):
        try:
            v = edges.get(
                urls[k],
                **({"headers": {"Range": "bytes=0-1023"}} if k == "mvum" else {})
            )
            row = dict(http=v.status_code)
            if k == "zone":
                soup = BeautifulSoup(v.content, "html.parser")
                fields = [
                    e.get_text(strip=True)
                    for e in soup.select("th")
                    if "zon" in e.get_text(strip=True).lower()
                ]
                row["zoning_field"] = bool(fields)
            if k == "mvum":
                row["zip"] = v.content.startswith(b"PK")
        except Exception as e:
            row = dict(error=status(e))
        return dict(row, host=urlsplit(urls[k]).hostname)

    with ThreadPoolExecutor(4) as pool:
        pages = dict(zip(urls, pool.map(check, urls)))
    write(W / "pages", pages)


def listings():
    hist = read("data/history.json")
    out = {}
    proj = project(4326, 32611)
    for f in sale.listing_sources():
        if not Path(f).exists():
            continue
        rows = read(f)
        for r in rows:
            if r.get("cf") != "USA":
                continue
            u = r.get("u", "")
            host = urlsplit(u).hostname
            if not host or "google.com" in host:
                continue
            v = out.setdefault(host, dict(last_seen="", rows=0, within250=0, exact=0))
            v["rows"] += 1
            v["last_seen"] = max(v["last_seen"], hist.get(u, {}).get("last_seen") or "")
            if str(r.get("parcel_id", "")).replace("-", "").lstrip("0") == "6510019":
                v["exact"] += 1
            try:
                a, b = float(r["lon"]), float(r["lat"])
                if (
                    -116 < a < -115
                    and 40 < b < 41
                    and p.distance(sh.Point(proj(a, b))) <= 250
                ):
                    v["within250"] += 1
            except (TypeError, KeyError, ValueError):
                pass
    write(
        W / "sale",
        dict(
            day=datetime.date.today().isoformat(),
            rows=sum(v["rows"] for v in out.values()),
            within250=sum(v["within250"] for v in out.values()),
            exact=sum(v["exact"] for v in out.values()),
            sources={
                k: v
                for k, v in out.items()
                if k.endswith("redfin.com") or v["within250"]
            },
        ),
    )


def title():
    t = d.u.t
    g = sh.geometry.shape(site["outline"])
    q = W / "queries"
    q.mkdir(exist_ok=True)
    args = {
        "plss": (sale.PLSS, "FRSTDIVID"),
        "row": (d.u.top.rights.MAPS["row"][0], "OBJECTID"),
        "mvum": (
            "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_01/MapServer/1",
            "OBJECTID",
        ),
    }
    with patch.object(d.u.mt.requests, "get", d.get):
        out = {}
        for k, (url, field) in args.items():
            doc = t.query(q, url, field, g.bounds)
            out[k] = dict(
                host=urlsplit(url).hostname,
                hits=(
                    None
                    if doc.get("error")
                    else sum(geom.intersects(g) for geom, _ in t.features(doc))
                ),
                error=doc.get("error"),
            )
        write(W / "land", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        records()
        title()
        listings()
