export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r149.json"),
    x = d.choices.c,
    [lon, lat] = x.point,
    members = d.lots.map((k) => d.parcels[k].geometry),
    t = d.a4.terrain.c;
  return [
    {
      snowrecon_id: d.id,
      code: d.id,
      cf: "Japan",
      rg: "Hokkaido",
      a: "赤井川村",
      name: "赤井川村 · road review",
      lon,
      lat,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + d.id,
      m2: d.area,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      review: {
        tier: "survey",
        lot_count: members.length,
        needs: [],
        amxLines: [
          "赤井川村 · road review · survey only · road gate fail · no lead",
          "Confirmed public road " +
            x.distance +
            " m · over 1,000 m by " +
            (x.distance - 1000) +
            " m. The nearby mapped way remains unconfirmed.",
          "Return " +
            x.median +
            " m · p25 " +
            x.p25 +
            " m · " +
            x.votes +
            "/16 · " +
            x.grade.mean +
            "°",
          "Snow estimates " + x.snow.join(" / ") + " cm",
          "Steep terrain review · " +
            t.steep_pct +
            "% above 35° · longest " +
            t.longest_m +
            " m. Potential avalanche runout onto lift, return and approach.",
          "Legal and winter access, title, club ties and sale status unverified. Registry check pending.",
          ...Object.entries(d.travel).map(
            ([k, [name, km]]) =>
              k + " · " + name + " · " + km.toFixed(2) + " km straight-line",
          ),
        ],
      },
    },
  ];
}
