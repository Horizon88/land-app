export function summary(x) {
  const v = x.lift?.closest;
  if (v)
    return [
      ...(x.void
        ? [
            "Unresolved · native coverage " +
              100 * x.coverage +
              "% · " +
              x.void +
              " missing cells",
          ]
        : []),
      "No qualifying lift · closest sampled line",
      "Pitch " + v.pitch[0] + "° to " + v.pitch[1] + "° · allowed 0–30°",
      "Cross-slope " + v.cross + "° · maximum 8°",
      "Gain " + v.gain + " m · length " + v.length + " m",
      "Base to cached public road " + v.road + " m · nearer roads unknown",
      "Return not reached · no discretion",
    ];
  return x.sources
    ? ["Prior record · excluded from measurement", x.sources.join(", ")]
    : [x.outcome + " · " + x.shortfall + " m² short"];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r173.json");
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
      a: "小樽市",
      name: "見晴町 · " + x.outcome,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        lot_count: members.length,
        needs: [],
        amxLines: [
          "Run 173 · survey only · no lead",
          x.area + " m² · " + members.length + " lots",
          ...summary(x),
          "Published outlines only. Snow evidence on hold. Title, winter access, valuation, sale and resort affiliation unknown.",
          "Travel from survey point · direct km",
          ...Object.entries(x.travel).map(
            ([k, [name, km]]) => k + " · " + name + " · " + km,
          ),
        ],
      },
    };
  });
}
