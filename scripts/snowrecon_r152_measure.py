"""Pinned native replays and footprint-only acquisition."""

from snowrecon_r152 import *
import snowrecon_r151_cells as cells
import snowrecon_r146 as terrain
import re

ROOT = Path.home() / ".cache/snowrecon"
DEST = ROOT / "r152"
DEST.mkdir(exist_ok=True)
pins = {**read(T / "r4_ledger")["pins"], **read(inp.R151)["pins"]}
original = locate


@lru_cache(None)
def index():
    paths = collections.defaultdict(list)
    for folder in [
        *sorted(ROOT.glob("hok-b71*")),
        *sorted(ROOT.glob("r1*")),
        Path("/tmp/bst125/dem"),
        *sorted(Path("/tmp").glob("*/dem")),
        Path("/tmp/dem_cache"),
    ]:
        for d, _, files in os.walk(folder):
            for f in files:
                match = re.fullmatch(r"(?:dem1a_png-)?(17-\d+-\d+\.png|16-\d+-\d+)", f)
                if match:
                    paths[match[1]].append(Path(d) / f)
    return paths


@lru_cache(None)
def path(k):
    name = k.replace("/", "-") + (".png" if k.startswith("17/") else "")
    for f in [original(k), *index()[name]]:
        if (
            k.startswith("16/")
            and f.exists()
            and f.stat().st_size
            and not f.read_bytes().lstrip().startswith(b"{")
        ):
            continue
        if f.exists() and (k not in pins or digest(f) == pins[k]):
            return f
    return DEST / name


native.locate = path
m.native = lambda k: path("/".join(map(str, k)))
m.rdcl_file = path


def acquire152(keys):
    missing = [k for k in keys if not path(k).exists()]
    if len(list(DEST.glob("17-*"))) + len(missing) > 3000:
        return False
    with patch.object(cells, "CACHE", DEST), ThreadPoolExecutor(2) as pool:
        list(pool.map(cells.acquire, [tuple(map(int, k.split("/"))) for k in missing]))
    for k in keys:
        if k in pins:
            assert digest(path(k)) == pins[k], k
    return True


def controls152():
    def loader(x, y, z):
        k = f"{z}/{x}/{y}"
        if not path(k).exists():
            assert acquire152([k])
        return m.load(x, y, z)

    with patch.object(m.lidar, "load", loader):
        q = m.replay_controls()
    assert q == read(inp.R147)["controls"] or q == read(inp.R145)["controls"]
    print(q, flush=True)
    out = []
    m.lidar.load = m.load
    for x in read(T / "r4")["covers"]:
        g = sh.union_all([belt.shape(y) for y in x["members"]])
        assert r.gid(g) == x["id"]
        assert acquire152(x["keys"])
        v = evaluate(g, x["keys"], dict(lines=[x["lift"]]))[0]
        assert abs(v["median"] - x["trial"]["median"]) < 1e-7
        p = local(sh.Point(x["lift"]["line"][0]))
        road = min(
            line.distance(p)
            for k in pins
            if k.startswith("16/") and path(k).exists()
            for line, kind in m.roads(k)
        )
        assert road == x["road"]["m"], (road, x["road"]["m"])
        print(x["id"][:8], v["median"], road, flush=True)
        out.append([v["median"], road])
    dump(T / "controls", dict(q, covers=out))


if __name__ == "__main__":
    controls152()


def vote152(g, keys, fit):
    src = source(g, keys)
    old.d = {"cells": [opp.snow.mesh_code(*x["line"][0][::-1]) for x in fit["lines"]]}
    old.snow_values.cache_clear()
    with patch.object(old.batch, "raw", lambda bounds: src):
        return r3.vote(g, fit)


def attempt_void(line, keys):
    lift = local(sh.LineString(line))
    base = sh.Point(lift.coords[0])
    src = source(geo(lift.buffer(12)), keys)

    def count(geom):
        mask = r3.geometry_mask(
            [core.to_metres(geo(geom), 3857)],
            src[0].shape,
            src[1],
            invert=True,
            all_touched=True,
        )
        return int((mask & ~np.isfinite(src[0])).sum())

    return dict(
        baseVoid=count(base),
        lineVoid=count(lift),
        corridorVoid=count(lift.buffer(10)),
        tracks=[None] * 16,
    )


def outer():
    d, a = read(OUT), read(inp.R151)
    cards = {str(x["block"]): x for x in a["cards"]}
    out = {}
    for i in ["38"] + sorted(
        [i for i, x in a["results"].items() if x["status"] == "pending"],
        key=lambda i: i not in cards,
    ):
        x = a["results"][i]
        keys = d["rows"][int(i)]["keys"]
        assert acquire152(keys)
        f = x["fit"]
        z = dict(
            coverage=f["coverage"],
            reason=x["reason"],
            margin=x["margin"],
            limit=x["limit"],
            status="pending",
            samples=[],
            tiles=len(keys),
        )
        if i in cards:
            g = belt.shape(cards[i]["geometry"])
            assert r.gid(g) == cards[i]["id"]
            v = measure(g, keys)
            assert v["fit"] == f
            trials = vote152(g, keys, f)
            assert json.loads(json.dumps(trials)) == x["traces"]
            z["samples"] = [
                {
                    k: t[k]
                    for k in (
                        "baseVoid",
                        "lineVoid",
                        "corridorVoid",
                        "tracks",
                        "median",
                        "p25",
                        "votes",
                        "index",
                    )
                }
                for t in trials
            ]
            if i == "38":
                assert (trials[0]["median"], trials[0]["p25"]) == (
                    105.34310570531139,
                    104.04935222036457,
                )
                continue
            if any(
                t["baseVoid"] or t["lineVoid"] or t["corridorVoid"] or any(t["tracks"])
                for t in trials
            ):
                z["reason"] = "unresolved (void on route)"
            else:
                z["status"] = "fail"
        else:
            if f.get("attempt"):
                z["samples"] = [attempt_void(f["attempt"]["line"], keys)]
            z["diagnostic"] = z["reason"]
            z["reason"] = "incomplete DEM1A, no qualifying lift or return to trace"
        out[i] = z
        print(i, z["reason"], flush=True)
    assert len(out) == 66
    dump(T / "outer", out)


def jobs():
    c = read(T / "r4_census")
    s = read(SCOPE152)
    pool = {}
    for f in sorted(T.glob("geom0*")):
        pool.update(load(f.name))
    gs = {}
    skip = {}
    for i in s["order"]:
        ix = c["groups"][int(i)]
        ids = [c["ids"][j] for j in ix]
        if i in s["blocked"]:
            skip[i] = "reserved"
            continue
        if any(h not in pool for h in ids):
            skip[i] = "no verified archive"
            continue
        g = sh.union_all([pool[h] for h in ids])
        assert abs(local(g).area - c["rows"][i]["area"]) < 1, i
        gs[i] = g
    print(len(gs), collections.Counter(skip.values()), flush=True)
    save("sites", gs)
    dump(T / "skip", skip)


def sweep():
    assert (T / "outer").exists()
    c = read(T / "r4_census")
    for i, g in load("sites").items():
        f = T / ("job" + i)
        if f.exists():
            continue
        belt.guard()
        keys = c["rows"][i]["keys"]
        if not acquire152(keys):
            break
        z = measure(g, keys)
        dump(f, z)
        print(
            i,
            len(keys),
            z["fit"].get("reason"),
            [(t["status"], t["median"]) for t in z["trials"][:1]],
            flush=True,
        )
