from control124 import *


def run():
    i = ids[-1]
    target = query(
        tax, where="Parcel='" + i + "'", outFields=columns, returnGeometry="false"
    )[0]["attributes"]
    t = taxkey(target)
    site = sh.union_all(list(iron_geos().values()))
    footprints = layer(ski, site, 32612, 25000)
    matches = []
    for g in footprints:
        for x in operating(tax, columns, g, 32612):
            a = x["attributes"]
            s = taxkey(a)
            if s[1] != t[1]:
                continue
            p = sh.make_valid(f.s.geometry(x["geometry"]))
            matches.append(
                dict(
                    entity=s[0] == t[0],
                    mail=True,
                    full_zip=key(a["Zip"]) == key(target["Zip"]),
                    inside_m2=g.intersection(p).area,
                    fraction=g.intersection(p).area / p.area,
                    area_m2=p.area,
                )
            )
    print(matches)
    m.save("mail-check", dict(source=ski, lot=i, comparisons=matches))


if __name__ == "__main__":
    with live():
        run()
