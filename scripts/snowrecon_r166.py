"""Run 166. Offline after the source audit. Use Run 163 archive/index setup."""

from collections import Counter
from snowrecon_r159 import (
    T,
    read,
    write,
    inp,
    sha,
    hashes,
    sh,
    np,
    Path,
    json,
    subprocess,
    gzip,
)

FULL = "docs/snowrecon_r165_ledger.json"
CURRENT = "unresolved: class mapping"


def holds():
    import snowrecon_r165 as r

    r.save("gs", r.geometry(r.restore_files()))
    r.setup()
    from functools import lru_cache
    from unittest.mock import patch
    from rasterio.transform import from_origin

    tile = lru_cache(256)(r.m.lidar.load)

    @lru_cache(128)
    def pixels(key):
        # Reuse the same pixel-centre road mask across overlapping sets.
        _, x, y = map(int, key.split("/"))
        axis = (np.arange(256) + 0.5) / 256
        u, v = np.meshgrid(
            (x + axis) * 360 / 2**17 - 180,
            np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + axis) / 2**17)))),
        )
        xx, yy = r.m.core.transformer(4326, 32654)(u, v)
        bounds = sh.box(xx.min(), yy.min(), xx.max(), yy.max())
        nearby = r.tree.query(bounds, predicate="dwithin", distance=1000)
        if not len(nearby):
            return None
        roads = sh.union_all(r.tree.geometries[nearby])
        sh.prepare(roads)
        use = sh.dwithin(roads, sh.points(xx, yy), 1000)
        t = tile(x, y, 17)
        return (
            xx[use],
            yy[use],
            np.isfinite(t[use]) if t is not None else np.zeros(use.sum(), bool),
        )

    d = read(FULL)
    out = {}
    for key in d["order"]:
        old = d["rows"][key]
        if old["stage"] != "corridor":
            continue
        _, members = r.group(key)
        z = sh.union_all([r.gs[t] for t in members])
        needed = r.window(z)
        assert all(k in r.c["keys"] and r.files[k].exists() for k in needed)
        pts = r.lift.lattice(z.buffer(-10))
        pp = sh.points(pts)
        ds = sh.distance(pp, r.tree.geometries[r.tree.nearest(pp)])
        # Same raw mosaic and transform as lidar.surface. No polygonization
        # is needed until a valid station exists.
        left, top, right, bottom = r.m.lidar.tile_bounds(r.geo(z), 17)
        size = 2 * np.pi * 6378137
        pixel = size / 2**25
        tf = from_origin(
            size * (left / 2**17 - 0.5), size * (0.5 - top / 2**17), pixel, pixel
        )
        raw = np.full(((bottom - top + 1) * 256, (right - left + 1) * 256), np.nan)
        for k in needed:
            _, x, y = map(int, k.split("/"))
            t = tile(x, y, 17)
            i, j = (x - left) * 256, (y - top) * 256
            if t is not None:
                raw[j : j + 256, i : i + 256] = t
        u, v = ~tf * r.m.core.transformer(32654, 3857)(*pts.T)
        h = r.map_coordinates(raw, [v - 0.5, u - 0.5], order=1, cval=np.nan)
        valid = np.isfinite(h)
        near = ds <= 1000
        assert not (near & valid).any()
        nearest = int(np.argmin(np.where(valid, ds, np.inf)))
        assert (
            ds[nearest] == old["actual"]
            and valid.sum() == old["finite"]
            and len(pts) == old["nodes"]
        )
        inner = z.buffer(-10)
        sh.prepare(z)
        sh.prepare(inner)
        reach = dict(clear=0, void=0, valid=0)
        for k in needed:
            if pixels(k) is None:
                continue
            xx, yy, finite = pixels(k)
            inside = sh.contains_xy(z, xx, yy)
            reach["clear"] += int(sh.contains_xy(inner, xx[inside], yy[inside]).sum())
            reach["valid"] += int(finite[inside].sum())
            reach["void"] += int((~finite[inside]).sum())
        cells = []
        for i in np.flatnonzero(near):
            j, l = int(np.floor(v[i] - 0.5)), int(np.floor(u[i] - 0.5))
            patch_values = raw[j : j + 2, l : l + 2]
            assert patch_values.shape == (2, 2) and not np.isfinite(patch_values).all()
            cells.append(
                dict(
                    xy=pts[i].tolist(),
                    road=float(ds[i]),
                    missing=int(np.isnan(patch_values).sum()),
                )
            )

        def sample(xy):
            assert np.array_equal(xy, pts)
            return h

        # Fail closed if a line would ever need testing.
        with patch.object(r, "terrain", return_value=(None, None, None, sample)):
            r.sweep_one(key)
        fit = read(T / ("fit" + key))
        assert fit["stage"] == "corridor" and fit["actual"] == old["actual"]
        target = r.tree.geometries[r.tree.nearest(pp[nearest])]
        segment = sh.shortest_line(pp[nearest], target)
        out[key] = dict(
            reach=reach,
            segment=sh.geometry.mapping(r.geo(segment)),
            band=old["band"],
            members=members,
            nodes=len(pts),
            finite=int(valid.sum()),
            geometry=sh.geometry.mapping(r.geo(z)),
            keys=needed,
            cells=cells,
            road=old["actual"],
            nearest=pts[nearest].tolist(),
            minRoad=float(ds.min()),
            status=(
                "unresolved (no DEM1A in corridor)"
                if cells
                else "unresolved (no lattice point in corridor)"
            ),
        )
    print(Counter(x["status"] for x in out.values()))
    write(T / "holds166", out)


