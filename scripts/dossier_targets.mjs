// Run from the repository root after updating the viewer catalog.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { survey, selectors } from "../docs/dossiers/rows.js";
const read = (file) => JSON.parse(readFileSync("docs/" + file));
const decks = JSON.parse(
  process.argv[2]
    ? readFileSync(process.argv[2])
    : execFileSync(process.execPath, ["scripts/research_inventory.cjs"], {
        maxBuffer: 64 * 1024 * 1024,
      }),
);
const catalog = new Map();
for (const [list, rows] of decks)
  for (const [id] of rows) {
    if (!catalog.has(id))
      catalog.set(
        id,
        {
          montana: "us",
          orid: "or-id",
          clearable: "clear",
          "snowrecon-furano": "furano",
        }[list] || list,
      );
  }
const targets = {},
  aliases = {};
function include(id) {
  if (catalog.has(id)) targets[id] = catalog.get(id);
}
for (const name of Object.keys(selectors)) {
  for (const { id, plot } of (await survey(name, read)).values()) {
    const amx = "AMX-" + plot.slice(0, 16);
    const existing = name === "fewlot_furano" && catalog.has(amx) ? amx : plot;
    if (catalog.has(existing)) {
      include(existing);
      if (existing !== id) (aliases[name] ??= {})[id] = existing;
    }
  }
}
for (const id of Object.keys(read("snowrecon_crb.json").cards)) include(id);
for (const x of read("snowrecon_sapporo_fewlot_ops.json").rows)
  include(x.hash.slice(0, 12));
for (const id of catalog.keys())
  if (/^(HB-|R9\d-|FSE-|MT-|ASM-MT-|SR-OG|HR-N|AMX-)/.test(id)) include(id);
for (const source of new Set(Object.values(read("dossiers/reports.json")))) {
  for (const row of read("dossiers/" + source + ".json"))
    if (row.plot) {
      // A road review can share an ID with an older belt card.
      if (/^r16[5-8]$/.test(source)) {
        const deck = decks.find(([tab]) => tab === source);
        if (!deck?.[1].some(([id]) => id === row.plot)) throw Error(row.plot);
        targets[row.plot] = source;
      } else include(row.plot);
    }
}
// Earlier survey decks reuse these IDs. Prefer the road-review evidence
// with verified lift-base distances and the current seven travel figures.
const roadCards = new Set(decks.find(([list]) => list === "r166")[1].map(([id]) => id));
for (const row of read("dossiers/r171.json"))
  if (roadCards.has(row.plot)) targets[row.plot] = "r166";
// Index complete US parcel sets only. Keep county-qualified identifiers
// distinct and suppress unqualified aliases for conflicting locations.
// Keep the 25 published destinations that changed during Run 174's
// regeneration. Only prefer matching records after the ambiguity checks.
const preferredPlots = new Map([
  ["03524006", "D-us-mask70-b62688e9592516e4"],
  ["03524009", "D-us-mask70-d2d7c68732debffb"],
  ["43159405101010000", "D-us-audit82-86d7a57aac6b8b4c"],
  ["43159405101010000+43169529101010000+43169532101010000", "D-us-audit82-6c8a6bd56c07e04f"],
  ["43159405101010000+43169532101010000", "D-us-audit82-558747238171c4fa"],
  ["43159405101010000+43159406101010000+43159408101010000", "D-us-audit82-4e3a7e03303ea0fc"],
  ["13146728201010000", "D-us-park77-e1945f0686cbeb52"],
  ["13146728201010000+13146728201020000", "D-us-park77-1911f62d66dda81a"],
  ["160040001", "D-us-ut117-B04-1"],
  ["170910035", "D-us-ut117-B05-1"],
  ["UT|Weber|160040001", "D-us-ut117-B04-1"],
  ["UT|Weber|160010004+160040001", "D-us-ut117-B04-2"],
  ["160010004+160040001", "D-us-ut117-B04-2"],
  ["UT|Weber|170910035", "D-us-ut117-B05-1"],
  ["UT|Weber|170910027+170910035", "D-us-ut117-B05-2"],
  ["170910027+170910035", "D-us-ut117-B05-2"],
  ["UT|020010016", "D-us-ut117-B12"],
  ["020010016", "D-us-ut117-B12"],
  ["49018220101050000", "D-us-corners118-f45a2b493122d7ef"],
  ["32052829403040104", "D-us-corners118-6d5e06cea61dd11d"],
  ["49018126401016000", "D-us-corners118-b6e5f15053247b0b"],
  ["47169902301010000", "D-us-corners118-14d5eb036edb6698"],
  ["49018219201010000", "D-us-corners118-2449c20629ca9663"],
  ["18049620101010000+18049621201010000+18049628101010000", "D-us-mt119-7e7103d3d8394ffd"],
  ["18049620101010000+18049628101010000+18049629101010000", "D-us-mt119-f2a120963e64c574"],
]);
const candidates = new Map(),
  parcels = {};
