"""Read pinned mesh depths from local MLIT files only."""

from snowrecon_b71_r10_land import *
import snowrecon_snowline as climate


def prepare():
    d = read("docs/snowrecon_b71_r9_ledger.json")["snow"]
    for edition in d["values"]:
        paths = {}
        for root in [
            CACHE / "snowline",
            PRESERVED,
            PRESERVED / "p1",
            CACHE / "tohoku-sweep",
            CACHE / "honshu-amx-belt",
            CACHE / "honshu-belt-sweep",
        ]:
            paths.update({p.name: p for p in root.glob(edition + "_????-jgd_GML.zip") if p.is_file()})
        for name, p in sorted(paths.items()):
            tile = name[7:11]
            if not tile.isdigit() or not (52 <= int(tile[:2]) <= 66):
                continue
            if edition == "G02-12" and int(tile[:2]) < 62:
                continue
            pin = hashfile(p)
            assert d["pins"].get(name, pin) == pin
            climate.CACHE = p.parent
            codes = {
                tile + f"{i}{j}{u}{v}"
                for i in range(8)
                for j in range(8)
                for u in range(10)
                for v in range(10)
            }
            d["values"][edition].update(climate.load_mesh(codes, {tile: pin}, source=edition))
            d["pins"][name] = pin
        print(edition, len(d["values"][edition]), flush=True)
    write(T / "snow", d)


if __name__ == "__main__":
    prepare()
