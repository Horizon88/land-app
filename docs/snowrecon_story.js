import {landNotice, resort, unchecked} from './snowrecon_us/land-status.js';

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
const metres = (n) => Math.round(n) + " m";
function dropText(value) {
  return value < 150 && Math.round(value) === 150 ? "just under 150 m" : "about " + metres(value);
}

function assessment(r, snow) {
  const m = r.metric,
    reason = m.blocker || "";
  if (m.tier === "discretion")
    return "It falls just short and is included for discretionary review only.";
  if (r.tab === "r2-shadow")
    return "This snow model has not been adopted, so the site remains unverified.";
  if (r.tab === "hokkaido-batch" && reason.includes("snow hold"))
    return "Newer snow figures fall short, so this site remains unverified.";
  if (/forest|保安林|国有林/.test(reason)) return "Forest overlap rules out a base here.";
  if (reason.includes("No sustained") || m.tier?.includes("steep"))
    return "Sustained steep slopes need review to see whether a snowcat and a skier can avoid them.";
  if (reason.includes("Snowcat")) return "The site fails the snowcat route check.";
  if (reason.includes("PAD-US")) return "Mapped protected land blocks this site.";
  if (reason.includes("water")) return "Mapped water blocks the proposed site.";
  if (reason.includes("Road")) return "The site fails the road access check.";
  if (reason.includes("Return"))
    return m.back != null && m.back < 150
      ? "The gentler return is too short to qualify."
      : "The return check failed, and the measured drop alone cannot explain why.";
  if (reason.startsWith("Floor: below") || reason.includes("Base floor"))
    return "The site falls below the required base elevation.";
  if (snow) return "The local snow estimate falls short of the required depth.";
  if (m.blocked || m.tier === "fail") return "The site fails the current checks.";
  if (m.tier === "pass" || reason === "6 gates verified")
    return "It passed the terrain screen, but access rights still need checking.";
  if (m.tier === "pending_lidar") return "A detailed elevation survey is still needed.";
  if (m.tier === "conditional") return "It depends on proposed changes to the screening rules.";
  if (m.tier === "near") return "The site narrowly missed the requirements.";
  if (m.tier === "sliver_review") return "Check the narrow boundary overlap before proceeding.";
  if (m.tier === "base-usfs") return "Use of national forest land would require a permit.";
  return "Keep this unverified until the outstanding checks are complete.";
}

