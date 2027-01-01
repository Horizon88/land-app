"""Run 168 offline fallback. Measure cell coverage, never infer parcels."""

from snowrecon_r167 import m, sh, np, local, geo, read, write, T, inp, sha, Path
from snowrecon_r168_recover import targets
from snowrecon_hok_b71_r4 import circle


def mesh_cells(g):
    w, b, e, n = g.bounds
    for x in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
        for y in range(int(b * 120), int(n * 120) + 1):
            k = m.opp.snow.mesh_code((y + 0.5) / 120, 100 + (x + 0.5) / 80)
            yield k, m.opp.snow.mesh_cell(k)


import json, subprocess, os, pickle
from pyproj import Geod

PARENT = "docs/snowrecon_r167_census.json"
LANE = "162ca437743a1ff337aadb8a2cd69c8ccb000d98"


def network():
    pins = read(PARENT)["roadPins"]
    files = pickle.loads(Path(os.environ["ROAD_INDEX"]).read_bytes())
    for k, h in pins.items():
        for p in [
            files.get(k),
            m.few.b.routes.CACHE / "gsi_rdcl" / (k + ".geojson"),
            *(
                Path.home() / ".cache" / "snowrecon" / s / k.replace("/", "-")
                for s in ("r160", "r162", "r163")
            ),
        ]:
            if p and p.is_file() and sha(p.read_bytes()) == h:
                files[k] = p
                break
        else:
            assert h == sha(b""), k
            (T / "empty").touch()
            files[k] = T / "empty"
    from snowrecon_r160_roads import network as build

    tree, refs = build(pins, files)
    assert len(refs) == 970
    return tree.geometries, refs


def outline(z):
    return json.loads(sh.to_geojson(sh.set_precision(geo(z.simplify(4)), 0.000001)))


def areas():
    japan = m.opp.scan.japan
    japan.N03 = Path(os.environ["N03_FILE"])
    codes = {k[:5] for k in targets()}
    geos = {code: g for (code, name), g in m.municipalities().items() if code in codes}
    assert set(geos) == codes
    roads, refs = network()
    belt = local(circle())
    corridor = sh.union_all(sh.buffer(roads, 1000, quad_segs=128))
    centers = m.belt.lifts()
    out = {}
    grids = {}
    for k in targets():
        g = geos[k[:5]]
        z = local(g).intersection(belt)
        reach = z.intersection(corridor)
        assert not z.is_empty
        bands = []
        for name, pt in centers.items():
            from shapely.ops import nearest_points

            near = nearest_points(z, local(sh.Point(pt)))[0]
            bands.append((Geod(ellps="WGS84").inv(*pt, *geo(near).coords[0])[2], name))
        dist, center = min(bands)
        keys = sorted({refs[i][0] for i in np.flatnonzero(sh.dwithin(roads, z, 1000))})
        out[k] = dict(
            center=center,
            band=int(dist // 10000),
            tileKeys=keys,
            zoneHa=z.area / 1e4,
            corridorHa=reach.area / 1e4,
            zone=outline(z),
            corridor=outline(reach),
            cells={},
        )
        if reach.area:
            for code, cell in mesh_cells(geo(reach)):
                a = local(cell.segmentize(0.00025)).intersection(reach)
                if a.area > 0:
                    grids[k, code] = a
        print(k, len(keys), reach.area / 1e4, flush=True)
    codes = {c for _, c in grids}
    depths = m.opp.depths(codes, False, source="G02-12")
    for (k, c), a in grids.items():
        out[k]["cells"][c] = [depths.get(c), a.area / 1e4]
    for k, row in out.items():
        live = [
            grids[k, c]
            for c, (h, a) in row["cells"].items()
            if h is not None and h >= 159.41
        ]
        row["liveHa"] = sum(a.area for a in live) / 1e4
        row["unknownHa"] = sum(a for h, a in row["cells"].values() if h is None)
        row["live"] = outline(sh.union_all(live)) if live else None
        assert abs(sum(a for h, a in row["cells"].values()) - row["corridorHa"]) < 1e-4
    write(T / "areas", out)


def publish():
    scan = read(T / "scan.json")
    records = read(T / "areas")
    pins = targets()
    assert not read(T / "saved.private") and all(
        not v.get("exact") for v in scan["hits"].values()
    )
    assert set(pins) == set(records) == set(scan["hits"])
    raw = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r18.json"]
    )
    scope = json.loads(raw)["scope"]
    assert scope["intersection"] == 0
    rows = []
    order = sorted(
        pins, key=lambda k: (not k.startswith("01397"), records[k]["band"], k)
    )
    for name in order:
        x = records[name]
        # Interior label point on the displayed search area, never a site or station.
        area = sh.geometry.shape(x["live"] or x["zone"])
        pt = max(sh.get_parts(area), key=lambda g: g.area).representative_point()
        rows.append(
            dict(
                id="R168-" + name[:5],
                file=name,
                **pins[name],
                **x,
                hits=scan["hits"][name],
                labelPoint=pt.coords[0],
                status="unavailable locally"
            )
        )
    data = dict(
        rows=rows,
        scopes=scan["stats"],
        status="unresolved",
        recovered=0,
        archiveRequests=0,
        newDEM=0,
        newRoad=0,
        measured=0,
        passes=0,
        discretion=0,
        earlier="On 2026-12-31, 01397 and other Shiribeshi archives matched their pins in temporary run storage. Those copies are now absent from the earlier locations.",
        reason="not fetched: G空間 not authorised in this lane",
        source=dict(
            n03=m.opp.scan.japan.TABLE["n03"]["sha256"],
            roads=len(read(PARENT)["roadPins"]),
            segments=970,
            mesh="G02-12",
            floorCm=159.41,
            limitM=1000,
            crs=32654,
            quadSegments=128,
        ),
        lane18=dict(head=LANE, sha256=sha(raw), intersection=0, honshu=scope["honshu"]),
        totalHa=sum(x["liveHa"] for x in rows),
    )
    write(inp.R168, inp.stamped(inp.R168, data))


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
