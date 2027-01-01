"""Reconstitute the exact permitted polygons by hash without re-numbering the census."""

from snowrecon_b71_r14_native import *
from snowrecon_b71_r12_permit import measure_lots
import gzip, json

P15 = "docs/snowrecon_b71_r15"
W = T / "lane15"
W.mkdir(exist_ok=True)


@lru_cache(None)
def base15():
    return read(OLD + ".json")["correction"]


def ledger15(k):
    assert not k.startswith("01")
    p = Path(OLD + "_" + k + ".json.gz")
    assert hashfile(p) == base15()["pins"][k]
    return json.loads(gzip.decompress(p.read_bytes()))


def restore15(k):
    disk()
    target = W / ("parts" + k)
    if target.exists():
        return
    graph = ledger15(k)
    forest = read(OLD + "_forest.json")["towns"][k]
    lookup = {h: int(i) for i, h in graph["members"].items()}
    lookup.update({h: r["ordinal"] for h, r in forest.items()})
    lookup.update({h: r["ordinal"] for h, r in graph["prior"].items()})
    out = {}
    if lookup:
        src = base.verified(census()["towns"][k]["file"])
        assert hashfile(src) == ledger()["archives"][k]

        def save(buf):
            for h, g in zip(ids(buf), buf):
                if h in lookup:
                    out[lookup[h]] = g

        raw = W / ("all" + k)
        if raw.exists():
            out = pickle.loads(raw.read_bytes())
        elif k == K:
            save(pickle.loads((T / "wholeN").read_bytes()))
        else:
            buf = []
            for g, _ in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(src)):
                buf.append(g)
                if len(buf) == 5000:
                    save(buf)
                    buf = []
            if buf:
                save(buf)
        assert len(out) == len(lookup), (k, len(out), len(lookup))
        if not raw.exists():
            raw.write_bytes(pickle.dumps(out))
        index = sorted(map(int, graph["edges"]))
        if index:
            expected = {r["ordinal"]: r for r in forest.values()}
            expected.update({r["ordinal"]: r for r in graph["prior"].values()})

            # A13 is windowed before projection. Match both lane 12 extents exactly,
            # including forest lots with zero remainder in the first window.
            def replay(rows):
                selection = [r["ordinal"] for r in rows.values() if r["ordinal"] in out]
                if selection:
                    yield from zip(selection, measure_lots(k, np.array([out[i] for i in selection])))

            for i, (r, a) in (*replay(forest), *replay(graph["prior"])):
                if (
                    r["clips"] != expected[i]["clips"]
                    or abs(r["retained_m2"] - expected[i]["retained_m2"]) >= 1e-5
                ):
                    raise AssertionError((k, i, r, expected[i]))
                if r["trimmed"]:
                    out[i] = a
        changed = {i for i in index if expected[i]["trimmed"]}
        out = {int(i): out[int(i)] for i in graph["members"]}
        for i in out:
            if i not in changed:
                out[i] = v.local(out[i])
    target.with_suffix(".part").write_bytes(pickle.dumps(out))
    target.with_suffix(".part").replace(target)
    print(k, len(out), flush=True)


@lru_cache(2)
def pieces(k):
    return pickle.loads((W / ("parts" + k)).read_bytes())


def site15(k, t):
    return v.geo(sh.union_all([pieces(k)[i] for i in t], grid_size=1e-6))


if __name__ == "__main__":
    order = sys.argv[1:] or list(base15()["pins"])
    with mp.get_context("fork").Pool(5, maxtasksperchild=1) as pool:
        list(pool.imap_unordered(restore15, order))
