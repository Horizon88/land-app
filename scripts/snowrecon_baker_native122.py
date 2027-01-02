"""One temporary USGS source at a time, on the #767 lattice."""

from snowrecon_baker122 import *
from snowrecon_eor_native120 import (
    utm,
    inv,
    rio,
    np,
    geometry_mask,
    hashlib,
    route_grid,
)
from snowrecon_sweep109 import base_angle
from rasterio import Affine


def stage():
    keys = next(g for g in read(W / "groups41001.json") if "B02035" in g)
    raw = read(W / "geometry41001")
    p = transform(
        utm, sh.union_all([sh.from_wkb(raw[k]) for k in keys])
    ).envelope.buffer(35)
    x, y, X, Y = p.bounds
    assert 400000 < x < X < 410000 and 4960000 < y < Y < 4970000
    left = 3 * np.floor(x / 3)
    top = 3 * np.ceil(Y / 3)
    z = np.full((int(top - y) + 3, int(X - left) + 3), np.nan, "float32")
    sources = next(
        r["products"] for r in read(OLD / "native.json") if r["id"] == BASE[0]
    )
    for i, v in enumerate(sources):
        guard = df()
        assert guard["free"] >= 6 * 2**30
        with patch.multiple(native, W=W, D=D):
            path = native.tile(v, p)
        assert path.parent == W and not path.is_symlink()
        fetched = df()
        with rio.open(path) as src:
            col, row = (~src.transform) * (left, top)
            assert max(abs(round(col) - col), abs(round(row) - row)) < 0.001
            win = rio.windows.Window(round(col), round(row), z.shape[1], z.shape[0])
            if not i:
                t = src.window_transform(win)
            a = src.read(1, window=win, masked=True).filled(np.nan)
            use = np.isfinite(a) & ~np.isfinite(z)
            z[use] = a[use]
        used = df()
        path.unlink()
        (W / (path.name + ".spans")).unlink(missing_ok=True)
        d = read(D / "disk.json")
        d["tiles"].append(
            dict(
                url=v["url"],
                before=guard,
                fetched=fetched,
                used=used,
                cells=int(use.sum()),
                deleted=df(),
            )
        )
        save(D / "disk.json", d)
        print(path.name, use.sum(), flush=True)
    assert df()["free"] > 6 * 2**30
    np.save(W / "window", z)
    save(W / "affine", list(t))


def crop(g):
    p = transform(utm, g)
    x, y, X, Y = p.bounds
    left = 3 * np.floor((x - 9) / 3)
    top = 3 * np.ceil((Y + 9) / 3)
    t = Affine(*read(W / "affine")[:6])
    col, row = map(round, (~t) * (left, top))
    z = np.load(W / "window.npy", mmap_mode="r")[
        row : row + int(top - y) + 10, col : col + int(X - left) + 10
    ]
    t = t * Affine.translation(col, row)
    mask = geometry_mask([p], z.shape, t, invert=True)
    assert np.isfinite(z[geometry_mask([p.buffer(5)], z.shape, t, invert=True)]).all()
    return z, t, p, mask


if __name__ == "__main__":
    stage()


def shapes():
    return {k: sh.from_wkb(v) for k, v in read(W / "land41001").items()}


def union(ps, keys):
    return sh.union_all([ps[k] for k in sorted(keys)])


def desk():
    ps = shapes()
    keys = next(g for g in read(W / "groups41001.json") if BASE[0].split("-")[0] in g)
    contacts = read(D / "contacts.json")
    before = read(D / "precheck.json")["sites"][BASE[0]]
    base = BASE[0].split("-")
    z, t, p, mask = crop(union(ps, base))
    digest = hashlib.sha256(z[mask].tobytes()).hexdigest()
    assert digest == next(
        r["sha256"] for r in read(OLD / "native.json") if r["id"] == BASE[0]
    )
    raw = np.load(W / "window.npy", mmap_mode="r")
    a, b = route_grid(raw, Affine(*read(W / "affine")[:6]), 26911)
    slope = base_angle(a)
    low, high = us.CFG["ski_degrees"]
    ski = (slope >= low) & (slope <= high)

    def geom(k):
        return transform(utm, ps[k])

    rawcells = {
        k: np.flatnonzero(geometry_mask([geom(k)], a.shape, b, invert=True) & ski)
        for k in keys
    }
    edges = {
        k: {
            j for j, v in contacts[k]["neighbors"].items() if v.get("retained_m", 0) > 0
        }
        for k in keys
    }

    def attached(lots):
        reached = {base[0]}
        for _ in lots:
            reached |= set(lots) & set.union(*(edges[k] for k in reached))
        return len(reached) == len(lots)

    def tally(k, f):
        return int(np.sum(a.flat[rawcells[k]] >= f["floor_m"]))

    rows = []
    for count in (1, 2):
        for extra in combinations(sorted(set(keys) - set(base)), count):
            lots = base + list(extra)
            if not attached(lots):
                continue
            g = union(ps, lots)
            f = fit(g)
            assert f["floor_m"] is not None
            cells = {k: tally(k, f) for k in extra}
            rows.append(
                dict(
                    id="-".join(lots),
                    lots=lots,
                    added=list(extra),
                    fit=f,
                    area_m2=g.area,
                    ski_cells=cells,
                    added_ski_ac=sum(cells.values()) * 9 / us.ACRE,
                    screen="no ski cells" if not all(cells.values()) else "ranked",
                )
            )
    rows.sort(
        key=lambda r: (
            r["screen"] != "ranked",
            -r["added_ski_ac"],
            len(r["added"]),
            r["id"],
        )
    )
    for i, r in enumerate(rows):
        if i < 8 and r["screen"] == "ranked":
            r["screen"] = "replay"
        print(
            r["added"],
            r["ski_cells"],
            round(r["added_ski_ac"], 2),
            r["fit"]["floor_m"],
            r["screen"],
            flush=True,
        )
    save(D / "desk.json", rows)


