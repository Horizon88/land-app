// Display only. Never derive eligibility, a score or parcel identity from proximity.
const sun = {
  N: "less direct winter sun",
  NE: "early sun",
  E: "morning sun",
  SE: "morning and midday sun",
  S: "midday sun",
  SW: "midday and afternoon sun",
  W: "afternoon sun",
  NW: "late sun",
};
const labels = {
  jp_base: "base",
  floor: "snow floor",
  public: "public land",
  cat: "cat route",
  return: "return",
  steep: "steep terrain",
  road: "road",
};
export function scoreText(m, reason) {
  const measures = [
    ["high", "top"],
    ["drop", "vertical"],
    ["road", "road"],
  ]
    .filter(([k]) => m[k] != null)
    .map(([k, l]) => l + " " + m[k] + " m");
  const score =
    m.score == null ? "Not scored (" + (reason || "gate checks only") + ")" : m.model + " " + m.score;
  const components = m.components;
  if (components) return score + " · " + components.map((c) => c.label + " " + c.value).join(", ");
  const good = m.checks?.find((x) => x[1] === true),
    bad = m.checks?.find((x) => x[1] === false);
  if (!measures.length && m.back != null) measures.push("return " + m.back + " m");
  if (!measures.length && good) measures.push(labels[good[0]] + " passes");
  if (!measures.length && bad) measures.push(labels[bad[0]] + " fails");
  return score + (measures.length ? " · from measured checks: " + measures.join(", ") : "");
}
export function storyBlock(data, esc) {
  function area(hit) {
    const a = data.areas[hit.id];
    return (
      (hit.inside ? "Inside " : "Nearest ") +
      a.status +
      " · " +
      (a.name?.split(", ")[0] || "name unknown") +
      (hit.inside ? "" : " " + hit.km + " km")
    );
  }
  function conflict(id) {
    const row = data.plots[id];
    if (!row?.operating.inside) return "";
    const use = row.facts?.current_use?.value;
    if (use === "suspension reported, reopening unknown") return "suspension";
    if (use === "reported closed despite map status") return "closure";
    return "";
  }
  function render(id, tab, reasons = "") {
    const r = data.variants[id]?.[tab] || data.plots[id];
    if (!r) return reasons;
    const m = r.metric,
      a = r.aspect,
      n = r.nomugi,
      f = r.facts || {},
      forest = r.forest || {},
      hon = !!r.unscored;
    const cite = new Set(r.sources);
    const refs = new Map(Object.entries(data.sources).map(([k, s]) => [s.url, k]));
    for (const v of Object.values(f))
      for (const s of Array.isArray(v) ? v : v.sources || v.searched || [])
        cite.add(refs.get(s.url || s));
    const risk =
      m.blocker ||
      {
        pass: "no blocking gate reported",
        fail: "failed screen",
        near: "near miss",
        conditional: "policy pending",
        "steep terrain review": "steep terrain review",
        sliver_review: "overlap review",
        discretion: "discretion only",
      }[m.tier] ||
      "verification pending";
    const lift =
      r.lift_status && r.lift_status !== "unknown"
        ? r.lift_status + " inventory lifts"
        : r.lifts.length
          ? r.lifts.join(" / ") + " lifts"
          : "lift status unknown";
    const why = hon
      ? r.ways.length
        ? "Lift inventory lead"
        : "Parcel boundary review"
      : tab === "decision-evidence"
        ? "Conditional evidence"
        : m.blocked
          ? "Rejected"
          : m.tier?.replaceAll("_", " ") || "Screening lead";
    const note = hon && forest.hoan_pct + forest.kokuyu_pct > 0 ? "forest blocks the base" : risk;
    const land = [
      forest.kokuyu_pct != null && !hon ? forest.kokuyu_pct + "% national forest" : "",
      forest.hoan_pct != null && !hon ? forest.hoan_pct + "% protection forest" : "",
      n
        ? "Municipal resort · company operator"
        : r.sweet
          ? "Ranch entity · PAD-US overlap " + r.sweet.pad_m2 + " m²"
          : "Owner type " + (f.owner_type?.value || "unknown"),
      "sale " +
        (Array.isArray(f.sales) ? f.sales.map((s) => s.year + " " + s.kind).join(", ") : "unknown"),
      "easements " + (f.easements?.value || "unknown"),
    ].filter(Boolean);
    const lines = [];
    const wind = r.wind ? " · station wind " + [...new Set(r.wind.modes)].join("/") : " · wind unknown";
    const add = (s, cls = "") => lines.push('<div class="story-line ' + cls + '">' + esc(s) + "</div>");
    if (r.operating.inside && (!hon || !reasons)) add(area(r.operating), "honshu-fail");
    add(
      [!r.operating.inside ? area(r.operating) : "", area(r.former)].filter(Boolean).join(" · "),
      "story-near",
    );
    if (hon && reasons) {
      const check = scoreText(m, "inventory").split(" · ")[1];
      if (check)
        reasons +=
          '<span class="story-measure">' +
          esc(check.replace("from measured", "From measured")) +
          "</span>";
    } else add(scoreText(m, r.unscored));
    add(
      a
        ? a.octant +
            " facing · " +
            a.degrees +
            "° mean · " +
            a.share +
            "% of 15–35° cells · " +
            sun[a.octant] +
            wind
        : "Aspect unknown · no complete qualifying DEM sample" + wind,
    );
    add(land.join(" · "));
    add(why + " · " + (n ? "opened " + n.opened + " · " : "") + lift + " · " + note, "story-risk");
    const more = [];
    for (const hit of [r.operating, r.former]) {
      const a = data.areas[hit.id];
      more.push(
        "OpenSkiMap · " +
          a.status +
          " · " +
          (a.name || "name unknown") +
          " · " +
          (hit.inside ? "contains " + hit.inside : hit.km + " km"),
      );
    }
    if (n)
      more.push(
        n.name_ja +
          " · village resort from " +
          n.opened +
          ". Municipal operation followed the " +
          n.merger +
          " merger. The pass is about " +
          n.pass_km +
          " km west. [History]",
        "Sky Liner quad " + n.quad + " · Sky Rabbit pair " + n.pair + ". [History]",
        "Resort-wide: " +
          n.lifts +
          " lifts, " +
          n.courses +
          " courses, about " +
          n.slope_m2 +
          " m². West slope, " +
          n.low +
          "–" +
          n.high +
          " m, about " +
          n.vertical +
          " m vertical, longest run " +
          n.longest +
          " m. [City reports]",
        "Designated management since FY" +
          n.management +
          ". Documented term " +
          n.term.join(" to ") +
          ". " +
          n.season +
          " opening delayed by low snow until " +
          n.start +
          ". [City reports]",
        n.study + " strategy. " + n.history_note + " Master plan funding unknown.",
      );
    else {
      const name = f.resort?.name_en || f.resort?.name_ja;
      more.push(
        (name || "Resort identity unknown") +
          " · opened " +
          (f.resort?.opened || "unknown") +
          (conflict(id) === "suspension" ? " · reopening unverified" :
            (conflict(id) ? " · reported closure " : " · closed ") + (f.resort?.closed || "unknown")),
      );
      if (f.history_note?.text_en) more.push(f.history_note.text_en);
    }
    if (r.ways?.length) more.push("Inventory OSM ways " + r.ways.join(", "));
    more.push(
      "Mapped lift status: " +
        (r.lifts.join(", ") || "unknown") +
        ". Other current use: " +
        (f.current_use?.value || "unknown") +
        ".",
    );
    if (r.sweet)
      more.push(
        "Partly plowed • " +
          r.sweet.winter_km +
          " km to published service. Local winter approach unknown. Historic or cultural easement overlap needs review. Land exchange and deed terms unverified. Sale availability unknown.",
      );
    if (r.wind)
      more.push(
        (r.wind.source.startsWith("wind") ? "JMA monthly prevailing wind" : "NOAA monthly vector mean") +
          " at " +
          r.wind.station +
          " (Dec / Jan / Feb): " +
          r.wind.modes.join(" / ") +
          ". Local wind unknown.",
      );
    if (r.restrictions?.sweet_restriction)
      more.push("Restriction flagged. Verify deed and access before proceeding.");
    if (m.back != null && !hon) more.push("Measured return " + m.back + " m.");
    if (
      r.restrictions?.cat_clear &&
      r.restrictions.return_clear &&
      r.restrictions.steep_max_run_m != null
    )
      more.push(
        "Longest steep run " +
          r.restrictions.steep_max_run_m +
          " m. Mapped cat and return paths avoid it.",
      );
    if (a) more.push(a.source + " · " + a.cells + " cells at 15–35° · " + a.dx + " × " + a.dy + " m.");
    more.push(
      "Distances from Getting there to mapped ski-area points. Proximity does not establish identity or title.",
    );
    return (
      '<section class="snow-story" data-story="' +
      esc(id) +
      '">' +
      reasons +
      lines.join("") +
      "<details><summary>Sources (" +
      cite.size +
      ") &amp; history</summary>" +
      more.map((s) => "<p>" + esc(s) + "</p>").join("") +
      Array.from(cite, (k) => {
        const s = data.sources[k];
        return (
          '<a href="' +
          esc(s.url) +
          '" target="_blank" rel="noopener noreferrer">' +
          esc(s.title) +
          (s.snapshot ? " · search snapshot only" : "") +
          " · " +
          esc(s.retrieved) +
          "</a>"
        );
      }).join("") +
      "</details></section>"
    );
  }
  return { render, conflict };
}
