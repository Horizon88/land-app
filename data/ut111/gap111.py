from access111 import *
from layers import SERVICES
import snowrecon_field102 as shared


def audit():
    key = SUMMIT
    line = sh.LineString(read("data/ut110/stops.json")[key]["supported"]["connector"])
    box = line.buffer(10)
    lots = s.get_geo("Summit", ["CD-728", "CD-729", "CD-727"])
    groups = {"PAD-US USFS": public(lots["CD-727"])}
    rows = {}
    for tag, (url, col) in SERVICES.items():
        fs = query(
            url,
            col,
            "1=1",
            True,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, lots["CD-727"].union(box).buffer(25).bounds)),
            inSR=32612,
            outSR=32612,
        )
        pieces = [
            (f["attributes"][col], sh.make_valid(s.geometry(f["geometry"]))) for f in fs
        ]
        groups[tag] = sh.union_all(
            [g for a, g in pieces if a not in ("PVT", "Private")]
        )
        rows[tag] = dict(
            unmapped_m=line.difference(sh.union_all([g for _, g in pieces])).length,
            public_m=line.intersection(groups[tag]).length,
        )
    q = query(
        U,
        "SERIAL",
        "1=1",
        True,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, box.bounds)),
        inSR=32612,
        outSR=32612,
    )
    access = read(D / "Summit.json")
    (hole,) = [r for r in access["parts"] if r["status"] == "unknown"]
    gap = substring(line, hole["start_m"], hole["end_m"])
    county = []
    for f in q:
        if not f.get("geometry"):
            continue
        g = sh.make_valid(s.geometry(f["geometry"]))
        if line.intersection(g).length:
            i = f["attributes"]["SERIAL"]
            county.append(
                dict(
                    lot=i if i and re.fullmatch(r"CD-\d+", i) else "unknown",
                    length_m=line.intersection(g).length,
                    gap_m=gap.intersection(g).length,
                )
            )
    for name, g in groups.items():
        rows.setdefault(name, {})["gap_m"] = gap.intersection(g).length
    p, details = shared.permitted_footprint(lots["CD-727"], groups)
    # Split at every actual ownership cut, retaining even sub-metre conflicts.
    chain = []
    for part in access["parts"]:
        piece = substring(line, part["start_m"], part["end_m"])
        points = {part["start_m"], part["end_m"]}
        for mask in groups.values():
            if not mask.is_empty:
                points.update(
                    line.project(sh.Point(x))
                    for x in sh.get_coordinates(piece.intersection(mask.boundary))
                )
        for l, h in zip(sorted(points), sorted(points)[1:]):
            mid = line.interpolate((l + h) / 2)
            masks = [name for name, g in groups.items() if g.covers(mid)]
            status = part["status"]
            if (
                status == "same_block"
                and masks
                and part["lot"] == "CD-727"
                and not p.covers(mid)
            ):
                status = "unknown"
            if status == "public" and len(masks) != len(groups):
                status = "unknown"
            chain.append(
                dict(
                    start_m=l,
                    end_m=h,
                    length_m=h - l,
                    lot=part["lot"],
                    status=status,
                    public_layers=masks,
                    block=part.get("block") if status == "same_block" else None,
                )
            )
    return dict(
        chain=chain,
        sources=rows,
        county=county,
        checks=details,
        retained_m2=p.area,
        shared_m={
            i: p.boundary.intersection(lots[i].boundary).length
            for i in ["CD-728", "CD-729"]
        },
        retained_connector_m=p.intersection(line).length,
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        r = audit()
        write(D / "gap.json", r)
        print(r)
