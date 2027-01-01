"""Test both newly identified areas and terrain-only gaps in context."""

from fill97 import *


def process(r):
    i = r["order"]
    out = W / f"mixed-{i}.gz"
    if out.exists():
        previous = read(out)
        error = (
            archive["windows"][i]["private_without_parcel_m2"]
            - previous["added_m2"]
            - previous["remaining_m2"]
        )
        if abs(error) < 1e-6:
            return
    old = sh.from_wkb((W / f"union-{i}.wkb").read_bytes())
    gap = sh.from_wkb((W / f"gap-{i}.wkb").read_bytes())
    shapes = []
    sources = {}
    clips = []
    for file in sorted(W.glob(f"alt-*-{i}.gz")):
        k = file.name.split("-")[1]
        data = read(file)
        gs = [sh.from_wkb(h) for v, h in data["rows"]]
        clipped = polygons(
            [
                sh.make_valid(geom.intersection(gap))
                for geom in gs
                if geom.intersects(gap)
            ]
        )
        clips.append(clipped)
        shapes.extend(g for g in gs if g.intersects(gap))
        sources[k] = dict(
            objects=len(gs), coverage_m2=clipped.area, error=data.get("error")
        )
    identified = polygons(clips) if clips else sh.Polygon()
    missing = polygons([gap.difference(identified)])
    if (
        abs(
            identified.area
            + missing.area
            - archive["windows"][i]["private_without_parcel_m2"]
        )
        >= 1e-6
    ):
        cover = polygons(shapes)
        identified = polygons([gap.intersection(cover)])
        missing = polygons([gap.difference(cover)])
    if abs(identified.area + missing.area - gap.area) >= 1e-6:
        cover = polygons(shapes)
        # Overlay disconnected components independently for tiny slivers.
        bits = sh.get_parts(gap)
        identified = polygons(list(sh.intersection(bits, cover)))
        missing = polygons(list(sh.difference(bits, cover)))
    assert abs(identified.area + missing.area - gap.area) < 1e-6, (
        i,
        identified.area,
        missing.area,
        gap.area,
    )
    result = dict(sources=sources, added_m2=identified.area, remaining_m2=missing.area)
    for mode, extra in [("identified", identified), ("private_by_exclusion", missing)]:
        if extra.is_empty:
            result[mode] = dict(s2=0, s3=0, leaders=[], status="empty")
            continue
        mask = polygons([old, identified] if mode == "identified" else [old, gap])
        assert mask.is_valid
        sh.prepare(extra)
        sh.prepare(old)

        def crosses(a):
            path = line(a)
            return (
                not old.covers(path)
                and extra.intersects(path)
                and path.intersection(extra).length > 0
                and (mode == "identified" or not enriched.covers(path))
            )

        enriched = polygons([old, identified])
        sh.prepare(enriched)
        run(r, mode, mask, crosses)
        result[mode] = read(W / f"{mode}-{i}.gz")
    write(out, result)
    print(
        i,
        region(r),
        result["added_m2"],
        result["identified"]["s3"],
        result["private_by_exclusion"]["s3"],
        flush=True,
    )


if __name__ == "__main__":
    with get_context("spawn").Pool(2) as pool:
        list(pool.imap_unordered(process, targets()))
