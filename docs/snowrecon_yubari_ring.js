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
    r.refs.map((p) => p.所在 + " " + p.地番).join(" · "),
    r.status === "conditional"
      ? "MOJ 2026 audited · conditional title lookup"
      : "MOJ 2026 audited · review only · no lookup",
    ...r.boundaryNotes,

    r.avoidance
      ? "Steep-terrain review · cat and at least one return avoid sustained cells"
      : "",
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
    "Relief " +
      r.relief_1a +
      " m · median " +
      r.median +
      " m · p25 " +
      r.p25 +
      " m",
    r.mode === "graded"
      ? "Graded 3 m / 5 m · " + r.graded_3m + " / " + r.graded_5m + " m"
      : "Natural return",
    "G02-22 floor met · " +
      r.version +
      (r.both ? " · both normals" : " · current normal only"),
    "Station " + r.point[1] + ", " + r.point[0],
    "Road " +
      r.road_m +
      " m · cat " +
      r.cat_km +
      " km · max " +
      r.cat_max_deg +
      "°",
    "Steep run " +
      r.steep +
      " m · T-bar " +
      (r.tbar ? "fits" : "exception needed"),
    "Furano base lift " +
      r.km.toFixed(2) +
      " km · clear targets " +
      (r.view.clear.join(", ") || "none confirmed"),
    r.shares.length
      ? "Alternative · shares lots with " +
        r.shares.length +
        " other configurations"
      : "",
    ...r.access,
  ].filter(Boolean);
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_yubari_ring_cards.json");
  const sites = new Map();
  for (const t of Object.values(d.towns)) {
    for (const r of t.rows || []) {
      if (!d.sites.includes(r.id)) continue;

      r.adjacent = Object.fromEntries(
        r.lots
          .flatMap((k) => Object.entries(t.adjoining[k]))
          .filter(([j]) => !r.lots.includes(j)),
      );
      r.boundaryNotes = r.lots.flatMap((k, i) =>
        t.records[k].review.map((layer) => {
          const [area, pct, w] = t.records[k].overlaps[layer];
          return (
            r.refs[i].地番 +
            " · " +
            layer +
            " · " +
            area +
            " m² · " +
            pct +
            "% · " +
            w +
            " m wide"
          );
        }),
      );
      const names = {
        strip: "Airstrip",
        public: "Public airport",
        airline: "Airline airport",
        major: "Major airport",
        centre: "Population centre",
        "50k": "50k+",
        "100k": "100k+",
      };
      r.access = [
        "Getting there · nearest in the published inventory only · straight line",
        ...Object.entries(r.travel).map(
          ([k, [name, km]]) =>
            names[k] + " · " + name + " · " + km.toFixed(1) + " km",
        ),
      ];
      sites.set(r.id, r);
    }
  }
  return d.sites.map((id) => {
    const r = sites.get(id);
    r.shares = [...sites.values()]
      .filter((x) => x.id !== id && x.lots.some((k) => r.lots.includes(k)))
      .map((x) => x.id);
    if (
      !r.audit ||
      !["eligible", "sliver_review"].includes(r.gate) ||
      r.lots.length > 5
    )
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
      review: {
        neighbors: Object.keys(r.adjacent).map((k) => d.shapes[k]),
        amxLines: lines(r),
        tier: r.status,
        needs: r.needs,
        lot_count: r.lots.length,
      },
    };
  });
}
