export async function cards(readJSON) {
  const d = await readJSON("snowrecon_r170.json");
  const prior = new Map(
    (await readJSON("snowrecon_r168.json")).rows.map((x) => [x.file, x]),
  );
  return d.rows.map((x) => {
    const [lon, lat] = prior.get(x.file).labelPoint;
    return {
      snowrecon_id: x.id,
      code: x.id,
      lon,
      lat,
      cf: "Japan",
      rg: "Hokkaido",
      a: x.town,
      name: x.town + " · archive unresolved",
      plotGeometry: prior.get(x.file).zone,
      u: "https://www.google.com/maps?q=" + lat + "," + lon + "#" + x.id,
      review: {
        tier: "survey",
        dossier: true,
        needs: [],
        amxLines: [
          "Run 170 · survey only · no lead",
          "Search area, lot boundaries unknown",
          x.file + " · HTTP " + x.archive.http + " · unavailable",
          "Catalogue HTTP " + x.catalogue.http + " · Redirect not followed",
          "Expected SHA-256 " + x.pin.sha256,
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
