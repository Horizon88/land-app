export function notes(x) {
  return [
    x.name + " · survey only · 50 m search window",
    x.classification + " · " + x.outcome,
    x.note,
    x.reason,
    x.margin != null
      ? "Missed by " + x.margin + x.unit + " against " + x.limit + x.unit
      : null,
    "Current title, club use, public access, plowing, sale and valuation unknown. No lead.",
    "Getting there · straight line from mapped centre, routing unknown",
    ...Object.entries(x.travel).map(
      ([k, [n, d]]) => k + " · " + n + " · " + d.toFixed(1) + " km",
    ),
  ].filter(Boolean);
}
export async function cards(readJSON, hok) {
  const d = await readJSON("snowrecon_b71_r6.json");
  return d.cards
    .filter((x) => (x.pref === "01") === hok)
    .map((x) => {
      const [lon, lat] = x.point;
      return {
        land_status: x.outcome.startsWith("not a lead")
          ? "operating resort or private club land"
          : undefined,
        snowrecon_id: x.id,
        code: x.id,
        cf: "Japan",
        rg: hok ? "Hokkaido" : "Honshu",
        lat,
        lon,
        a: Object.values(x.towns).join(" · "),
        name: x.name,
        u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
        searchOnly: true,
        plotGeometry: x.window,
        review: {
          tier: "survey",
          formerSki: true,
          lot_count: 0,
          needs: [],
          amxLines: notes(x),
        },
      };
    });
}