def replay():
    ps = shapes()
    for r in read(D / "desk.json"):
        if r["screen"] != "replay":
            continue
        path = D / (r["id"] + ".json")
        if path.exists():
            continue
        g = union(ps, r["lots"])
        window = crop(g)
        with patch.object(native, "grid", return_value=window), patch.multiple(
            routes, grid=lambda _: window, D=D
        ):
            assert native.measure(r) == "further gates required"
            print(r["id"], r["stops"]["best"], flush=True)
            assert r["stops"]["best"]["margin_m"] >= 0
            evidence = routes.evaluate(r)
            parts = routes.all_stops(r)
        assert max(x["days"] for x in parts) == evidence["terrain"]["days"]
        days = evidence["terrain"]["days"]
        r.update(
            **evidence,
            components=parts,
            outcome="capacity_met" if days >= 3 else "capacity_short",
            shortfall_days=max(0, 3 - days)
        )
        save(path, r)
        print(r["id"], days, flush=True)


def account():
    """Partition each measured stop component across the lots, holding its floor fixed."""
    from scipy.sparse.csgraph import connected_components
    from snowrecon_sweep109 import rt

    ps = shapes()
    before = read(D / "precheck.json")["sites"][BASE[0]]
    archive = read(OLD / "capacity.json")[BASE[0]][0]
    report = {}
    for f in sorted(D.glob("B*.json")):
        r = read(f)
        lots = r["lots"]
        own = r["fit"]
        parts = r["components"]
        assert (
            len(parts) == 1
            and r["component_fit"]["floor_m"]
            == own["floor_m"]
            == before["fit"]["floor_m"]
        )
        raw, t, p, _ = crop(union(ps, lots))
        z, t = route_grid(raw, t, 26911)
        mask = geometry_mask([p], z.shape, t, invert=True)
        a, b, length, grade = rt.links(z, mask, p, t)
        ok = abs(grade) <= 25
        graph = rt.csr_matrix((length[ok], (a[ok], b[ok])), shape=(z.size, z.size))
        _, labels = connected_components(graph, directed=False)
        reach = mask & (labels.reshape(z.shape) == labels[r["endpoint"]["stop_cell"]])
        slope = base_angle(z)
        lo, hi = us.CFG["ski_degrees"]
        ski = reach & (slope >= lo) & (slope <= hi) & (z >= own["floor_m"])
        assert ski.sum() * 9 / us.ACRE == parts[0]["ski_ac_above_floor"]
        alloc = {}
        remaining = ski.copy()
        for k in lots:
            m = geometry_mask([transform(utm, ps[k])], z.shape, t, invert=True)
            alloc[k] = int((remaining & m).sum())
            remaining &= ~m
        assert not remaining.any()
        roles = {}
        for k in r["added"]:
            without = fit(union(ps, set(lots) - {k}))
            assert without["floor_m"] == own["floor_m"]
            # Keeping every other reachable ski cell is optimistic if the removal disconnects land.
            area = (int(ski.sum()) - alloc[k]) * 9 / us.ACRE
            d = us.capacity(area, parts[0]["vert_above_floor_m"])["private_tracked"][
                "days_without_refill"
            ]
            roles[k] = dict(
                without_fit=without,
                held_vertical_days=d,
                role=role(
                    0,
                    before["terrain"]["road_m"],
                    r["terrain"]["road_m"],
                    d,
                    r["terrain"]["days"],
                ),
            )
        report[r["id"]] = dict(
            reachable_ski_cells=alloc,
            roles=roles,
            days=r["terrain"]["days"],
            gain=r["terrain"]["days"] - archive["days"],
        )
        print(r["added"], alloc, flush=True)
    save(D / "attribution.json", report)


def check_original():
    ps = shapes()
    out = {}
    for k in BASE + list(read(D / "attribution.json")):
        r = read((OLD if k in BASE else D) / (k + ".json"))
        ks = k.split("-")
        track = [
            transform(fs.xy, sh.LineString(p["polyline"]))
            for p in r["route"]["paths"].values()
        ]
        route = [j for j in ks if any(p.intersection(ps[j]).length > 0 for p in track)]
        f = fit(union(ps, route))
        assert f["floor_m"] == r["component_fit"]["floor_m"]
        out[k] = dict(route_lots=route, route_fit=f)
        if "B04405" in ks:
            reduced = fit(union(ps, set(ks) - {"B04405"}))
            assert reduced["floor_m"] == f["floor_m"]
            out[k].update(without_B04405=reduced, B04405="centroid_only")
    save(D / "route-fits.json", out)
