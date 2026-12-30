export function sites(d) {
  const index = new Map(
    [...d.sapporo, ...Object.values(d.towns).flatMap((t) => t.rows || [])]
      .filter((r) => r.gate === "eligible")
      .map((r) => [r.id, r]),
  );
  return d.sites.map((id) => index.get(id));
}
export function lines(r) {
  const n = r.lots.length;
  return [
    n +
      (n === 1 ? " lot" : " lots") +
      " · " +
      r.town +
      " · " +
      (r.area / 10000).toFixed(2) +
      " ha",
    (r.miss ? "Discretion · " : "") +
      (r.avoidance ? "Steep terrain review · " : "") +
      "MOJ 2026 audited",
    "Pending " + (r.needs.join(" · ") || "no switches"),
    "Relief " + r.relief_1a + " m · road " + r.road_m + " m",
    "Natural median / p25 " + r.median + " / " + r.p25 + " m",
    "Graded 3 m / 5 m " + r.graded_3m + " / " + r.graded_5m + " m",
    ...(r.miss
      ? [r.miss.metric + " short by " + r.miss.shortfall_m + " m"]
      : []),
    "Steep run " +
      r.steep +
      " m · " +
      (r.cat ? "cat feasible" : "cat unconfirmed") +
      " · " +
      (r.tbar ? "lift fits" : "lift exception needed"),
    "Clear targets · " + (r.view.clear.join(", ") || "none confirmed"),
    ...(r.source
      ? [
          "Terrain from Run " +
            r.source +
            " on AMX outlines · parcel audit only",
        ]
      : []),
    ...(r.shares.length
      ? ["Choose one · shared lots with " + r.shares.join(", ")]
      : []),
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_verified_fringe.json");
  return sites(d).map((r) => {
    const [lon, lat] = r.point;
    return {
      snowrecon_id: r.id,
      code: r.id,
      cf: "Japan",
      rg: "Hokkaido",
      lat,
      lon,
      a: r.town,
      name: r.town,
      u:
        "https://www.google.com/maps?q=" +
        lat +
        "," +
        lon +
        "#" +
        (r.identity || r.id),
      m2: r.area,
      members: r.lots.map((k) => d.shapes[k]),
      plotGeometry: r.geometry,
      review: { measurements: r, amxLines: lines(r), tier: r.status },
    };
  });
}
