// Reuse Run 114's identity so a vote or pin follows the footprint across decks.
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_furano_followup.json");
  return d.cards.map((r) => {
    if (
      r.lane !== "pending_moj" ||
      !r.needs.includes("moj2026_audit") ||
      r.lot_count !== r.base.length ||
      r.lot_count > 5
    )
      throw Error("Invalid pending lead");
    const id = "AMX-" + r.hash,
      [lon, lat] = r.low;
    const area = r.lot_count + (r.lot_count === 1 ? " lot · " : " lots · ") + r.town;
    const ray = r.rays.furano;
    const labels = {
      "mesh_src=G02-22": "G02-22",
      moj2026_audit: "MOJ audit",
      return_graded: "graded return",
      tbar_flag: "T-bar as flag",
    };
    const summary = [
      area,
      "MOJ audit pending · geometry only",
      "AMX 2024 · no title lookup · " + r.ha.toFixed(2) + " ha",
      ...(r.parent ? ["Lift expansion of AMX-" + r.parent] : []),
      "Still needs " + r.needs.map((k) => labels[k] || k).join(" · "),
      "Relief " + r.relief_1a + " m · median " + r.median + " m · p25 " + r.p25 + " m",
      "T-bar " +
        (r.tbar ? "fits" : "limited by " + r.lift.reason) +
        " · road " +
        r.road_m +
        " m · winter " +
        r.access.winter,
      "Cat " + r.cat.km.toFixed(3) + " km · " + r.cat.verdict,
      "Furano view · ground " +
        (ray.bare_m == null ? "unknown" : ray.bare_m.toFixed(1) + " m") +
        " · surface " +
        (ray.dsm ? ray.dsm.margin + " m" + (ray.dsm.clear ? " clear" : " below clearance") : "unknown"),
    ];
    if (r.needs.includes("return_graded"))
      summary.push("Graded return (3 / 5 m) " + r.graded_3m + " / " + r.graded_5m + " m");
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
      members: r.base,
      plotGeometry: { type: "GeometryCollection", geometries: r.base },
      review: { measurements: r, furanoEvidence: r.hash, furanoLines: summary, area, tier: "unverified", needs: r.needs },
    };
  });
}
