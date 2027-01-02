// The anchor belongs to one render. A delayed response cannot populate the next plot.
let pending, retries;
function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function link(url, title) {
  const a = element("a", title);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
// EcoFlight's July 2020 Crazy Mountains gallery names the summit on both
// frames. Link the public thumbnails in place, with its noncommercial terms.
const fairview = [
  ["3505911164", "Fairview Peak in Crazy Mountains"],
  ["3505910864", "Fairview Peak Crazy Mountains"],
].map(([frame, title]) => ({
  title,
  thumbnail: `https://ecoflight.zenfolio.com/img/s/v-10/p${frame}-2.jpg`,
  url: "https://ecoflight.org/flight/crazy-mountains/",
  credit: "© EcoFlight",
  licence: "https://ecoflight.org/photos/",
  rights: "Noncommercial use",
}));

export async function attach(anchor, id) {
  if (!anchor?.isConnected) return;
  pending ??= fetch(new URL("peaks.json", import.meta.url))
    .then((r) => {
      if (!r.ok) throw Error("Peak records unavailable");
      return r.json();
    })
    .catch((err) => {
      pending = null;
      throw err;
    });
  const data = await pending;
  const key = data.aliases[id] || id;
  let row = data.plots[key];
  const baker = [
    "D-us-eor123-16be2be30add1f14",
    "D-us-eor123-c317beef803617e7",
    "D-us-eor123-614dfa99fd8a51ea",
  ].includes(id);
  if (baker) {
    const r = await fetch(new URL("../report-ready/baker-186/peak.json", import.meta.url));
    if (!r.ok) return;
    row = await r.json();
  } else if (row?.status === "unknown") {
    retries ??= fetch(new URL("../mt121/photos.json", import.meta.url))
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .catch(() => {
        retries = null;
        return {};
      });
    const retry = (await retries)[key];
    if (retry?.gnis === row.peak.gnis)
      row = { ...row, ...retry, retried: true };
  }
  if (!row || !anchor.isConnected) return;
  const panel = element("section", "");
  panel.className = "snow-metrics";
  panel.dataset.usPeak = id;
  panel.style.overflowWrap = "anywhere";
  const n = row.peak;
  const title =
    row.association === "unresolved"
      ? "Nearby peak · connection unresolved"
      : row.association === "coincident"
        ? "Summit near the high cell"
        : "Uphill summit · possible view";
  panel.append(
    element("strong", title),
    element(
      "div",
      n.summit +
        " · " +
        Math.round(n.elevation_m) +
        " m elevation · " +
        Math.round(n.distance_m) +
        " m away · " +
        (Math.round(n.bearing_deg) % 360) +
        "°",
    ),
  );
  if (baker) panel.append(element("div", row.stage));
  if (row.excluded)
    panel.append(element("b", "Not a lead: resort or club land"));
  const sweetGrass = id === "MT-4794AFC2C63919B1" && n.gnis === "783272";
  const photos = sweetGrass ? fairview : row.photos;
  if (sweetGrass)
    panel.append(element("div", "Aerial views · Crazy Mountains, Montana"));
  for (const photo of photos) {
    const image = document.createElement("img");
    image.src = photo.thumbnail;
    image.alt = photo.title;
    image.referrerPolicy = "no-referrer";
    image.style.cssText =
      "display:block;width:100%;max-width:500px;height:auto;margin:8px auto;border-radius:8px";
    image.addEventListener("error", () =>
      image.replaceWith(element("span", "Thumbnail unavailable · ")),
    );
    const a = link(photo.url, "");
    a.append(image);
    panel.append(
      a,
      link(photo.url, photo.title),
      " · " + photo.credit + " · ",
      link(photo.licence, photo.rights || "CC BY 2.0"),
    );
  }
  if (!photos.length)
    panel.append(
      element(
        "div",
        row.status === "no_public_photo_found"
          ? "No photo found"
          : "Photo availability unknown · search incomplete",
      ),
    );
  const detail = element("details", "");
  detail.append(
    element("summary", "Summit evidence"),
    element("div", "GNIS " + n.gnis + " · " + row.basis + " · " + row.reason),
  );
  if (baker)
    detail.append(
      link("https://edits.nationalmap.gov/apps/gaz-domestic/public/summary/" + n.gnis, "GNIS summit"),
      " · ",
      link("https://www.openstreetmap.org/node/" + n.osm, "Elevation © OpenStreetMap contributors"),
    );
  if (baker && row.photo_review) {
    const { checked, sources } = row.photo_review;
    detail.append(
      element("div", "From the high cell · " + n.distance_m.toFixed(3) +
        " m · " + n.bearing_deg.toFixed(3) + "°"),
      element("div", "Photo search · " + checked.slice(0, 10) + " UTC"),
      element("div", "Neither Flickr result shows the Oregon peak. Both describe Mount Rainier in Washington. No Commons file identified Mount Ruth."),
    );
    const history = element("details", "");
    history.append(element("summary", "Search results and errors"));
    for (const r of sources)
      history.append(element("p", r.source + " · " +
        r.utc.slice(0, 19).replace("T", " ") + " UTC · HTTP " + r.status +
        " · " + r.finding));
    detail.append(history);
  }
  if (row.retried)
    detail.append(
      element(
        "div",
        "Photo retry · " +
          Object.entries(row.search)
            .map(([source, result]) => source + " " + result)
            .join(" · "),
      ),
    );
  if (row.rule10) detail.append(element("div", row.rule10));
  if (sweetGrass)
    detail.append(
      element(
        "div",
        "Distance from the plot high point at 45.9572104, −110.2655685 to the GNIS summit. The KML marker is within 1 m of the OpenStreetMap peak.",
      ),
      link(
        "https://www.openstreetmap.org/node/357934790",
        "Fairview Peak · © OpenStreetMap contributors",
      ),
    );
  panel.append(detail);
  anchor.after(panel);
}