def roads():
    packet = read(inp.R158)
    old = packet["rows"]
    base = read(inp.R160)["reviews"]
    assert len(old) == 227 and len(base) == 246 and old.keys() <= base.keys()
    for n in range(161, 166):
        assert read(f"docs/snowrecon_r{n}.json")["roadReviews"] == {
            k: {f: x[f] for f in ("road", "penalty", "town")} for k, x in base.items()
        }
    extra = {
        x["ref"]: x
        for x in read(inp.R151)["backup"]["rows"]
        if x["source"] == "B71.1" and x["gate"] == "road"
    }
    census = read("docs/snowrecon_r160_census.json")
    links = {v[4:]: k for k, x in census["rows"].items() for v in x.get("original", [])}
    shapes = list(packet["shapes"].values())
    polygons = dict(
        zip(hashes(np.array([sh.geometry.shape(x) for x in shapes])), shapes)
    )
    rows = []
    for key, v in base.items():
        x = old[key] if key in old else extra[key]
        del v["travel"]  # Earlier origins can differ from the lift base.
        members = sorted(census["ids"][i] for i in census["members"][links[key]])
        assert len(members) == v["count"] <= 5 and set(members) <= polygons.keys()
        assert v["road"] == x["road"] > 1000 and v["penalty"] == v["road"] - 1000
        if key in old:
            assert v["point"] == x["liftBase"]
        rows.append(
            dict(
                **v,
                id=key,
                members=members,
                config=x.get("config"),
                km=min(x["km"].values()) if key in old else x["km"],
                clear=x["clear"] if key in old else x["view"],
                median=x["median"],
                p25=x["p25"],
                current=None,
                reason=CURRENT,
            )
        )
    assert len({tuple(x["members"]) for x in rows}) == 246
    rows.sort(key=lambda x: (x["km"], not x["clear"], x["road"], -x["median"], x["id"]))
    return rows, polygons


SAMPLE = "09e63caf24c09c45df6f986e0427d44729dde6327752a33b6a881d7ac6397cf9"


def sample_layer(raw):
    import mapbox_vector_tile

    assert sha(raw) == SAMPLE
    layer = mapbox_vector_tile.decode(raw)["road"]
    size = layer["extent"]
    lines = []
    for f in layer["features"]:
        p = f["properties"]
        assert p["rdCtg"] == 2 and "lfSpanTo" not in p

        def geo(xy):
            x, y = xy.T
            return np.column_stack(
                (
                    (14605 + x / size) / 16384 * 360 - 180,
                    np.degrees(
                        np.arctan(np.sinh(np.pi * (1 - 2 * (6040 - y / size) / 16384)))
                    ),
                )
            )

        lines.append(
            dict(
                code=p["ftCode"],
                rdCtg=2,
                geometry=sh.geometry.mapping(
                    sh.transform(sh.geometry.shape(f["geometry"]), geo)
                ),
            )
        )
    assert Counter(t["code"] for t in lines) == {2701: 14, 2721: 4}
    return lines


