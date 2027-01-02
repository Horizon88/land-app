export function facts(x, d) {
  const c = d.cells[x.high],
    cm = c.mesh["G02-12"];
  return [
    "Below snow floor · 0 ha passed",
    "Highest G02-12 estimate " +
      cm +
      " cm · " +
      (c.required - cm) +
      " cm short of " +
      c.required +
      " cm",
    "Run 145 zone " +
      x.zoneHa +
      " ha · strict " +
      x.tiers.strict +
      " ha · wide only " +
      x.tiers.wide +
      " ha · live only " +
      x.tiers["live only"] +
      " ha",
    Object.keys(x.cells).length +
      " intersecting cells · " +
      x.tiers.below +
      " ha below the floor · " +
      x.tiers.unknown +
      " ha unknown",
    "Map shows the part of cell " +
      x.high +
      " inside " +
      x.town +
      ". No parcel or lift was assessed.",
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r175.json");
  return d.rows.map((x) => {
    const [lon, lat] = x.point;
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · snow survey",
      plotGeometry: x.geometry,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        needs: [],
        amxLines: [
          "Run 175 · survey only · no lead",
          ...facts(x, d),
          "Direct distances from survey marker · km",
          ...Object.entries(x.travel).map(
            ([k, [n, v]]) => k + " · " + n + " · " + v,
          ),
        ],
      },
    };
  });
}
