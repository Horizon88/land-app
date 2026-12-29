// Survey alternatives never enter this deck. Votes belong to the audited union.
export async function cards(readJSON, candidate) {
  const { sites, rows } = await readJSON("snowrecon_backlog_106.json");
  const { seeds } = await readJSON("snowrecon_lift_growth.json");
  return sites.map((site) => {
    const seed = seeds.find((s) => s.id === site.seed);
    const trial = seed.variants.find((v) => v.fingerprint === site.fingerprint);
    const { lift } = rows.find((r) => r.fingerprint === site.fingerprint);
    const row = candidate(site);
    row.review.liftGrowth = [
      "Alternative to " +
        seed.id +
        " · +" +
        (trial.growth * 100).toFixed(2) +
        "% · cyan additions " +
        trial.added.map((p) => p.地番).join(", "),
      "DEM1A lift " +
        (site.flag
          ? "failed · " + site.reason
          : "fits · " +
            lift.metrics.tbar_len_m.toFixed(2) +
            " m long · " +
            lift.metrics.tbar_gain_m.toFixed(2) +
            " m gain") +
        " · cat " +
        site.cat_km.toFixed(2) +
        " km",
      "Relief " +
        site.relief.toFixed(2) +
        " m · median " +
        site.median.toFixed(2) +
        " m [p25 " +
        site.p25.toFixed(2) +
        " m]",
      "Pending acceptance · removed " +
        seed.needs.filter((n) => !site.needs.includes(n)).join(" + "),
    ];
    row.growthSurvey = { seed, trial, site };
    return row;
  });
}

L.Map.addInitHook(function () {
  if (this.getContainer().id !== "snowMap") return;
  this.whenReady(() => {
    const survey = this._snowRow?.growthSurvey;
    if (!survey) return;
    const { seed, trial, site } = survey;
    const pane = "growthTrial";
    Object.assign(this.createPane(pane).style, {
      zIndex: 430,
      pointerEvents: "none",
    });
    const lots = L.featureGroup().addTo(this);
    for (const [parts, color] of [
      [seed.base, "white"],
      [trial.added, "#36edff"],
    ]) {
      for (const p of parts) {
        L.geoJSON(p.geometry, {
          pane,
          interactive: false,
          style: {
            color,
            weight: 2,
            fillOpacity: color === "white" ? 0.04 : 0.32,
          },
        })
          .bindTooltip(document.createTextNode(p.地番), {
            permanent: true,
            direction: "center",
            className: "growth-lot",
            offset: [0, -9],
          })
          .addTo(lots);
      }
    }
    const path = (points, color, dashArray) =>
      L.polyline(
        points.map(([x, y]) => [y, x]),
        { pane, color, weight: 4, dashArray, interactive: false },
      ).addTo(this);
    const layers = { "Whole lots": lots, Cat: path(site.map.cat, "#facc15") };
    if (site.map.tbar)
      layers[site.flag ? "Failed lift" : "Fitted lift"] = path(
        site.map.tbar,
        "#ff91cf",
        site.flag ? "6 5" : null,
      );
    L.control.layers({}, layers).addTo(this);
    const link = document.createElement("a");
    link.href = "snowrecon_backlog_106.html#" + site.fingerprint;
    link.textContent = "Compare lift trials ↗";
    link.target = "_blank";
    link.rel = "noopener";
    document.querySelector(".snow-body .snow-notes")?.before(link);
  });
});
