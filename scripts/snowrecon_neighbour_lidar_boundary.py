"""Exact-footprint Boundary County neighbour audit. No published tier changes."""

import json
from unittest.mock import patch
import snowrecon_id_counties_follow as f
from snowrecon_id_counties_follow import e, c, read, save, uid, members, sh, transform

W = e.ROOT / ".west/boundary32"
OUT = e.ROOT / "data/snowrecon_us_neighbour_lidar_boundary.json"
LANE = "NEIGHBOUR-LIDAR-BOUNDARY"
BASE = "72880c4750fe3e46e6c7c94db0a5ee3f6dfde51c"
CARDS = [r for r in f.CARDS if r["lots"][0].startswith("Boundary:")]
CLAIMS = c.shared.CLAIMS


def reserve():
    W.mkdir(exist_ok=True, parents=True)
    if not (W / "before").exists():
        save(W / "before", e.guard())
    e.guard()
    claims = read(CLAIMS)
    for r in CARDS:
        key = "+".join(sorted(members(r)))
        if key in claims:
            assert claims[key]["id"] == uid(r)
        else:
            claims[key] = dict(
                lane=LANE, id=uid(r), source=str(OUT.relative_to(e.ROOT)), status="reserved"
            )
    CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")


def acquire():
    reserve()
    e.W = f.W = W
    for r in CARDS:
        save(W / (uid(r) + ".input"), r)
    with patch.object(e.west.prior, "LIMIT", e.LIMIT):
        e.lidar(lambda: [[r] for r in CARDS if r["tier"] == "near"])
    # The parent runner checks its own reservations. Verify this lane's exact keys instead.
    with patch.object(f, "require_claims", require_claims):
        f.run()
        for r in CARDS:
            if r["tier"] == "steep_review":
                with patch.object(f, "BEN", r):
                    f.regression()
                (W / "regression").replace(W / (uid(r) + ".result"))


def require_claims():
    claims = read(CLAIMS)
    for r in CARDS:
        assert claims["+".join(sorted(members(r)))]["id"] == uid(r)


def neighbours():
    require_claims()
    c.W = W
    c.configure()
    for r in CARDS:
        e.guard()
        dest = W / (uid(r) + ".adj")
        if dest.exists():
            continue
        bounds = sh.geometry.shape(r["geometry"]).envelope.buffer(0.0002).bounds
        args = dict(inSR=4326, geometryType="esriGeometryEnvelope", geometry=",".join(map(str, bounds)))
        count = c.call("Boundary", **args, returnCountOnly="true")["count"]
        ids = c.call("Boundary", **args, returnIdsOnly="true")["objectIds"]
        assert len(set(ids)) == count
        lots = {}
        for item, token in c.parcel("Boundary", sorted(set(ids))):
            k = "Boundary:" + item["pid"]
            assert item["pid"] and k not in lots
            lots[k] = (e.polygon(sh.geometry.shape(item["geometry"])), token, item["public"])
        graph = e.ob.edges({k: v[0] for k, v in lots.items()})
        rows = []
        for root in r["lots"]:
            p, t, _ = lots[root]
            prior = f.block(r)["lots"][root]
            assert sorted(graph[root]) == prior["neighbors"] and not prior["unidentified_neighbors"]
            for k in sorted(graph[root]):
                g, u, public = lots[k]
                match = bool(t and t == u)
                assert match == (k in prior["same"])
                rows.append(
                    dict(
                        root=root,
                        lot=k,
                        acres=transform(e.xy, g).area / 4046.8564224,
                        shared_edge_m=transform(e.xy, p.intersection(g)).length,
                        basis="public" if public else "same_owner" if t and u else "contiguity",
                        reason=(
                            "already included"
                            if k in r["lots"]
                            else (
                                "public"
                                if public
                                else "different recorded group" if t and u and not match else "eligible"
                            )
                        ),
                    )
                )
        save(dest, dict(count=count, adjoining=rows))
        print(uid(r), len(rows), [x["reason"] for x in rows], flush=True)


