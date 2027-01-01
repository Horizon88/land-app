export async function cards(readJSON) {
  const [d, roads, snow, backup] = await Promise.all(
    ["r171", "r166", "snow_r141", "otaru_r143"].map((k) =>
      readJSON("snowrecon_" + k + ".json"),
    ),
  );
  const road = new Map(roads.roads.map((x) => [x.id, x]));
  const extra = new Map(backup.backup.rows.map((x) => [x.id, x]));
  return d.rows.map((x) => {
    const [lon, lat] = x.point;
    const members = road.has(x.id)
      ? road.get(x.id).members.map((k) => roads.shapes[k])
      : (snow.sites[x.id]?.footprints ??
        extra.get(x.id).lots.map((k) => backup.backup.lots[k].geometry));
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · " + x.status,
      members,
      plotGeometry: { type: "GeometryCollection", geometries: members },
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        lot_count: x.count,
        needs: [],
        amxLines: [
          "Run 171 · survey only · no lead",
          x.status,
          "Road " +
            x.road +
            " m" +
            (x.penalty != null ? " · penalty " + x.penalty + " m" : ""),
          "Return " + x.median + " / " + x.p25 + " m",
          ...(x.town === "壮瞥町"
            ? ["壮瞥町 · Run 141 evidence Below floor."]
            : []),
          "Peak photo: unknown (sources tried) · Commons HTTP 403",
          "Resort affiliation, title, winter access, valuation and sale unknown.",
          ...Object.entries(x.travel).map(
            ([k, v]) => k + " · " + [v].flat().join(" · ") + " km direct",
          ),
        ],
      },
    };
  });
}
