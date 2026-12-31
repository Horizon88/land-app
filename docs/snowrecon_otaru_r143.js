export async function cards(readJSON) {
  const [d, prior] = await Promise.all(
    ["snowrecon_otaru_r143.json", "snowrecon_otaru_r142.json"].map((file) =>
      readJSON(file),
    ),
  );
  const others = d.backup.rows.filter((t) => t.verdict === "Supported");
  return [...prior.rows.slice(0, 3), ...others].map((x) => {
    const id = x.id,
      snow = d.snow.sites[id],
      town = x.town || "小樽市 見晴町",
      parts = snow ? prior.parcels : d.backup.lots;
    const members = x.lots.map((i) => parts[i].geometry);
    const [lon, lat] = x.paths.lift[0],
      h = snow ? x : x.history[x.selected];
    const notes = snow
      ? [
          x.notice,
          "Annual evidence only · G02-22 " +
            snow.difference.verdict +
            " (" +
            snow.difference.hits +
            "/" +
            snow.difference.n +
            ") · same-side lapse " +
            snow.lapse.verdict +
            " (" +
            snow.lapse.hits +
            "/" +
            snow.lapse.n +
            "). Only 15–17 of 103 adjusted station-years reach the floor. Meshes may include held-out stations.",
          "Legal access and plowing unverified · avalanche field review needed · D8 reaches return: " +
            d.terrain.segments[id].return.reaches,
        ]
      : [
          x.status,
          x.notice,
          ...x.stops,
          "Snow " +
            h.depth +
            " cm · lower " +
            h.lower +
            " cm · " +
            h.years.pooled[2].hits +
            "/" +
            h.years.pooled[2].n +
            " station-years · views " +
            (x.view.clear.join(", ") || "none confirmed"),
        ];
    return {
      snowrecon_id: id,
      code: id,
      cf: "Japan",
      rg: "Hokkaido",
      lat,
      lon,
      a: town,
      name: town,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + id,
      m2: snow ? x.lots.reduce((n, k) => n + parts[k].area, 0) : x.area,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      studyRoutes: { ski: x.paths.return, road: x.paths["cat 1"] },
      review: {
        tier: "survey",
        lot_count: x.lots.length,
        needs: h.needs || [],
        amxLines: [
          town + " · " + x.lots.length + " lots · survey only",
          ...notes,
          "Return " +
            h.median +
            " m [p25 " +
            h.p25 +
            "] · road " +
            (x.road_m ?? x.road) +
            " m",
          "Steep terrain review · " +
            x.steep +
            "% above 35° · longest " +
            x.longest +
            " m · exposure above return / lift " +
            (x.above_return ?? x.return_exposure) +
            " / " +
            (x.above_lift ?? x.lift_exposure) +
            " m²",
          "Affiliation, winter rights, assessed value and sale unknown.",
          ...Object.entries(x.travel).map(
            ([kind, [name, km]]) =>
              kind + " · " + name + " · " + km.toFixed(2) + " km straight-line",
          ),
        ],
      },
    };
  });
}
