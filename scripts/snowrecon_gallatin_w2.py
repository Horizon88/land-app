"""Gallatin W2 contact audit. Only geometry and equality survive DNRC queries."""
from pathlib import Path
from unittest.mock import patch
import re

import requests
from shapely.ops import transform
import snowrecon_neighbour_evidence as n
from snowrecon_neighbour_evidence import ob, sh, read, w
import snowrecon_top_leads as top

ROOT = "06025623101010000"
SITE = "W2-MT-" + ROOT
OUT = Path("docs/snowrecon_us/gallatin-w2")
URL = ob.co.DNRC


def survey():
    used = 0

    def query(url, **params):
        nonlocal used
        n.guard()
        assert url == URL and used + 8 * 2**20 < 2**31
        with requests.get(url + "/query", params=params, stream=True, timeout=35) as r:
            r.raise_for_status()
            raw = r.raw.read(8 * 2**20, decode_content=True)
            used += len(raw)
            if len(raw) >= 8 * 2**20:
                raise ValueError("response limit")
            r._content = raw
            r._content_consumed = True
            result = r.json()
            if "error" in result or result.get("exceededTransferLimit"):
                raise ValueError("incomplete survey")
            return result

    with patch.object(w, "request", query):
        [(a, p)] = w.raw(URL, ["PARCELID"], f"PARCELID='{ROOT}'")
        assert a["PARCELID"] == ROOT
        parcels, tokens = {}, {}
        for attrs, q in w.raw(URL, ob.DNRC_FIELDS, box=p.buffer(.0001).bounds):
            lot = attrs["PARCELID"]
            if p.intersects(q):
                assert re.fullmatch(r"[0-9]{17}", lot) and lot not in parcels
                parcels[lot] = sh.geometry.mapping(q)
                tokens[lot] = ob.normalize(attrs["OwnerName"])
    assert tokens[ROOT] and len(tokens)>1
    basis = {lot: ("same_owner" if token==tokens[ROOT] else
                   "different_owner" if token else "unknown") for lot,token in tokens.items()}
    return dict(parcels=parcels, basis=basis, bytes=used)


def connected(seed, geometry, basis):
    # Restrict the graph before walking it. A point cannot start or extend a chain.
    owned = {k: g for k, g in geometry.items() if basis[k] == "same_owner"}
    graph = ob.edges(owned)
    layouts = []
    for group in ob.groups(graph, {seed}):
        # A corner neighbour requires a direct common edge-neighbour in the layout.
        if all(k == seed or not owned[k].touches(owned[seed]) or k in graph[seed]
               or graph[k] & graph[seed] & set(group) for k in group):
            layouts.append(group)
    return sorted(layouts, key=lambda g: (len(g), g))


def classify(layouts, ledger):
    result = []
    for group in layouts:
        key = "+".join(sorted(group))
        if key not in ledger:
            result.append(dict(lots=sorted(group), status="needs_measurement"))
        else:
            result.append(dict(lots=sorted(group), status="cited", key=key,
                               fits={floor: dict(status=f["status"], return_m=f.get("return_m"))
                                     for floor, f in ledger[key]["fits"].items()}))
    return result


