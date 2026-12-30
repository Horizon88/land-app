// Run 114 is an audit queue only. Keep it separate from admissions and title lookup.
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_fewlot_furano.json");
  const index = new Map(d.rows.map((r) => [r.fingerprint, r]));
  return d.sites.map((key) => {
    const r = index.get(key);
    if (
      r.gate !== "pending_moj" ||
      !r.needs.includes("moj2026_audit") ||
      r.lot_count !== r.lots.length ||
      r.lot_count > Math.min(9, d.pitch_max_lots)
    )
      throw new Error("Unexpected AMX review row");
    const id = "AMX-" + key.slice(0, 16);
    const [lon, lat] = r.low;
    const members = r.lots.map((k) => d.parcels[k]);
    const area = r.lot_count + (r.lot_count === 1 ? " lot · " : " lots · ") + r.town;
    const lines = [
      area,
      "AMX 2024 (unaudited) · MOJ 2026 identity pending",
      "Geometry only · no title lookup · " + r.ha.toFixed(2) + " ha",
      "Relief " + r.relief_1a + " m · median return " + r.median + " m · p25 " + r.p25 + " m",
      "Road " + r.road_m + " m · steep run " + r.steep + " m · cat " + r.cat_km + " km",
      "Snow at station · G02-22 " +
        r.snow_version +
        " · " +
        (r.snow_robust ? "both normals" : "current normal only"),
      "Clear views · " + (r.view.clear.join(", ") || "none confirmed"),
      "Needs · " + r.needs.join(" · "),
    ];
    if (!r.natural) lines.push("Graded return (3 / 5 m) " + r.graded_3m + " / " + r.graded_5m + " m");
    if (r.miss)
      lines.push(
        r.miss.metric +
          " " +
          r.miss.measured_m +
          " m · " +
          r.miss.shortfall_m +
          " m under " +
          r.miss.cutoff_m +
          " m · discretion",
      );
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
      m2: r.ha * 10000,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      review: { measurements: r, amxLines: lines, area, tier: "unverified", needs: r.needs },
    };
  });
}
