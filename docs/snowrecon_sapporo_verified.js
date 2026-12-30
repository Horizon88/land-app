export function sites(d) {
  const index = new Map(
    Object.values(d.wards)
      .flatMap((t) => t.sets || [])
      .filter((x) => x.gate === "eligible")
      .map((x) => [x.id, x]),
  );
  return d.sites.map((id) => index.get(id));
}
// Proximity disclosure only. No change to the footprint or the ski gate.
export function bankeiNote(r) {
  const { area_m, line_m } = r.bankei;
  if (Math.min(area_m, line_m) > 50) return "";
  return (
    "Bankei adjacency · さっぽろばんけいスキー場 · " +
    area_m.toFixed(2) + " m to mapped ski area · " +
    line_m.toFixed(2) + " m to nearest piste/lift line. " +
    "Measured from the lot boundary. Check winter access and operating limits."
  );
}
export function lines(r) {
  const count = r.lots.length;
  return [
    count +
      (count === 1 ? " lot" : " lots") +
      " · " +
      r.ward +
      " · " +
      (r.area / 10000).toFixed(2) +
      " ha",
    (r.miss ? "Discretion · " : "") +
      (r.avoidance ? "Steep terrain review · " : "") +
      "MOJ 2026 audited",
    "Needs " +
      (r.needs
        .map(
          (k) =>
            ({
              "mesh_src=G02-22": "current snow normals",
              return_graded: "graded construction",
              tbar_flag: "failed straight lift fit",
              "verify-doyu": "registry check",
            })[k] || k,
        )
        .join(" · ") || "none"),
    ...(bankeiNote(r) ? [bankeiNote(r)] : []),
    "Station snow margin " + r.snow_margin + " cm",
    ["rusutsu", "niseko", "kiroro"]
      .map((k) => k + " " + r.km[k].toFixed(2) + " km")
      .join(" · "),
    r.refs.map((p) => p.所在 + " " + p.地番).join(" · "),
    "Relief " +
      r.relief_1a +
      " m · median / p25 " +
      r.median +
      " / " +
      r.p25 +
      " m",
    "Graded 3 / 5 m · " +
      (r.graded_3m ?? "unmeasured") +
      " / " +
      (r.graded_5m ?? "unmeasured") +
      " m",
    ...(r.miss
      ? [
          r.miss.metric +
            " · " +
            r.miss.measured_m +
            " m · " +
            r.miss.shortfall_m +
            " m short",
        ]
      : []),
    "Steep run " +
      r.steep +
      " m · road " +
      r.road_m +
      " m · cat maximum " +
      r.cat_grade +
      "°",
    "T-bar " +
      (r.tbar ? "fits" : "exception required") +
      " · clear targets " +
      (r.view.clear.join(", ") || "none confirmed"),
    ...(r.shares.length
      ? [
          "Choose one · shares lots with " +
            r.shares.length +
            " other configurations",
        ]
      : []),
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_sapporo_verified.json");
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
