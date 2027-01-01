from lots92 import *
import native85


def options():
    geo = geos()
    rows = {
        str(j): dict(rank=a["rank_m"], lots=list(a["hits"]))
        for j, a in enumerate(
            [a for r in read(W / "selected").values() for a in r["rows"]]
        )
    }
    for i, k in enumerate(read(W / "extras")):
        rows["extension" + str(i)] = dict(rank=0, lots=[k])
    flags = read(W / "flags")["checks"]
    for k, v in flags.items():
        if k in blocked or k.split("|")[-1] in blocked:
            v["land"] = gate.EXCLUDED
    native85.W = W
    with patch.object(native85, "inventory", lambda: (rows, geo)), patch.object(
        native85, "allgeo", geos
    ), patch.object(
        native85, "read", lambda f: dict(checks=flags) if f == W / "flags" else read(f)
    ):
        native85.options()
    opts = read(W / "options")
    op = read(W / "operating")
    for k, v in opts.items():
        if v["land"] == gate.EXCLUDED:
            continue
        if any(
            op[i]["runs"]["length_m"]
            or op[i]["areas"]["area_m2"]
            or read(stem(i))["ski_gap_m"] <= 5
            or flags[i]["signal"]
            or (flags[i].get("flags") or {}).get("plat_signal")
            for i in v["parts"]
        ):
            v["land"] = "operating land review"
        if any(flags[i]["identity"] == "ownership_unverified" for i in v["parts"]):
            assert len(v["parts"]) == 1
            v["basis"] = "ownership_unverified"
    eligible = [
        k
        for k, v in opts.items()
        if v["status"] == "qualified" and v["land"] == "unresolved"
    ]
    chosen = sorted(
        eligible,
        key=lambda k: (
            opts[k]["basis"] == "ownership_unverified",
            len(opts[k]["parts"]) == 1,
            -opts[k]["rank"],
            k,
        ),
    )[:15]
    write(W / "chosen", chosen)
    write(W / "options", opts)
    print("selected", chosen, flush=True)
    journeys = [
        [
            k,
            None,
            None,
            sh.geometry.mapping(
                transform(
                    project(32612, 4326),
                    sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes()),
                )
            ),
        ]
        for k in chosen
    ]
    if journeys:
        d = access.build(
            Path.home() / ".cache/snowrecon/story/access", [("ut92", journeys)]
        )
        write(W / "travel", {k: travel(d, k) for k in chosen})
    else:
        write(W / "travel", {})


def measure_new():
    b.W = lots.WORK = n.WORK = lidar.W = mosaic.W = measure.W = edges.W = W
    for k in read(W / "chosen"):
        if win.budget() > 2040 * 10**6:
            break
        with patch.object(b, "read", lambda f: [k] if f == W / "chosen" else read(f)):
            b.run()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        options()
        measure_new()
