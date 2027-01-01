export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r153.json");
  return d.cards.map((x) => {
    const [lon, lat] = x.point;
    const y = d.results[x.block];
    return {
      snowrecon_id: x.id,
      code: x.id,
      cf: "Japan",
      rg: x.block.startsWith("H") ? "Hokkaido" : "Tohoku",
      a: x.town,
      name:
        x.town + " · block " + x.block + " · " + y.status + " · " + y.reason,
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
            x.block +
            " · survey only · " +
            y.status +
            " · " +
            y.reason +
            " · no lead",
          "Return " +
            x.median +
            " m · p25 " +
            x.p25 +
            " m · " +
            x.votes +
            "/16 · " +
            (x.median - 150) +
            " m relative to 150 m",
          Object.entries(y.traces[y.index].base.mesh)
            .map((pair) => pair.join(" "))
            .join(" · ") +
            " cm · required " +
            y.traces[y.index].base.required +
            " cm",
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
