"""Public rules, local maps and dated listing checks for MT-O19."""

from snowrecon_onward116 import *
from snowrecon_block115 import mapping


def check():
    stage("rules")
    rec = {}
    pages = [
        ("Snow designation", "https://www.law.cornell.edu/cfr/text/36/212.81"),
        ("Snow use", "https://www.law.cornell.edu/cfr/text/36/261.14"),
        (
            "MDT county directory",
            "https://www.mdt.mt.gov/other/webdata/external/Planning/maps/County/",
        ),
        ("County government", "https://ravalli.gov/"),
        ("County GIS", "https://ravalli.us/125/GIS"),
    ]
    pages.extend(
        (x["source"], x["url"]) for x in read(B / "pages.json") if x["http"] == 200
    )
    for k, url in pages:
        raw = fetch(k, url, rec)
        if not raw:
            continue
        doc = BeautifulSoup(raw, "html.parser")
        if k.startswith("Snow"):
            print(" ".join((doc.select_one("#content") or doc).stripped_strings)[:820])
            rec[k]["heading"] = doc.title.get_text().split("|")[0].strip()
        elif "listings" in k:
            rec[k].update(
                matches=[
                    name for name, key in mapping().items() if key.encode() in raw
                ],
                price_markers=doc.get_text().count("$"),
            )
        else:
            rec[k]["unserved"] = "Page Not Served" in doc.get_text()
            print(
                [
                    urljoin(url, x["href"])
                    for x in doc.select("a[href]")
                    if re.search("ravalli|road|transportation|maps", x.get_text(), re.I)
                ][:8]
            )
    save(D / "rules.json", rec)
    clean("rules")


def atlas():
    stage("atlas")
    data = []
    for q in [
        '"Ravalli" AND "road" type:PDF',
        '"Ravalli" AND "county roads"',
        '"Ravalli" AND "road" AND "record"',
        '"Montana" AND "road system" AND "MDT"',
        '"Bitterroot" AND "over-snow"',
        '"Lolo" AND "over-snow"',
        '"Montana" AND "ski" AND "permit boundary"',
    ]:
        url = "https://www.arcgis.com/sharing/rest/search"
        raw = retry(base.meter.fetch, "Map catalogue", url, dict(q=q, f="json", num=30))
        result = json.loads(raw or b"{}")
        hits = [
            x
            for x in result.get("results", [])
            if re.search("road|snow|permit", x["title"], re.I)
        ]
        print(q, [(x["title"][:72], x["id"]) for x in hits[:6]], flush=True)
        data.append(
            dict(
                q=q,
                time=now(),
                source=url,
                total=result.get("total"),
                examined=len(result.get("results", [])),
                matches=[x["id"] for x in hits],
            )
        )
    save(D / "atlas.json", data)
    clean("atlas")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
