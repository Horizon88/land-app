// Survey IDs retain the measured shape hash across packet editions.
export function honshuPeakPanel(cards, escape) {
  const safe = (url, host) => {
    const u = new URL(url);
    if (u.protocol !== "https:" || u.hostname !== host)
      throw Error("Unexpected peak source");
    return u.href.replaceAll("&", "&amp;").replaceAll('"', "&quot;");
  };
  return (id) => {
    const row = cards[id];
    if (!row) return "";
    try {
      const p = row.peak;
      const heading = p
        ? `<a href="https://www.openstreetmap.org/node/${Number(p.node)}" target="_blank" rel="noopener">${escape(p.name)}</a> · ${escape(p.published ?? "published height unknown")}${p.published ? " m" : ""} · ${p.m.toFixed(1)} m from lift top`
        : "Unknown";
      const photos = row.photos
        .map((photo) => {
          const page = safe(photo.page, "commons.wikimedia.org");
          const licence = safe(photo.licenceUrl, "creativecommons.org");
          const img =
            photo.embed && /^CC BY-SA (3|4)\.0$/.test(photo.licence)
              ? `<img loading="lazy" style="width:100%;height:auto;border-radius:8px" src="${safe(photo.url, "upload.wikimedia.org")}" alt="${escape(photo.title).replaceAll('"', "&quot;")}">`
              : "";
          return `<figure style="margin:10px 0"><a href="${page}" target="_blank" rel="noopener">${img}${escape(photo.title)}</a><figcaption>${escape(photo.credit)} · <a href="${licence}" target="_blank" rel="noopener">${escape(photo.licence)}</a> · Wikimedia Commons</figcaption></figure>`;
        })
        .join("");
      return `<section class="snow-metrics honshu-peak"><strong>Peak</strong> · ${heading}<div>${escape(row.method)}</div>${photos || "Photo · " + escape(row.status)}</section>`;
    } catch {
      return "";
    }
  };
}
