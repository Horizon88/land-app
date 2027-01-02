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
  if (row?.status === "unknown") {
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
  if (row.excluded)
    panel.append(element("b", "Not a lead: resort or club land"));
  for (const photo of row.photos) {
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
  if (!row.photos.length)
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
  panel.append(detail);
  anchor.after(panel);
}
