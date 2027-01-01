export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r166.json");
  return d.roads.map((x) => {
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
      name: x.town + " · road review with penalty",
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        lot_count: x.count,
        needs: [],
        amxLines: [
          "Run 166 · survey only · no lead",
          "experimental_rdcl " +
            x.road +
            " m · road penalty " +
            x.penalty +
            " m",
          "GSI Vector · " + x.reason,
          "Return median " + x.median + " m · p25 " + x.p25 + " m",
          "Legal access, plowing, title, buildings, valuation and resort interests unresolved.",
          ...(x.town === "壮瞥町"
            ? ["壮瞥町 · Run 141 snow evidence Below floor."]
            : []),
          ...Object.entries(x.travel).map(
            ([k, [name, km]]) => k + " · " + name + " · " + km + " km direct",
          ),
        ],
      },
    };
  });
}
