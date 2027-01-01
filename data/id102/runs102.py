"""Separate polygon hits from exact positive-length operating-run crossings."""

from access102 import *


def run():
    c = "Clearwater"
    full = dict(rows(c))
    keys = set(map(int, read(W / "Clearwater.flags")))
    area = transform(xy, counties[c])
    areas = resorts()
    refs = {
        i
        for g in areas.values()
        if g.area and g.intersects(area)
        for i, p in full.items()
        if g.intersects(p) and g.intersection(p).area
    }
    checks = {i: [] for i in keys | refs}
    with (Path.home() / ".cache/snowrecon/honshu-retry/runs.geojson").open("rb") as f:
        for line in f:
            if not line.startswith(b'{"geometry"') or not any(
                x in line for x in (b"-116.", b"-115.", b"-114.")
            ):
                continue
            a = json.loads(line.strip().rstrip(b","))
            prop = a["properties"]
            if prop["status"] != "operating" or not a["geometry"]:
                continue
            g = sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
            if not g.intersects(counties[c]):
                continue
            v = transform(xy, g)
            for i in checks:
                length = full[i].intersection(v).length
                if length > 0:
                    checks[i].append(
                        dict(id=prop["id"], uses=prop["uses"], length_m=length)
                    )
    print([(i, len(checks[i])) for i in refs])
    # Repeat the comparison on the run-intersected reference subset only.
    matched = references(
        c,
        keys,
        {i: p for i, p in full.items() if i in refs and checks[i]},
        {j: areas[j] for j in areas},
    )
    write(
        W / "runs",
        dict(
            crossings=[checks[i] for i in sorted(refs)],
            matches=matched,
            direct={i: checks[i] for i in keys},
        ),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
