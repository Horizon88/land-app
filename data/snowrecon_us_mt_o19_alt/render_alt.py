from screen_alt import D, key, higher, hand, read, t, ids
from pathlib import Path


def main():
    evidence = read(D / "evidence.json")
    road = read(D / "approach.json")
    rule = read(D / "rule10.json")
    assert key == evidence["layout"] == road["layout"] == rule["layout"]
    assert rule["outcome"] == "unresolved" and all(
        v["match"] == "no_match"
        and not v["built"]
        and not v["valuation"]["high_assessed_value"]
        for v in rule["lots"].values()
    )
    assert evidence["coverage"]["percentage"] == 0
    x = higher["measured"][key]
    assert x["routes"]["cat"]["clear"] and x["routes"]["return"]["clear"]
    b = evidence["boundary_verify"]
    boundary = f"High lot {ids[-1]} · verify public overlap depths of {b['pad']['depth_m']} m (PAD-US), {b['sma']['depth_m']} m (BLM SMA) and {b['state']['depth_m']} m (Montana)."
    ring = read(D / "ring.json")
    private = "13187114101020000"
    widths = ring["boundary"][private]["sources"]
    assert b["pad"]["width_m"] > 5 and widths["pad"]["width_m"] > 5
    boundary += (
        f" PAD-US USFS width {b['pad']['width_m']} m exceeds 5 m."
        " BLM SMA is a prior measurement. Independent recheck returned HTTP 500."
    )
    extension = ring["layouts"]["+".join(sorted([*ids, private]))]
    extra = extension["travel"]
    adjoining = (
        f"Same-block lot {private} shares {ring['lots'][private]['contacts'][ids[-1]]['shared_m']} m with the high lot."
        f" Adding it gives {extension['return_m']} m return and {extension['days']} days."
        f" Its PAD-US width is {widths['pad']['width_m']} m. Survey hold applies to both layouts."
    )
    public = "Five other neighbours at the high lot are exempt, mapped predominantly as USFS forest. Verify public edges and crossing or lease rights."
    travel = evidence["travel"]
    lines = [
        f"Boundary review · comparison only · {key}. {boundary}",
        adjoining,
        f"Four-lot distances in km · strip {extra['strip']}, public {extra['public']}, airline {extra['airline']}, major {extra['major']}, town {extra['town']}, city 50k {extra['city50k']}, city 100k {extra['city100k']}.",
        public,
        f"Steep terrain review · 1 m lidar · {x['return_m']} m return, {x['gates']['floor']['value']} m above floor, {x['days']} days. Cat and return avoid sustained steep cells.",
        f"Over 35° · {x['steep_pct']}% of terrain, longest section {x['steep_max_run_m']} m. Exposure above return {x['exposure']['avalanche_exposure']['area_m2']} m².",
        "Rule 10 unresolved · no cadastral match, mapped improvement or high-value flag. Verify plats, operating boundaries and corporate affiliations. One recorded block for the triple. Precise type unknown.",
        "Mapped easement 0% across NCED, Montana and PAD-US. Deed and exchange limits, road rights, winter access and sale unknown.",
        f"Base to road · {higher['context']['base_road_gap_m']} m straight, {hand['road']['distance_m']} m terrain link. Separate mapped road approach · {road['nearest_m']} m to MDT winter service.",
        f"Triple distances in km · strip {travel['strip']}, public {travel['public']}, airline {travel['airline']}, major {travel['major']}, town {travel['town']}, city 50k {travel['city50k']}, city 100k {travel['city100k']}.",
    ]
    t.save(Path("docs/snowrecon_us/o19-alt.json"), {"MT-O19": lines})
    (D / "ravalli.md").write_text(
        f"""# Ravalli County · combined draft · unsent

Retain the [existing crossing questions and intervals](../../docs/snowrecon_records_requests/ravalli_roads.md) once. Add this comparison to the same packet. Omit personal details and obtain a fee estimate before processing.

MT-O19 · {key}

Survey office and BLM survey records — {boundary} {adjoining} {public} See [all six contacts](ring.json). Provide the controlling plat, corner and survey evidence, public boundary survey and any unresolved discrepancies before relying on this layout.

Recorder and planning office — confirm patents, deed reservations, exchanges, plat status, resort restrictions and conservation instruments. Verify easements, permissions for commercial recreation, gates and legal road access across the [crossing intervals](approach.json).

Road office — identify accepted roads, maintenance limits, winter closures and the last plowed point along the {road['nearest_m']} m approach before the first MDT match. Verify the connection to the base separately.
"""
    )
    old = (D.parent / "snowrecon_us_mt_subdiv/edmund.md").read_text()
    old = (
        old.replace("the #483 draft", "the #485 draft")
        .replace("(montana.json)", "(../snowrecon_us_mt_subdiv/montana.json)")
        .replace(
            "excluding the three controls,",
            "excluding the three controls, plus the [MT-O19 triple](rule10.json),",
        )
        .replace("(iron.json)", "(../snowrecon_us_mt_subdiv/iron.json)")
        .replace(
            "Confirm winter maintenance separately with the road office.",
            "Verify the parent’s $1,136,363 assessment once across repeated records. Both layouts touch mapped roads at 0 m. Confirm dedicated public access, private permissions, commercial use, gates and winter maintenance for both with the road office.",
        )
    )
    (D / "edmund.md").write_text(old)


if __name__ == "__main__":
    main()
