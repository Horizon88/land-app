from screen_alt import (
    D,
    ids,
    key,
    hand,
    higher,
    WORK,
    read,
    t,
    sh,
    guarded,
    patch,
    requests,
)
from collect import Q, top, d
from diligence import transform
import snowrecon_county_roads as roads
from concurrent.futures import ThreadPoolExecutor


def prerequisite(rule):
    if (
        rule["layout"] != key
        or set(rule["lots"]) != set(ids)
        or rule["outcome"] != "unresolved"
    ):
        raise ValueError("Review exact Rule 10 outcome before diligence")


def run():
    prerequisite(read(D / "rule10.json"))
    from ring import alt

    block = alt["recorded_block"]
    assert block["status"] == "same_owner" and block["classes"] == dict.fromkeys(
        ids, "other"
    )
    Q.mkdir(exist_ok=True)
    geo = {i: sh.geometry.shape(g) for i, g in read(WORK / "geo").items()}
    assert sorted(geo) == ids
    p = sh.union_all(list(geo.values()))
    row = dict(id=key, state="MT", lots=ids, geometry=sh.geometry.mapping(p))

    def get(job):
        i, m, args = job
        return (i, m), t.query(Q, *args)

    with ThreadPoolExecutor(4) as pool:
        results = dict(
            pool.map(get, top.jobs(row, {("MT", i): g for i, g in geo.items()}))
        )
    layers = top.easements(Q, row, p, results)
    checks = {
        i: {
            m: r.get("error")
            or sum(q.intersection(geo[i]).area > 0 for q, _ in t.features(r))
            for (j, m), r in results.items()
            if j == i
        }
        for i in ids
    }
    evidence = dict(
        layout=key,
        date=t.DAY,
        rule7="checked",
        owner_type="other (precise type unknown)",
        owner_count=1,
        deeds="not_available_public",
        recorder="https://ravalli.us/129/Clerk-Recorder",
        recorder_http=404,
        directory="https://publicrecords.netronline.com/state/MT/county/ravalli",
        GLO="unknown (HTTP 401)",
        trust_exchange="unknown",
        state_notices=t.NOTICE,
        intersections=checks,
        easements={k: v["pct"] for k, v in layers.items()},
        coverage=d.coverage(layers),
        rights="unknown",
        winter="unknown",
        sale="unknown",
        boundary_verify=higher["overlaps"][ids[-1]],
        high_lot=ids[-1],
        travel=higher["context"]["travel"][key],
    )
    assert evidence["travel"] == hand["getting_there_km"]
    with patch.object(t, "BASE", "62f5008d"):
        sources, matches = t.sales(
            [
                dict(id=i, state="MT", lots=[i], geometry=sh.geometry.mapping(g))
                for i, g in geo.items()
            ]
        )
    evidence["sources"] = [
        {k: r[k] for k in ["file", "sha256", "refreshed"]} for r in sources
    ]
    evidence["listings"] = {
        i: {k: v[k] for k in ["listed_count", "checked_on", "radius_m", "result"]}
        for i, v in matches.items()
    }
    t.save(D / "evidence.json", evidence)
    print(roads.route((WORK, "MT-O19", "MT", row["geometry"])), flush=True)


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        run()