def build(data):
    from shapely.ops import nearest_points
    from hashlib import sha256

    n.guard()
    basis = data["basis"]
    geo = {k: sh.geometry.shape(v) for k, v in data["parcels"].items()}
    lots = {k: transform(ob.mt.project, v) for k, v in geo.items()}
    parent = lots[ROOT]
    prior = read(n.OUT / "adjacency.json")["lots"][ROOT]["neighbours"]
    earlier = {a["lot"]: a for a in prior}
    if set(earlier) != set(lots) - {ROOT}:
        raise ValueError("changed cadastral inventory requires comparison")
    ledger = read(n.OUT / "layouts.json")
    related = {k for k in lots if k != ROOT and basis[k] == "same_owner"}
    existing = [k.split("+") for k in ledger if "+" in k and related.intersection(k.split("+"))]
    blocks = classify(existing, ledger)
    groups = connected(ROOT, lots, basis)
    if groups != [(ROOT,)]:
        raise ValueError("New edge found. Expand the component and measure before publishing.")
    tree = ob.roads(lots)
    route = top.route(SITE)[1]
    first = transform(ob.mt.project, sh.LineString(route["segments"][0]["line"]))
    gap = sh.LineString(nearest_points(parent, first))
    assert abs(gap.length - route["boundary_gap_m"]) < .01
    assert abs(gap.length - ob.road(parent, tree)) < .01
    forest = sh.union_all([transform(ob.mt.project, z) for z, a in
                           top.pad(None, "MT", "Fee", sh.union_all(list(geo.values())))
                           if a["Mang_Name"] == "USFS"])
    assert not forest.is_empty
    contacts = []
    for k in sorted(earlier):
        q = lots[k]
        common = parent.intersection(q)
        assert not common.is_empty
        contact = "overlap" if common.area else "edge" if common.length else "corner"
        assert (contact, basis[k]) == (earlier[k]["contact"], earlier[k]["basis"])
        assert basis[k] in ("same_owner", "different_owner")
        contacts.append(dict(
            lot=k, contact=contact, basis=basis[k],
            edge_m=parent.boundary.intersection(q.boundary).length,
            cadastral_overlap=ob.overlap(parent, common),
            forest_fee_overlap=ob.overlap(q, q.intersection(forest)),
            road_m=ob.road(q, tree), gap_intersection_m=gap.intersection(q).length,
            possible_bridges=[dict(lot=i, basis=basis[i], shared_m=g.intersection(q).length)
                              for i,g in sorted(lots.items()) if i != ROOT and g.touches(parent)
                              and g.intersection(parent).length > 0 and g.touches(q)
                              and g.intersection(q).length > 0] if k in related else [],
            reason="different recorded owner" if basis[k]!="same_owner"
                   else "point contact only, no same-owner edge bridge"))
    window = read(n.OUT/"windows.json")["windows"][ROOT]
    terrain = ledger[ROOT]
    exposure = read(n.DATA/"snowrecon_us_exposure/measurements.json")["sites"][SITE]
    assert window["source_m"] == 1 and exposure["status"] == "computed"
    assert all(f["assessment"]=="pass" and f["cat_clear"] and f["return_clear"]
               for f in terrain["fits"].values())
    return dict(
        site=SITE, checked="2026-12-31", source=URL, bytes_read=data["bytes"],
        projection="EPSG:32612", contacts=contacts, prior_neighbours_match=True,
        road_source="TIGER 2025 S1100/S1200/S1400", recorded_gap_m=route["boundary_gap_m"],
        nearest_line_m=gap.length, line_utm12=list(gap.coords), legal="unknown", winter="unknown",
        forest_layer="PAD-US 4.0 Montana Fee, USFS management",
        archive_sha256=sha256((top.dw.CACHE/top.PADS["MT"]).read_bytes()).hexdigest(),
        parent_forest_fee_overlap=ob.overlap(parent, parent.intersection(forest)),
        existing_sites=[r["id"] for r in n.scope()
                        if r["id"].startswith("MB-") and related.intersection(r["lots"])],
        existing_blocks=blocks, eligible_layouts=classify(groups, ledger),
        outcome="no_eligible_neighbours", ranking="unchanged, no connected extension",
        lidar_sources=window["products"], parent=terrain, exposure=exposure)


def lines(audit):
    corners = [r for r in audit["contacts"] if r["basis"]=="same_owner"]
    crossing, = [r for r in audit["contacts"] if r["gap_intersection_m"]>0]
    assert all(r["contact"]=="corner" for r in corners)
    assert crossing["basis"]=="different_owner"
    return [
        "Eight adjoining lots · no connected same-owner extension.",
        *[f"{r['lot']} · same owner, 0 m shared edge · {r['road_m']} m to road."
          for r in corners],
        f"The shortest mapped connection crosses {crossing['lot']} under different ownership. No right of way confirmed.",
    ]


def publish(data):
    result = build(data)
    OUT.mkdir(exist_ok=True)
    top.t.save(OUT/"audit.json", result)
    print(result["outcome"], len(result["contacts"]), result["bytes_read"])


if __name__ == "__main__":
    publish(survey())
