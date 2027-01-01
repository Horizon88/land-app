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
    if (row.plot) include(row.plot);
}
writeFileSync(
  "docs/dossiers/targets.json",
  JSON.stringify({ targets, aliases }, null, 2) + "\n",
);