def scope(ids):
    import re

    lanes = read(FULL)["proof"]["lanes"]

    def blob(head, path):
        return subprocess.check_output(["git", "show", head + ":" + path])

    for n in ("12", "13", "14"):
        for path, pin in lanes[n]["pins"].items():
            raw = blob(lanes[n]["head"], path)
            assert sha(raw) == pin
            data = json.loads(raw)
            if isinstance(data, dict):
                data.pop("run160", None)
            assert not ids.intersection(re.findall("[a-f0-9]{64}", json.dumps(data)))
    prior = read("docs/snowrecon_b71_r15.json")
    honshu = set()
    for code, pin in prior["pins"].items():
        raw = Path(f"docs/snowrecon_b71_r12_{code}.json.gz").read_bytes()
        assert not code.startswith("01") and sha(raw) == pin
        honshu.update(json.loads(gzip.decompress(raw))["members"].values())
    head = "7ef096887b4987e1437d99e5e56ca65440461a36"
    raw = blob(head, "docs/snowrecon_b71_r16.json")
    assert json.loads(raw)["towns"].keys() == prior["towns"].keys()
    assert len(honshu) == 131857 and not ids & honshu
    return dict(
        hokkaido=len(ids),
        overlap=0,
        lanes12to14={k: lanes[k]["head"] for k in ("12", "13", "14")},
        honshu=len(honshu),
        lane16=head,
        digest16=sha(raw),
        lane17="No separate committed identities at fetch",
    )


def replay_legacy(rows):
    from snowrecon_r160_roads import available, network, local, geo

    # Replay the winning segments only. Search windows remain those
    # established by the original, pinned road surveys.
    pins = {
        "16/58420/24162": "923ec97c4ed89e0e871891bda08ad6997880cacbd6ae399c3d4aaa39a6d31219",
        "16/58402/24061": "a9e25be681f73fc2ba24233fcaccdd78b7c50e41ea757cfc6e86325fd68e61aa",
        "16/58433/24185": "b2a69ece2321f2ef19193b735d733d2a34867a9683dbf732eda63f153bac3cfb",
    }
    files = available()
    assert all(sha(files[k].read_bytes()) == v for k, v in pins.items())
    tree, refs = network(pins, files)
    for x in rows:
        point = local(sh.Point(x["point"]))
        i = tree.nearest(point)
        line = tree.geometries[i]
        assert point.distance(line) == x["road"]
        x["tile"], x["kind"] = refs[i]
        x["segment"] = sh.geometry.mapping(geo(sh.shortest_line(point, line)))
    return pins


def publish():
    rows, polygons = roads()
    pins = replay_legacy(rows)
    audit = read(T / "holds166")
    from snowrecon_r151_report import travel

    travel_rows = [
        dict(id=k, point=x["segment"]["coordinates"][0]) for k, x in audit.items()
    ]
    travel(rows + travel_rows, [])
    for item in travel_rows:
        audit[item["id"]]["travel"] = item["travel"]
    prev = read(inp.R165)
    frontier = prev["frontier"]
    identities = set(polygons) | {
        h for x in [*audit.values(), *frontier.values()] for h in x["members"]
    }
    c = read(inp.R164)["controls"]
    historical = next(
        v["excludedStation"]
        for v in read(inp.R158)["rows"].values()
        if v.get("config") == "3553623"
    )
    assert historical["road"] == read(inp.R149)["configurations"]["3553623"]["public"]
    best = max((x["crb"] for x in prev["cards"]), key=lambda x: x["median"])
    controls = dict(
        station3553623=historical,
        otaru=[c["otaru"], c["otaruRoad"]],
        native=[best["median"], best["p25"]],
    )
    data = dict(
        legacyPins=pins,
        roads=rows,
        shapes=polygons,
        holds=audit,
        frontier=frontier,
        coverage=prev["coverage"],
        scope=scope(identities),
        sample=sample_layer((T / "bv14").read_bytes()),
        controls=controls,
    )
    write(inp.R166, inp.stamped(inp.R166, data))


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
