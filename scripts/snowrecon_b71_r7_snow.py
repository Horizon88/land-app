"""Extract annual maxima from MLIT normals and keep the island gates separate."""

from snowrecon_b71_r7_land import *
import snowrecon_snowline as climate
import snowrecon_r145 as m


def cells(g):
    a, b, c, d = g.bounds
    for i in range(int((a - 100) * 80), int((c - 100) * 80) + 1):
        for j in range(int(b * 120), int(d * 120) + 1):
            k = climate.mesh_code((j + 0.5) / 120, 100 + (i + 0.5) / 80)
            if climate.mesh_cell(k).intersects(g):
                yield k


def build_snow():
    root = CACHE / "snowline"
    climate.CACHE = T
    pins = {}
    values = {}
    errors = []
    for edition in ["G02-22", "G02-12"]:
        codes = {
            k
            for x in seeds()
            if x["pref"] == "01" or edition == "G02-22"
            for k in cells(shape(x["window"]))
        }
        values[edition] = {}
        for tile in sorted({k[:4] for k in codes}):
            name = f"{edition}_{tile}-jgd_GML.zip"
            p = T / name
            if not p.exists():
                cached = next(
                    (
                        d / name
                        for d in (
                            root,
                            PRESERVED,
                            CACHE / "tohoku-sweep",
                            CACHE / "honshu-amx-belt",
                            CACHE / "honshu-belt-sweep",
                        )
                        if (d / name).is_file()
                    ),
                    None,
                )
                if cached:
                    p.symlink_to(cached.resolve())
                elif not get(climate.MESH_URL.format(source=edition) + name, p):
                    errors.append(name)
                    continue
            pins[name] = hashfile(p)
            values[edition].update(
                climate.load_mesh(
                    {k for k in codes if k.startswith(tile)}, {tile: pins[name]}, source=edition
                )
            )
            print(name, len(values[edition]), flush=True)
        print(edition, len(codes), len(values[edition]))
    write(T / "snow", dict(values=values, pins=pins, missing=errors))


@lru_cache(None)
def table():
    return read(T / "snow")["values"]


def snow(pt, z, hok):
    k = climate.mesh_code(*pt[::-1])
    if hok:
        t = m.snow(pt, z, "Kamikawa" if pt[0] > 141.6 else "Shiribeshi", table())
        t["cm"] = t["mesh"]["G02-12"]
        return t
    cm = table()["G02-22"].get(k)
    return dict(
        code=k,
        cm=cm,
        point=pt,
        z=z,
        required=172 + 10.709340522994108,
        live=climate.verdict(cm, 172, 10.709340522994108),
    )


if __name__ == "__main__":
    build_snow()
