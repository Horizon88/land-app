export function facts(x) {
  const l = x.line,
    s = x.snow;
  return [
    x.crb
      ? "Station snow hold · " + x.margin + " cm short of 159.41 cm"
      : x.reason === "pitch"
        ? "Inadequate pitch"
        : "Excess cross-slope",
    x.crb
      ? "Return " +
        x.crb.votes +
        "/16 votes · median " +
        x.crb.median +
        " m · lower quartile " +
        x.crb.p25 +
        " m"
      : "Angular excess " +
        x.margin +
        "° · measured " +
        x.actual +
        "° against " +
        x.limit +
        "°",
    "Lift gain " +
      l.gain +
      " m · length " +
      l.length +
      " m · pitch " +
      l.pitch[0] +
      "° to " +
      l.pitch[1] +
      "° · cross-slope " +
      l.cross +
      "°",
    "Inset coverage " +
      100 * x.share +
      "% · " +
      x.void +
      " missing of " +
      x.total +
      " pixels",
    x.crb
      ? "Native samples throughout the lift and return. No snow waiver."
      : "Tested base, line, 10 m corridor and side samples clear of gaps. Return untested because the lift failed.",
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
      ". Route means the attempted lift or a measured return. No unused lot counts toward a gate.",
    "No lead. Title, winter access, valuation, resort affiliation and neighbours outside the corpus remain unknown.",
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r178.json");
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
          "Run 178 · survey only · no lead",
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