def combinations(roots, edges):
    graph = {k: set() for k in roots}
    for edge in edges:
        if edge["reason"] in ("eligible", "already included"):
            a, b = edge["root"], edge["lot"]
            graph.setdefault(a, set()).add(b)
            graph.setdefault(b, set()).add(a)
    return sorted(
        (list(g) for g in e.ob.groups(graph) if set(roots) <= set(g)), key=lambda g: (len(g), g)
    )


def publish():
    require_claims()
    packet = read(f.DECK)
    claims = read(CLAIMS)
    sources = read(c.INFO / "report.json")["sources"]
    sites = {}
    for r in packet["rows"]:
        key = uid(r)
        if key not in {uid(card) for card in CARDS}:
            continue
        audit = read(W / (key + ".adj"))
        groups = combinations(r["lots"], audit["adjoining"])
        if groups != [sorted(r["lots"])]:
            raise RuntimeError("Changed neighbours require expanded claims and lidar before publication")
        source = read(W / (key + ".source")) if r["tier"] == "near" else sources[key]
        claim = claims["+".join(sorted(members(r)))]
        if source.get("reason"):
            assert claim["lane"] == LANE
            claim["status"] = "pending_retry"
            sites[key] = dict(
                **audit,
                basis="same_owner",
                published_tier=r["tier"],
                outcome="no_eligible_neighbours",
                layouts=[dict(lots=r["lots"], source=source, proposed_tier="pending_retry")],
            )
            r["lidar_audit"] = [
                f"Boundary · lidar pending retry · {source['host']} · {source['reason']}"
            ]
            continue
        result = read(W / (key + ".result"))
        status = result["check"]["status"]
        if claim["lane"] == LANE:
            claim["status"] = status
        else:
            assert claim["status"] == status
        proposed = f.proposal(result)
        layout = dict(
            lots=r["lots"],
            acres=r["acres"],
            road_m=r["road_m"],
            floor_m=r["floor_m"],
            proposed_tier=proposed,
            source=source,
            measurement=result,
            delta=dict(
                lots=0,
                road_m=0,
                vertical_m=result["vertical_m"] - r["vertical_m"],
                return_m=result["return_m"] - r["return_m"],
                days=result["days"] - r["days"],
            ),
        )
        sites[key] = dict(
            **audit,
            basis="same_owner",
            published_tier=r["tier"],
            outcome="no_eligible_neighbours",
            layouts=[layout],
        )
        external = {v["lot"] for v in audit["adjoining"]} - set(r["lots"])
        r["lidar_audit"] = [
            f"Boundary · {len(external)} adjoining lots outside the layout · no eligible same-owner extension",
            f"1 m lidar · proposed {proposed.replace('_',' ')} · vertical {result['vertical_m']} m · return {result['return_m']} m · {result['days']} days",
            f"Steep cells · cat {result['cat_hits']} · return {result['return_hits']} · {result['routes']['private_road']['status']} · winter access unverified",
        ]
        if result["return_m"] < e.us.CFG["minimum_return_m"]:
            r["lidar_audit"].append(
                f"Return shortfall {e.us.CFG['minimum_return_m']-result['return_m']} m"
            )
    meter = read(W / "meter")
    assert len(sites) == 6 and meter["used"] <= e.LIMIT
    save(
        OUT,
        dict(
            date="2026-12-30",
            base=BASE,
            sites=sites,
            method="Positive shared edge. In-memory comparison only. All layouts include the full original lot set. Deltas compare the same footprint to published metrics, not a change of land.",
            sources=dict(
                parcels=c.SERVICES["Boundary"][0] + "/query",
                roads="https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_16021_roads.zip",
                terrain="USGS 1 m COG windows on the shared 3 m routing grid. URLs and bounds per layout.",
            ),
            regression=dict(
                id=uid(f.BEN),
                return_m=read(W / "regression")["return_m"],
                tier=read(W / "regression")["tier"],
            ),
            meter=dict(meter, limit=e.LIMIT, before=read(W / "before"), after=e.guard()),
        ),
    )
    CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")
    save(f.DECK, packet)


if __name__ == "__main__":
    reserve()
    neighbours()
    acquire()
    with patch.object(f, "require_claims", require_claims):
        f.regression()
    publish()
