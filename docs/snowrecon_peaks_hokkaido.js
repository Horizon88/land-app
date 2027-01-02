// Hokkaido survey evidence only. No scoring or changes to the selected plot.
let inventory;
function add(parent, tag, text) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  parent.append(el);
  return el;
}
function link(parent, url, text) {
  if (new URL(url).protocol !== "https:") throw Error("Invalid evidence URL");
  const a = add(parent, "a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  a.style.color = "inherit";
  return a;
}
export function section(card) {
  const box = document.createElement("section");
  box.className = "snow-metrics";
  box.dataset.hokkaidoPeak = "";
  box.style.cssText = "overflow-wrap:anywhere;text-align:left;line-height:1.5";
  const peak = card.peak;
  add(box, "strong", peak ? "Peak · " + peak.name : "Peak · unknown");
  if (!peak) {
    add(box, "div", card.reason + " Photo status unknown.");
    return box;
  }
  const facts = add(box, "div");
  link(
    facts,
    "https://www.openstreetmap.org/node/" + peak.node,
    peak.elevation + " m · OpenStreetMap",
  );
  facts.append(" · " + peak.distance.toFixed(2) + " m from lift top");
  add(
    box,
    "div",
    peak.method === "on ascent"
      ? "Named summit on the ascent."
      : "Highest named summit in the uphill sector. The traced ascent ends before this peak.",
  );
  add(
    box,
    "small",
    "DEM at summit · " + (peak.dem == null ? "unknown" : peak.dem + " m"),
  );
  if (!card.photos.length) add(box, "div", card.status);
  for (const photo of card.photos) {
    const figure = add(box, "figure");
    figure.style.margin = "12px 0";
    if (photo.embed) {
      if (new URL(photo.url).protocol !== "https:")
        throw Error("Invalid photo URL");
      const image = add(figure, "img");
      image.style.cssText =
        "display:block;width:100%;max-width:560px;height:auto;border-radius:8px";
      image.alt = photo.caption;
      image.width = 960;
      image.height = 720;
      image.referrerPolicy = "no-referrer";
      image.onerror = () => image.replaceWith("Image unavailable · see source");
      image.src = photo.url;
    }
    const caption = add(figure, "figcaption");
    link(caption, photo.source, photo.caption);
    caption.append(" · " + photo.credit + " · ");
    link(caption, photo.licenceUrl, photo.licence);
  }
  return box;
}
export async function attach(anchor, id, readJSON) {
  if (!anchor) return;
  inventory ??= readJSON("snowrecon_peaks_hokkaido.json").catch(() => {
    inventory = null;
    return {};
  });
  const cards = await inventory;
  if (anchor.isConnected && Object.hasOwn(cards, id))
    anchor.after(section(cards[id]));
}
