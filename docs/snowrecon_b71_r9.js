import { cards as prior } from "./snowrecon_b71_r8.js";
export { describe, caveat } from "./snowrecon_b71_r8.js";
export async function cards(readJSON, hok) {
  const cards = await prior(readJSON, hok);
  const updates = new Map(
    (await readJSON("snowrecon_b71_r9.json")).rows.map((d) => [d.id, d]),
  );
  for (const card of cards) {
    const d = updates.get(card.snowrecon_id);
    if (!d) continue;
    card.review.hillCompletion = true;
    card.review.amxLines.unshift(
      "Lane 9 · survey only · " +
        d.verdict +
        " · " +
        d.reason +
        (d.margin != null ? " · gap " + d.margin + " " + d.unit : "") +
        ". Earlier surveys below.",
    );
  }
  return cards;
}
