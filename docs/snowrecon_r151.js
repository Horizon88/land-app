export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r151.json");
  return d.cards.map((x) => {
    const [lon, lat] = x.point;
    const y = d.results[x.block];
    return {
      snowrecon_id: x.id,
      code: x.id,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · block " + x.block + " · " + y.status,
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
          "Block " + x.block + " · survey only · " + y.status + " · no lead",
          "Return " +
            x.median +
            " m · p25 " +
            x.p25 +
            " m · " +
            x.votes +
            "/16 · " +
            (150 - x.median) +
            " m below 150 m",
          x.count +
            " lots in search block. No qualifying cover. Road, avalanche and title unverified.",
          ...Object.entries(x.travel).map(
            ([k, [name, km]]) =>
              k + " · " + name + " · " + km.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
