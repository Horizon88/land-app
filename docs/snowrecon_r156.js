export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r156.json");
  return d.order.map((id) => {
    const x = d.rows[id],
      y = d.sets[x.best],
      [lon, lat] = x.line[0],
      members = x.lots.map((k) => d.parcels[k].geometry);
    const gap = (v) =>
      v.gate +
      " · " +
      v.margin +
      (v.gate === "average" ? "°" : " m") +
      " short";
    return {
      snowrecon_id: id,
      code: id,
      cf: "Japan",
      rg: "Hokkaido",
      a: "神恵内村",
      name: "神恵内村 · " + x.source + " · lift fail",
      lat,
      lon,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + id,
      review: {
        tier: "survey",
        lot_count: x.lots.length,
        needs: [],
        amxLines: [
          "Run 156 · survey only · lift fail · no lead",
          "Original " + gap(x),
          "Best growth · " + y.lots.length + " lots · " + gap(y),
          "G02-12 " +
            x.snow.mesh["G02-12"] +
            " cm · public road " +
            x.road.m +
            " m from original diagnostic base.",
          d.discretion[x.best] ? "Return median "+d.discretion[x.best].median+" m · cross-slope "+d.discretion[x.best].cross+"°" : "Return untested.",
          "Runout and resort interests unverified.",
          "壮瞥町 · Run 141 evidence remains Below floor.",
          ...Object.entries(x.travel).map(
            ([k, [n, v]]) =>
              k + " · " + n + " · " + v.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
