from source111 import *
import run110
from population110 import read as prior
from snowrecon_sale_title import sales


def run():
    docs = {}
    sites = []
    for k, v in run110.jobs():
        if k not in [SUMMIT, CACHE]:
            continue
        c, ids = k.split("|")[1:]
        if k == CACHE:
            p = sh.union_all(list(s.get_geo(c, ids.split("+")).values()))
            g = transform(s.project(32612, 4326), p)
        else:
            g = sh.geometry.shape(v["outline"])
        fit = run110.n.nw.snow(g)
        assert fit["floor_m"] == v["fit"]["floor_m"]
        r = run110.replay(k, v)
        old = prior("ut110/stops.json")[k]
        assert json.loads(json.dumps(r)) == old

        def snap(item, fit):
            return dict(
                floor_m=fit["floor_m"],
                n=fit["n"],
                r2=fit["r2"],
                return_m=item["supported"]["return_m"],
                road_m=item["supported"]["road_m"],
                within=item["above_within"],
                sha256=item["sha256"],
            )

        docs[k] = dict(
            before=snap(old, v["fit"]),
            after=snap(r, fit),
            travel=v["travel"],
            days=v["lidar"]["inputs"]["models"]["private_tracked"][
                "days_without_refill"
            ],
            vertical_m=v["lidar"]["inputs"]["vert_above_floor_m"],
        )
        sites.append(
            dict(
                id=ids,
                lots=ids.split("+"),
                county=c,
                state="UT",
                geometry=sh.geometry.mapping(g),
            )
        )
    sources, data = sales(sites)
    for k, v in docs.items():
        row = data[k.split("|")[-1]]
        v["sale"] = {
            f: row[f] for f in ["result", "listed_count", "checked_on", "radius_m"]
        }
    write(D / "replay.json", docs)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
