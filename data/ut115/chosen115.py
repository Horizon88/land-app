from check115 import *
import desk115, access115, access111
from native92 import access, travel


def choose():
    rows = [r for r in get("layouts") if r.get("stops", {}).get("supported")]
    return max(
        rows, key=lambda r: (r["stops"]["supported"]["return_m"], -len(r["lots"]))
    )


def run():
    row = choose()
    keys = row["lots"]
    stop = row["stops"]["supported"]
    key = "UT|Weber|" + "+".join(keys)
    target = identify("Weber", keys[0], None)
    assert target and all(target)

    def lookup(c, i):
        if i in keys:
            return target
        if i == "230070009":
            return ("", "")
        return identify(c, i, None) or ("", "")

    with patch.object(access111, "targets", lambda _: target), patch.object(
        access111, "identity", lookup
    ), patch.object(access111, "read", lambda path: {key: dict(supported=stop)}):
        save("chosen-chain", access111.walk(key))

    def source(f):
        return {key: dict(inside=stop)} if str(f).endswith("-stops.json") else read(f)

    with patch.object(desk115, "pair", keys), patch.object(
        desk115, "read", source
    ), patch.object(desk115, "save", lambda k, v: save("chosen-" + k, v)), patch.object(
        desk115.sale112, "write", lambda f, v: save("chosen-sale", v)
    ):
        desk115.evidence()


def gates():
    row = choose()
    folder = W / "grid"
    x, _, _, y = get("native")["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(folder / "block.npy", mmap_mode="r")
    lots = read(W / "kept")
    p = sh.union_all([sh.from_wkb(lots[i]) for i in row["lots"]])
    g = transform(s.project(32612, 4326), p)
    key = "+".join(row["lots"])
    r = n.nw.measure(folder, key, g, z, t, n.roads(g))
    assert r["fit"] == row["fit"]
    save(
        "gates",
        dict(
            lots=row["lots"],
            days=r["days"],
            vertical_m=r["gates"]["floor"]["value"],
            relief_m=r["relief_m"],
            steep_pct=r["steep_pct"],
            longest_m=r["steep_max_run_m"],
            exposure=r["exposure"],
            clear={k: v["clear"] for k, v in r["routes"].items()},
            return_m=r["return_m"],
        ),
    )


def trips():
    lots = read(W / "kept")
    journeys = []
    rows = get("layouts")
    order = [r["lots"][-1] for r in rows[1:6]]
    assert sorted(order) == adds
    for r in rows[:6] + [
        dict(lots=pair + list(v)) for v in list(combinations(order, 2))[:6]
    ]:
        p = sh.union_all([sh.from_wkb(lots[i]) for i in r["lots"]])
        g = transform(s.project(32612, 4326), p)
        journeys.append(["+".join(r["lots"]), None, None, sh.geometry.mapping(g)])
    tr = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut115", journeys)]
    )
    save("travel", {k: travel(tr, k) for k, *_ in journeys})


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        if "trips" in sys.argv:
            trips()
        else:
            run()
            gates()
