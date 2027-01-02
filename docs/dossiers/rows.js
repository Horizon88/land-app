// Read the same public geometry as the report. Never copy registry records,
// grades or parcel attributes into the listing inventory.
export const selectors = {
  b71_r12: "switch",
  b71_r13: "pick",
  b71_r14: "pick",
  b71_r15: null,
  b71_r19: null,
  r146: "pick",
  r147: "pick",
  coverage_bounds: "hash",
  registry_worklist: "pick",
  p1_bnb: "pick",
  p1_wholesite: "pick",
  hb035_tomamu: "choice",
  honshu_swarm_a: "site",
  honshu_swarm_b: "pick",
  otaru_r142: "pick",
  otaru_r143: "pick",
  hok_b71_r2: "pick",
  hok_b71_r3: "pick",
  snow_r141: "pick",
  niseko_midlot: "choice",
  niseko_coast: "picker",
  furano_rusutsu_fringe: "picker",
  fewlot: "pick",
  fewlot_niseko_ring: "pick",
  fewlot_furano: "pick",
  lift_growth: "variant",
  backlog_106: "variant",
  crb_station: "pick",
  crb_belt: "pick",
  free_base: "pick",
  return_definition: "pick",
  view_first: "pick",
  view_clear_dem1a: "pick",
  cache_complete: "pick",
  skithrough_preview: "pick",
  tbar_road: "pick",
};

