export const flag =
  "Otari terrain passes. Its parcels remain unplaced without 公図. Purchases are on hold.";
export function neighbours(d) {
  return Object.values(d.land.lots).filter((t) => !t.member && t.gap <= 5);
}
export function facts(d, free) {
  const r = d.road;
  return [
    d.name + " · " + d.group.length + " lots · survey only · " + d.verdict,
    ...(d.hazard
      ? [
          "The three lots together fit a lift and a natural return. None of the smaller combinations works. The main risk is reaching the base legally in winter.",
          "No mapped operating resort overlaps the lots. Suhara opened part of its terrain on 30 December 2026. The former 越後アクシオム ski area is marked abandoned only in map data. Its nearest marker is " +
            Math.min(
              ...Object.values(free.ski).map((t) => t.inactive[0]),
            ).toFixed(1) +
            " m away. Its boundary, title and possible club use remain unknown.",
          "Winter service unverified. The nearest mapped road is Route 70/345. Niigata lists two Route 70 winter closures farther away. Neither notice confirms plowing at the road point or along the approach.",
          neighbours(d).length +
            " neighbouring lots within 5 m, including " +
            neighbours(d).filter((t) => t.shared > 0).length +
            " sharing an edge. No title grouping. The three lots work together without adding neighbours.",
          "Survey only · " +
            d.reason +
            ". Lot numbers " +
            Object.values(d.land.lots)
              .filter((t) => t.member)
              .map((t) => t.number)
              .join(", ") +
            ".",
          "The proposed approach crosses " +
            Object.values(d.land.lots).filter((t) => t.access > 0).length +
            " numbered lots. Another " +
            d.land.unplaced +
            " m is outside the placed lots. The approach touches missing terrain and remains unresolved.",
          "T-bar · " +
            d.lift.length_m +
            " m long, " +
            d.lift.gain_m +
            " m gain, " +
            d.lift.avg_deg +
            "° average, " +
            d.lift.cross_deg +
            "° across the slope.",
          "Natural return · " +
            d.vote.median +
            " m median, " +
            d.vote.p25 +
            " m lower quartile, " +
            d.vote.votes +
            "/16 votes.",
          "Cat route · " +
            d.hazard.cat.cat_route_km +
            " km, maximum grade " +
            d.hazard.cat.max_grade +
            "° on the route grid.",
          "Steep terrain review · " +
            (100 * d.hazard.stats[4].share).toFixed(2) +
            "% above 35°, longest sustained section " +
            d.hazard.stats[4].longest +
            " m on the 3 m grid. Slopes above the return can reach it.",
          "Mapped road network · " +
            d.gate.metres +
            " m. Unverified gaps of " +
            d.gate.connectors.join(" and ") +
            " m. Legal access not found. Plowing unknown.",
          "Clearable by map screening · " +
            d.land.clearable +
            " m². No mapped buildings, lift, piste or development on site or in the 500 m ring. Permissions unknown.",
          "The forest plan and agricultural zone both cover the site. Mapped farmland overlaps " +
            d.warnings.farmland +
            " m². Urban planning coverage is unknown.",
          "Nearest operating ski area · " +
            d.rule10.areas[0][1] +
            " at " +
            d.rule10.areas[0][0] +
            " m.",
        ]
      : [
          d.reason +
            " · " +
            d.actual +
            " " +
            d.unit +
            " against " +
            d.limit +
            " " +
            d.unit +
            " · missed by " +
            d.margin +
            " " +
            d.unit,
        ]),
    "Snow " + d.snow.cm + " cm · " + d.label + " · " + d.basis,
    "Confirmed public road " +
      (r.exact ? r.m : "at least " + r.lower) +
      " m from " +
      d.basis +
      ". Tracks do not count.",
    "View · " +
      (d.view
        ? d.view.clear.join(", ") || "no clear target"
        : "Hokkaido targets only"),
    "Title, club ties, subdivision status, value, sale and winter access unknown. No lead.",
    d.routes
      ? "Getting there · straight line from footprint and mapped road distance from base, excluding connectors"
      : "Getting there · straight line from " +
        d.basis +
        ", road distances unknown",
    ...Object.entries(d.travel).map(
      ([k, [n, x]]) =>
        ({
          strip: "Airstrip",
          public: "Public airport",
          airline: "Airline airport",
          major: "Major airport",
          centre: "Population centre",
          "50k": "Centre ≥50k",
          "100k": "Centre ≥100k",
        })[k] +
        " · " +
        n +
        " · " +
        x.toFixed(1) +
        " km" +
        (d.routes
          ? d.routes[k][0] === null
            ? " · road unknown"
            : " · " + (d.routes[k][0] / 1000).toFixed(1) + " km road"
          : ""),
    ),
  ];
}
export async function cards(readJSON) {
  const free = await readJSON("snowrecon_b71_r10_free.json");
  return (await readJSON("snowrecon_b71_r10.json")).rows.map((d) => {
    const [lon, lat] = d.point;
    return {
      snowrecon_id: d.id,
      code: d.id,
      cf: "Japan",
      rg: d.k.startsWith("01") ? "Hokkaido" : "Honshu",
      lat,
      lon,
      a: d.name,
      name: d.name + " · " + d.reason,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + d.id,
      members: d.members,
      plotGeometry: d.geometry,
      review: {
        tier: "survey",
        largeLot: true,
        lot_count: d.group.length,
        needs: [],
        amxLines: [...facts(d, free)],
      },
    };
  });
}
