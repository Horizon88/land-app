from options import *
from measure import roads, n
import itertools


def basis(ids, records):
    values = {records[k]["block"] for k in ids}
    if len(values - {None}) > 1:
        return "multiple"
    return "ownership_unverified" if None in values else "same_owner"


def options(geo, contacts):
    out = {}
    for root, ring in contacts.items():
        c, pid = root.split("|")
        ids = [k for k, v in ring.items() if v["reason"] == "connected"]

        def add(parts):
            label = c + "|" + "+".join(sorted([pid, *parts]))
            out[label] = sh.union_all([geo[root], *[geo[c + "|" + k] for k in parts]])

        for size in range(1, 3):
            for parts in itertools.combinations(ids, size):
                add(parts)
        if len(ids) >= 3:
            # Keep every shorter combination. Add high and road-reaching land up to five.
            road = roads(geo[root])
            ranked = sorted(
                ids,
                key=lambda k: (
                    geo[c + "|" + k].distance(road),
                    -geo[c + "|" + k].area,
                    k,
                ),
            )
            for count in (3, 4):
                if len(ids) >= count:
                    add(ranked[:count])
    return out


def run():
    geo = {k: sh.geometry.shape(v) for k, v in load(W / "blocks.gz").items()}
    contacts = load(W / "contacts.gz")
    candidates = options(geo, contacts)
    print(len(candidates), flush=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(readpart, jobs(candidates.values())))
    travel = [
        [k, None, None, sh.geometry.mapping(sh.make_valid(transform(inv, p)))]
        for k, p in candidates.items()
    ]
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", travel)]
    )
    result = {}
    for k, p in candidates.items():
        if p.geom_type != "Polygon":
            result[k] = dict(reason="separate components")
            continue
        result[k] = dict(**proxy(p), getting_there_km=n.travel(data, k))
    dump(W / "extensions.gz", result)
    print(Counter(r["reason"] for r in result.values()))


if __name__ == "__main__":
    run()