export async function survey(name, read) {
  const load = (key) => read("snowrecon_" + key + ".json");
  const d = await load(name === "backlog_106" ? "lift_growth" : name);
  const rows = new Map();
  function add(key, x, parts, id = x.id || x.fingerprint || key) {
    const members = parts?.map((p) => p?.geometry || p);
    const geometry =
      members?.length && members.every((p) => p?.coordinates)
        ? { type: "GeometryCollection", geometries: members }
        : x.geometry || x.outline || x.footprints;
    const point = x.point || x.base?.point || x.view?.point?.slice(0, 2);
    if (!geometry?.type && !Array.isArray(point)) return;
    rows.set(String(key), {
      id: String(key),
      plot: String(id),
      label: x.town || x.municipality || name.replaceAll("_", " "),
      geometry: geometry?.type
        ? geometry
        : { type: "Point", coordinates: point },
    });
  }
  const lots = (x, pool) => x.lots?.map((i) => pool?.[i]);
  switch (name) {
    case "b71_r19":
      for (const [town, packet] of Object.entries(d.packet)) {
        for (const x of packet.drawings) {
          add(x.id, {
            town: town + " · " + x.id.slice(0, 8) + " · measured lift",
            geometry: { type: "LineString", coordinates: x.lift.line },
          });
        }
      }
      break;
    case "b71_r15": {
      function site(id, x) {
        const line = x.lift?.line;
        add(
          id,
          {
            town: x.k + " · " + id.slice(0, 8),
            point: x.snow?.point,
            geometry: line && { type: "LineString", coordinates: line },
          },
          null,
          "B71-L-" + id.slice(0, 16),
        );
      }
      for (const x of d.frontier) site(x.shape, x);
      for (const [id, x] of Object.entries(d.survey))
        if (id === x.minimal) site(id, x);
      for (const [id, x] of Object.entries(d.incompleteRoads)) site(id, x);
      site(d.five.id, d.five);
      break;
    }
    case "b71_r12":
    case "b71_r13":
    case "b71_r14": {
      const prior = name === "b71_r12" ? d : await load("b71_r12");
      const first = (await load("b71_r10")).rows[0];
      const candidates = [
        first,
        ...prior.sites,
        ...prior.otherSites,
        ...prior.north,
      ];
      const shapes = new Map(candidates.map((x) => [x.shape || x.id, x]));
      for (const x of prior.forest.expansions)
        if (x.lift?.line)
          shapes.set(x.shape, {
            geometry: { type: "LineString", coordinates: x.lift.line },
          });
      const surveys = name === "b71_r12" ? candidates : d.sites;
      if (name === "b71_r14")
        for (const x of (await load("b71_r13")).sites)
          if (!shapes.has(x.id)) shapes.set(x.id, x);
      surveys.forEach((x, i) => {
        const y = shapes.get(x.id) || x;
        const line = y.lift?.line;
        add(
          i,
          {
            ...y,
            town: (y.name || "Honshu") + " · " + x.id.slice(0, 8),
            geometry:
              y.geometry ||
              (line ? { type: "LineString", coordinates: line } : undefined),
          },
          y.members,
          x.id.startsWith("B71-") ? x.id : "B71-L-" + x.id.slice(0, 16),
        );
      });
      break;
    }
    case "r146":
    case "r147": {
      const cells = d.mesh?.cells || d.context.areas;
      for (const [id, x] of Object.entries(cells)) {
        const line = x.candidate?.line || x.line;
        if (line?.length >= 2)
          add(id, {
            town: "Survey line · " + id,
            geometry: { type: "LineString", coordinates: line.slice(0, 2) },
          });
      }
      if (name === "r147")
        d.stations
          .filter((x) => x.road)
          .sort((a, b) => (a.road.m ?? Infinity) - (b.road.m ?? Infinity))
          .forEach((x, i) =>
            add("base-" + i, {
              town: "Road check · base " + (i + 1),
              point: x.point,
            }),
          );
      break;
    }
    case "coverage_bounds":
      for (const x of d.rows) add(x.id, x, [x.base]);
      break;
    case "cache_complete":
      for (const x of d.rows) {
        const [a, b, c, e] = x.bounds_xy;
        const box = {
          type: "Polygon",
          coordinates: [
            [
              [a, b],
              [c, b],
              [c, e],
              [a, e],
              [a, b],
            ],
          ],
        };
        add(x.order, {
          ...x,
          geometry: x.outline || box,
          town: x.outline ? x.town : "Survey window · " + x.town,
        });
      }
      break;
    case "registry_worklist":
    case "p1_bnb":
    case "p1_wholesite":
      for (const [id, x] of Object.entries(d.sites))
        add(id, x, lots(x, d.lots), id);
      break;
    case "hb035_tomamu":
      for (const x of d.blocks) add(x.id, x, lots(x, d.lots));
      break;
    case "honshu_swarm_a":
      for (const x of d.sites) add(x.id, x);
      break;
    case "honshu_swarm_b":
      d.rows.forEach((x, i) => add(i, x, x.parcels));
      break;
    case "otaru_r142":
    case "otaru_r143": {
      const old = name === "otaru_r142" ? d : await load("otaru_r142");
      for (const x of old.rows) add(x.id, x, lots(x, old.parcels));
      for (const x of d.backup?.rows || [])
        add(x.id, x, lots(x, d.backup.lots));
      break;
    }
    case "hok_b71_r2":
    case "hok_b71_r3":
      for (const x of [...d.cards, ...d.frontier]) add(x.id, x, x.members);
      break;
    case "snow_r141":
      for (const [id, x] of Object.entries(d.sites))
        add(id, x, lots(x, d.neighbours.parcels), id);
      break;
    case "niseko_midlot":
      for (const x of [...d.seeds, ...d.variants])
        add(x.outline, x, lots(x, d.shapes), x.outline);
      break;
    case "niseko_coast":
      for (const t of [
        ...Object.values(d.towns),
        d.kamisunagawa,
        ...Object.values(d.phase_b),
      ])
        for (const x of (t?.rows || [])
          .filter((x) => d.travel[x.id])
          .sort((a, b) => a.lots.length - b.lots.length))
          add(rows.size, x, lots(x, d.shapes));
      break;
    case "furano_rusutsu_fringe":
      for (const [id, x] of Object.entries(d.cards))
        add(id, x, lots(x, d.shapes), id);
      break;
    case "fewlot":
    case "fewlot_niseko_ring":
    case "fewlot_furano":
      d.rows.forEach((x, i) => add(i, x, lots(x, d.parcels || d.shapes)));
      break;
    case "lift_growth":
    case "backlog_106":
      for (const x of d.seeds)
        for (const v of x.variants)
          add(v.fingerprint, x, [...x.base, ...v.added], v.fingerprint);
      break;
    case "crb_station":
      for (const x of d.rows)
        if (x.roles) add(x.shape, x, lots(x, d.parcels), x.shape);
      for (const [id, x] of Object.entries(d.controls))
        add(id, x, undefined, id);
      break;
    case "crb_belt":
      for (const id of [...d.focus, ...d.recoveries]) {
        const x = d.table[id];
        add(
          id,
          x,
          x.ring?.filter((l) => l.base),
          id,
        );
      }
      break;
    case "free_base": {
      const prior = await load("crb_station");
      for (const { shape, source } of d.rows) {
        const x = d.cards[shape] || prior.rows[source];
        add(
          shape,
          x,
          lots(x, d.cards[shape] ? d.parcels : prior.parcels),
          shape,
        );
      }
      break;
    }
    case "return_definition":
      for (const [id, x] of Object.entries(d.cards)) add(id, x, undefined, id);
      break;
    case "tbar_road": {
      add("fit", d.fit.site, lots(d.fit.site, d.fit.parcels), "fit");
      const source = await load("crb_station");
      for (const [kind, checks] of Object.entries({
        lift: d.lifts,
        road: d.roads,
        growth: d.variants,
      })) {
        for (const [i, y] of Object.entries(checks)) {
          const x = source.rows[kind === "growth" ? y.seed : i];
          const parts = [
            ...new Set([
              ...x.lots,
              ...(kind === "growth" ? y.added : x.added || []),
            ]),
          ];
          add(
            kind + "-" + i,
            x,
            parts.map((k) => source.parcels[k]),
            kind + "-" + i,
          );
        }
      }
      break;
    }
    default:
      for (const x of d.rows)
        add(x.rank || x.priority || x.order || x.fingerprint, x);
  }
  return rows;
}

