"""Keep each anchor and all connected one-to-three lot options testing its neighbours."""

from native91 import *


def layouts():
    ids = read(W / "identity")
    extra = read(W / "additions.gz")
    keys = sorted(roots() | set(extra))
    lots91 = {k: read(stem91(k)) for k in keys}
    graph = {k: set() for k in keys}
    blocks = {}
    for k, v in lots91.items():
        i = k.split("|")[-1]
        a = ids.get(i, {})
        blocks[k] = tuple(sorted([i] + a["same"])) if "same" in a else None
        for e in v["neighbours"]:
            j = "NV|Elko|" + str(e["parcel"])
            if e["county"] == "Elko" and e["connected"] and j in graph:
                graph[k].add(j)
                graph[j].add(k)
    results = {}
    gaps = read(W / "skigaps")
    for group in gate.same_owner(graph, blocks, set(keys)):
        if len(group) > 3:
            continue
        key = "NV|Elko|" + "+".join(k.split("|")[-1] for k in group)
        rows = [lots91[k] for k in group]
        flags = [ids.get(k.split("|")[-1], {}) for k in group]
        land = gate.land_status(
            near=any(gaps[k] <= 5 for k in group)
            or any(
                v.get("operator_signal")
                or v.get("plat_signal")
                or "ski_or_club" in v.get("irs", [])
                for v in flags
            )
        )
        a = dict(
            parts=group,
            land=land,
            identity=(
                "same_owner"
                if len(group) > 1
                else ("checked" if blocks[key] else "ownership_unverified")
            ),
        )
        results[key] = a
        if not all(v["boundary_ok"] for v in rows):
            a["status"] = "boundary review"
            continue
        if any(v.get("neighbour_errors") for v in rows):
            a["status"] = "pending contact"
            continue
        if any(v.get("public_indicator") for v in flags):
            a["status"] = "public indicator"
            continue
        pieces = [
            sh.from_wkb(stem91(k).with_suffix(".wkb").read_bytes()) for k in group
        ]
        p = sh.union_all(pieces)
        if len(group) > 1 and p.geom_type != "Polygon":
            components = sorted(sh.get_parts(p), key=lambda g: -g.area)
            spanning = [
                g
                for g in components
                if all(g.intersection(piece).area > 0 for piece in pieces)
            ]
            a["component_areas_m2"] = [g.area for g in components]
            if not spanning:
                a["status"] = "disconnected after clipping"
                continue
            p = spanning[0]
            a["isolated_m2"] = [g.area for g in components if g is not p]
        fit = gate.site_fit(transform(project(32611, 4326), p))
        a.update(fit=fit, status=fit["status"], area_m2=p.area)
        if len(group) > 1:
            write(
                stem91(key),
                dict(
                    fit=fit,
                    land=land,
                    boundaries={},
                    layers=[v["boundaries"] for v in rows],
                ),
            )
            stem91(key).with_suffix(".wkb").write_bytes(p.wkb)
    write(W / "layouts", results)
    print(Counter(v["status"] for v in results.values()), flush=True)
    eligible = [k for k, v in results.items() if v["status"] == "qualified"]
    ranks = {
        k: max(
            a["rank_m"]
            for area in read(W / "selected").values()
            for a in area["selected"]
            if any(h["parcel"] == k for h in a["hits"])
        )
        for k in roots()
    }
    chosen = sorted(
        eligible,
        key=lambda k: (
            len(results[k]["parts"]) > 1,
            -max(ranks.get(i, 0) for i in results[k]["parts"]),
            k,
        ),
    )[:15]
    write(W / "chosen", chosen)
    print(chosen, flush=True)
    jobs = [
        [
            k,
            None,
            None,
            sh.geometry.mapping(
                transform(
                    project(32611, 4326),
                    sh.from_wkb(stem91(k).with_suffix(".wkb").read_bytes()),
                )
            ),
        ]
        for k in chosen
    ]
    data = access.build(Path.home() / ".cache/snowrecon/story/access", [("nv91", jobs)])
    write(W / "travel", {k: travel(data, k) for k in chosen})


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        layouts()
