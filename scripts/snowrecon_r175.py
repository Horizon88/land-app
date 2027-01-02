"""Read-only Sapporo ward screen. No parcel extraction before snow."""

from pathlib import Path
import hashlib, json, sys
from snowrecon_r172 import CACHE, DOC, data, inp

CODES = ("01102", "01103", "01104", "01105", "01108", "01110")
MANIFEST = Path("scripts/snowrecon_moj2026.json")


def snapshot():
    return {
        p.name: dict(
            bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()
        )
        for p in sorted((CACHE / "moj").iterdir())
        if p.is_file()
    }


def expected():
    return {
        Path(r["url"]).name: dict(bytes=r["bytes"], sha256=r["sha256"])
        for r in json.loads(MANIFEST.read_bytes())
        if Path(r["url"]).name[:5] in CODES
    }


def cells():
    def offline(event, args):
        if event in ("socket.connect", "socket.getaddrinfo"):
            raise RuntimeError("offline")

    sys.addaudithook(offline)
    before = snapshot()
    assert before == expected() and len(before) == 6
    import snowrecon_r145 as m

    def mesh_cells(g):
        w, b, e, n = g.bounds
        for u in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
            for v in range(int(b * 120), int(n * 120) + 1):
                code = m.opp.snow.mesh_code((v + 0.5) / 120, 100 + (u + 0.5) / 80)
                yield code, sh.box(
                    100 + u / 80, v / 120, 100 + (u + 1) / 80, (v + 1) / 120
                )

    import shapely as sh
    import rasterio
    from snowrecon_candidate_book import PIN
    from functools import lru_cache

    japan = m.opp.scan.japan
    japan.N03 = CACHE / "preserved-pr197-scan/ci-home/N03-20260101_01_GML.zip"
    parts = {k: [] for k in CODES}
    names = {}
    for f in m.opp.scan.boundaries():
        p = f["properties"]
        k = p["N03_007"]
        if k in parts:
            assert p["N03_001"] == "北海道"
            names[k] = p["N03_004"] + p["N03_005"]
            parts[k].append(sh.make_valid(sh.geometry.shape(f["geometry"])))
    areas = {}
    points = {}
    wards = {}
    for k, v in parts.items():
        g = sh.union_all(v)
        wards[k] = g
        areas[k] = {}
        for code, b in mesh_cells(g):
            clip = g.intersection(b)
            if clip.area:
                areas[k][code] = m.core.to_metres(clip, 32654).area / 10000
                points[code] = list(b.centroid.coords[0])
    d = m.depths(set(points))
    zone = data("r145")["zone"]
    print(len(points), {k: len(v) for k, v in d.items()}, flush=True)
    pins = {}

    @lru_cache(None)
    def layer(name):
        path = Path("/tmp/book95") / (name + ".tif")
        assert m.digest(path) == PIN[name]
        pins[name] = PIN[name]
        with rasterio.open(path) as src:
            return src.read(1), src.transform

    records = {}
    for code, pt in sorted(points.items()):
        name = f"Copernicus_DSM_COG_10_N{int(pt[1])}_00_E{int(pt[0])}_00_DEM"
        a, tf = layer(name)
        i, j = map(int, ~tf * tuple(pt))
        z = float(a[j, i])
        assert 0 <= z < 4000, (pt, z)
        r = m.snow(pt, z, "Shiribeshi" if pt[0] <= 141.6 else "Kamikawa", d)
        assert r["code"] == code
        r.update(
            source=name,
            zone145=zone.get(code),
            tier=(
                "strict"
                if r["strict"]
                else (
                    "wide"
                    if r["wide"]
                    else (
                        "live only"
                        if r["live"] == "pass"
                        else "unknown" if r["mesh"]["G02-12"] is None else "below"
                    )
                )
            ),
        )
        records[code] = r
    rows = []
    for k, ha in areas.items():
        tiers = {
            t: sum(v for c, v in ha.items() if records[c]["tier"] == t)
            for t in ("strict", "wide", "live only", "below", "unknown")
        }
        high = max(ha, key=lambda c: records[c]["mesh"]["G02-12"] or -1)
        g = wards[k]
        row = dict(
            id="R175-" + k,
            code=k,
            town=names[k],
            cells=ha,
            tiers=tiers,
            high=high,
            point=list(
                g.intersection(m.opp.snow.mesh_cell(high))
                .representative_point()
                .coords[0]
            ),
            area=m.core.to_metres(g, 32654).area / 10000,
            zoneHa=sum(v for c, v in ha.items() if c in zone),
        )
        print(
            k,
            names[k],
            tiers,
            high,
            records[high]["mesh"],
            row["area"] - sum(ha.values()),
            row["zoneHa"],
            flush=True,
        )
        assert tiers["below"] == sum(ha.values()) and not row["zoneHa"]
        assert abs(row["area"] - sum(ha.values())) < 0.00001
        row["geometry"] = sh.geometry.mapping(
            g.intersection(m.opp.snow.mesh_cell(high))
        )
        rows.append(row)
    from snowrecon_r151_report import travel

    travel(rows, [])
    assert before == snapshot()
    return dict(
        archives=before, n03=m.digest(japan.N03), dem=pins, rows=rows, cells=records
    )


LANE = "a5d7b10b0c3f047f9c0a3f683f019b115800d773"


def scope():
    import gzip, subprocess

    raw = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r23_census.json.gz"]
    )
    lots = json.loads(gzip.decompress(raw))["lots"]
    codes = {v["k"] for v in lots.values()}
    assert not codes.intersection(CODES) and not any(k.startswith("01") for k in codes)
    return dict(
        head=LANE,
        sha256=hashlib.sha256(raw).hexdigest(),
        laneLots=len(lots),
        intersection=0,
    )


def build():
    d = cells()
    assert all(c["live"] == "fail" for c in d["cells"].values())
    d.update(
        scope=scope(),
        restore="not run: gate closed",
        requests=0,
        census=dict(
            lots=0,
            sets=0,
            prior=0,
            fresh=0,
            measured=0,
            roles=[],
            leads=0,
            reason="No ward land passed live G02-12 v1",
        ),
    )
    return d


if __name__ == "__main__":
    d = build()
    (DOC / "snowrecon_r175.json").write_text(
        json.dumps(
            inp.stamped(inp.R175, d),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
