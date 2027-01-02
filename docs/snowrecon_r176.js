export function facts(x) {
  const l = x.line,
    s = x.snow;
  return [
    x.status,
    l
      ? "Sampled pitch " +
        l.pitch[0] +
        "° to " +
        l.pitch[1] +
        "° (allowed 0–30°) · cross-slope " +
        l.cross +
        "° (limit 8°)"
      : "Longest possible inset span " + x.actual + " m · minimum 300 m",
    l
      ? "Largest angular excess · " + x.reason + " " + x.margin + "°"
      : "Span shortfall " + x.margin + " m · no length waiver",
    l
      ? "Lift gain " +
        l.gain +
        " m against 80 m · length " +
        l.length +
        " m · no qualifying lift"
      : "No lift base tested",
    (l ? "Attempted base" : "Nearest permitted footprint point") +
      " to cached public road " +
      x.road +
      " m · closer roads unknown",
    "G02-12 " +
      s.mesh["G02-12"] +
      " cm at marker" +
      (l
        ? " · adjusted lower " +
          s.lower +
          " cm · station lapse " +
          s.lapse +
          " cm"
        : " · station estimates unknown"),
    "Lot roles in listed order · " +
      x.roles.join(", ") +
      ". Route means the attempted line only. No unused lot counts toward a gate.",
    "No lead. Title, winter access, valuation, resort affiliation and neighbours outside the corpus remain unknown.",
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r176.json");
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
          "Run 176 · survey only · no lead",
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
