import { travel } from "./snowrecon_hok_b71_r2.js";
export function notes(x) {
  const t = x.trial,
    b = t.base;
  return [
    x.town + " · " + x.lots.length + " lots · survey only · " + t.label,
    "G02-12 " +
      b.mesh["G02-12"] +
      " cm · " +
      (b.required - b.mesh["G02-12"]) +
      " cm below " +
      b.required +
      " cm",
    "G02-22 " +
      b.mesh["G02-22"] +
      " cm · adjusted " +
      b.difference +
      " · less one SE " +
      b.lower +
      " · lapse " +
      b.lapse +
      " cm",
    "Return " +
      t.median +
      " m · p25 " +
      t.p25 +
      " m · " +
      t.votes +
      "/16 votes",
    "Lift " +
      x.lift.length_m +
      " m · gain " +
      x.lift.gain_m +
      " m · cross slope " +
      x.lift.cross_deg +
      "°",
    "No voids on selected route. Interior coverage " + x.coverage * 100 + "%.",
    "Nearest OSM " +
      x.osm.kind +
      " " +
      x.osm.m +
      " m · public road untested after snow stop",
    Object.keys(x.contacts).length +
      " neighbours within 5 m · " +
      x.resorts[0][1] +
      " " +
      x.resorts[0][0] +
      " m",
    "Title, resort affiliation, legal access, plowing, sale, assessed value, avalanche exposure and cat route unknown.",
    ...travel(x),
  ];
}
export async function cards(readJSON) {
  return (await readJSON("snowrecon_hok_b71_r3.json")).cards
    .filter((x) => x.trial)
    .map((x) => {
      const { id, town, members } = x,
        [lon, lat] = x.point;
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
          gapReview: true,
          lot_count: x.lots.length,
          needs: [],
          amxLines: notes(x),
        },
      };
    });
}
