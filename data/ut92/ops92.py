from ruby92 import *
from identity78 import elko, norm


def run():
    from flags78 import CACHE

    areas = []
    rect = sh.box(-118, 39, -113, 42)
    for kind in ["ski_areas", "runs", "lifts"]:
        path = (
            next((CACHE.parent / "openskimap").glob("78b31b*.geojson"))
            if kind == "ski_areas"
            else CACHE.parent / "honshu-retry" / (kind + ".geojson")
        )
        for line in path.open("rb"):
            if not line.startswith(b'{"geometry"'):
                continue
            v = json.loads(line.rstrip(b",\r\n"))
            if v["properties"].get("status") != "operating":
                continue
            g = sh.force_2d(sh.geometry.shape(v["geometry"]))
            if not rect.intersects(g):
                continue
            g = sh.make_valid(transform(project(4326, 32611), g))
            if p.distance(g) <= 100000:
                areas.append((kind, g))
    refs = set()
    for g in sh.get_parts(sh.union_all([g for _, g in areas])):
        for c, i, _, q in getlots("NV", "NV", g.bounds):
            if c == "Elko" and i.isdigit() and q.intersects(g):
                refs.add(i)
    ids = [key.split("|")[-1]] + [x["parcel"] for x in lot["neighbours"]]
    print(len(areas), len(refs), flush=True)
    with ThreadPoolExecutor(3) as pool:
        keys = sorted(set(ids) | refs)
        records = dict(zip(keys, pool.map(elko, keys)))
    name, mail, flags = records[ids[0]]

    def cmp(i):
        n, a, _ = records[i]
        return dict(
            checked=bool(n and a and name and mail),
            entity=bool(name and n == name),
            mail=bool(mail and a == mail),
        )

    out = dict(
        operations=[dict(kind=k, gap_m=p.distance(g)) for k, g in areas],
        neighbours={i: cmp(i) for i in ids[1:]},
        comparisons=[cmp(i) for i in sorted(refs)],
        flags=flags,
    )
    flags["affiliation"] = flags.pop("operator_signal", None)
    irs = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_nv.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    out["irs"] = dict(
        rows=len(irs),
        matches=[
            us72.category(r, us72.operating())
            for r in irs
            if (name and norm(r["NAME"]) == name)
            or (
                mail
                and norm("".join(r[k] for k in ["STREET", "CITY", "STATE", "ZIP"]))
                == mail
            )
        ],
    )
    write(W / "ops", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
