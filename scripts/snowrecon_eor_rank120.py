"""Ranking only. Compare disjoint blocks before giving one block a second slot."""

from snowrecon_eor_native120 import *


def screen(code):
    assert read(D / "priority.json")
    sets = load("sets", code)
    groups = {k: g[0] for g in load("groups", code) for k in g}
    for i, r in enumerate(sets):
        r.update(code=code, id="-".join(r["lots"]), group=groups[r["lots"][0]])
        if r["status"] != "qualified":
            continue
        p = polygon(r)
        z = r["estimate"] = proxy(p)
        if z["status"] != "estimate":
            continue
        best = max(
            [
                s
                for s in sets[: i + 1]
                if set(s["lots"]) <= set(r["lots"])
                and "return_m" in s.get("estimate", {})
            ],
            key=lambda s: s["estimate"]["return_m"],
        )
        z.update(
            best_m=best["estimate"]["return_m"],
            best_lots=best["lots"],
            margin_m=z["max_m"] - r["fit"]["floor_m"],
            best_p90=best["estimate"]["r_p90"],
        )
        if i % 50 == 0:
            print(code, i, flush=True)
    save(D / ("sets" + code + ".json"), sets)


def ranking():
    rows = [
        r
        for k in COUNTIES
        for r in load("sets", k)
        if "best_m" in r.get("estimate", {})
    ]

    def score(r):
        z = r["estimate"]
        return (-min(z["margin_m"], 150), -z["best_m"], len(r["lots"]), r["id"])

    taken = set()
    order = []
    for r in sorted(rows, key=score):
        if r["group"] not in taken:
            order.append(r)
        taken.add(r["group"])
    order += sorted([r for r in rows if r not in order], key=score)
    save(D / "ranking.json", [x["id"] for x in order])
    for x in order[:15]:
        print(x["id"], x["estimate"]["margin_m"], x["estimate"]["best_p90"])
    return order


if __name__ == "__main__":
    for c in sys.argv[1:]:
        screen(c)


def shortlist():
    rows = ranking()[:15]
    box = sh.union_all([polygon(r).envelope for r in rows]).envelope
    bbox = transform(fs.ll, box.buffer(100)).bounds
    cache = W / "catalog"
    if not cache.exists():
        response = get(
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            "shortlist TNM",
            dict(
                bbox=",".join(map(str, bbox)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        )
        assert len(response["items"]) == response["total"]
        save(
            cache,
            [
                dict(
                    url=v["downloadURL"],
                    valid_metadata=v.get("validCellCount"),
                    bounds=v["boundingBox"],
                )
                for v in response["items"]
            ],
        )
    products = read(cache)
    print(len(products), products[:1], flush=True)
    for r in rows:
        area = transform(fs.ll, polygon(r).buffer(12))
        save(
            W / (r["id"] + ".tnm"),
            [
                v
                for v in products
                if area.intersects(
                    sh.box(*(v["bounds"][k] for k in ("minX", "minY", "maxX", "maxY")))
                )
            ],
        )
    run(rows, "native")


def fallback():
    import xml.etree.ElementTree as ET

    host = "https://prd-tnm.s3.amazonaws.com/"
    keys = []
    for project in [
        "NorthEastGaps_D24",
        "Malheur_A22",
        "UmatillaWallowaWhitman_B22",
        "UpperJohnDay_2020_A20",
        "SouthEast_D22",
        "UmatillaUnionMorrow_2021_D21",
        "Wallowa_2015",
        "DOGAMI_2017",
        "NRCSUSGS_2019_D19",
    ]:
        prefix = f"StagedProducts/Elevation/1m/Projects/OR_{project}/TIFF/USGS_1M_11_x"
        params = {"list-type": "2", "prefix": prefix}
        while True:
            root = ET.fromstring(get(host, "S3 index " + project, params))
            keys.extend(
                x.text for x in root.findall(".//{*}Key") if x.text.endswith(".tif")
            )
            more = root.find("{*}NextContinuationToken")
            if more is None:
                break
            params["continuation-token"] = more.text
    rows = ranking()[:15]
    for row in rows:
        p = transform(utm, polygon(row)).buffer(12)
        products = []
        for k in keys:
            x, y = map(int, re.search(r"_x(\d+)y(\d+)_", k).groups())
            if sh.box(
                x * 10000 - 6, (y - 1) * 10000 - 6, (x + 1) * 10000 + 6, y * 10000 + 6
            ).intersects(p):
                products.append(dict(url=host + k, valid_metadata=None))
        print(row["id"], [v["url"].split("/")[-1] for v in products], flush=True)
        save(W / (row["id"] + ".tnm"), products)
    run(rows, "native")
