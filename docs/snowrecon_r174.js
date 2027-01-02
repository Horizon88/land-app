export function facts(x) {
  return [
    x.status,
    x.members.length + " lots · " + x.area + " m²",
    "Lift gain " + x.line.gain + " m · length " + x.line.length + " m",
    "Lift base to cached public road " +
      x.line.road +
      " m · nearer roads unknown",
    "Return " +
      x.crb.median +
      " m median · " +
      x.crb.p25 +
      " m lower quartile · " +
      x.crb.votes +
      "/16 votes",
    "Snow · live " +
      x.snow.mesh["G02-12"] +
      " cm · adjusted lower estimate " +
      x.snow.lower +
      " cm · station lapse " +
      x.snow.lapse +
      " cm",
    "Station shortfall " + (159.41 - x.snow.lapse) + " cm against 159.41 cm",
    "No promotion. Neighbours outside the corpus, title, sale status, valuation, winter access and resort affiliation remain unknown.",
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r174.json");
  return d.rows.map((x) => {
    const [lon, lat] = x.point,
      members = x.members.map((k) => d.shapes[k]);
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · " + x.status,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        lot_count: members.length,
        needs: [],
        amxLines: [
          "Run 174 · survey only · no lead",
          ...facts(x),
          "Travel from lift base · direct km",
          ...Object.entries(x.travel).map(
            ([k, [n, v]]) => k + " · " + n + " · " + v,
          ),
        ],
      },
    };
  });
}
