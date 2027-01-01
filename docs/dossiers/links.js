import { selectors } from "./rows.js";

const bar = document.querySelector(".dossier[data-report]");
const name = bar.dataset.report;
const viewer = bar.firstElementChild.getAttribute("href").split("#")[0];
const read = async (path) => {
  const response = await fetch(new URL("../" + path, import.meta.url));
  if (!response.ok) throw Error(path);
  return response.json();
};
function link(label, tab, id) {
  const a = document.createElement("a");
  a.className = "plot-open";
  a.href = viewer + "?plot=" + encodeURIComponent(id) + "#snowrecon-" + tab;
  a.textContent = (label ? label + " · " : "") + "Open on map";
  return a;
}
function archived(row, source = name) {
  return link(row.label, "dossier-" + source, "D-" + source + "-" + row.id);
}
function directory(items) {
  if (items.length < 5) {
    bar.append(...items);
    return;
  }
  const details = document.createElement("details"),
    summary = document.createElement("summary");
  summary.textContent = "Open on map · " + items.length + " sites ▾";
  const list = document.createElement("div");
  details.append(summary);
  if (items.length > 12) {
    const filter = document.createElement("input");
    filter.placeholder = "Find a site or lot";
    filter.type = "search";
    filter.oninput = () =>
      list.replaceChildren(
        ...items.filter((a) =>
          a.textContent
            .toLowerCase()
            .includes(filter.value.trim().toLowerCase()),
        ),
      );
    details.append(filter);
  }
  list.append(...items);
  details.append(list);
  bar.append(details);
}
const { targets, aliases } = await read("dossiers/targets.json");
const sources = await read("dossiers/reports.json");
const reference = sources[name] || name;
const entries = sources[name]
  ? await read("dossiers/" + reference + ".json")
  : [];
const items = entries.map((row) =>
  targets[row.plot]
    ? link(row.label, targets[row.plot], row.plot)
    : archived(row, reference),
);
// Exact parcel sets recur in later runs that retain only measurements.
const related = {
  "us-id83": ["bitterroot80"],
  "us-park77": ["gate2-private"],
  "us-ut94": ["nv91"],
  "us-ut92": ["nv91"],
  "us-ut108": ["wy103", "nv91"],
  "us-review84": ["pending89", "site87", "audit82"],
  "us-rescreen106": ["king101", "c68", "se103", "id79"],
  "us-id105": [
    "ut100",
    "ut97",
    "ut94",
    "ut92",
    "ut88",
    "ut85",
    "nv91",
    "nv90",
    "id79",
    "se103",
  ],
  "us-ut85": ["ut88"],
  "us-ut88": ["ut85"],
  "us-gaps88": ["id79", "id74"],
};
const fallback = new Map();
for (const source of related[name] || []) {
  const tab = "us-" + source;
  for (const row of await read("dossiers/" + tab + ".json")) {
    const key = lotKey(row.label.split(" · ").at(-1));
    if (row.plot)
      fallback.set(row.plot, () =>
        targets[row.plot]
          ? link(row.label, targets[row.plot], row.plot)
          : archived(row, tab),
      );
    if (key.length < 6 || fallback.has(key)) continue;
    fallback.set(key, () =>
      targets[row.plot]
        ? link(row.label, targets[row.plot], row.plot)
        : archived(row, tab),
    );
  }
}
const picker =
  selectors[name] || { crb: "pick", sapporo_fewlot_ops: "pick" }[name];

