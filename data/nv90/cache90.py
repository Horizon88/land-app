"""Read fresh Cache identities in memory. Do not use mailing equality for ownership."""

from live90 import *


def check():
    keys = sorted(
        {
            i
            for k, a in prior["options"].items()
            if "steep" in a["status"] or "cap" in a["status"]
            for i in a["parts"]
        }
    )
    ids = [i.split("|")[-1] for i in keys]
    controls = ["16-007-0001", "16-007-0004", "16-014-0002"]
    allids = ids + controls
    data = county(
        where="tax_id IN ("
        + ",".join(map(repr, allids + [i.replace("-", "") for i in allids]))
        + ")",
        returnGeometry="false",
    )
    pairs = {}
    for i in allids:
        values = [
            identity(f["properties"])
            for f in data
            if f["properties"]["tax_id"].replace("-", "") == i.replace("-", "")
        ]
        pairs[i] = values[0] if len(values) == 1 else (None, None)
    assert all(all(pairs[i]) for i in controls)
    names = us72.operating()
    exempt = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    irs = [
        (normalize(v["NAME"]), " ".join(us72.postal(v) or ()), us72.category(v, names))
        for v in exempt
    ]
    references = [
        "Powder Mountain",
        "Snowbasin",
        "Park City Mountain",
        "Deer Valley",
        "Brian Head",
    ]
    areas = defaultdict(list)
    for line in next(
        (Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
    ).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        v = json.loads(line.rstrip(b",\n\r"))
        if v["properties"].get("status") != "operating":
            continue
        for label in references:
            if label.lower() in str(v["properties"].get("name")).lower():
                areas[label].append(
                    sh.make_valid(sh.force_2d(sh.geometry.shape(v["geometry"])))
                )
    geo = get_geo("Cache", ids)
    out = {}
    for k, i in zip(keys, ids):
        p = pairs[i]
        g = transform(project(32612, 4326), geo[i])
        out[k] = dict(
            checked=bool(p[0]),
            comparable=bool(all(p)),
            same=[j for j in ids if p[0] and p[0] == pairs[j][0]],
            run_match=bool(all(p) and p in [pairs[j] for j in controls]),
            terms=bool(terms(p[0]) or p[0] in names),
            irs=sorted({c for n, a, c in irs if n and n == p[0] or a and a == p[1]}),
            areas={
                name: (
                    any(g.intersects(q) for q in areas[name]) if areas[name] else None
                )
                for name in references
            },
        )
    write(
        W / "cache",
        dict(
            checks=out,
            irs_rows=len(irs),
            references={k: len(areas[k]) for k in references},
        ),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        check()
