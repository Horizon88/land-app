from measure78 import *
import nv as screen
from itertools import combinations


def fetch():
    d, g = inventory("NV")
    extra = {}
    for k in queue("NV"):
        p = g["NV|" + k]
        for c, i, v, q in getlots("NV", "NV", p.buffer(6).bounds):
            if (
                i.isdigit()
                and c == "Elko"
                and p.distance(q) <= 5
                and "NV|Elko|" + i not in g
                and contact(p, q)["connected"]
            ):
                extra["NV|Elko|" + i] = q
    write(W / "additions.gz", {k: p.wkb_hex for k, p in extra.items()})
    screen.run(extra)


def options():
    ids = read(W / "identity")
    options = {}
    for root in queue("NV"):
        first = lots.stem("NV", root)
        record = read(first)
        i = root.split("|")[1]
        matches = ids.get(i, {}).get("same", [])
        adjacent = []
        for r in record["neighbours"]:
            j = r["parcel"]
            if r["connected"] and j and j in matches and r["county"] == "Elko":
                f = lots.stem("NV", "Elko|" + j)
                if (
                    f.exists()
                    and read(f)["boundary_ok"]
                    and not read(f).get("neighbour_errors")
                ):
                    adjacent.append(j)
        for count in (1, 2):
            for pair in combinations(sorted(set(adjacent)), count):
                parts = sorted((i, *pair))
                k = "Elko|" + "+".join(parts)
                files = [lots.stem("NV", "Elko|" + v) for v in parts]
                p = sh.union_all(
                    [sh.from_wkb(f.with_suffix(".wkb").read_bytes()) for f in files]
                )
                p = sh.union_all([a for a in sh.get_parts(p) if a.area])
                row = dict(
                    fit=gate.site_fit(transform(project(32611, 4326), p)),
                    identity="same_owner",
                    boundaries={},
                    layers=[read(f)["boundaries"] for f in files],
                    land="unresolved",
                    boundary_ok=True,
                    area_m2=p.area,
                )
                dest = lots.stem("NV", k)
                write(dest, row)
                dest.with_suffix(".wkb").write_bytes(p.wkb)
                options[k] = row["fit"]["status"]
    write(W / "extras", list(options))
    print(options, flush=True)
    nv([k for k, v in options.items() if v == "qualified"][:7])


if __name__ == "__main__":
    fetch()
