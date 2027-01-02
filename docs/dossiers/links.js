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
const { targets, aliases, parcels } = await read("dossiers/targets.json");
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
  let key = name === "b71_r14" ? String(select.selectedIndex) : select.value;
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
  if (
    (name === "us-idwa111" ||
      name === "us-return-cascades" ||
      label.length >= 6) &&
    (!byKey.has(lotKey(label)) || targets[row.plot])
  )
    byKey.set(lotKey(label), i);
  if (name === "us-gate76d" && label.split("+").length === 2)
    byKey.set(label.split("|")[0], i);
}
function match(el) {
  if (el.dataset.reportRow) return byKey.get(el.dataset.reportRow) ?? -1;
  if (name === "us-queue113") {
    const rank = el.cells
      ? el.cells[0].textContent.match(/^Rank (\d+)/)?.[1]
      : el.id.split("-").at(-1);
    return byKey.get("rank-" + rank) ?? -1;
  }
  if (["us-residual114", "us-carbon116"].includes(name))
    return byKey.get(el.id) ?? -1;
  if (name === "us-ravalli-113") {
    const stop = el.querySelector('a[href^="ravalli/alternative/stop-"]');
    if (stop) return byKey.get("stop-" + stop.textContent) ?? -1;
    return byKey.get(["1", "2", "3", "4", "stop-8"][el.sectionRowIndex]) ?? -1;
  }
  if (name === "us-queue112") {
    if (el.closest("#additions")) {
      const block = document.getElementById(
        "block-plus" + el.cells[0].textContent,
      );
      return block ? match(block) : -1;
    }
    const row = el.closest("tr");
    const text = row
      ? Array.from(row.cells[0].childNodes)
          .filter((n) => n.nodeType === 3)
          .map((n) => n.textContent)
          .join(" ") + (el.matches("p") ? el.textContent.split(" · ")[0] : "")
      : el.querySelector("h2").textContent;
    return byKey.get((text.match(/\b[ML]\d+\b/g) || []).sort().join("+")) ?? -1;
  }
  if (el.matches("#ledger > details")) {
    const key = lotKey(el.querySelector("summary").lastChild.textContent);
    return byKey.get(key) ?? parcels[key] ?? -1;
  }
  if (reference === "us-mtqueue111") {
    if (el.matches("article")) return byKey.get("rank-105") ?? -1;
    const stop = el
      .querySelector('a[href^="stop-"]')
      ?.getAttribute("href")
      .match(/^stop-(\d+)\.json$/);
    if (stop && byKey.has("rank-" + stop[1]))
      return byKey.get("rank-" + stop[1]);
  }
  if (name === "us-ut109")
    return (
      byKey.get(
        el.querySelector("small")?.textContent.match(/^RECORD (\d+)/)?.[1],
      ) ?? -1
    );
  if (el.dataset.layout) return byKey.get(lotKey(el.dataset.layout)) ?? -1;
  const header = el.querySelector("h2,h3")?.textContent.trim() || "";
  if (name === "us-ut110" || name === "us-ut111" || name === "us-ut112") {
    const county = el.querySelector("small").textContent.split(" · ")[0];
    return (
      parcels["UT|" + county + "|" + lotKey(header)] ??
      parcels[county + "|" + lotKey(header)] ??
      -1
    );
  }
  const id = el.id.replace(/^lot-|^native-|^comparison~/, "");
  if (name === "us-c68")
    return entries.findIndex(
      (x) => el.id === "native-" + x.label.split(" · ")[0],
    );
  const texts = [el.id, id, id.replaceAll("--", "+"), header];
  if (name === "us-mt96-157" && el.matches("article"))
    texts.push(
      document.querySelector("article ~ h2 + p")?.textContent.split(".")[0],
    );
  if (name === "us-warners96") texts.push(header.replace(/^41\d{3}-/, ""));
  // A block may contain several layouts. Its own heading wins over a
  // nested comparison, and a list separated by BRs is one complete set.
  for (const node of [
    el,
    ...el.querySelectorAll("code,p,div,small,b,strong,h2,h3,td"),
  ]) {
    if (
      node.closest("article, tr, details") !== el &&
      node !== el &&
      node
        .closest("details")
        ?.querySelector("summary")
        ?.textContent.includes("lot(s)")
    )
      continue;
    const lines = Array.from(node.childNodes, (n) =>
      n.nodeType === 3 ? n.textContent.trim() : "",
    ).filter(Boolean);
    if (lines.length > 1 && lines.every((v) => /^[A-Z0-9-]{6,}$/.test(v)))
      texts.push(lines.join("+"));
    else texts.push(...lines);
  }
  const keys = [];
  for (const text of texts) {
    if (!text || text.length > 250) continue;
    for (const token of text.split(" · ")) {
      const key = lotKey(token);
      if (!key) continue;
      if (byKey.has(key)) return byKey.get(key);
      keys.push(key);
    }
  }
  for (const key of keys) if (Object.hasOwn(parcels, key)) return parcels[key];
  return -1;
}
function missing(el) {
  if (
    el.id.toLowerCase().startsWith("king-") ||
    (name === "us-idwa110" && el.textContent.startsWith("King · WA"))
  )
    return "Contact records only · no located lot layout.";
  if (name === "us-mtqueue111")
    return "Queue entry · no complete lot outlines or published fit point matched.";
  if (name === "us-ut109")
    return "Calculation replay · no verified location for this measurement.";
  if (
    [
      "us-absaroka93",
      "us-private90",
      "us-union90",
      "us-gate74d",
      "us-nv83",
      "us-cascades",
      "us-eor-mask",
    ].includes(name) ||
    (name === "us-gate76d" && el.textContent.includes("windows"))
  )
    return "Regional summary · no individual parcel geometry matched.";
  if (
    [
      "us-review84",
      "us-floor86",
      "us-id105",
      "us-rescreen106",
      "us-ut110",
    ].includes(name)
  )
    return "Comparison record · no exact parcel set and location matched.";
  return "No verified geometry matched to this exact layout.";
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
  if (name === "b71_r15") {
    for (const el of document.querySelectorAll("[data-site]:empty")) {
      const id = el.dataset.site,
        target = aliases[name]?.[id];
      el.append(target ? link("", targets[target], target) : archived({ id }));
    }
  }
  if (!name.startsWith("us-")) return;
  for (const card of document.querySelectorAll("article[data-layout]")) {
    if (card.dataset.layout === card.dataset.previous) continue;
    card.dataset.previous = card.dataset.layout;
    delete card.dataset.mapped;
    card.querySelector(":scope > .plot-open,:scope > .plot-missing")?.remove();
  }
  for (const el of document.querySelectorAll(
    "details.rank:not([data-mapped]),article:not([data-mapped]),#rows p:not([data-mapped]),#ledger tbody tr:not([data-mapped]),#changes tbody tr:not([data-mapped]),#excluded details:not([data-mapped])" +
      (["us-mtfinish", "us-queue111a"].includes(name)
        ? ",#ledger > details:not([data-mapped])"
        : "") +
      (name === "us-queue112"
        ? ",tbody tr:not([data-mapped]),#montana tbody details p:not([data-mapped])"
        : "") +
      (name === "us-queue113" ? ",#montana tbody tr:not([data-mapped])" : "") +
      (name === "us-ravalli-113" ? ",table:is(:first-of-type,:nth-of-type(2),:last-of-type) tbody tr:not([data-mapped])" : "") +
      (name === "us-mtqueue111" ? ",main > section:not([data-mapped])" : "") +
      (name === "us-cascades" ? ",#cards > details:not([data-mapped])" : "") +
      (name === "us-mt96-157"
        ? ",table:last-of-type tbody tr:not([data-mapped])"
        : "") +
      (name === "us-sweep100" ? ",article details:not([data-mapped])" : ""),
  )) {
    if (!el.textContent.trim() || el.querySelector("a.plot-open")) continue;
    if (name === "us-ravalli-113" && !el.cells) continue;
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
    const index = match(el);
    const container = el.cells?.[0] || el;
    if (Array.isArray(index) || index >= 0) {
      el.dataset.mapped = "yes";
      container.append(
        Array.isArray(index)
          ? link("", ...index)
          : items[index].cloneNode(true),
      );
    } else if (
      !el.matches("#rows p") &&
      (!el.matches("details") ||
        el.querySelector("summary")?.textContent.includes("lot(s)") ||
        el.matches(".rank") ||
        el.closest("#excluded,#cards,#ledger"))
    ) {
      el.dataset.mapped = "unmatched";
      const notice = document.createElement(el.matches("p") ? "span" : "p");
      notice.className = "plot-missing";
      notice.textContent = "Not on map yet · " + missing(el);
      container.append(notice);
    }
  }
}
const seen = new Set();
if (name === "coverage_bounds") {
  const data = await read("snowrecon_coverage_bounds.json");
  for (const x of data.rows)
    items.push(archived({ id: x.id, label: x.town + " · " + x.id }));
}
if (name === "b71_r15") {
  const data = JSON.parse(document.getElementById("data").textContent);
  for (const x of [data.trio, data.five]) {
    const label = "Uonuma · " + x.group.length + " lots";
    const target = aliases[name]?.[x.id];
    items.push(
      target
        ? link(label, targets[target], target)
        : archived({ id: x.id, label }),
    );
  }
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
if (name === "b71_r14") {
  const data = await read("snowrecon_b71_r14.json");
  data.sites.forEach((x, i) => {
    const target = aliases[name]?.[i];
    const label =
      (i < 3 ? "Nishikawa" : "Uonuma") +
      " · " +
      x.group.length +
      " lots · " +
      x.id.slice(0, 8);
    items.push(
      target
        ? link(label, targets[target], target)
        : archived({ label, id: i }),
    );
  });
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
  attributeFilter: ["href", "data-layout"],
});
addEventListener("change", schedule);
addEventListener("hashchange", schedule);
bar.dataset.ready = "true";
