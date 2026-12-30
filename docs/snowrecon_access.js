// Each row holds alternating POI indexes and WGS84 distances in tenths of a km.
const supplements = new Map();
export function registerAccess(tab, table) {
  supplements.set(tab, table);
}

export function accessTable(data, esc) {
  const row = (id, tab) => data.variants[id]?.[tab] ?? data.plots[id];
  const airline = (id, tab) => supplements.get(tab)?.plots[id]?.[7] ?? row(id, tab)?.[7] ?? Infinity;
  const surface = (value) =>
    value
      .toUpperCase()
      .split(/[-/]/)
      .map(
        (k) =>
          ({
            ASPH: "asphalt",
            ASP: "asphalt",
            CONC: "concrete",
            GRVL: "gravel",
            GRS: "grass",
            TRTD: "treated",
            F: "fair",
            PEM: "partially concrete, asphalt or bituminous",
          })[k] || k.toLowerCase(),
      )
      .join(" / ");
  function render(id, tab, sort) {
    const extra = supplements.get(tab);
    const v = extra?.plots[id] ?? row(id, tab);
    if (!v) return "<small>Getting there · distances unavailable</small>";
    const points = extra?.plots[id] ? extra.points : data.points;
    const point = (i) => points[v[i * 2]],
      km = (i) => (v[i * 2 + 1] / 10).toFixed(1) + " km";
    const air = (i, label) => {
      const [code, name, use, length, material] = point(i);
      const access =
        use === "private"
          ? "private, permission needed"
          : use === "public"
            ? "public use"
            : "access unverified, permission needed";
      const runway =
        (length ? length.toLocaleString("en-US") + " ft" : "length unknown") +
        " · " +
        (material ? surface(material) : "surface unknown");
      return (
        "<div><b>" +
        label +
        " · " +
        km(i) +
        "</b> · " +
        esc(name) +
        " (" +
        esc(code) +
        ")<br><small>" +
        access +
        " · Runway " +
        esc(runway) +
        "</small></div>"
      );
    };
    const town = (i, label) => {
      const [name, pop, year] = point(i);
      return (
        "<div><b>" +
        label +
        " · " +
        km(i) +
        "</b> · " +
        esc(name) +
        " · " +
        pop.toLocaleString("en-US") +
        " (" +
        year +
        ")</div>"
      );
    };
    const origin = id === "RB-001" ? "terrain marker" : "plot centroid";
    return `<details class="snow-metrics snow-access" style="overflow-wrap:anywhere">
      <summary style="cursor:pointer;min-height:44px"><strong>Getting there · straight-line</strong><br>
      Airline ${esc(point(3)[0])} ${km(3)} · Strip ${km(0)} · Town ${km(6)}</summary>
      <small>From ${origin} · same country · no driving estimate</small>
      ${air(0, "Nearest strip")}${air(1, "Public airport")}${air(3, "Scheduled airline")}${air(5, "Major hub")}
      ${town(6, "Town or city")}${town(9, "City 50k+")}${town(10, "City 100k+")}
      <details><summary>Other nearby options</summary>${air(2, "Next public")}${air(4, "Next airline")}${town(7, "Next town")}${town(8, "Third town")}</details>
      <small>December 2026 · Verify permission, runway conditions and schedules. <a href="snowrecon_access.md" target="_blank" rel="noopener">Sources and definitions</a></small>
      ${sort ? '<button type="button" class="btn" id="airSort">' + (sort === "airline" ? "Restore deck rank" : "Sort by airline distance") + "</button>" : ""}
    </details>`;
  }
  return { airline, render };
}
