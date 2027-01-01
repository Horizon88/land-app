from source81 import *
from grid import project, transform, sh
from snowrecon_ak_matsu_land import geometry
from records import SOURCE
from snowrecon_neighbour_evidence import access, travel
import snowrecon_search_gate2 as gate

ROOT = "16-014-0002"


def cache_ids():
    return sorted(
        set(
            i
            for k in read("data/nv78/lots.json.gz")["cache_extensions"]
            for i in k.split("+")
        )
    )


def geometries(county, ids):
    file = W / (county + ".geo")
    if not file.exists():
        q = edges.get(
            SOURCE.format(county) + "/query",
            params=dict(
                f="json",
                where=ut63.clause(ids),
                outFields="PARCEL_ID",
                outSR=32612,
                returnGeometry="true",
                geometryPrecision=4,
            ),
        ).json()
        assert not q.get("exceededTransferLimit")
        items = {}
        for v in q["features"]:
            items.setdefault(v["attributes"]["PARCEL_ID"], []).append(
                sh.make_valid(geometry(v["geometry"]))
            )
        assert set(ids) == items.keys(), set(ids) - items.keys()
        write(file, {i: sh.union_all(ps).wkb_hex for i, ps in items.items()})
    result = {i: sh.from_wkb(v) for i, v in read(file).items()}
    if county == "Weber":
        table = read("data/snowrecon_us_blocks_ut_nv_id/adjacency.json")["lots"]
        pid = "230070009"
        area = next(
            v["area_m2"]
            for root in WEB[9:].split("--")
            for v in table[root]["neighbours"]
            if v["lot"] == pid
        )
        (result[pid],) = [
            g for g in sh.get_parts(result[pid]) if abs(g.area - area) < 1
        ]
    return result


def run():
    shapes = {}
    for c in ("Iron", "Weber", "Cache"):
        ids = (
            cache_ids()
            if c == "Cache"
            else sorted(
                {
                    i
                    for k in queue()
                    if k.startswith(c)
                    for i in k.split("|")[1].split("+")
                }
            )
        )
        shapes.update(geometries(c, ids))
    keys = [k for k in queue() if not k.startswith("Davis")] + ["Cache|" + ROOT]
    geo = {
        k: transform(
            project(32612, 4326),
            sh.union_all([shapes[i] for i in k.split("|")[1].split("+")]),
        )
        for k in keys
    }
    jobs = [[k, None, None, sh.geometry.mapping(g)] for k, g in geo.items()]
    data = access.build(Path.home() / ".cache/snowrecon/story/access", [("ut81", jobs)])
    write(
        W / "fits",
        {k: dict(fit=gate.site_fit(g), travel=travel(data, k)) for k, g in geo.items()},
    )


if __name__ == "__main__":
    run()
