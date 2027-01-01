"""Honshu 1 km cells, independent of the optional 5 m gap evidence."""

from snowrecon_r154 import *
import rasterio


def grid():
    members = defaultdict(list)
    for code, x in read(T / "inv").items():
        if x["status"] != "verified":
            continue
        g = load("town" + code)
        w, s, e, n = g.bounds
        codes = [
            hs.climate.mesh_code((j + 0.5) / 120, (i + 0.5) / 80)
            for i in range(int(w * 80), int(e * 80) + 1)
            for j in range(int(s * 120), int(n * 120) + 1)
        ]
        sh.prepare(g)
        for k in np.array(codes)[
            sh.intersects(g, [hs.climate.mesh_cell(k) for k in codes])
        ]:
            members[str(k)].append(code)
    folder = ROOT / "closed"
    hashes = read("scripts/snowrecon_g02_22.json")["sha256"]
    pins = {
        key: val
        for key, val in hashes.items()
        if (folder / f"G02-22_{key}-jgd_GML.zip").exists()
    }
    print("missing", set(k[:4] for k in members) - pins.keys())
    with patch.object(hs.climate, "CACHE", folder):
        snow = hs.climate.load_mesh(
            {k for k in members if k[:4] in pins}, pins, source="G02-22"
        )
    rows = {}
    for k, codes in sorted(members.items()):
        cm = snow.get(k)
        x = rows[k] = dict(
            towns=codes,
            cm=cm,
            live=hs.climate.verdict(cm, FLOOR["threshold"], FLOOR["se"]),
        )
        if cm is not None:
            x["margin"] = cm - (FLOOR["threshold"] + FLOOR["se"])
        x["stop"] = (
            "terrain"
            if x["live"] == "pass"
            else "snow" if cm is not None else "snow unavailable"
        )
    dump(T / "live", rows)
    print(Counter(x["stop"] for x in rows.values()), flush=True)


def adjacent(k):
    p = hs.climate.mesh_cell(k).centroid
    return [
        hs.climate.mesh_code(p.y + j / 120, p.x + i / 80)
        for i in [-1, 0, 1]
        for j in [-1, 0, 1]
    ]


def belt154():
    cells = read(T / "live")
    zones = defaultdict(set)
    for k, x in cells.items():
        if x["stop"] == "terrain":
            for j in adjacent(k):
                p = hs.climate.mesh_cell(j).centroid
                zones[int(p.x), int(p.y)].add(j)
    pins = {}
    evidence = {}
    for (i, j), keys in sorted(zones.items()):
        name = f"Copernicus_DSM_COG_10_N{j}_00_E{i}_00_DEM"
        f = fetch(
            f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif",
            T / (name + ".tif"),
        )
        pins[name] = digest(f)
        with rasterio.open(f) as src:
            z = src.read(1)
            tx = src.transform
        for k in sorted(keys):
            w, s, e, n = hs.climate.mesh_cell(k).bounds
            a, b = ~tx * (w, n)
            c, d = ~tx * (e, s)
            v = z[max(0, round(b)) : round(d), max(0, round(a)) : round(c)]
            if not v.size or np.min(v) < -100:
                continue
            dy, dx = np.gradient(
                v, 111132 * abs(tx.e), 111320 * tx.a * math.cos(math.radians(s))
            )
            angles = np.degrees(np.arctan(np.hypot(dx, dy)))
            evidence[k] = dict(
                lo=float(v.min()),
                hi=float(v.max()),
                share=float(((angles >= 15) & (angles <= 35)).mean()),
            )
    for k, x in cells.items():
        if x["stop"] != "terrain":
            continue
        if k not in evidence:
            x["stop"] = "missing terrain"
            continue
        a = [evidence[v] for v in adjacent(k) if v in evidence]
        x.update(
            evidence[k],
            known=len(a),
            relief=max(v["hi"] for v in a) - min(v["lo"] for v in a),
        )
        x["stop"] = (
            "slope"
            if x["share"] < 0.3
            else (
                "qualified"
                if x["relief"] >= 150
                else "relief" if len(a) == 9 else "unresolved"
            )
        )
    print(Counter(v["stop"] for v in cells.values()))
    dump(T / "belt154", dict(cells=cells, pins=pins))


if __name__ == "__main__":
    grid()
    belt154()
