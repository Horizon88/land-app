"""Continue the published Idaho Front queue in #101 order with S2 rank-only triage."""

from snowrecon_freeze117 import (
    D as log,
    W,
    read,
    save,
    stage,
    clean,
    patch,
    prior,
    r,
    sys,
)
from snowrecon_o19_115 import sh, transform, edge, queue, m, b, routes, old, retry
import snowrecon_search_gate2 as gate
from snowrecon_ravalli113 import connected
import json

US = queue.US
D = US / "front117"
K = US / "king101"


def source():
    rows = read(K / "Front/layouts.json")
    return sorted(
        [(k, v) for k, v in rows.items() if v["status"] == "pending_lidar"],
        key=lambda kv: (
            len(kv[1]["ids"]) > 3,
            -kv[1]["coarse_return_m"],
            -len(kv[1]["ids"]),
            kv[0],
        ),
    )


def inventory():
    D.mkdir(exist_ok=True)
    cal = read(US / "gate74/calibration.json")["corridor"]["calibration"]
    corr = read(K / "Front/corridors.json")
    contacts = read(K / "Front/contacts.json")
    measured = {v["complete_rank"] for v in read(K / "native.json").values()}
    assert measured == {1, 5}
    rows = []
    chosen = 0
    for i, (k, x) in enumerate(source(), 1):
        rank = x["complete_rank"]
        ids = x["ids"]
        d = contacts[x["county"]]
        check = gate.shortlist(x["coarse_return_m"], cal)
        assert check["rank_m"] == corr[rank - 1]["rank_m"]
        verified = x["ownership"] == "same record" and all(
            set(ids) <= set(d["groups"][a]) for a in ids
        )
        if not verified:
            status = "ownership_unverified"
        elif rank in measured:
            status = "prior measured corridor"
        elif not check["keep"]:
            status = "below proxy cutoff"
        elif chosen >= 15:
            status = "queued"
        else:
            status = "shortlist"
            chosen += 1
        rows.append(
            dict(
                position=i,
                county=x["county"],
                origin=rank,
                status=status,
                proxy_m=x["coarse_return_m"],
                median_m=check["rank_m"],
                p90_m=x["coarse_return_m"] * cal["p90"],
                lots=len(ids),
                triage_only=True,
            )
        )
    assert len(rows) == 805
    save(D / "inventory.json", rows)


def selected():
    return {
        row["position"]: src
        for row, (_, src) in zip(read(D / "inventory.json"), source())
        if row["status"] == "shortlist"
    }


def parcels():
    stage("valley")
    picks = selected()
    evidence = read(K / "Front/contacts.json")["Valley"]
    url = read(K / "Front/unions.json")["groups"]["Front"]["counties"]["Valley"][
        "source"
    ]
    keys = sorted(set(k for x in picks.values() for k in x["ids"]))
    labels = {k: f"V{i:02}" for i, k in enumerate(keys, 1)}
    out = {}
    for k in keys:
        info = evidence["flags"][k]
        assert all(
            max(v["width_m"], v["depth_m"]) <= 5 for v in info["layers"].values()
        )
        d = retry(
            r.data,
            "Valley parcel geometry",
            url + "/query",
            dict(
                f="geojson",
                where=f"County='Valley' AND PARCEL_ID='{k}'",
                outFields="OBJECTID",
                outSR=4326,
                geometryPrecision=8,
                returnGeometry="true",
            ),
        )
        if not d or len(d.get("features", [])) != 1:
            print(
                labels[k], r.log["requests"][-1].get("http"), list(d or {}), flush=True
            )
            break
        p = transform(
            edge.xy, sh.make_valid(sh.geometry.shape(d["features"][0]["geometry"]))
        )
        out[labels[k]] = dict(
            geometry=sh.geometry.mapping(p),
            flags=info,
            screen=evidence["screen"][k],
            neighbors=len(evidence["contacts"][k]),
        )
        save(D / "parcels.json", out)
    print("geometry", len(out), len(keys), flush=True)
    clean("valley")


def fits():
    out = read(D / "parcels.json")
    picks = selected()
    labels = {
        k: f"V{i:02}"
        for i, k in enumerate(
            sorted(set(k for x in picks.values() for k in x["ids"])), 1
        )
    }
    for rank in [6, 16]:
        dest = D / str(rank)
        dest.mkdir(exist_ok=True)
        rows = {}
        ps = {}
        for i, x in picks.items():
            if x["complete_rank"] != rank:
                continue
            lots = [labels[k] for k in x["ids"]]
            ps.update({k: sh.geometry.shape(out[k]["geometry"]) for k in lots})
            edges = {
                k: {
                    j: ps[k].boundary.intersection(ps[j].boundary).length
                    for j in lots
                    if j != k
                }
                for k in lots
            }
            p = sh.union_all([ps[k] for k in lots])
            fit = b.prev.fit(p)
            assert abs(p.area - x["area_m2"]) < max(
                1,
                sum(
                    v["area_m2"]
                    for k in lots
                    for v in out[k]["flags"]["layers"].values()
                )
                + 1,
            )
            rows[i] = dict(
                lots=lots,
                edges=edges,
                fit=fit,
                status=(
                    ("eligible" if fit["status"] == "qualified" else fit["status"])
                    if connected(lots, edges)
                    else "contact_only"
                ),
                travel_km=x["travel"],
            )
        save(dest / "retained.json", {k: sh.geometry.mapping(p) for k, p in ps.items()})
        save(dest / "fits.json", rows)
        print(rank, [(k, x["status"]) for k, x in rows.items()])


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
