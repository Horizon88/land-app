"""Clip cached MLIT mesh cells to N03 boundaries in the lane 24 projection."""

from snowrecon_b71_r24_snow import *
from snowrecon_b71_r26_scope import D, P
import gzip


def atlas():
    scope = read(P)
    prior = json.load(gzip.open(P24 + "_census.json.gz"))
    assert prior["snow"] == hashfile(T / "snow")
    north = {"02", "03", "05"}
    out = {}
    pins = {}
    wanted = scope["former"]
    for pref in sorted(north | {k[:2] for k in wanted}):
        p = CACHE / "closed" / f"N03-20260101_{pref}_GML.zip"
        assert p.exists(), p
        pins[p.name] = hashfile(p)
        towns = defaultdict(list)
        with fiona.open("zip://" + str(p)) as f:
            for r in f:
                k = r["properties"]["N03_007"]
                if k and k.isdigit() and (pref in north or k in wanted):
                    towns[k].append(r)
        for k, rows in sorted(towns.items()):
            g = sh.union_all([sh.make_valid(sh.geometry.shape(r["geometry"])) for r in rows])
            a, b, c, d = g.bounds
            codes = [
                climate.mesh_code((j + 0.5) / 120, 100 + (i + 0.5) / 80)
                for i in range(int((a - 100) * 80), int((c - 100) * 80) + 1)
                for j in range(int(b * 120), int(d * 120) + 1)
            ]
            cells = np.array([climate.mesh_cell(u) for u in codes])
            sh.prepare(g)
            ix = np.flatnonzero(sh.intersects(g, cells))
            ha = sh.area(v.local(sh.intersection(cells[ix], g))) / 10000
            data = {}
            totals = Counter()
            for j, area in zip(ix, ha):
                if area <= 0:
                    continue
                u = codes[j]
                cm = table()["G02-22"].get(u)
                verdict = climate.verdict(cm, 172, 10.709340522994108) or "unknown"
                data[u] = [cm, float(area), verdict]
                totals[verdict] += area
            if k in prior["towns"]:
                assert data == prior["towns"][k]["cells"], k
            out[k] = dict(
                name=rows[0]["properties"]["N03_004"],
                ha=totals,
                totalHa=float(ha.sum()),
                passing=sum(x[2] == "pass" for x in data.values()),
                cells=data,
            )
        print(pref, len(towns), flush=True)
    print("unmatched", set(wanted) - out.keys())
    prefixes = {u[:4] for t in out.values() for u in t["cells"]}
    z = dict(
        towns=out,
        n03=pins,
        snow=prior["snow"],
        mesh={
            k: h
            for k, h in read(T / "snow")["pins"].items()
            if k.startswith("G02-22") and k[7:11] in prefixes
        },
    )
    Path("docs/snowrecon_b71_r26_atlas.json.gz").write_bytes(
        gzip.compress(json.dumps(z, separators=(",", ":")).encode(), mtime=0)
    )


if __name__ == "__main__":
    atlas()
