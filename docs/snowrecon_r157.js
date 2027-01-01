export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r157.json");
  return d.order.map((id) => {
    const x = d.rows[id],
      p = x.component || x.fine,
      [lon, lat] = p.line[0],
      members = x.lots.map((k) => d.parcels[k].geometry),
      town = x.group === "1518" ? "室蘭市" : "神恵内村";
    return {
      snowrecon_id: id,
      code: id,
      cf: "Japan",
      rg: "Hokkaido",
      a: town,
      name: town + " · " + id.slice(0, 12) + " · lift fail",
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
          "Run 157 · survey only · no lead",
          "Rejected diagnostic · " +
            x.coarse.gain +
            " → " +
            x.fine.gain +
            " m gain",
          x.limit + " · " + (x.margin ?? "no pair") + " m short",
          "Return untested · no lift. Public road " +
            x.road.lower +
            " m from diagnostic base.",
          "Steep share " +
            (100 * x.steepShare).toFixed(2) +
            "% · longest " +
            x.longestM +
            " m. Runout unknown.",
          "Resort interests and value unknown. 壮瞥町 · Below floor.",
          ...Object.entries(x.travel).map(
            ([k, [n, v]]) =>
              k + " · " + n + " · " + v.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
