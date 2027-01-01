"""Rehydrate the historical USGS windows and retain each prior grid alignment."""

from snowrecon_mtqueue111 import (
    D,
    W,
    DATA,
    US,
    read,
    save,
    stage,
    clean,
    sh,
    np,
    transform,
    patch,
    native,
    f,
    b,
    order,
    Q,
    group,
    shapes,
    sweep,
    edge,
    hashlib,
)
from pyproj import Transformer
import sys, requests


def grids(label):
    if label == "north":
        return [read(US / "audit82/blocks.json")["grids"]["MT-12"]["info"]]
    if label == "south":
        return [
            read(DATA / "snowrecon_us_block_meagher/windows.json")["windows"][
                "06025613101010000"
            ]
        ]
    if label == "small":
        return [
            read(US / "park77/report.json")["layouts"]["MT-8D84D490D3635124"]["grid"]
        ]
    if label == "east":
        return [read(DATA / "snowrecon_us_close66/370-grid.json")["meta"]]
    if label == "single":
        return [read(US / "rank-w-mt-ut/MT-O79.json")["dem"]]
    if label == "chain":
        src = read(DATA / "snowrecon_us_rank_mt63/chain.json")
        return [
            dict(src["grid"], sha256=src["identity"]["extended_sha256"]),
            src["survey_grid"],
            src["reference_grid"],
        ]
    raise ValueError(label)


def acquire(label):
    if label == "chain":
        from snowrecon_mtgrid111 import run

        return run()
    folder = stage(label)
    frames = grids(label)
    checks = []
    for j, frame in enumerate(frames):
        inv = Transformer.from_crs(frame["epsg"], 4326, always_xy=True).transform
        area = transform(inv, sh.box(*frame["bounds"]).buffer(-61))
        products = [w["url"] for w in frame["windows"] if w.get("window")]
        name = "grid" + str(j)
        save(folder / "jobs", {name: dict(f.n.row(name, area), preferred=products)})
        save(folder / (name + ".json"), products)
        if j and not (folder / ("tiles-" + name)).exists():
            (folder / ("tiles-" + name)).symlink_to(
                folder / "tiles-grid0", target_is_directory=True
            )
        if not (folder / (name + ".identity")).exists():
            with patch.object(requests, "head", native.size), patch.object(
                f.n.audit, "fetch_range", native.chunk
            ), patch.object(f.n.audit, "metadata", lambda job: None):
                b.window(name)
        info = read(folder / (name + ".info"))
        tests = read(folder / (name + ".identity"))
        print(label, info["bounds"], info["sha256"], frame.get("sha256"), flush=True)
        assert info["bounds"] == frame["bounds"] and info["epsg"] == frame["epsg"]
        assert all(
            v["valid"] and not v["different"] and v["resolution_m"] == 1 for v in tests
        )
        if frame.get("sha256"):
            assert info["sha256"] == frame["sha256"]
        checks.append(dict(info=info, tests=tests))
    save(D / label / "native.json", checks)


if __name__ == "__main__":
    for label in sys.argv[1:]:
        if any(
            row["status"] == "eligible"
            for row in read(D / label / "fits.json").values()
        ):
            acquire(label)
