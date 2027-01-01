export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r168.json");
  return d.rows.map((x) => {
    const [lon, lat] = x.labelPoint;
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · archive unresolved",
      plotGeometry: x.zone,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        needs: [],
        amxLines: [
          "Run 168 · survey only · no lead",
          "Search area, lot boundaries unknown",
          x.file + " · unavailable locally",
          x.liveHa.toFixed(2) +
            " ha of live snow cells within the proven road corridor",
          "No parcel census, terrain bounds or site verdict. Marker locates the search area only.",
          ...(x.town === "壮瞥町"
            ? ["壮瞥町 · Run 141 snow evidence Below floor."]
            : []),
        ],
      },
    };
  });
}
