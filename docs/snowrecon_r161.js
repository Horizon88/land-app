export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r161.json");
  return d.cards.map((x) => {
    const [lon, lat] = x.point,
      y = d.trials[x.key], review = d.discretion.cases[x.key],
      unit = ["pitch","average"].includes(y.status) ? "°" : " m";
    return {
      snowrecon_id: x.id,
      code: x.id,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · " + (review ? review.label : y.status) + " · survey only",
      lon,
      lat,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      members: [x.geometry],
      plotGeometry: x.geometry,
      review: {
        tier: "survey",
        lot_count: x.count,
        needs: [],
        amxLines: [
          "Run 161 · owner grouping unresolved · survey only · no lead",
          y.status + " · " + y.actual + unit + " · gap " + y.margin + unit,
          "Public road " +
            y.road +
            " m · 1,000 m limit · legal access and plowing unknown",
          (review ? "Discretion candidate · rejected lift ("+review.status+") · diagnostic median "+review.return.median+" m · G02-12 " : "Return untested · G02-12 ") +
            x.snow.mesh["G02-12"] +
            " cm · " +
            x.band +
            "–" +
            (x.band + 10) +
            " km band",
          "Resort or club interests, buildings in the wider area, assessed value and runout unverified.",
          "壮瞥町 · Run 141 evidence Below floor.",
          ...Object.entries(x.travel).map(
            ([k, [name, km]]) =>
              k + " · " + name + " · " + km.toFixed(2) + " km direct",
          ),
        ],
      },
    };
  });
}
