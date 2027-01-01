import { travel } from "./snowrecon_hok_b71_r2.js";
export function notes(x) {
  const t = x.trial,
    b = t.base,
    h = x.terrain,
    r = h.segments.return;
  return [
    x.town +
      " · " +
      x.group.length +
      " lots · survey only · road review · no lead",
    "The lift and return fit together. The closest confirmed public road is " +
      Math.round(x.road.m) +
      " m away, beyond the 1,000 m limit.",
    "The live mesh passes at " +
      b.mesh["G02-12"] +
      " cm. Both adjusted estimates are below the 159.41 cm floor.",
    "Return " +
      t.median +
      " m · p25 " +
      t.p25 +
      " m · " +
      t.votes +
      "/16 votes",
    "Avalanche exposure above the return · " +
      r.release_m2 +
      " m² of 30–45° terrain in its catchment. Field review required.",
    "Rule-10 registry check pending. Access rights, plowing, sale and assessed value unknown.",
    ...travel(x),
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_hok_b71_r4.json");
  return d.cards
    .map((c) => d.covers.find((x) => x.id === c.id))
    .map((x) => {
      const { id, town, members } = x,
        [lon, lat] = x.trial.base.point;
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
          blockReview: true,
          lot_count: x.lots.length,
          needs: [],
          amxLines: notes(x),
        },
      };
    });
}
