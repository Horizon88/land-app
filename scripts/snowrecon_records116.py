"""County road inventory and public land management classes, without personal fields."""

from snowrecon_onward116 import *


def inspect():
    stage("county")
    out = {}
    for k, u, col in [
        ("public", base.a.b.STATE, "OWNER"),
        (
            "inventory",
            read(P / "approach/rights.json")["inventory"]["url"],
            "JURISDICT",
        ),
        (
            "maintenance",
            read(P / "approach/rights.json")["maintained"]["url"],
            "AGENCY",
        ),
    ]:
        route = lines()
        hits, info = layer(k, u, col, sh.union_all(route).buffer(0.0004).bounds)
        if hits is not None:
            values = {}
            for g, a in hits:
                label = (a[col] or "").strip().upper() or "unclassified"
                if k == "public":
                    if "FOREST" in label or label == "USFS":
                        label = "USFS"
                    elif "STATE" in label and "UNITED" not in label:
                        label = "state"
                    elif "BLM" in label:
                        label = "BLM"
                    else:
                        label = "public unknown"
                values.setdefault(label, []).append(transform(xy, g))
            info["coverage"] = {}
            for label, gs in values.items():
                g = sh.union_all(gs)
                cover = g if k == "public" else g.buffer(15)
                info["coverage"][label] = [
                    transform(xy, line).intersection(cover).length for line in route
                ]
            print(
                k,
                [(key, round(v[0], 3)) for key, v in info["coverage"].items()],
                flush=True,
            )
        out[k] = info
        save(D / "county.json", out)
    clean("county")


def sources():
    stage("sources")
    rec = {}
    for k, url in [
        ("Ravalli County", "https://ravallicounty.gov/"),
        ("MDT system", "https://www.mdt.mt.gov/publications/maps/functional.aspx"),
        (
            "MDT files",
            "https://www.mdt.mt.gov/other/webdata/external/Planning/county-maps/",
        ),
        ("Forest travel", "https://www.law.cornell.edu/cfr/text/36/261.13"),
        ("Forest designation", "https://www.law.cornell.edu/cfr/text/36/212.51"),
    ]:
        raw = fetch(k, url, rec)
        if raw:
            doc = BeautifulSoup(raw, "html.parser")
            print(
                " ".join(doc.stripped_strings)[:120],
                [
                    (x.get_text(strip=True)[:50], urljoin(url, x["href"]))
                    for x in doc.select("a[href]")
                    if re.search(
                        "road|ravalli|county map|functional|system map|county road",
                        str(x),
                        re.I,
                    )
                ][:8],
                flush=True,
            )
            if k.startswith("Forest"):
                print(" ".join(doc.stripped_strings)[100:920])
    save(D / "sources.json", rec)
    clean("sources")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
