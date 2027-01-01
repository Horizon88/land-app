"""Rebuild only the unmeasured exact #612 footprints and two pending Weber grids."""

from native85 import *
from snowrecon_neighbour_evidence import access, travel
from snowrecon_ut_blocks_finish import contact
from summary76 import meter
from check_snowrecon_story import safe
import subprocess, shutil

D = Path("data/ut88")
W = edges.W = lots.WORK = lidar.W = n.WORK = measure.W = mosaic.W = Path(".west/ut88")
W.mkdir(exist_ok=True, parents=True)
base = read("data/ut85/review.json")
request = edges.requests.request


def guard():
    free = int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
    if free < 6 * 2**20 or (W / "stop").exists():
        (W / "stop").touch()
        raise RuntimeError("6 GiB stop")
    return free


def guarded(*args, **kw):
    free = guard()
    with (W / "before").open("a") as f:
        print(free, file=f)
    return request(*args, **kw)


def get_geo(c, ids):
    q = edges.query(
        c,
        where=ut.clause(sorted(ids)),
        outFields="PARCEL_ID",
        returnGeometry="true",
        outSR=32612,
        geometryPrecision=4,
    )
    g = {
        f["attributes"]["PARCEL_ID"]: sh.make_valid(geometry(f["geometry"]))
        for f in q["features"]
    }
    assert set(g) == set(ids) and len(g) == len(q["features"])
    return g


def morgan():
    prior = read("data/ut85/compare.json.gz")
    ids = set(i for k in prior["attention"] for i in k.split("+"))
    g = get_geo("Morgan", ids)
    adj = {}
    for i, p in g.items():
        adj[i] = [
            dict(parcel=j, private=v, **contact(p, q))
            for c, j, v, q in getlots("UT", "Morgan", p.buffer(6).bounds)
            if j != i and p.distance(q) <= 5 and re.fullmatch("[0-9-]+", j)
        ]
    out = {}
    for k, a in base["attention"].items():
        f = gate.site_fit(
            transform(project(32612, 4326), sh.union_all([g[i] for i in k.split("+")]))
        )
        assert f["floor_m"] == a["fit"]["floor_m"]
        out[k] = dict(
            a,
            historical=prior["historical"][str(a["old_floor_m"])],
            shortfall_m=150 - a["own"]["vertical_m"],
            recovery="ownership_unverified",
            reason="www.morgancountyutah.gov HTTP 403 in UT71. No retry. UGRC geometry alone cannot establish common ownership.",
        )
    write(W / "morgan", dict(layouts=out, contacts=adj))
    print("Morgan", len(out), sum(map(len, adj.values())), flush=True)


def prepare():
    keys = [k for k, a in base["options"].items() if "cap" in a["status"]] + list(
        base["backup"]
    )
    jobs = []
    for c in ["Cache", "Weber"]:
        ids = {
            i for k in keys if k.split("|")[1] == c for i in k.split("|")[-1].split("+")
        }
        geo = get_geo(c, ids)
        for key in keys:
            if key.split("|")[1] != c:
                continue
            row = base["options"][key]
            layers = {}
            for part in row["parts"]:
                lot = base["lots"][part]
                assert lot["boundary_ok"] and all(
                    b["area_m2"] == 0 for b in lot["boundaries"].values()
                )
                layers.update({part + "-" + j: v for j, v in lot["boundaries"].items()})
            p = sh.union_all([geo[i] for i in key.split("|")[-1].split("+")])
            g = transform(project(32612, 4326), p)
            fit = gate.site_fit(g)
            assert all(
                fit[j] == row["fit"][j] for j in ["floor_m", "stations", "n", "r2"]
            )
            write(stem(key), dict(fit=fit, boundaries=layers, land=row["land"]))
            stem(key).with_suffix(".wkb").write_bytes(p.wkb)
            jobs.append([key, None, None, sh.geometry.mapping(g)])
    data = access.build(Path.home() / ".cache/snowrecon/story/access", [("ut88", jobs)])
    write(W / "travel", {k: travel(data, k) for k in keys})
    write(W / "chosen", keys)
    print(len(keys), "fits", flush=True)


def run():
    for key in read(W / "chosen"):
        if stem(key).with_suffix(".lidar").exists():
            continue
        guard()
        k = key[3:]
        with patch.object(n, "ranked", lambda: [("UT", k)]), patch.object(
            n, "budget", lambda: int((W / "bytes").read_text())
        ), patch.object(n, "products", lambda p: sorted(products("UT", p))):
            n.run([k])
        shutil.rmtree(W / stem(key).stem, ignore_errors=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guarded):
        if not (W / "morgan").exists():
            morgan()
        if not (W / "chosen").exists():
            prepare()
        run()