function sentences(r, conflict, diligence) {
  const m = r.metric,
    f = r.facts || {},
    h = f.history_note?.text_en || "";
  const name = f.resort?.name_en || f.resort?.name_ja;
  const snow =
    m.blocker?.startsWith("Floor:") || m.checks?.some(([k, v]) => k === "floor" && v === false);
  const forest = r.forest?.hoan_pct > 0 || r.forest?.kokuyu_pct > 0;
  if (r.sweet)
    return [
      "These three Sweet Grass lots reportedly include former national forest land from an exchange that closed in January " +
        r.sweet.closed.slice(0, 4) +
        ".",
      "The site offers about " +
        metres(r.sweet.vertical) +
        " above the snow line, but a " +
        metres(r.sweet.steepRun) +
        " stretch over 35° needs steep-terrain review.",
      "The " +
        r.sweet.decision_year +
        " Forest Service decision describes a conservation easement, but its recording is unverified.",
      "The mapped climb and return avoid those slopes, but check the deed and winter access before proceeding.",
    ];
  if (r.nomugi)
    return [
      "Nomugitoge opened in December " +
        r.nomugi.opened.slice(0, 4) +
        " and the city later considered a private transfer.",
      "There is no confirmed sale.",
      "The west-facing slope gets afternoon sun, but the " +
        metres(m.drop) +
        " drop is between the disused lift endpoints only.",
      "Rule out a separate base here because of the forest overlap.",
    ];
  const c = r.candidate;
  if (c && r.tab === "top-picks") {
    const where = c.town === "赤井川村" ? "Akaigawa" : c.town;
    const intro =
      (c.lot_count === 1 ? "One lot" : c.lot_count + " lots") +
      " in " +
      where +
      (c.lot_count === 1 ? " sits" : " sit") +
      " about " +
      metres(m.road) +
      " from a mapped road.";
    const terrain =
      "The terrain drops " +
      metres(c.relief) +
      (c.natural
        ? ", with " + dropText(c.median) + " on the gentler natural return."
        : ", but the return needs grading.");
    if (c.town === "赤井川村" && c.needs.length === 1 && c.needs.includes("mesh_src=G02-22"))
      return [
        intro,
        terrain,
        "The older snow estimate was marginal at " +
          c.snow["G02-12"].cm +
          " cm, while the newer estimate passes at " +
          c.snow["G02-22"].cm +
          " cm.",
        "Keep it conditional until the newer snow figures are accepted.",
      ];
    return [
      intro,
      terrain,
      "Past use and sale history are unconfirmed.",
      c.lot_count > 5
        ? "Set it aside because it needs too many lots."
        : c.miss
          ? "The return falls short, so this needs a discretionary review."
          : c.needs.includes("verify-doyu")
            ? "Check state forest boundaries before proceeding."
            : c.needs.includes("tbar_flag")
              ? "It remains conditional because the planned surface lift does not fit."
              : "The snow assessment still depends on proposed rule changes.",
    ];
  }
  if (diligence?.id === "HON-EDGE-01" && diligence.registry === "hold")
    return [
      "The connected slope band on these two Tsukioka forest lots spans " + dropText(diligence.transport.return_m) + ". A continuous descent is unverified.",
      diligence.canopyModel?.estimate === "closed"
        ? "The base is too short for a T-bar. Meta/WRI estimates closed canopy on the return and climb across " +
          diligence.canopyModel.lot + " from " + diligence.canopyModel.acquired + " imagery. Check tree spacing on site."
        : "The base is too short for a T-bar, and the aerial shows no continuous opening for a snowcat.",
      "The road about " + metres(diligence.winter.road_m) + " away is an expressway with no confirmed entry here.",
      "Winter access, ski-through rights and prefectural forest status remain unconfirmed.",
    ];
  if (r.unscored && !r.ways.length)
    return [
      "The two Tsukioka forest lots have a mapped road about " + metres(m.road) + " away.",
      m.back==null?"Continuous return unknown.":"The gentler return drops " + dropText(m.back) + ".",
      "The narrow national forest overlap is within the limit. Registry rights, prefectural forest and canopy still need checking.",
    ];
  if (r.unscored) {
    const intro = name
      ? name +
        (f.resort.opened ? " dates to " + f.resort.opened : " is the ski area linked to these lifts") +
        "."
      : "The mapped lifts have no confirmed resort identity.";
    const past = conflict
      ? "Current operation is unverified."
      : h.startsWith("The resort opening year")
        ? "When the mapped lift stopped running is unknown."
        : h
          ? h.split(". ")[0].replace(/\.$/, "") + "."
          : "The site's operating history is unclear.";
    const terrain =
      m.drop != null
        ? "The mapped lift endpoints differ by about " + metres(m.drop) + "."
        : "The lift’s vertical drop is unknown.";
    return [
      intro,
      past,
      terrain,
      forest
        ? "Forest overlap rules out a separate base."
        : snow
          ? "The local snow estimate is too low to qualify."
          : r.operating.inside
            ? "Do not assume the resort land is available."
            : "Check the parcel boundaries before proceeding.",
    ];
  }
  const place = h.match(/^(?:A (?:single|multi)-lot assessment in )?([^ ·.]+[町市村])(?: ·|\.)/);
  const use = h.startsWith("Conditional terrain")
    ? "The return would need grading."
    : h.startsWith("The Tomamu")
      ? "A forest lease may affect this Tomamu site."
      : h.includes("land-use screen")
        ? "A land-use notice needs checking."
        : "Previous use and sale history are unconfirmed.";
  const verdict = assessment(r, snow);
  const access=m.roadKind==="track"?"mapped track":"mapped road";
  const road =
    m.road != null
      ? m.road === 0
        ? " touches a "+access+"."
        : m.road < 1
          ? " is less than a metre from a "+access+"."
          : " is about " + metres(m.road) + " from a "+access+"."
      : null;
  const intro =
    "This site" +
    (place ? " in " + place[1] : "") +
    (road ||
      (r.operating.inside ? " lies within a mapped ski area." : " has no confirmed road distance."));
  const terrain =
    m.back != null
      ? "The gentler return drops " + dropText(m.back) + "."
      : m.drop != null
        ? "The measured vertical is " + dropText(m.drop) + "."
        : r.aspect
          ? "The slope gets " + sun[r.aspect.octant] + "."
          : "";
  if (h.startsWith("Mapped location: ")) {
    const location = h.slice("Mapped location: ".length).replaceAll(" / ", " and ");
    const mapped = f.easements?.value === "mapped overlap, recording unverified";
    const placeLine = name
      ? "The marker falls inside the mapped boundary of " +
        name +
        ", which opened in " +
        f.resort.opened +
        "."
      : "This site in " + location + (road || " has no confirmed road distance.");
    const risk =
      f.easements?.value === "boundary alignment review"
        ? "Check the survey because a tiny overlap on the easement map may reflect boundary misalignment."
        : mapped
          ? "A mapped easement overlaps the site, but its deed terms are unverified."
          : name
            ? "Ski rights and sale availability are unknown."
            : use;
    return [placeLine, terrain, risk, verdict].filter(Boolean);
  }
  return [intro, terrain, use, verdict].filter(Boolean);
}
export function storyBlock(data, esc) {
  const refs = new Map(Object.entries(data.sources).map(([k, s]) => [s.url, k]));
  function conflict(id) {
    const row = data.plots[id];
    if (!row?.operating.inside) return "";
    const use = row.facts?.current_use?.value;
    if (use === "suspended" || use === "suspension reported, reopening unknown") return "suspension";
    if (use === "closed" || use === "reported closed despite map status") return "closure";
    return "";
  }
  function render(id, tab, reasons = "", status, resortHold = false, diligence, active, layout) {
    const notice = landNotice(status);
    let r = data.variants[id]?.[tab] || data.plots[id];
    if (!r) return notice || reasons;
    const snowHold=r.metric.blocker?.includes("snow hold");
    // A reviewed 1 m return supersedes the earlier continuous-descent estimate for this layout.
    const lidarNearMiss = !active?.crb && layout?.snowrecon_id === id && layout.lidar_class === "weakened" &&
      layout.tier === "discretion" && layout.return_m >= 145 && layout.return_m < 150 &&
      layout.return_m === r.metric.back && r.metric.tier === "discretion";
    if(active && !lidarNearMiss){
      const {road,vertical,back}=active.facts;
      const metric={...r.metric,road,back,roadKind:active.roadKind,drop:r.unscored?r.metric.drop:vertical};
      if(active.blocked || (active.patch!=null&&back==null&&!metric.blocker?.includes('snow hold'))){
        metric.blocker=active.blocked||'Continuous return unknown';
        metric.tier=active.blocked?'fail':'unverified';
      }
      if(active.crb && !metric.blocker?.includes("snow hold")){
        metric.tier=active.blocked?'Not a lead':active.pending?'Return unverified':'CR-B return passes';
        metric.blocker=active.blocked||active.returnLabel;
      }
      r={...r,metric};
    }
    const m = r.metric,
      a = r.aspect,
      n = r.nomugi,
      f = r.facts || {},
      forest = r.forest || {},
      hon = !!r.unscored;
    const cite = new Set(r.sources);

    for (const v of Object.values(f))
      for (const s of Array.isArray(v) ? v : v.sources || v.searched || [])
        cite.add(refs.get(s.url || s));
    const land = [
      forest.kokuyu_pct != null && !hon ? forest.kokuyu_pct + "% national forest" : "",
      forest.hoan_pct != null && !hon ? forest.hoan_pct + "% protection forest" : "",
      n
        ? "Municipal resort · company operator"
        : r.sweet
          ? "Ranch entity · PAD-US overlap " + r.sweet.pad_m2 + " m²"
          : f.owner_type?.sources?.[0]?.kind === "blm"
            ? "BLM map classifies the site as private · title unverified"
            : "Owner type " + (f.owner_type?.value || "unknown"),
      "sale " +
        (Array.isArray(f.sales) ? f.sales.map((s) => s.year + " " + s.kind).join(", ") : "unknown"),
      "easements " + (f.easements?.value || "unknown"),
    ].filter(Boolean);
    const story = sentences(r, conflict(id), diligence?.id === id ? diligence : null);
    if (lidarNearMiss) {
      const back = layout.return_m;
      story[1] = "The 1 m lidar return drops " + back.toFixed(2) + " m, " +
        (150 - back).toFixed(2) + " m short of 150 m.";
    } else if(active && !r.sweet && !r.nomugi && !r.unscored){
      const back=active.facts.back;
      const line=back==null?'A continuous 15–25° descent is unverified.':
        'The continuous 15–25° return drops '+(+back.toFixed(2))+' m.';
      const vertical=active.facts.vertical;
      story[1]=Number.isFinite(vertical)?'Usable vertical '+(+vertical.toFixed(2))+' m. '+line:line;
      if(active.blocked && status!==resort) story[story.length-1]=active.blocked+'.';
    }
    if(active?.crb && !r.nomugi && !r.sweet && !r.unscored){
      story[1]=active.returnLabel+'.';
      if(story.length>2 && !m.blocker?.includes("snow hold") && !conflict(id))
        story[story.length-1]=active.blocked?active.blocked+'.':
          active.pending?'Return unverified. A detailed elevation survey is still needed.':
          active.crb.needs?'Conditional alternative base. Check snow, lift and winter access.':'Check access rights and winter conditions.';
    }
    if(snowHold && active?.crb) story[story.length-1]='Newer snow figures fall short, so this site remains unverified.';
    if (status === resort) story.splice(2);
    if (status === unchecked && (m.tier === "pass" || m.blocker === "6 gates verified"))
      story[story.length-1] = "Check ownership before treating this site as a lead.";
    if (resortHold && status !== resort)
      story[story.length - 1] = "Check existing ski-area use before considering this land.";
    const lines = story.map(
      (line, i, all) =>
        '<span class="story-line' +
        (i === all.length - 1 ? " story-risk" : "") +
        '">' +
        esc(line) +
        "</span>",
    );
    const more = [land.join(" · ")];

    if (r.sweet && m.road != null) more.push("Road distance " + m.road + " m.");
    if (r.sweet)
      more.push(
        "Earlier three-lot survey: " +
          r.sweet.vertical +
          " m above the snow line, " +
          r.sweet.return_m +
          " m on the gentler return. The exchange history comes from the reported project decision and closing. Check the county record for the easement.",
      );
    if (!resortHold && status !== resort && m.blocker && m.blocker !== "Owner not checked") more.push(m.blocker);
    if (!resortHold && status !== resort && m.tier && m.tier !== "Owner not checked") more.push("Review category: " + m.tier);
    if (a)
      more.push(a.octant + " facing · " + a.degrees + "° mean · " + a.share + "% of qualifying slopes.");
    if (n)
      more.push(
        "Mapped lift endpoints " +
          r.lift_span.join("–") +
          " m give " +
          m.drop +
          " m of lift vertical. The wider terrain survey spans " +
          r.terrain_relief +
          " m. Neither measures the entire resort.",
      );
    if (r.candidate)
      more.push(
        "Connected slope span median " +
          r.candidate.median +
          " m. Required changes: " +
          r.candidate.needs.join(", "),
      );
    for (const hit of [r.operating, r.former]) {
      const a = data.areas[hit.id];
      more.push(
        (hit === r.operating && hit.inside && ["suspended", "closed"].includes(f.current_use?.value)
          ? "Outdated OpenSkiMap label · "
          : "OpenSkiMap · ") +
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
    else if (!r.sweet) {
      const name = f.resort?.name_en || f.resort?.name_ja;
      more.push(
        (name || "Resort identity unknown") +
          " · opened " +
          (f.resort?.opened || "unknown") +
          (conflict(id) === "suspension"
            ? " · reopening unverified"
            : (conflict(id) ? " · reported closure " : " · closed ") + (f.resort?.closed || "unknown")),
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
          " km to published service. Local winter approach unknown. Historic or cultural easement overlap needs review. The reported exchange does not establish recorded deed terms. Sale availability unknown.",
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
    if (!active?.crb && m.back != null && !r.sweet && (m.drop != null || m.high != null || m.road != null))
      more.push("Measured return " + m.back + " m.");
    if (
      r.restrictions?.cat_clear &&
      r.restrictions.return_clear &&
      r.restrictions.steep_max_run_m != null
    )
      more.push(
        "Longest steep run " +
          (active?.facts.run ?? r.restrictions.steep_max_run_m) +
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
      notice + reasons +
      lines.join(" ") +
      "<details><summary>Sources (" +
      (cite.size + Number(!!r.sweet) + Number(!!diligence?.canopyModel)) +
      ") &amp; history</summary>" +
      (r.sweet
        ? '<a href="' +
          esc(r.sweet.project) +
          '" target="_blank" rel="noopener noreferrer">USFS Custer Gallatin project 56687 · South Crazy Mountains Land Exchange</a>'
        : "") +
      (diligence?.canopyModel
        ? '<a href="' + esc(diligence.canopyModel.source) +
          '" target="_blank" rel="noopener noreferrer">Meta/WRI · High Resolution Canopy Height Maps · CC BY 4.0</a>' +
          '<a href="snowrecon_tsukioka_canopy.json" target="_blank" rel="noopener">Route samples and canopy heights</a>'
        : "") +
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
  function skiArea(id,tab){
    const row=data.variants[id]?.[tab] || data.plots[id];
    const hit=row?.operating;
    return {
      operatingInside:!conflict(id) && (
        (!!hit?.inside && data.areas[hit.id]?.status==='operating') ||
        row?.facts?.current_use?.value==='operating lift mapped across footprint'
      ),
      formerStatus:data.areas[row?.former?.id]?.status
    };
  }
  return { render, conflict, skiArea, listFor:id=>data.plots[id]?.tab };
}
