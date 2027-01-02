"""Import prior evidence only. Held blocks are indexed by original whole-lot ordinal."""

from snowrecon_b71_r27_reduce import *
from snowrecon_b71_r24_cache import manifest
from snowrecon_b71_r26_run import local as inherited
import snowrecon_b71_r10_land as land
from snowrecon_b71_r25_pair import map_coordinates

D = T / "lane28"
PREFIX = "docs/snowrecon_b71_r28"
BASE = "eea54fe0a39f769f9a15c3f83abac9c79e9e6916"
SCOPE = Path("scripts/snowrecon_b71_r28_scope.json.gz")
TOWNS = ["06203", "06365"]


def packed(p):
    return json.load(gzip.open(p))


def save(p, x):
    Path(p).write_bytes(
        gzip.compress(json.dumps(x, separators=(",", ":"), allow_nan=False).encode(), mtime=0)
    )


def spikes(a, tf, path):
    xy = sh.get_coordinates(v.local(sh.LineString(path)))
    d = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    pts = []
    scale = []
    for start, end, m0 in zip(xy, xy[1:], d):
        n0 = math.ceil(m0)
        if n0:
            pts.extend(np.linspace(start, end, n0, endpoint=False))
            scale.extend([m0 / n0] * n0)
    px, py = (~tf) * core.transformer(32654, 3857)(*np.array(pts + [xy[-1]]).T)
    z = map_coordinates(a, [py - 0.5, px - 0.5], order=1, cval=np.nan)
    angles = np.degrees(np.arctan2(abs(np.diff(z)), scale))
    assert np.all(np.isfinite(angles))
    return dict(
        m=float(d.sum()),
        peak=float(angles.max()),
        overM=float(np.sum(np.array(scale)[angles > 25])),
        spikes=[[int(i), scale[i], angles[i]] for i in np.flatnonzero(angles > 25)],
    )


def hold(k, t):
    with patch.object(land, "T", D24):
        gs = land.whole(k)
    mask = sh.union_all([climate.mesh_cell(u) for u, row in t["cells"].items() if row[-1] == "pass"])
    sh.prepare(mask)
    ix = np.flatnonzero(sh.intersects(mask, gs) & ~sh.touches(gs, mask))
    assert len(ix) == t["flags"]["no cached public corridor"]
    ps = v.local(gs[ix])
    keys = sorted(t["missing"] + list(t["road"]))
    tr = sh.STRtree(ps)
    blocks = {}
    for u in keys:
        js = tr.query(v.local(n.road.bounds(u)), predicate="dwithin", distance=1000)
        if len(js):
            blocks[u] = sorted(map(int, js))
    print(k, len(ix), len(blocks), flush=True)
    return dict(
        index=ix.tolist(),
        hashes=land.ids(gs[ix]),
        blocks=blocks,
        archive=t["archive"],
        whole=hashfile(D24 / ("whole" + k)),
        known=t["road"],
    )


def history():
    old = {u for f in T.glob("lane*/used17") for u in read(f)}
    for i in range(12, 27):
        z = lane(i)
        for k in ("dem", "tiles", "receipts"):
            if isinstance(z.get(k), dict):
                old.update(z[k])
    for j in [25, 26]:
        old.update(read(T / f"lane{j}/tiles"))
    return old


def build():
    setup24()
    write(D / "before", manifest())
    z = lane(27)
    t = packed(P24 + "_native.json.gz")
    _, a = data24()
    used = {
        u
        for i, r in packed("docs/snowrecon_b71_r27_search.json.gz")
        for j in a[i]["idx"]
        if j
        for u in t["lots"][K][str(j)]["keys"]
        if not t["pins"][u]
    }
    assert len(used) == 81
    old = history()
    status = {}
    for u in sorted(used):
        p = inherited(u)
        status[u] = (
            "partial"
            if p.is_file() and p.stat().st_size
            else (
                "recorded empty"
                if p.exists() or p.with_suffix(".error").exists() or u in old
                else "never requested"
            )
        )
    print(Counter(status.values()), flush=True)
    sites = {}
    for h, x in z["newSites"].items():
        cat = x["cat"]
        r = dict(
            group=x["group"],
            lift=x["lift"]["line"],
            descent=x["trial"]["reference"],
            status=x["status"],
            endGap=x["endGap"],
        )
        if cat.get("feasible"):
            p = v.geo(shape24(K, x["group"]))
            path = [r["lift"][1], *cat["path"], r["descent"][0]]
            s = spikes(*v.source(p, x["keys"])[:2], path)
            assert all(s[k0] == cat["native"][k0] for k0 in ["m", "peak"])
            r.update(original=s, path=path)
        sites[h] = r
    print(len(sites), flush=True)
    c = packed("docs/snowrecon_b71_r27_census.json.gz")
    towns = {k: hold(k, c["towns"][k]) for k in TOWNS}
    files = [
        "scripts/snowrecon_" + f + ".py"
        for f in (
            "routes",
            "hok_b71_r4_report",
            "b71_r25_pair",
            "b71_r27_reduce",
            "snowline",
            "field102",
        )
    ] + ["docs/snowrecon_b71_r27" + suffix for suffix in (".json", "_census.json.gz", "_search.json.gz")]
    save(
        SCOPE,
        dict(
            base=BASE,
            pins={p: hashfile(Path(p)) for p in files},
            sites=sites,
            towns=towns,
            missing=status,
            grade=25,
            roadKeys=400,
            demKeys=500,
            searches=80000,
            queue=778941,
        ),
    )


if __name__ == "__main__":
    build()
