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
// Preserve the published Audit82, Park77 and Mask70 parcel links when
// newer reports cover the same lots. Scope and location conflicts still win.
const preferredReports = new Map([
  ["03524006", "us-mask70"],
  ["03524009", "us-mask70"],
  ["43159405101010000", "us-audit82"],
  ["43159405101010000+43169529101010000+43169532101010000", "us-audit82"],
  ["43159405101010000+43169532101010000", "us-audit82"],
  ["43159405101010000+43159406101010000+43159408101010000", "us-audit82"],
  ["13146728201010000", "us-park77"],
  ["13146728201010000+13146728201020000", "us-park77"],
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
    if (["us-front117", "us-mt-o19-native", "us-extension119", "us-eor120", "us-recovery121", "us-baker122"].includes(source))
      keys.push(ref[1]);
    if (row.plot) keys.push(row.plot);
    if (
      !["us-eor120", "us-recovery121", "us-baker122"].includes(source) &&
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
      const priority = preferredReports.get(id) === source ? 5 : score;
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
for (const row of read("dossiers/b71_r23.json"))
  targets["D-b71_r23-" + row.id] = "dossier-b71_r23";
for (const row of read("dossiers/b71_r22.json"))
  targets["D-b71_r22-" + row.id] = "dossier-b71_r22";
for (const [id, value] of candidates) if (value) parcels[id] = value.ref;
writeFileSync(
  "docs/dossiers/targets.json",
  JSON.stringify({ targets, aliases, parcels }) + "\n",
);
