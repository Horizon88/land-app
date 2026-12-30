export function lines(r) {
  const n = r.lots.length;
  return [
    n + (n === 1 ? " lot" : " lots") + " · " + r.town + " · " + (r.area / 10000).toFixed(2) + " ha",
    r.refs.map((p) => p.所在 + " " + p.地番).join(" · "),
    ...Object.entries(r.book_overlap).map(
      ([k, ids]) => "Alternative · shares " + r.refs[r.lots.indexOf(k)].地番 + " with " + ids.join(", "),
    ),
    "MOJ 2026 audited · " + (r.amx ? "AMX match " + r.amx : "New footprint"),
    ...Object.entries(r.review || {}).flatMap(([k, parts]) =>
      Object.entries(parts).map(
        ([label, [area, pct, width]]) =>
          "Boundary review · " +
          r.refs[r.lots.indexOf(k)].地番 +
          " · " +
          label +
          " " +
          area +
          " m² / " +
          pct +
          "% · " +
          width +
          " m wide",
      ),
    ),
    r.avoidance ? "Steep-terrain review · cat and at least one return avoid sustained cells" : "",
    r.miss
      ? "Discretion · " +
        r.miss.metric +
        " " +
        r.miss.measured_m +
        " m · " +
        r.miss.shortfall_m +
        " m under " +
        r.miss.cutoff_m +
        " m"
      : "",
    r.needs.length ? "Requires " + r.needs.join(" · ") : "Current gates met",
    "Relief " + r.relief_1a + " m · median " + r.median + " m · p25 " + r.p25 + " m",
    r.mode === "graded"
      ? "Graded 3 m / 5 m · " + r.graded_3m + " / " + r.graded_5m + " m"
      : "Natural return",
    "G02-22 " +
      r.snow.current_cm +
      " cm · " +
      r.snow.required_cm +
      " cm required · G02-12 " +
      r.snow.old_cm +
      " cm",
    "Station " + r.point[1] + ", " + r.point[0],
    "Road " + r.road_m + " m · cat " + r.cat_km + " km · max " + r.cat_max_deg + "°",
    "Steep run " + r.steep + " m · T-bar " + (r.tbar ? "fits" : "exception needed"),
    "Base lift " +
      r.km.toFixed(2) +
      " km · clear targets " +
      (r.view.clear.join(", ") || "none confirmed"),
    r.shares.length ? "Alternative · shares lots with " + r.shares.join(", ") : "",
  ].filter(Boolean);
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_furano_verified_cards.json");
  return d.cards.map((r) => {
    if (!r.audit || !["eligible", "sliver_review"].includes(r.gate) || r.lots.length > 5)
      throw Error("Invalid site");
    const [lon, lat] = r.point,
      members = r.lots.map((k) => d.shapes[k]);
    return {
      snowrecon_id: r.id,
      code: r.id,
      cf: "Japan",
      rg: "Hokkaido",
      lat,
      lon,
      a: r.town,
      name: r.town,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + r.id,
      m2: r.area,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      studyRoutes: {
        ski: (r.paths.natural || r.paths.return_track).coordinates,
        road: r.paths.cat.coordinates,
      },
      review: { measurements: r,
        neighbors: Object.keys(r.adjacent).map((k) => d.shapes[k]),
        amxLines: lines(r),
        tier: r.status,
        needs: r.needs,
        lot_count: r.lots.length,
      },
    };
  });
}
