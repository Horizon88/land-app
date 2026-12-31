export function notes(x) {
  const q = x.station,
    t = x.terrain;
  return [
    x.town + " · " + x.lots.length + " lots · survey only · public road beyond 1 km",
    x.label + " · G02-22 difference " + x.base.difference + " cm",
    "Return grade " + x.grade.mean + "° · P90 " + x.grade.p90 + "°" + (x.grade.warning ? " · outside 15–25°" : ""),
    "Return " +
      q.median +
      " m [p25 " +
      q.p25 +
      "] · deficits " +
      Math.max(0, 150 - q.median) +
      " / " +
      Math.max(0, 135 - q.p25) +
      " m",
    "Public road " +
      x.road.m +
      " m · margin " +
      x.road.margin +
      " m" +
      (x.road.thin ? " · thin road margin" : ""),
    "T-bar " +
      x.line.length_m +
      " m · gain " +
      x.line.gain_m +
      " m · cross slope " +
      x.line.cross_deg +
      "°",
    "G02-12 " +
      x.base.mesh["G02-12"] +
      " cm · difference less one SE " +
      x.base.lower +
      " cm · lapse " +
      x.base.lapse +
      " cm",
    "Steep terrain review · " +
      t.steep_pct +
      "% over 35° · longest " +
      t.longest_m +
      " m · " +
      t.above_m2 +
      " m² above return within 100 m",
    "Closest mapped operating area · " + x.resorts[0][1] + " · " + x.resorts[0][0] + " m",
    "Cat route, avalanche runout, winter access, title, resort affiliation, assessed value and sale unknown.",
    ...Object.entries(x.travel).map(
      ([k, [name, km]]) =>
        k + " · " + name + " · " + km.toFixed(2) + " km straight-line",
    ),
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_hok_b71.json");
  return d.cards.map((x) => {
    const { id, town, members } = x,
      [lon, lat] = x.base.point;
    return {
      snowrecon_id: id,
      code: id,
      cf: "Japan",
      rg: "Hokkaido",
      lat,
      lon,
      a: town,
      name: town,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + id,
      m2: x.area,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      review: {
        tier: "survey",
        lot_count: x.lots.length,
        needs: [],
        amxLines: notes(x),
      },
    };
  });
}
