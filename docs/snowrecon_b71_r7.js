import { cards as previous } from "./snowrecon_b71_r6.js";
export const caveat = "Lot cover pending; not a pass or lead.";
export function road(d) {
  const r = d.road;
  return (
    (r.exact
      ? r.kind + " · " + r.m + " m"
      : (r.lower ? "At least " + r.lower + " m" : "No positive lower bound") +
        (r.m != null ? " · confirmed road by " + r.m + " m" : "") +
        " · 300-tile budget reached") +
    " from " +
    d.basis +
    "."
  );
}
export function describe(d) {
  const t = d.vote,
    b = t?.base || d.reference;
  return [
    d.verdict + " · " + caveat,
    d.cover
      ? "Parcel check failed. Even all " +
        d.cover.members +
        " intersecting lots together miss at least " +
        d.cover.minimum +
        " m of each tested reference return."
      : d.reason +
        (d.margin != null
          ? " · " +
            d.actual +
            d.unit +
            " against " +
            d.limit +
            d.unit +
            " · missed by " +
            d.margin +
            d.unit
          : ""),
    d.archive + " · " + d.land.ha.toFixed(3) + " ha remaining",
    t
      ? "Return median " +
        t.median +
        " m · p25 " +
        t.p25 +
        " m · " +
        t.votes +
        "/16 votes"
      : null,
    "Snow at " +
      d.basis +
      " · " +
      (b.cm == null ? "unknown" : b.cm + " cm against " + b.required + " cm") +
      " · " +
      (t?.label || b.label || b.live || "unknown"),
    b.mesh
      ? "Snow estimates in cm · station difference " +
        (b.difference ?? "unknown") +
        " · lower estimate " +
        (b.lower ?? "unknown") +
        " · lapse rate " +
        (b.lapse ?? "unknown")
      : null,
    road(d),
  ].filter(Boolean);
}
export async function cards(readJSON, hok) {
  const rows = await previous(readJSON, hok),
    data = await readJSON("snowrecon_b71_r7.json");
  const byId = new Map(data.rows.map((d) => [d.id, d]));
  for (const x of rows) {
    const d = byId.get(x.snowrecon_id);
    if (!d) continue;
    const lines = x.review.amxLines;
    x.review.terrainSurvey = true;
    x.review.amxLines = [
      lines[0],
      ...describe(d),
      lines[1].split(" · ")[0],
      ...lines.slice(2),
    ];
  }
  return rows;
}
