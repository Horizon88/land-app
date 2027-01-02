from blocks121 import *
from functools import lru_cache
import json


@lru_cache(None)
def resorts():
    results = defaultdict(list)
    for kind in ["runs", "lifts"]:
        for line in (
            f.Path.home() / ".cache/snowrecon/honshu-retry" / (kind + ".geojson")
        ).open("rb"):
            if not line.startswith(b'{"geometry"') or not (
                b"Brian Head" in line or b"Eagle Point" in line
            ):
                continue
            a = json.loads(line.rstrip(b",\r\n"))
            p = a["properties"]
            if p.get("status") != "operating":
                continue
            for area in p.get("skiAreas") or []:
                name = area["properties"].get("name") or ""
                if name.startswith(("Brian Head", "Eagle Point")):
                    results[name, kind].append(
                        f.transform(
                            f.grid.xy, f.sh.force_2d(f.sh.geometry.shape(a["geometry"]))
                        )
                    )
    assert len(results) >= 4
    return results


def operating(p):
    return {
        name + " " + kind: sum(g.intersection(p).length > 0 for g in lines)
        for (name, kind), lines in resorts().items()
    }


def ring(c, i, p, out):
    lots = f.query(c, p.buffer(70))
    g = lots[i, "Private"]
    assert p.envelope.buffer(65).covers(g)
    contacts = [
        (j, kind, h) for (j, kind), h in lots.items() if i != j and g.distance(h) <= 5
    ]
    d = {}
    if c == "Sevier":
        ids = {i} | {
            j
            for j, kind, h in contacts
            if kind == "Private" and not j.startswith("unkeyed")
        }
        try:
            for a in query(
                url,
                cols,
                "Parcel_Number IN (" + ",".join(map(literal, sorted(ids))) + ")",
            ):
                x = a["attributes"]
                k = x["Parcel_Number"]
                d[k] = fingerprint(c, x) if k not in d else None
        except Exception as e:
            out["tax_error"] = type(e).__name__
    t = d.get(i)
    out.update(
        ring=[],
        identity="available" if t else "unknown",
        entity_trigger=(
            bool(gr.affiliation72.terms(t[0]) or t[0] in f.s.us72.operating())
            if t
            else None
        ),
    )
    group = {i: g}
    for j, kind, h in contacts:
        edge = g.boundary.intersection(h.boundary).length
        why = (
            "other class"
            if kind != "Private"
            else (
                "unknown"
                if not t or not d.get(j)
                else (
                    "same"
                    if t == d[j]
                    else (
                        "partial"
                        if any(x == y for x, y in zip(t, d[j]))
                        else "different"
                    )
                )
            )
        )
        if why == "same" and edge > 0:
            group[j] = h
        out["ring"].append(
            dict(
                lot=j,
                gap_m=g.distance(h),
                edge_m=edge,
                overlap_m2=g.intersection(h).area,
                relation=why,
            )
        )
    out.update(
        same_block=sorted(group),
        flags=f.flags(c, group),
        infrastructure={j: operating(p) for j, p in group.items()},
    )
    return group


def run():
    rows = m.load("inventory")
    groups = m.load("groups") if (m.D / "groups.json").exists() else []
    path = m.W / "polygons.gz"
    shapes = f.grid.load(path) if path.exists() else {}
    for c in ["Sevier", "Sanpete", "Piute", "Beaver", "Iron", "Garfield"]:
        if len(sys.argv) > 2 and c not in sys.argv[2:]:
            continue
        bank = f.load(c)
        seeds = sorted(
            [r for r in rows if r["county"] == c and r["status"] == "estimate"],
            key=gr.score,
        )
        queue = (
            seeds[: (5 if c == "Sevier" else 3)]
            + sorted(seeds, key=lambda r: -r["r_p90_m"])[:1]
        )
        if "focus" in sys.argv and c in ["Iron", "Beaver"]:
            # Diversify the largest-area sample around the two operating mountains.
            lines = [
                g
                for (area, kind), gs in resorts().items()
                if area.startswith("Brian Head" if c == "Iron" else "Eagle Point")
                for g in gs
            ]
            tree = f.sh.STRtree(lines)

            def gap(r):
                p = bank[r["lot"]]
                return p.distance(tree.geometries[tree.nearest(p)])

            scope = [r for r in rows if r["county"] == c and "fit" in r]
            queue = sorted(scope, key=gap)[:2]
            if c == "Iron":
                queue += sorted(
                    [r for r in scope if r["origin"][0] > -113],
                    key=lambda r: -r["area_m2"],
                )[:3]
        for seed in queue:
            i = seed["lot"]
            if any(a["county"] == c and a["anchor"] == i for a in groups):
                continue
            out = dict(
                county=c,
                anchor=i,
                block="U%02d" % (1 + len(groups)),
                layouts=[],
                origin=seed["origin"],
            )
            groups.append(out)
            try:
                group = ring(c, i, bank[i], out)
                for r, p in gr.layouts(c, i, group, out):
                    near(r)
                    hits = sum(
                        sum(out["infrastructure"][j].values()) for j in r["lots"]
                    )
                    r["rule10"].update(
                        intersections=hits,
                        status=(
                            "not a lead: resort or club land" if hits else "unresolved"
                        ),
                    )
                    shapes[r["key"]] = p.wkb_hex
            except Exception as e:
                out.update(error=type(e).__name__, stamp=m.stamp())
                report_error(e)
            print(
                c,
                i,
                out.get("same_block"),
                f.Counter(a.get("status") for a in out["layouts"]),
                flush=True,
            )
            f.grid.dump(path, shapes)
            m.save("groups", groups)


if __name__ == "__main__":
    print({k: len(v) for k, v in resorts().items()}, flush=True)
    if "run" in sys.argv:
        with live(), patch.object(maps112, "fetch", f.fetch), patch.object(
            replay.gates.sl, "fetch", replay.local
        ):
            run()
