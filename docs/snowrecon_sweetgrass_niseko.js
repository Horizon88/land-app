// Only the non-overlapping review selection gets voting identities.
export function shortfall(m) {
  return m
    ? m.metric +
        " " +
        m.measured_m +
        " m · " +
        m.shortfall_m +
        " m under " +
        m.cutoff_m +
        " m, included by discretion"
    : "";
}
export function decisions(r) {
  return r.needs
    .map(
      (n) =>
        ({
          "mesh_src=G02-22": "G02-22 snow",
          return_graded: "graded return",
          tbar_flag: "T-bar as flag",
          allow_skithrough: "ski-through only",
          "verify-doyu": "verify-doyu · forest check",
        })[n] || n,
    )
    .join(" · ");
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_sweetgrass_niseko.json");
  return d.sites.map((key) => {
    const r = d.trials.find((t) => t.outline === key);
    if (r.gate !== "eligible" || r.audit !== "ok" || r.lots.length > 5) throw Error("Invalid assembly");
    const parts = r.lots.map((k) => d.parcels[k]),
      members = parts.map((p) => p.geometry);
    const area = r.lots.length + (r.lots.length === 1 ? " lot · " : " lots · ") + r.town,
      id = "SG-" + key.slice(0, 12),
      [lon, lat] = r.low;
    const lines = [
      area +
        " · " +
        (r.avoidance
          ? "Steep-terrain review"
          : r.status === "discretion"
            ? "Discretion"
            : "Conditional"),
      parts.map((p) => p.所在 + " " + p.地番).join(" · "),
      shortfall(r.miss),
      "Needs " + decisions(r),
      "Relief " + r.relief_1a + " m · median " + r.median + " m · p25 " + r.p25 + " m",
      r.mode === "graded" ? "Graded 3 / 5 m · " + r.graded_3m + " / " + r.graded_5m + " m" : "",
      (r.avoidance ? "Steep warning · " : "Steep run · ") + r.steep + " m",
      "Road " + r.road_m + " m · cat " + r.cat_km + " km · max " + r.cat_max_deg + "°",
      "T-bar " +
        (r.tbar ? "fits" : "does not fit") +
        " · views " +
        (r.view.clear.join(", ") || "none confirmed"),
      r.replay
        ? "Builder classification · live steep gate still fails · MOJ 2026"
        : "Existing area · expanded footprint · MOJ 2026",
    ].filter(Boolean);
    return {
      snowrecon_id: id,
      code: id,
      cf: "Japan",
      rg: "Hokkaido",
      lat,
      lon,
      a: area,
      name: area,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + id,
      m2: parts.reduce((sum, p) => sum + p.area_m2, 0),
      plotGeometry: { type: "GeometryCollection", geometries: members },
      members,
      review: { measurements: {...r,refs:parts},
        tier: r.status,
        needs: r.needs,
        area,
        lot_count: r.lots.length,
        amxLines: lines,
        sweetgrass: key,
      },
    };
  });
}
