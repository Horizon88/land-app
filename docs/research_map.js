import { landLabel } from "./snowrecon_us/land-status.js";
import { regionTabs } from "./snowrecon_regions.js";
import { accessTable } from "./snowrecon_access.js";
import { researchStore } from "./research_store.js";
import { decode } from "./parcel_context/layer.js";

const jumps = [
  "All",
  "Hokkaido",
  "Honshu",
  "USA",
  "Montana",
  "Idaho",
  "Utah",
  "Wyoming",
  "Washington",
  "Oregon/Nevada",
  "Alaska",
];
const fmt = (v, unit) =>
  v == null ? "—" : Math.round(v).toLocaleString("en-US") + unit;
const area = (p) =>
  p.area == null ? "—" : (p.area / 10000).toFixed(1) + " ha";
const label = (p) => landLabel(p.land_status, p.tier) || "review";
const liveOrder = (a,b) => a.priority-b.priority || b.score-a.score || a.id.localeCompare(b.id);
const notice = rows => rows.length && rows.every(p=>p.priority>=3) ? " · All blocked" : "";
const returnText = p => p.back==null?"CR-B unknown":"CR-B "+(p.bound?"≥":"")+p.back.toFixed(2)+" m";
const tier = (p) => p.priority===0 ? "pass" : p.priority===1 ? "pending" : "review";
const regionMatch = (p, name) =>
  name === "All" || (name === "USA" ? p.lon < 0 :
    name === p.tab || name.split("/").includes(p.region));
const line = (s) =>
  String(s || "")
    .replace(/[\r\n\t]+/g, " ")
    .slice(0, 240);
const keyOf = (p) => p.tab + ":" + p.id.replaceAll(".", "%2E");
const summary = (p) =>
  [
    p.region,
    fmt(p.lots, p.lots === 1 ? " lot" : " lots"),
    area(p),
    fmt(p.vertical, " m vertical"),
    returnText(p),
    label(p),
  ].join(" · ");

// A Pacific-centred overview keeps Japan and western North America on one screen.
function position(p, center) {
  return [p.lat, p.lon + 360 * Math.round((center - p.lon) / 360)];
}
function unpack([
  id,
  tab,
  region,
  lat,
  lon,
  lots,
  area,
  vertical,
  back,
  tier,
  vote,
  tile,
  bounds,
  land_status,
]) {
  const u =
    "https://www.google.com/maps?q=" +
    (vote.startsWith("!") ? vote.slice(1) : vote + "#" + id);
  return {
    id,
    tab,
    region,
    lat,
    lon,
    lots,
    area,
    vertical,
    back,
    tier,
    tile,
    bounds,
    land_status,
    u,
  };
}

