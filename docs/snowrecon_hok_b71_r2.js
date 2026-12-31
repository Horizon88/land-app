export function notes(x) {
  const b = x.base,
    t = x.terrain,
    q = x.station;
  return [
    x.town + " · " + x.lots.length + " lots · survey only · " + x.label,
    "Snow " +
      b.mesh["G02-12"] +
      " cm against " +
      b.required +
      " cm · " +
      (b.required - b.mesh["G02-12"]) +
      " cm short",
    "G02-22 " +
      b.mesh["G02-22"] +
      " cm · adjusted " +
      b.difference +
      " cm · less one SE " +
      b.lower +
      " cm · lapse " +
      b.lapse +
      " cm",
    "Return " +
      q.median +
      " m · p25 " +
      q.p25 +
      " m · " +
      x.trials[x.selected].votes +
      "/16 votes · " +
      x.grade.mean +
      "° mean",
    "Lift " +
      x.line.length_m +
      " m · gain " +
      x.line.gain_m +
      " m · cross slope " +
      x.line.cross_deg +
      "°",
    "OSM " +
      x.osm.kind +
      " " +
      x.osm.m +
      " m · GSI public road untested after snow stop",
    t.steep_pct +
      "% over 35° · longest " +
      t.longest_m +
      " m · " +
      t.above_m2 +
      " m² above return within 100 m",
    Object.keys(x.contacts).length +
      " neighbours within 5 m · " +
      x.resorts[0][1] +
      " " +
      x.resorts[0][0] +
      " m",
    "Title, club affiliation, assessed value, cat route, avalanche runout, legal and winter access and sale unknown.",
    ...travel(x),
  ];
}
export function travel(x) {
  return Object.entries(x.travel).map(
    ([key, [name, km]]) => key + " · " + name + " " + km.toFixed(2) + " km",
  );
}
export async function cards(readJSON) {
  return (await readJSON("snowrecon_hok_b71_r2.json")).cards.map((x) => {
    const { id, members, town } = x,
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
        roadFirst: true,
        lot_count: x.lots.length,
        needs: [],
        amxLines: notes(x),
      },
    };
  });
}
