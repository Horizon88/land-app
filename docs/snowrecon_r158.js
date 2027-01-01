export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r158.json");
  return d.order.map((id) => {
    const x = d.rows[id],
      [lon, lat] = x.point,
      members = x.members.map((k) => d.shapes[k]);
    return {
      snowrecon_id: id,
      code: id,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · " + "road review with penalty",
      lat,
      lon,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + id,
      review: {
        tier: "survey",
        lot_count: x.count,
        needs: [],
        amxLines: [
          "road review with penalty",
          "Run 158 · survey only · no lead",
          "Road penalty " + (x.road - 1000) + " m over 1,000 m",
          "Confirmed public road " +
            x.road +
            " m · legal access and plowing unknown",
          "Return " + x.median + " / " + x.p25 + " m · " + x.votes + "/16",
          x.label + " · " + x.registry,
          "Site only · " + x.count + " records · ¥" + x.siteOnly[1],
          ...(x.town === "壮瞥町"
            ? ["壮瞥町 · Run 141 evidence Below floor."]
            : []),
          ...Object.entries(x.travel).map(
            ([k, [n, v]]) =>
              k + " · " + n + " · " + v.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