export async function openResearch({
  readJSON,
  escHtml: esc,
  snowMark,
  cardHash,
  subscribe,
}) {
  const api = SnowReconMap;
  const root = document.createElement("div");
  root.id = "research";
  root.innerHTML = `
    <header><svg width="26" height="26" viewBox="0 0 26 26" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 21 10 5l5 9 4-7 6 14Z M6 13l4-2 4 2"/></svg>
      <h1>Research map</h1><small id="rmCount"></small>
      <a class="rm-link" style="margin-left:auto" href="index.html#snowrecon">Plot Swipe ↗</a>
    </header>
    <nav class="plot-tabs" aria-label="Jump to region"></nav>
    <div class="rm-main">
      <div class="rm-stage map-deck">
        <div id="researchMap" aria-label="SnowRecon plots"></div>
        <div class="rm-tools">${["Satellite", "Topo", "Steepness", "Parcels"].map((t) => `<button>${t}</button>`).join("")}</div>
        <div class="rm-legend"><b>● Research</b>　<span id="rmHint">Loading plots…</span><div id="rmSlope" hidden>${api.slopeLegend()}</div></div>
      </div>
      <aside>
        <button class="rm-sheet" aria-expanded="false"></button>
        <section class="rm-detail" hidden></section>
        <section>
          <div class="rm-row"><h2>Find plots</h2><small id="rmTotal"></small><button id="rmReset">Reset</button></div>
          <input type="search" placeholder="Find a plot ID" aria-label="Find a plot ID" id="rmSearch">
          <div id="rmResults"></div>
          <div class="rm-fields">
            <label>Region<select id="rmRegion"></select></label>
            <label>Tier<select id="rmTier"><option value="">All tiers</option><option value="pass">Pass</option><option value="pending">Pending</option><option value="review">Review</option></select></label>
            <label>Min vertical (m)<input id="rmVertical" type="number" min="0" inputmode="numeric" placeholder="Any"></label>
            <label>Plot Swipe<select id="rmVotes"><option value="">Show all</option><option value="both">Hide Kept + Passed</option><option value="keep">Hide Kept</option><option value="pass">Hide Passed</option></select></label>
          </div>
          <p class="rm-empty">Select a dot or outline. Shift-click to toggle Research.</p>
        </section>
        <section>
          <div class="rm-row"><h2 id="rmTitle">Research</h2><select id="rmSort" aria-label="Sort research list"><option value="region">Region</option><option value="vertical">Vertical ↓</option><option value="airline">Nearest airline</option></select></div>
          <small id="rmStatus" role="status"></small>
          <button id="rmRead" hidden>Check anonymous read</button>
          <small id="rmReadResult" role="status"></small>
          <div id="rmList"></div>
          <button id="rmCopy">Copy research list</button>
        </section>
      </aside>
    </div>`;
  document.body.append(root);
  const $ = (selector) => root.querySelector(selector);
  const [live, index, tabs, travel] = await Promise.all([
    readJSON("snowrecon_live_map.json"),
    readJSON("research/index.json"),
    readJSON("snowrecon_tabs.json").catch(() => ({ lists: {} })),
    readJSON("snowrecon_access.json").catch(() => null),
  ]);
  const access = travel && accessTable(travel, esc);
  // Newly published decks can precede the next access-table refresh.
  // Restrict the fallback to listed scheduled airports, and label it as such.
  const airports = travel?.points.filter((a) => a[5] === true) || [];
  const fallback = new Map();
  function listed(p) {
    if (!fallback.has(p)) {
      let km = Infinity,
        code;
      for (const a of airports) {
        const [x, y] = a.slice(-2);
        if (Math.sign(x) !== Math.sign(p.lon)) continue;
        const d = L.latLng(p.lat, p.lon).distanceTo([y, x]) / 1000;
        if (d < km) {
          km = d;
          code = a[0];
        }
      }
      fallback.set(p, { km, code });
    }
    return fallback.get(p);
  }
  const airline = (p) =>
    Number.isFinite(access?.airline(p.id, p.tab))
      ? access.airline(p.id, p.tab)
      : listed(p).km * 10;
  function gettingThere(p) {
    if (travel?.plots[p.id]) return access.render(p.id, p.tab);
    const { km, code } = listed(p);
    return (
      "<small>Getting there · " +
      (code
        ? "closest listed airline airport " +
          esc(code) +
          " ≈ " +
          Math.round(km) +
          " km straight-line (partial coverage)"
        : "distances unavailable") +
      "</small>"
    );
  }
  const plots = index.plots.map(unpack).map(p=>{
      const [priority,tier,score,vertical,back,bound]=live[p.tab+":"+p.id]||[1,"Unverified",0,null,null,false];
      return {...p,priority,tier,score,vertical,back,bound};
    }).sort(liveOrder),
    byKey = new Map(plots.map((p) => [keyOf(p), p]));
  for (const tab of ["utah", "carson", "plateaus"]) {
    try {
      const old = new Set(
        JSON.parse(
          localStorage.getItem("snowrecon_" + tab + "_keeps_v1") || "[]",
        ),
      );
      for (const p of plots) if (p.tab === tab) p.legacyKeep = old.has(p.id);
    } catch {}
  }
  const region = $("#rmRegion"),
    search = $("#rmSearch"),
    detail = $(".rm-detail"),
    sheet = $("aside");
  for (const name of new Set([...jumps, ...plots.map((p) => p.region).sort()]))
    region.add(new Option(name, name));
  const count = name => plots.filter(p => regionMatch(p, name)).length;
  const totals = Object.fromEntries(jumps.slice(0,4).map(name => [name,count(name)]));
  const decks = [...new Set(plots.map(p => p.tab))].map(id =>
    [id, tabs.lists[id]?.[1] || id, count(id)]);
  for (const [id,label] of decks) region.add(new Option("List · "+label,id));
  const states = jumps.slice(4).map(name => [name,"State · "+name,count(name)]);
  const map = L.map("researchMap", {
    preferCanvas: true,
    zoomControl: false,
    boxZoom: false,
    minZoom: 2,
    maxZoom: 19,
    zoomAnimation: false,
  });
  L.control.zoom({ position: "bottomright" }).addTo(map);
  const dots = L.layerGroup().addTo(map),
    shapes = L.layerGroup().addTo(map);
  const pane = map.createPane("parcelContext");
  pane.style.zIndex = 390;
  pane.style.pointerEvents = "none";
  const renderer = L.canvas({ pane: "parcelContext", padding: 0.1 });
  const slope = api.makeSlope({inlineLegend:true}),
    stage = $(".rm-stage"),
    choices = api.readLayers();
  const controls = [...root.querySelectorAll(".rm-tools button")];
  let base,
    baseKey,
    selected,
    visible = plots,
    store,
    version = 0,
    controller;
  const saved = (p) => store.picks[keyOf(p)];
  const marked = (p) => snowMark(p);
  const activeParcels = new Map(),
    outlines = new Map(),
    locations = {};
  const small = () => matchMedia("(max-width:760px)").matches;
  function expand(open) {
    sheet.classList.toggle("open", open);
    $(".rm-sheet").setAttribute("aria-expanded", String(open));
    if (open) sheet.scrollTop = 0;
    map.invalidateSize({ animate: false });
  }
  $(".rm-sheet").onclick = () => expand(!sheet.classList.contains("open"));
  new ResizeObserver(() => map.invalidateSize({ animate: false })).observe(
    $("#researchMap"),
  );

  function backgrounds() {
    const japan = map.getCenter().wrap().lng > 0 && map.getZoom() >= 6;
    const name = choices.base + japan;
    if (baseKey !== name) {
      base?.remove();
      base =
        choices.base === "sat"
          ? api.satelliteLayer(japan)
          : api.topoLayer(japan);
      base.addTo(map);
      baseKey = name;
    }
    const steep = choices.layers.includes("slope");
    $("#rmSlope").hidden = !steep;
    if (steep && map.getZoom() >= 10) {
      if (!map.hasLayer(slope)) slope.addTo(map);
    } else slope.remove();
    SnowControls.theme(stage, choices);
    [
      choices.base === "sat",
      choices.base === "topo",
      steep,
      choices.parcels,
    ].forEach((v, i) => controls[i].setAttribute("aria-pressed", v));
  }
  controls.forEach(
    (button, i) =>
      (button.onclick = () => {
        if (i < 2) choices.base = i === 0 ? "sat" : "topo";
        if (i === 2) {
          choices.layers = choices.layers.includes("slope")
            ? choices.layers.filter((k) => k !== "slope")
            : [...choices.layers, "slope"];
          choices.custom = choices.layers;
          choices.preset = "custom";
        }
        if (i === 3) choices.parcels = !choices.parcels;
        api.saveLayers(choices);
        draw();
      }),
  );

  async function parcels(bounds, signal) {
    const region = map.getCenter().lng > 0 ? "jp" : "us";
    const show = choices.parcels && map.getZoom() >= 13;
    const files = show
      ? (locations[region] ||= await readJSON(
          "parcel_context/" + region + "/index.json",
        )).tiles
      : [];
    if (signal.aborted) return;
    const needed = new Set(
      files
        .filter(([, w, s, e, n]) =>
          bounds.intersects([
            [s / 1e6, w / 1e6],
            [n / 1e6, e / 1e6],
          ]),
        )
        .map((a) => a[0]),
    );
    for (const [key, layer] of activeParcels)
      if (!needed.has(key)) {
        layer.remove();
        activeParcels.delete(key);
      }
    await Promise.all(
      [...needed]
        .filter((k) => !activeParcels.has(k))
        .map(async (k) => {
          const rings = await decode(region, k, signal);
          if (signal.aborted) return;
          activeParcels.set(
            k,
            L.polyline(rings, {
              renderer,
              interactive: false,
              smoothFactor: 0,
              color: "#fff",
              weight: 1.6,
              opacity: 1,
            }).addTo(map),
          );
        }),
    );
  }

  function select(p, zoom = false) {
    selected = p;
    renderDetail();
    expand(true);
    if (zoom) map.setView([p.lat, p.lon], 13, { animate: false });
    draw();
  }
  function write(p, note) {
    store.update(
      keyOf(p),
      note === null
        ? null
        : {
            id: p.id,
            tab: p.tab,
            lat: p.lat,
            lon: p.lon,
            region: p.region,
            note: line(note),
          },
    );
  }
  function toggle(p) {
    write(p, saved(p) ? null : "");
  }
  function bind(layer, p) {
    layer.bindTooltip(
      () => `<strong>${esc(p.id)}</strong><br>${esc(summary(p))}`,
      { direction: "top", sticky: true },
    );
    return layer.on("click", (e) => {
      L.DomEvent.stopPropagation(e);
      if (e.originalEvent.shiftKey) toggle(p);
      else select(p);
    });
  }
  function marker(group, center) {
    const p = group[0],
      count = group.length,
      cluster = count > 1;
    const size = cluster
      ? Math.min(50, 26 + Math.log2(count) * 3)
      : saved(p) || p === selected
        ? 19
        : 14;
    const ll = cluster
      ? L.latLngBounds(group.map((q) => position(q, center))).getCenter()
      : position(p, center);
    const icon = L.divIcon({
      className:
        "rm-dot" +
        (group.some(saved) ? " picked" : "") +
        (group.includes(selected) ? " selected" : ""),
      iconSize: [size, size],
      html: cluster ? String(count) : "",
    });
    const m = L.marker(ll, {
      icon,
      title: cluster ? count + " plots" : p.id,
      riseOnHover: true,
      bubblingMouseEvents: false,
    });
    if (cluster)
      m.on("click", () =>
        map.fitBounds(
          group.map((q) => position(q, center)),
          { padding: [48, 48], maxZoom: 13 },
        ),
      );
    else bind(m, p);
    dots.addLayer(m);
  }
  async function polygons(rows, signal) {
    const style = getComputedStyle(stage);
    const byFile = new Map();
    for (const p of rows) {
      if (!byFile.has(p.tile)) byFile.set(p.tile, []);
      byFile.get(p.tile).push(p);
    }
    await Promise.all(
      [...byFile].map(async ([tile, group]) => {
        if (!outlines.has(tile)) {
          const res = await fetch("research/" + index.files[tile], { signal });
          if (!res.ok) throw Error("Outline unavailable");
          const geometries = await res.json();
          if (signal.aborted) return;
          if (outlines.size >= 18)
            outlines.delete(outlines.keys().next().value);
          outlines.set(tile, geometries);
        }
        for (const p of group) {
          const g = outlines.get(tile)[p.tab + ":" + p.id],
            chosen = p === selected || saved(p);
          const color = saved(p)
            ? "#ffdb44"
            : p === selected
              ? "#ff749d"
              : style.getPropertyValue("--plot");
          const weight = chosen ? 4 : 2;
          shapes.addLayer(
            L.geoJSON(g, {
              interactive: false,
              style: {
                color: style.getPropertyValue("--halo"),
                weight: weight + 2,
                fill: false,
              },
            }),
          );
          const layer = L.geoJSON(g, {
            style: {
              color,
              weight,
              opacity: 1,
              fillOpacity: chosen ? 0.35 : 0.11,
              bubblingMouseEvents: false,
            },
          });
          shapes.addLayer(bind(layer, p));
          if (chosen) layer.bringToFront();
        }
      }),
    );
  }

  function draw() {
    if (!store || !map._loaded) return;
    const center = map.getCenter(),
      zoom = map.getZoom();
    if (zoom >= 6 && Math.abs(center.lng) > 180) {
      map.setView(center.wrap(), zoom, { animate: false });
      return;
    }
    backgrounds();
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    dots.clearLayers();
    shapes.clearLayers();
    const groups = new Map(),
      rows = [],
      bounds = map.getBounds().pad(0.08);
    for (const p of visible) {
      const ll = position(p, center.lng);
      if (zoom >= 10 && p.bounds) {
        const [w, s, e, n] = p.bounds;
        if (
          bounds.intersects([
            [s, w],
            [n, e],
          ])
        )
          rows.push(p);
      }
      if (!bounds.contains(ll)) continue;
      const pt = map.latLngToContainerPoint(ll);
      const k =
        zoom < 11
          ? Math.floor(pt.x / 55) + ":" + Math.floor(pt.y / 55)
          : keyOf(p);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(p);
    }
    // Adjacent grid cells can put two large labels on top of each other.
    const clusters = [];
    for (const group of groups.values()) {
      if (zoom >= 11) {
        marker(group, center.lng);
        continue;
      }
      const pt = map.latLngToContainerPoint(
        L.latLngBounds(group.map((p) => position(p, center.lng))).getCenter(),
      );
      const near = clusters.find((c) => c.pt.distanceTo(pt) < 52);
      if (near) near.group.push(...group);
      else clusters.push({ pt, group });
    }
    for (const c of clusters) marker(c.group, center.lng);
    $("#rmHint").textContent =
      zoom < 10
        ? "Zoom for outlines & steepness"
        : zoom < 13 && choices.parcels
          ? "Zoom for parcel lines"
          : "Plot boundaries";
    Promise.all([polygons(rows, signal), parcels(bounds, signal)]).catch(() => {
      if (!signal.aborted)
        $("#rmHint").textContent = "Some map data unavailable";
    });
  }
  function renderDetail() {
    const p = selected;
    detail.hidden = !p;
    if (!p) return;
    const url = new URL(location.href);
    url.search = "";
    url.searchParams.set("plot", p.id);
    url.hash = cardHash(p.tab);
    detail.innerHTML = `<div><small>${esc(p.region)} · ${esc(label(p))} ${marked(p) === "keep" ? "· Kept" : marked(p) === "pass" ? "· Passed" : ""}</small>
      <h3>${esc(p.id)}</h3></div>
      <div class="rm-numbers">${[
        ["Lots", p.lots ?? "—"],
        ["Area", area(p)],
        ["Vertical", fmt(p.vertical, " m")],
        ["Return", returnText(p)],
      ]
        .map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`)
        .join("")}</div>
      <div class="rm-row"><button id="researchToggle" aria-pressed="${!!saved(p)}">${saved(p) ? "✓ Research" : "+ Research"}</button><a class="rm-link" id="rmCard">Open card ↗</a></div>
      ${p.tile ? "" : "<small>Terrain marker · no published outline</small>"}
      ${gettingThere(p)}`;
    $("#rmCard").href = url.href;
    $("#researchToggle").disabled = !store.ready;
    $("#researchToggle").onclick = () => toggle(p);
    if (saved(p))
      detail.insertBefore(noteField(p), detail.querySelector(".snow-access"));
  }
  function noteField(p) {
    const input = document.createElement("input");
    input.setAttribute("aria-label", "Research note for " + p.id);
    input.placeholder = "Add a research note";
    input.maxLength = 240;
    input.value = line(saved(p)?.note);
    input.disabled = !store.ready;
    input.oninput = () => write(p, input.value);
    input.onblur = () =>
      setTimeout(() => {
        if (!root.contains(document.activeElement)) {
          renderList();
          renderDetail();
        }
      }, 180);
    return input;
  }
  function sorted() {
    const sort = $("#rmSort").value;
    return Object.keys(store.picks)
      .map((k) => byKey.get(k))
      .filter(Boolean)
      .sort((a, b) => {
        const diff =
          sort === "vertical"
            ? (b.vertical ?? -1) - (a.vertical ?? -1)
            : sort === "airline"
              ? airline(a) - airline(b)
              : a.region.localeCompare(b.region);
        return a.priority-b.priority || diff || a.id.localeCompare(b.id);
      });
  }
  function entry(p, remove) {
    const row = document.createElement("div");
    row.className = "rm-entry";
    const distance = airline(p);
    row.innerHTML = `<div class="rm-row"><button>${esc(p.id)}<small>${esc(p.region)} · ${esc(label(p))+" · "}${fmt(p.vertical, " m")}${Number.isFinite(distance) ? " · ✈ " + (distance / 10).toFixed(1) + " km" : ""}</small></button></div>`;
    row.querySelector("button").onclick = () => {
      if (!visible.includes(p)) reset();
      select(p, true);
    };
    if (remove) {
      const button = document.createElement("button");
      button.textContent = "Remove";
      button.setAttribute("aria-label", "Remove " + p.id);
      button.disabled = !store.ready;
      button.onclick = () => write(p, null);
      row.firstChild.append(button);
      if (p !== selected) row.append(noteField(p));
    }
    return row;
  }
  function renderList() {
    const picks = sorted();
    $("#rmTitle").textContent = "Research · " + picks.length + notice(picks);
    $(".rm-sheet").textContent =
      "Filters & research (" +
      picks.length +
      ")  " +
      (sheet.classList.contains("open") ? "▾" : "▴");
    $("#rmList").replaceChildren(...picks.map((p) => entry(p, true)));
    if (!picks.length)
      $("#rmList").innerHTML =
        '<p class="rm-empty">Add a plot to compare it here.</p>';
    $("#rmCopy").disabled = !picks.length;
  }
  $("#rmSort").onchange = renderList;
  $("#rmCopy").onclick = async () => {
    const text = sorted()
      .map((p) =>
        [p.id, p.region, p.lat + "," + p.lon, line(saved(p).note)].join("\t"),
      )
      .join("\n");
    try {
      await navigator.clipboard.writeText(text);
      $("#rmCopy").textContent = "Copied ✓";
      setTimeout(() => ($("#rmCopy").textContent = "Copy research list"), 1800);
    } catch {
      prompt("Copy research list", text);
    }
  };
  function fit() {
    if (!visible.length) return;
    const center = region.value === "All" ? 190 : visible[0].lon;
    map.fitBounds(
      visible.map((p) => position(p, center)),
      { maxZoom: 13, padding: [45, 65], animate: false },
    );
  }
  function filter() {
    const votes = $("#rmVotes").value,
      bucket = $("#rmTier").value,
      min = Number($("#rmVertical").value);
    visible = plots.filter(
      (p) =>
        regionMatch(p, region.value) &&
        (!bucket || tier(p) === bucket) &&
        (!(min > 0) || p.vertical >= min) &&
        (!votes ||
          !(votes === "both"
            ? ["keep", "pass"].includes(marked(p))
            : marked(p) === votes)),
    );
    $("#rmCount").textContent =
      visible.length.toLocaleString("en-US") + " footprints";
    $("#rmTotal").textContent = visible.length + " shown" + notice(visible);
    if (selected && !visible.includes(selected)) {
      selected = null;
      renderDetail();
    }
    search.oninput();
    draw();
  }
  search.oninput = () => {
    const q = search.value.trim().toLowerCase();
    const results = q
      ? visible.filter((p) => p.id.toLowerCase().includes(q)).slice(0, 12)
      : [];
    $("#rmResults").replaceChildren(...results.map((p) => entry(p, false)));
    if (notice(results)) $("#rmResults").prepend("All matches blocked");
    if (q && !results.length)
      $("#rmResults").textContent = "No matches in current filters";
  };
  function jump(name) {
    region.value = name;
    const group = tabs.lists[name]?.[0] || (name in totals ? name : "USA");
    const lists = decks.filter(([id]) => tabs.lists[id]?.[0] === group);
    if (group === "USA" || group === "All") lists.push(...states);
    regionTabs($("nav"), totals, group, lists, name, jump);
    map.invalidateSize({animate:false});
    selected = null;
    renderDetail();
    filter();
    expand(false);
    fit();
  }
  function reset() {
    for (const el of root.querySelectorAll(".rm-fields select"))
      el.selectedIndex = 0;
    $("#rmVertical").value = search.value = "";
    jump("All");
  }
  $("#rmReset").onclick = reset;
  region.onchange = () => jump(region.value);
  for (const id of ["#rmVotes", "#rmTier", "#rmVertical"])
    $(id).oninput = filter;
  map.on("moveend", draw);
  map.on("click", () => {
    if (small()) expand(false);
  });
  $("#rmRead").onclick = async () => {
    const out = $("#rmReadResult"),
      scope = store.scope;
    const [db, room] = JSON.parse(scope);
    const url = new URL(db);
    url.pathname =
      "/rooms/" + encodeURIComponent(room) + "/picks/research.json";
    url.search = "?shallow=true";
    out.textContent = "Checking…";
    try {
      const res = await fetch(url, { credentials: "omit", cache: "no-store" });
      if (scope !== store.scope) return;
      out.textContent =
        res.ok && res.headers.get("content-type")?.includes("json")
          ? "Anonymous read allowed"
          : [401, 403].includes(res.status)
            ? "Anonymous read denied"
            : "Could not confirm read access";
    } catch {
      out.textContent = "Could not confirm read access";
    }
  };
  let displayedScope;
  store = researchStore(subscribe, () => {
    const current = ++version;
    queueMicrotask(() => {
      if (version !== current) return;
      $("#rmStatus").textContent = store.message;
      $("#rmRead").hidden = !store.scope;
      const switched = displayedScope !== store.scope;
      displayedScope = store.scope;
      if (switched) $("#rmReadResult").textContent = "";
      if (
        !switched &&
        document.activeElement?.matches(
          '#research input[aria-label^="Research note"]',
        )
      )
        return;
      renderDetail();
      renderList();
      filter();
    });
  });
  jump("All");
  const wanted = new URLSearchParams(location.search).get("plot");
  const target = plots.find((p) => p.id === wanted);
  if (target) select(target, true);
}
