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


def cache_groups(rows, existing, checks):
    """Include ring-only neighbours even when they have no corridor of their own."""
    graph = defaultdict(set)
    roots = set()
    for key, row in rows.items():
        if not key.startswith("UT|Cache|"):
            continue
        root = key.split("|")[-1]
        roots.add(root)
        for edge in row["neighbours"]:
            if (
                edge["connected"]
                and edge["comparison"] == "same_owner"
                and edge["county"] == "Cache"
                and edge["parcel"]
            ):
                other = edge["parcel"]
                graph[root].add(other)
                graph[other].add(root)

    groups = {}
    for middle, neighbours in graph.items():
        for size in (1, 2):
            for others in combinations(sorted(neighbours), size):
                ids = sorted([middle, *others])
                key = "+".join(ids)
                missing = [i for i in ids if i not in roots]
                entry = existing.get(
                    key,
                    dict(
                        result="pending_checks",
                        reason="Needs per-lot boundaries, connected footprint, own R0 and native lidar",
                    ),
                ).copy()
                entry["ring_only"] = missing
                entry["land"] = cache_land([checks[i] for i in ids])
                groups[key] = entry
    assert existing.keys() <= groups.keys()
    return dict(
        sorted(
            groups.items(), key=lambda item: (item[1]["land"] == gate.EXCLUDED, item[0])
        )
    )


def cache_land(checks):
    if any(v.get("confirmed_match") for v in checks):
        return gate.EXCLUDED
    if any(v["affiliation_signal"] or "ski_or_club" in v["irs"] for v in checks):
        return gate.land_status(near=True)
    return gate.land_status()
