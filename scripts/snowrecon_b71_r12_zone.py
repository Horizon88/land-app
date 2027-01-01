"""Intersect pinned official layers with the three whole Uonuma lots."""

from snowrecon_b71_r10_land import *
import fiona, zipfile


def zones(g, k="15225"):
    records = []
    for prefix, suffixes in {
        "A10": {11: "Park ordinary", 12: "Park special", 13: "Special protection"},
        "A13": {8: "National forest", 9: "Forest plan", 10: "Protection forest"},
        "A12": {5: "Agricultural region", 6: "Farmland"},
        "A09": {0: "Urban planning"},
        "A29": {0: "Use district"},
    }.items():
        city = prefix in ("A09", "A29")
        if city and k != "15225":
            continue
        file = next(
            (T / "public" if city else PRESERVED / "p1" if prefix == "A10" else PRESERVED).glob(
                prefix + "-*_" + k[:2] + "_GML.zip"
            )
        )
        pin = hashfile(file)
        if city:
            assert pin == next(
                t["sha256"] for t in read(T / "public/log.json") if t["name"] == file.name
            )
        elif prefix == "A10" or k[:2] == "06":
            assert pin in Path("scripts/snowrecon_honshu_snowbelt_sources.json").read_text()
        else:
            assert pin == read("docs/snowrecon_b71_r10_ledger.json")["warnings"][file.name]
        for name in zipfile.ZipFile(file).namelist():
            if not name.endswith(".shp") or city and "15225" not in name:
                continue
            code = 0 if city else int(name[-6:-4])
            if code not in suffixes:
                continue
            parts = collections.defaultdict(list)
            with fiona.open(f"zip://{file}!{name}", encoding="CP932") as src:
                count = len(src)
                for rec in src.filter(bbox=g.bounds):
                    geom = shape(rec.geometry)
                    if not geom.is_valid:
                        geom = sh.make_valid(geom)
                    if not geom.intersects(g):
                        continue
                    kind = (
                        rec.properties["layer_no"]
                        if prefix == "A09"
                        else rec.properties["A29_005"] if prefix == "A29" else code
                    )
                    parts[kind].append(geom.intersection(g))
            for key in list(parts) or [code]:
                part = sh.union_all(parts[key])
                area = core.to_metres(part, core.local_crs(g)).area if not part.is_empty else 0
                records.append(
                    dict(
                        layer=suffixes[code],
                        code=key,
                        name=file.name,
                        sha256=pin,
                        count=count,
                        m2=area,
                        geometry=sh.geometry.mapping(part) if area else None,
                    )
                )
    return records


if __name__ == "__main__":
    result = zones(shape(read("docs/snowrecon_b71_r10.json")["rows"][0]["geometry"]))
    write(T / "zones", result)
    for t in result:
        print(t["layer"], t["code"], t["m2"])