// Only load the referenced report on a deep link. Large cadastral censuses
// are browsable in batches without building thousands of Leaflet layers.
export async function archiveRows(name, read) {
  const rows = Object.hasOwn(selectors, name)
    ? [...(await survey(name, read)).values()]
    : await read("dossiers/" + name + ".json");
  const { targets, aliases } = await read("dossiers/targets.json");
  const unique = rows.filter(
    (x) => !Object.hasOwn(targets, aliases[name]?.[x.id] || x.plot || x.id),
  );
  if (name === "us-king101") {
    const traces = await read("dossiers/corridors.json");
    for (const x of unique)
      if (x.trace != null)
        x.geometry = { type: "LineString", coordinates: traces[x.trace] };
  }
  return unique;
}
export async function archive(tab, read, wanted) {
  const name = tab.slice("dossier-".length);
  const unique = await archiveRows(name, read);
  const report = ["b71_r27", "b71_r28"].includes(name) ? await read(`snowrecon_${name}.json`) : null;
  const attempts = report && new Map(report.frontier.map(x => [x.shape, x]));
  const start = Math.max(
    0,
    Math.floor(
      unique.findIndex((x) => "D-" + name + "-" + x.id === wanted) / 100,
    ) * 100,
  );
  return unique.slice(start, start + 100).map(({ id, label, geometry }) => {
    const key = "D-" + name + "-" + id;
    const trial = attempts?.get(id);
    const site = report?.newSites[id];
    const grade = site?.cat?.native?.peak;
    const members = geometry.geometries;
    const [lon, lat] = (members?.[0] || geometry).coordinates.flat(Infinity);
    const point =
      geometry.type === "Point" || members?.every((g) => g.type === "Point");
    return {
      snowrecon_id: key,
      code: key,
      cf: name.startsWith("us-") ? "USA" : "Japan",
      rg: label,
      name: label,
      a: label,
      lat,
      lon,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + key,
      plotGeometry: geometry,
      members,
      review: {
        dossier: true,
        tier: "survey",
        failure: "Historical survey only",
        amxLines: [
          label,
          trial
            ? `Lift miss · ${trial.reason === "pitch" ? "Pitch" : "Cross-slope"} shortfall ${trial.margin}° · Cross-slope ${trial.attempt.cross_deg}° · ${trial.coverage} · Road ${trial.road.exact ? "" : "≤ "}${trial.known} m`
            : site && name === "b71_r28"
            ? `Survey pass · ${site.group.length} lots · Native cat route ${site.cat.trace.m.toFixed(1)} m, maximum ${site.cat.trace.peak}° (25° limit) · Return median ${site.trial.median} m · Public road ${site.road.exact ? "" : "≤ "}${site.road.upperM} m · Avalanche exposure warning. Affiliation, winter access, rights and valuation unknown. Not a lead.`
            : site
            ? `Unresolved · ${site.status} · ${site.group.length} lots · Lift trace · Road ${site.road.exact ? "" : "≤ "}${site.road.upperM} m · ${grade ? "Native upper route maximum " + grade + "°" : "Upper route unknown"} · Steep terrain and avalanche exposure warning. Affiliation, winter access, rights and valuation unknown.`
            : name === "b71_r26" && geometry.type === "LineString"
            ? "Survey pass, pre-report items open (frozen 2027-01-02). Affiliation, winter access, rights, valuation, title restrictions and availability unknown. Re-check only on new evidence. Steep terrain and avalanche exposure warning"
            : name === "b71_r25" && geometry.type === "LineString"
            ? "Survey pass, pre-report items open: affiliation, winter access, rights, valuation, title restrictions and sale status unknown. Steep terrain and avalanche exposure warning"
            : point
              ? "Survey point only · no parcel outline"
              : label.includes("Survey window")
                ? "Terrain coverage only · not parcel boundaries"
                : "Source survey geometry",
          "Original verdict applies · no promotion",
        ],
      },
    };
  });
}