const slot = document.createElement("div");
if (picker) bar.append(slot);
const baseSlot = document.createElement("div");
if (name === "r147") bar.append(baseSlot);
let previous;
function selected() {
  if (name === "r147") {
    const i = document.getElementById("base")?.value;
    if (i && baseSlot.dataset.id !== i) {
      baseSlot.dataset.id = i;
      baseSlot.replaceChildren(
        archived({ id: "base-" + i, label: "Selected base" }),
      );
    }
  }
  const select =
    picker === "hash"
      ? { value: location.hash.slice(1) }
      : document.getElementById(picker);
  if (!select?.value || /^Loading/.test(select.value)) {
    slot.replaceChildren();
    previous = undefined;
    return;
  }
  let key = select.value;
  if (name === "tbar_road" && key !== "fit") {
    const kind = document.getElementById("group").value;
    key = (kind === "family" ? "lift" : kind) + "-" + key;
  }
  if (previous === key) return;
  previous = key;
  const target = aliases[name]?.[key] || key;
  const a = Object.hasOwn(targets, target)
    ? link("", targets[target], target)
    : selectors[name]
      ? archived({ id: key, label: "" })
      : null;
  if (a) {
    a.title = select.selectedOptions?.[0]?.text || key;
    slot.replaceChildren(a);
  } else
    slot.textContent =
      "Not on map yet · no published outline or survey point for this selection.";
}
// Match whole parcel sets, including the state/county-prefixed Utah keys.
// A single constituent lot must never open a different multi-lot layout.
function lotKey(text) {
  return text
    .split("+")
    .map((part) => part.trim().split("|").at(-1))
    .sort()
    .join("+");
}
const byKey = new Map();
for (const [i, row] of entries.entries()) {
  byKey.set(row.id, i);
  if (row.plot) byKey.set(row.plot, i);
  if (name === "us-site91") byKey.set(row.label.split(" ").at(-1), i);
  const label = row.label.split(" · ").at(-1);
  if (label.length >= 6) byKey.set(lotKey(label), i);
}
function match(el) {
  if (name === "us-ut109")
    return (
      byKey.get(
        el.querySelector("small")?.textContent.match(/^RECORD (\d+)/)?.[1],
      ) ?? -1
    );
  const id = el.id;
  const identity = id.replace(/^lot-|^native-|^comparison~/, "");
  const header = el.querySelector("h2,h3")?.textContent || "";
  const code = el.querySelector("code");
  const numbers = el.textContent.match(/(?<!\d)\d{17}(?!\d)/g);
  for (const text of [
    id,
    identity,
    identity.replaceAll("--", "+"),
    name === "us-warners96" && header.replace(/^41\d{3}-/, ""),
    header,
    code &&
      Array.from(code.childNodes, (n) => n.textContent)
        .filter(Boolean)
        .join("+"),
    numbers && [...new Set(numbers)].join("+"),
    ...Array.from(el.childNodes, (n) =>
      n.nodeType === 3 ? n.textContent.trim() : "",
    ),
    header.split(" · ").at(-1),
    ...Array.from(
      el.querySelectorAll("p,#lots,small,strong,code"),
      (p) => p.textContent,
    ),
  ]) {
    if (!text || text.length > 250) continue;
    const index = byKey.get(text) ?? byKey.get(lotKey(text));
    if (index !== undefined) return index;
  }
  if (name === "us-c68")
    return entries.findIndex((x) => id === "native-" + x.label.split(" · ")[0]);
  const readable = el.textContent.replace(/\s*\+\s*/g, "+");
  // Some of the older phone cards put IDs next to bare text nodes.
  return entries.findIndex((x) => {
    const label = x.label
      .split(" · ")
      .at(-1)
      .replace(/\s*\+\s*/g, "+");
    if (label.length < 10 || !label.includes("+")) return false;
    const start = readable.indexOf(label);
    return (
      start >= 0 &&
      readable[start - 1] !== "+" &&
      readable[start + label.length] !== "+"
    );
  });
}
function refresh() {
  if (picker) selected();
  for (const a of document.querySelectorAll(
    'a[href*="index.html?plot="]:not(.plot-open)',
  )) {
    if (!a.textContent.trim()) continue;
    a.classList.add("plot-open");
    if (/^Open in Plot Swipe/i.test(a.textContent))
      a.textContent = "Open on map";
    else if (!/open on map/i.test(a.textContent)) a.append(" · Open on map");
  }
  if (!entries.length && name !== "us-s2p90") return;
  for (const el of document.querySelectorAll(
    "article:not([data-mapped]),#rows p:not([data-mapped])",
  )) {
    if (!el.textContent.trim() || el.querySelector("a.plot-open")) continue;
    const title = el.querySelector("h2,h3")?.textContent;
    if (
      (name === "us-s2p90" && title === "Sweet Grass") ||
      (name === "us-ut108" && title === "CD-729 + CD-738 + CD-739")
    ) {
      const existing = bar.querySelector(
        name === "us-s2p90" ? "a.plot-open" : 'a[href*="D-us-id105-"]',
      );
      if (existing) {
        el.append(existing.cloneNode(true));
        continue;
      }
    }
    if (Object.hasOwn(targets, el.id)) {
      el.append(link("", targets[el.id], el.id));
      continue;
    }
    if (
      title &&
      el.textContent.includes("49052034401010000 + 49052035301010000") &&
      ["us-park101", "us-sweep100", "us-edge102"].includes(name)
    ) {
      el.append(bar.querySelector('a[href*="D-us-site93-"]').cloneNode(true));
      continue;
    }
    const alt = fallback.has(el.id)
      ? el.id
      : lotKey(title?.split(" · ").at(-1) || "");
    const index = match(el);
    if (index < 0 && fallback.has(alt)) {
      el.append(fallback.get(alt)());
      continue;
    }
    if (index >= 0) {
      el.dataset.mapped = "yes";
      el.append(items[index].cloneNode(true));
    } else if (
      el.matches("article") &&
      !["us-union90", "us-private90", "us-coverage88"].includes(name) &&
      (el.id || title) &&
      !(
        name === "us-absaroka93" && el.textContent.includes("Private endpoints")
      ) &&
      !el.querySelector("select") &&
      !el.querySelector('input[type="range"]')
    ) {
      el.dataset.mapped = "unmatched";
      const notice = document.createElement("p");
      notice.textContent =
        "Not on map yet · no verified geometry matched to this exact record.";
      el.append(notice);
    }
  }
}
const seen = new Set();
if (name === "coverage_bounds") {
  const data = await read("snowrecon_coverage_bounds.json");
  for (const x of data.rows)
    items.push(archived({ id: x.id, label: x.town + " · " + x.id }));
}
if (!picker && !document.querySelector('a[href*="index.html?plot="]')) {
  for (const token of document.body.innerText.match(/[A-Za-z0-9_-]{5,}/g) ||
    []) {
    if (Object.hasOwn(targets, token) && !seen.has(token)) {
      seen.add(token);
      items.push(link(token, targets[token], token));
    }
  }
}
if (name === "run68" || name === "run70") {
  const reason =
    "共和町/7 · Not on map yet · 100% DEM1A coverage, so the gap layer has no geometry for this assembly.";
  bar.append(
    Object.assign(document.createElement("span"), { textContent: reason }),
  );
  if (name === "run68") {
    for (const row of document.querySelectorAll("tbody tr")) {
      const key = row.cells[0].textContent + "/" + row.cells[1].textContent;
      const i = entries.findIndex((x) => x.label.startsWith(key + " · "));
      if (i >= 0) row.cells[0].append(items[i].cloneNode(true));
      else if (key === "共和町/7")
        row.cells[0].append(" · Not on map yet (no gap geometry)");
    }
  }
}
directory(items);
refresh();
let queued = false;
function schedule() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => {
    queued = false;
    refresh();
  });
}
new MutationObserver(schedule).observe(document.body, {
  subtree: true,
  childList: true,
  attributes: true,
  attributeFilter: ["href"],
});
addEventListener("change", schedule);
addEventListener("hashchange", schedule);
bar.dataset.ready = "true";
