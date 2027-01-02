export function facts(x) {
  const l = x.line,
    s = x.snow;
  return [
    x.status === "vertical and snow"
      ? "Return and snow shortfalls · no discretion"
      : "Return ceiling below minimum",
    x.status === "vertical and snow"
      ? "Measured median short by " +
        x.margin +
        " m against 150 m · station short by " +
        (159.41 - s.lapse) +
        " cm"
      : "Upper bound on return median " +
        x.actual +
        " m · " +
        x.margin +
        " m below 150 m. Upper bound on lower quartile " +
        x.p25 +
        " m against 135 m.",
    "Tested station · " +
      x.crb.votes +
      "/16 votes · median " +
      x.crb.median +
      " m · lower quartile " +
      x.crb.p25 +
      " m",
    "Lift gain " +
      l.gain +
      " m · length " +
      l.length +
      " m · cross-slope " +
      l.cross +
      "°",
    "Attempted base to cached public road " +
      x.road +
      " m · closer roads unknown",
    "G02-12 " +
      s.mesh["G02-12"] +
      " cm · adjusted lower " +
      s.lower +
      " cm · station lapse " +
      s.lapse +
      " cm · " +
      (s.strict ? "agreement" : "snow hold"),
    x.useful.length +
      " route lot(s) · " +
      x.routeArea / 10000 +
      " ha · survey only",
    "Lot roles in listed order · " +
      x.roles.join(", ") +
      ". Route includes the tested lift and returns. No unused lot counts toward a gate.",
    "No lead. Title, winter access, valuation, resort affiliation and neighbours outside the corpus remain unknown.",
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r177.json");
  return d.rows.map((x) => {
    const [lon, lat] = x.point,
      members = x.useful.map((k) => d.shapes[k]);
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
          "Run 177 · survey only · no lead",
          ...facts(x),
          "Travel from survey marker · direct km",
          ...Object.entries(x.travel).map(
            ([k, [n, v]]) => k + " · " + n + " · " + v,
          ),
        ],
      },
    };
  });
}
