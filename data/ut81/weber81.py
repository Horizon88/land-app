from catalog78 import products, lots, n, lidar, measure, mosaic
from geometry81 import *

edges.W = lots.WORK = lidar.W = n.WORK = measure.W = mosaic.W = W


def run():
    assert (D / "weber.json").exists()
    keys = []
    for k in queue():
        if not k.startswith("Weber"):
            continue
        ids = k.split("|")[1].split("+")
        flags = read(D / "weber.json")["data"]
        if any(flags[i]["record_match"] or flags[i]["unit_match"] for i in ids):
            continue
        shapes = geometries("Weber", ids)
        p = sh.union_all([shapes[i] for i in ids])
        f = lots.stem("UT", k)
        f.with_suffix(".wkb").write_bytes(p.wkb)
        write(
            f,
            dict(
                fit=gate.site_fit(transform(project(32612, 4326), p)),
                boundaries={
                    "public": {
                        "depth_m": read("data/snowrecon_us_blocks_ut_nv_id/land.json")[
                            "sites"
                        ][WEB]["lots"]["230070009"]["strip"]["max_depth_m"]
                    }
                },
                land="unresolved",
            ),
        )
        keys.append(k)
    with patch.object(n, "ranked", lambda: [("UT", k) for k in keys]), patch.object(
        n, "budget", lambda: int((W / "bytes").read_text())
    ), patch.object(n, "products", lambda p: list(products("UT", p))):
        n.run(keys)
    save("replay", {k: read(lots.stem("UT", k).with_suffix(".lidar")) for k in keys})


if __name__ == "__main__":
    run()
