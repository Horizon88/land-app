export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r167.json");
  return d.frontier.map((x) => {
    const [lon, lat] = x.point,
      members = x.shape;
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · survey miss",
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        lot_count: members.length,
        needs: [],
        amxLines: [
          "Run 167 · survey only · no lead",
          "Fail · " + x.stage + " · margin " + x.margin + (x.crb ? " m" : "°"),
          "Gate road " +
            x.base.road +
            " m · G02-12 " +
            x.snow.mesh["G02-12"] +
            " cm",
          "Lift gain " +
            x.base.gain +
            " m · clearance " +
            x.base.clearance +
            " m",
          x.crb
            ? "Return median " + x.crb.median + " m · p25 " + x.crb.p25 + " m"
            : "Return untested · lift failed",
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
