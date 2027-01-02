export function facts(x, d) {
  const c = d.cells[x.mesh],
    l = c.lift,
    r = c.descent,
    b = c.band * 10,
    rank = d.rank.findIndex((t) => t.code === x.code) + 1;
  return [
    "Archive priority " + rank + " · " + x.town + " · mesh " + x.mesh,
    x.ha.toFixed(4) +
      " ha of live corridor · G02-12 " +
      x.snow +
      " cm · within 1,000 m of a mapped public road",
    c.nearest +
      " · " +
      c.km.toFixed(2) +
      " km from mesh centre · " +
      b +
      "–" +
      (b + 10) +
      " km band",
    c.source +
      " · " +
      ((100 * c.valid) / c.total).toFixed(2) +
      "% of the nine-cell window cached and valid",
    "Straight line · " +
      l.gain +
      " m gain over " +
      l.length.toFixed(2) +
      " m at " +
      l.angle.toFixed(2) +
      "°" +
      (l.met
        ? ""
        : " · below 80 m even at the " +
          l.componentRange +
          " m connected range"),
    "Connected descent · " +
      r.drop +
      " m " +
      (r.met ? "meets" : "below") +
      " the 145 m scheduling threshold",
    c.view
      ? "Cached view samples · " +
        c.view.length +
        " in this mesh · " +
        (Array.from(new Set(c.view.flatMap((v) => v.clear))).join(", ") ||
          "no clear sightline recorded")
      : "View unknown · no located sample in this mesh",
    "Map shows the clipped search area. The terrain tests can extend into adjacent meshes. Neither establishes a ski route or land availability.",
    ...(x.code === "01575"
      ? ["壮瞥町 · Run 141 snow evidence Below floor."]
      : []),
  ];
}
export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r179.json");
  return d.rows.map((x) => {
    const [lon, lat] = x.point;
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · terrain atlas " + x.mesh,
      plotGeometry: x.geometry,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        needs: [],
        amxLines: ["Run 179 · scheduling only · no lead", ...facts(x, d)],
      },
    };
  });
}
