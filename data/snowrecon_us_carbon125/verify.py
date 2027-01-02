from public import *


def details():
    results = {}
    for k, url, fields in [
        ("nced", sources["nced"], "report_href,comments,esmthldr"),
        ("state", sources["wy0"] + "/0", "BASELINE,NOTES,DATE_,EASEMENT_H"),
        ("conservation", sources["wy2"] + "/0", "PROT_DATE"),
    ]:
        r = next(
            r
            for r, g in t.query(url, fields, t.shapes()["A"].bounds)
            if g.intersects(t.shapes()["A"])
        )
        results[k] = {}
        for field, v in r.items():
            s = str(v or "").strip()
            results[k][field] = dict(
                present=bool(s),
                web=s.startswith("http"),
                restriction_text=bool(re.search("ski|groom|recreation", s, re.I)),
            )
            if field in ["DATE_", "PROT_DATE"] and isinstance(v, int):
                results[k][field]["year"] = dt.datetime.fromtimestamp(
                    v / 1000, dt.timezone.utc
                ).year
    save(D / "documents.json", results)
    print(results)


def edw():
    area = t.shapes()["A"]
    base = "https://apps.fs.usda.gov/arcx/rest/services/"
    for k, url in [
        ("EDW", base + "EDW"),
        ("MVUM service", base + "EDW/EDW_MVUM_01/MapServer"),
        ("permit coverage", permit),
    ]:
        try:
            x = get(url, dict(f="json"), k, True).json()
            print(
                k,
                x.get("extent"),
                str(x.get("layers"))[:400],
                [
                    s
                    for s in x.get("services", [])
                    if re.search("MVUM|ski|OSV|permit", s["name"], re.I)
                ],
            )
        except Exception as e:
            print(k, type(e).__name__)


if __name__ == "__main__":
    details()
    check(
        {
            "county planning": "https://www.carboncountywy.gov/",
            "county plat": "https://www.carboncountywy.gov/sitemap.aspx",
            "county zoning": "https://www.carbonwy.com/Planning-Zoning",
            "county subdivision": "https://www.carbonwy.com/Subdivision-Regulations",
            "county snow": "https://www.carbonwy.com/Road-Bridge",
            "county alternative": "https://carboncountywy.gov/",
            "county code": "https://library.municode.com/wy/carbon_county/codes/code_of_ordinances",
            "BLM WY": "https://www.blm.gov/wyoming",
            "USFS exchange inventory": "https://www.fs.usda.gov/land/staff/lands_exchanges.shtml",
        }
    )
    edw()