for (const source of new Set(Object.values(read("dossiers/reports.json")))) {
  if (!source.startsWith("us-")) continue;
  // Report-local ranks, survey pins and connectors cannot identify parcels.
  if (/^us-(ut11[345]|ravalli-113|residual114|queue113|carbon116|provenance115)$/.test(source))
    continue;
  for (const row of read("dossiers/" + source + ".json")) {
    const parts = row.label
      .split(" · ")
      .at(-1)
      .split("+")
      .map((v) => v.trim());
    const key = parts
      .map((x) => x.split("|").at(-1))
      .sort()
      .join("+");
    const scope = parts[0].split("|").slice(0, -1).join("|");
    let xy = (row.geometry?.geometries?.[0] || row.geometry)?.coordinates;
    while (Array.isArray(xy?.[0])) xy = xy[0];
    if (!xy) continue;
    const ref = targets[row.plot]
      ? [targets[row.plot], row.plot]
      : ["dossier-" + source, "D-" + source + "-" + row.id];
    const score = targets[row.plot]
      ? 4
      : row.label.includes("Survey window")
        ? 0
        : row.geometry.type === "Point"
          ? 1
          : 2;
    const keys = [];
    // Use the full dossier ID, never short survey-local codes as parcel aliases.
    if (["us-front117", "us-mt-o19-native", "us-extension119", "us-eor120", "us-recovery121", "us-baker122", "us-eor123", "us-wa124"].includes(source))
      keys.push(ref[1]);
    if (row.plot) keys.push(row.plot);
    if (
      !["us-eor120", "us-recovery121", "us-baker122", "us-eor123", "us-wa124"].includes(source) &&
      parts.every(
        (x) => /^[A-Z0-9_-]{6,}$/.test(x.split("|").at(-1)) && /[0-9]/.test(x),
      )
    ) {
      if (scope) keys.push(scope + "|" + key);
      if (!scope || key.length >= 7) keys.push(key);
    }
    for (const id of keys) {
      const prior = candidates.get(id);
      if (prior === null) continue;
      if (
        prior &&
        ((scope && prior.scope && scope !== prior.scope) ||
          Math.max(
            Math.abs(prior.xy[0] - xy[0]),
            Math.abs(prior.xy[1] - xy[1]),
          ) > 0.15)
      ) {
        candidates.set(id, null);
        continue;
      }
      const priority = preferredPlots.get(id) === ref[1] ? 5 : score;
      if (!prior || prior.score < priority)
        candidates.set(id, { xy, scope, score: priority, ref });
    }
  }
}
// The viewer resolves these measured lines through its dossier archive.
for (const row of read("dossiers/b71_r20.json"))
  targets["D-b71_r20-" + row.id] = "dossier-b71_r20";
for (const row of read("dossiers/b71_r21.json"))
  targets["D-b71_r21-" + row.id] = "dossier-b71_r21";
for (const row of read("dossiers/b71_r25.json"))
  targets["D-b71_r25-" + row.id] = "dossier-b71_r25";
for (const row of read("dossiers/b71_r24.json"))
  targets["D-b71_r24-" + row.id] = "dossier-b71_r24";
for (const row of read("dossiers/b71_r23.json"))
  targets["D-b71_r23-" + row.id] = "dossier-b71_r23";
for (const row of read("dossiers/b71_r22.json"))
  targets["D-b71_r22-" + row.id] = "dossier-b71_r22";
for (const [id, value] of candidates) if (value) parcels[id] = value.ref;
writeFileSync(
  "docs/dossiers/targets.json",
  JSON.stringify({ targets, aliases, parcels }) + "\n",
);
