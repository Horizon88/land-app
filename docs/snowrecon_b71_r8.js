import { cards as prior, road } from "./snowrecon_b71_r7.js";
export const caveat = "Survey only · no pass or lead.";
export function describe(d) {
  const b = d.vote?.base || d.reference;
  return [
    d.verdict + " · " + caveat,
    (d.subset ? "No connected set fits. " : "") +
      d.reason +
      (d.margin == null
        ? ""
        : " · " +
          d.actual +
          " " +
          d.unit +
          " against " +
          d.limit +
          " " +
          d.unit +
          " · gap " +
          d.margin +
          " " +
          d.unit),
    d.archive + " · " + d.land.ha.toFixed(3) + " ha remaining",
    d.vote
      ? "Return median " +
        d.vote.median +
        " m · p25 " +
        d.vote.p25 +
        " m · " +
        d.vote.votes +
        "/16 votes"
      : null,
    "Snow at " +
      d.basis +
      " · " +
      (b.cm == null ? "unknown" : b.cm + " cm against " + b.required + " cm") +
      " · " +
      (d.vote?.label || b.label || b.live || "unknown"),
    road(d),
  ].filter(Boolean);
}
export async function cards(readJSON, hok) {
  const rows = await prior(readJSON, hok);
  const updates = new Map(
    (await readJSON("snowrecon_b71_r8.json")).rows.map((d) => [d.id, d]),
  );
  for (const card of rows) {
    const d = updates.get(card.snowrecon_id);
    if (!d) continue;
    card.review.hillSurvey = true;
    card.review.amxLines.unshift(
      "Lane 8 · " +
        (d.subset ? "No connected set fits" : "Hill window") +
        " · " +
        d.verdict +
        " · " +
        d.reason +
        (d.margin != null ? " · gap " + d.margin + " " + d.unit : "") +
        ". No lead. Original mapped footprint below.",
    );
  }
  return rows;
}
