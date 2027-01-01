export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r165.json");
  return d.cards.map((x) => {
    const [lon, lat] = x.base,
      y = x,
      unit = ["pitch","average","cross"].includes(y.status) ? "°" : " m";
    return {
      snowrecon_id: x.id,
      code: x.id,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · " + y.status + " · survey only",
      lon,
      lat,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      members: [x.geometry],
      plotGeometry: x.geometry,
      review: {
        tier: "survey",
        lot_count: x.members.length,
        needs: [],
        amxLines: [
          "Run 165 · owner grouping unresolved · survey only · no lead",
          y.status + " · " + y.crb.median + unit + " · gap " + y.crb.medianGap + unit,
          "Public road " +
            y.road +
            " m · 1,000 m limit · legal access and plowing unknown",
          "Native return · median " + y.crb.median + " m · G02-12 " +
            x.snow.mesh["G02-12"] +
            " cm · " +
            x.band +
            "–" +
            (x.band + 10) +
            " km band",
          "Resort or club interests, assessed value and runout unresolved. Buildings on site " + x.context.mapped.building.on + ", within 500 m " + x.context.mapped.building.ring + ".",
          "壮瞥町 · Run 141 evidence Below floor.",
          ...Object.entries(x.travel).map(
            ([k, [name, km]]) =>
              k + " · " + name + " · " + km.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
