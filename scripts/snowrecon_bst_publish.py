"""Build the HB record and role overlays only after the DEM1A gates pass."""
import shapely as sh
from functools import lru_cache

import snowrecon_inputs as inputs
import snowrecon_batch as b
from snowrecon_bst import LANE, PREVIEW


@lru_cache(maxsize=1)
def anchors():
    return b.scan.resolve()


def return_outline(evidence, crs, union):
    from rasterio.features import shapes

    mask = evidence["return_mask"]
    if not mask.any():
        return None
    polygons = [sh.geometry.shape(g) for g, _ in shapes(
        mask.astype("uint8"), mask=mask, transform=evidence["dst"])]
    outline = b.core.from_metres(sh.union_all(polygons), crs)
    return sh.geometry.mapping(outline.intersection(union).buffer(0))


def make_row(name, lower, upper, union, base, ski, low, top, distance, cat, lift, metrics, evidence, indices, *, outside=False):
    crs = b.core.local_crs(union)
    def area(g):
        return b.core.to_metres(g, crs).area

    def refs(rows):
        return [dict(所在=p["所在"], 地番=p["地番"], area_m2=round(area(g), 2)) for g, p, _ in rows]

    track = evidence.get("return_track")
    town, _ = b.japan.screen_towns({0: (union, False)})[0]
    if not town or (town in b.japan.LISTED) != outside or town[1] != name:
        raise ValueError("unresolved prefectural forest")
    plans = [g for g, _ in b.permits.features(b.japan.CACHE / "A13-15_01_GML.zip", base.envelope.buffer(.001))]
    ha = area(base.intersection(sh.union_all(plans))) / 10000
    rows = lower + upper
    digest, = {h for _, _, h in rows}
    lines = dict(base=sh.geometry.mapping(base), skithru=sh.geometry.mapping(ski))
    if not upper:
        del lines["skithru"]
    natural = return_outline(evidence, crs, union)
    if natural:
        lines["return"] = natural
    overlay = dict(lines=lines, paths=dict(cat=cat.pop("path")), tbar=sh.geometry.mapping(lift[1]) if lift else None)
    if track:
        overlay["return_track"] = track
    row = dict(metrics, lane=LANE, base_clear=True, district=town[0], municipality=name,
               base_parcels=refs(lower), skithru_parcels=refs(upper), parcel_count=len(rows),
               geometry=sh.geometry.mapping(union), parcel_geometries=[sh.geometry.mapping(g) for g, _, _ in rows],
               chiban_source="MOJ 2026 XML " + digest, area_crs=crs, mesh=b.climate.mesh_code(*top[::-1]),
               area_ha=area(union)/10000, base_ha=area(base)/10000, skithru_ha=area(ski)/10000,
               skithru_share=area(ski)/area(union), ski_through_edge_m=round(b.shared_edge(
                   b.core.to_metres(base, crs), b.core.to_metres(ski, crs)), 2) if upper else 0,
               floor="pass", road_m=round(distance, 2), run=[top, low], land_use=b.status(union, indices),
               forestplan_ha=ha, permit=b.permits.permit_level(0, ha), lift=lift[0] if lift else {"tbar_ok": False}, tbar=bool(lift), cat=True,
               terrain=evidence["metrics"], vertical_m=metrics["relief_1a"], return_m=metrics["return_1a"],
               steep_m=metrics["steep_1a"], return_mode="graded" if track else "natural",
               routes=dict(cat=cat, tracked=None), overlay=overlay,
               **b.scan.resort_view(union, anchors()))
    if name in PREVIEW:
        row.update(floor_v1=b.floor(name, low, region="Kamikawa", version="v1"), floor_v2="pass")
    if track:
        row.update({k: evidence[k] for k in ("return_track_km", "return_max_deg", "return_switchbacks", "return_graded_m")})
    if outside:
        import snowrecon_forest as forest
        row.update(lane="doyu-outside", doyu_basis=forest.OUTSIDE, doyu_pct=0, doyu_src=forest.OUTSIDE_SOURCE)
    row["terrain_failure"] = b.terrain_failure(row)
    if row["terrain_failure"]:
        raise ValueError("invalid terrain evidence")
    return row


def publish(data, results):
    from snowrecon_inputs import require_replay_policy
    require_replay_policy(results, inputs.policy())
    book = b.read(b.ID_BOOK)
    selected = []
    for row in sorted(results, key=lambda r: -r["vertical_m"]):
        g = sh.geometry.shape(row["geometry"])
        if any(g.intersection(sh.geometry.shape(r["geometry"])).area for r in selected):
            continue
        selected.append(row)
    additions = b.number(selected, book)
    margins = b.forest_margins({pid: sh.geometry.shape(r["geometry"]) for pid, r in additions.items()})
    for pid, r in additions.items():
        if pid in data["plots"] or pid in b.excluded():
            raise ValueError("reserved HB identity")
        r["forest_office_m"] = margins[pid]
        book[pid] = b.lot_key(r)
    b.ID_BOOK.write_text(b.json.dumps(dict(sorted(book.items())), indent=2) + "\n")
    data["plots"].update(additions)
    b.publish(data)
    return len(additions)
