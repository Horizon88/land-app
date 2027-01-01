export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r154.json");
  return d.cards.map((x) => {
    const [lon, lat] = x.point;
    const y = d.results[x.block];
    return {
      snowrecon_id: x.id,
      code: x.id,
      cf: "Japan",
      rg: x.block.startsWith("H")
        ? "Hokkaido"
        : x.block.startsWith("T")
          ? "Tohoku"
          : "Niigata",
      a: x.town,
      name:
        x.town +
        " · block " +
        x.block.slice(0, 12) +
        " · " +
        y.status +
        " · " +
        y.cause,
      lon,
      lat,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      members: [x.geometry],
      plotGeometry: x.geometry,
      review: {
        tier: "survey",
        lot_count: x.count,
        needs: [],
        amxLines: [
          "Block " +
            x.block.slice(0, 12) +
            " · survey only · " +
            y.status +
            " · " +
            y.cause +
            " · no lead",
          x.reason +
            " · " +
            x.margin +
            (["pitch", "average", "cross"].includes(x.reason) ? "°" : " m") +
            " short · " +
            x.origin,
          "Return untested · Public road " + x.road.lower + " m direct",
          Object.entries(x.snow.mesh)
            .map((pair) => pair.join(" "))
            .join(" · ") +
            " cm · required " +
            x.snow.required +
            " cm",
          ...(x.block.length === 64
            ? [
                "Boundary review · 9.458133104359725 m² protected strip below 0.367 m wide.",
              ]
            : []),
          x.count +
            " lots in search block. No qualifying site. Avalanche, title and resort interests unverified.",
          ...Object.entries(x.travel).map(
            ([k, [name, km]]) =>
              k + " · " + name + " · " + km.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
