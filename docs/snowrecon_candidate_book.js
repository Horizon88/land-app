// Candidate groups stay outside the live plot inventory and verified filters.
window.CandidateBook = (() => {
  let book,
    rows = [];
  async function load(read) {
    book = await read("snowrecon_candidate_book_v2.json");
    rows = book.groups.map((s) => ({
      candidate: s,
      deck: "candidates",
      snowrecon_id: s.id,
      code: s.id,
      cf: "Japan",
      rg: s.town,
      a: s.id.slice(0, 16),
      lat: s.low[1],
      lon: s.low[0],
      m2: s.map.parcels.reduce((n, p) => n + p.area_m2, 0),
      u:
        "index.html?plot=" + encodeURIComponent(s.id) + "#snowrecon-candidates",
    }));
  }
  const labels = {
    "mesh_src=G02-22": "G02-22",
    return_graded: "graded return",
    tbar_flag: "T-bar flag",
    discretion: "discretion lookup",
    Kamikawa: "Kamikawa v2",
    "verify-doyu": "registry lookup",
  };
  const fmt = (n) => (n == null ? "—" : n.toFixed(2));
  let notice = "";
  function resolve(id) {
    notice = "";
    if (!id) return "";
    const parent = book.groups.find(
      (s) => s.id === id || s.id.slice(0, 16) === id,
    );
    if (parent) return parent.id;
    const matches = book.groups.filter((s) =>
      s.alternatives.some((c) => c.id === id || c.id.slice(0, 16) === id),
    );
    if (matches.length === 1) {
      notice =
        "Alternative configuration. Showing its parent assembly on the map.";
      return matches[0].id;
    }
    notice = "Candidate link not found. Select a group below.";
    return "";
  }
  function picker(s, esc) {
    return `<select id="candidatePick" aria-label="Candidate group" style="width:100%;min-height:38px;background:#152735;color:white;border-radius:8px">${rows.map(({ candidate: c }) => `<option value="${esc(c.id).replaceAll('"', "&quot;")}" ${s === c ? "selected" : ""}>${c.rank} · ${esc(c.town)} · ${esc(c.id.slice(0, 16))}</option>`).join("")}</select>`;
  }
  function heading(s, esc) {
    const message = notice;
    notice = "";
    return `<div class="snow-meta">${message ? `<p role="status">${esc(message)}</p>` : ""}<strong>${esc(s.town)} · Pending acceptance</strong><br>Needs ${s.needs.map((k) => labels[k]).join(" + ")}<br>Relief ${fmt(s.relief)} m · return ${fmt(s.median)} m · p25 ${fmt(s.p25)} m</div>`;
  }
  function capacity(t, esc) {
    const days = fmt(t.storm_days);
    if (t.missing || t.capacity_days == null)
      return (
        "Unmeasured · " +
        esc(t.missing || "no capacity reported") +
        (t.storm_days != null ? " · refill " + days + " d" : "")
      );
    const verdict =
      t.lasts_to_refill == null
        ? "unknown"
        : t.lasts_to_refill
          ? "lasts to refill"
          : "short";
    return fmt(t.capacity_days) + " d / " + days + " d · " + verdict;
  }
  function evidence(s, esc) {
    const rd = s.access.rdcl;
    const centreline = rd
      ? [rd.rdCtg, rd.rnkWidth, rd.state].map(esc).join(" / ") +
        " · " +
        fmt(rd.distance_m) +
        " m from OSM point"
      : "rdcl" in s.access
        ? "no match in sampled tiles"
        : "not recorded";
    const v = s.view,
      status = (b) => (b == null ? "unmeasured" : b ? "clear" : "blocked");
    return `<div class="snow-meta" style="overflow-wrap:anywhere">
      <strong>${s.map.parcels.length} lots · ${s.lookup_now ? "lookup now" : "lookup on hold"}</strong>
      <p>${s.map.parcels.map((p) => esc(p.所在 + " " + p.地番)).join(" · ")}</p>
      <p>Road ${fmt(s.road_m)} m · ${esc(s.access.osm?.highway || s.road_class || s.road_src)} · winter service ${esc(s.access.winter)}<br>
      ${s.access.network_m != null ? "Road network to major road · " + fmt(s.access.network_m) + " m<br>" : ""}
      GSI experimental_rdcl centreline · ${centreline}<br>
      Cat ${fmt(s.cat_km)} km · straight lift ${s.flag ? "failed · " + esc(s.reason) : "fits"} · steep ${fmt(s.steep)} m<br>
      Snow G02-12 / G02-22 · ${s.snow["G02-12"].cm} / ${s.snow["G02-22"].cm} cm</p>
      <p>${esc(s.layers.pending) || "Return pitch and lift fit available on map"}</p>
      <strong>Summit view · 5 m clearance</strong>
      ${Object.entries(v.dsm)
        .map(
          ([k, d]) =>
            `<p><b>${esc(k)}</b> · GSI ${status(v.bare[k])}${v.gsi.view_clear_m[k] != null ? " (" + fmt(v.gsi.view_clear_m[k]) + " m)" : ""} · DSM ${status(d.clear)}${d.clear ? " (" + fmt(d.margin) + " m)" : " at " + d.at_m + " m"}</p>`,
        )
        .join("")}
      ${v.best ? `<p>Best sampled view · GSI ${v.best.bare.clear.join(", ") || "none"} · DSM ${v.best.dsm.clear.join(", ") || "none"}</p>` : ""}
      <small>${esc(book.attribution)} Surface height includes structures and vegetation.</small>
      <h3>Storm capacity</h3>
      <p>12 riders × 6 laps · days to track out / refill</p>
      <p>${s.capacity.length ? s.capacity.map((t) => `T${t.tier} · ${capacity(t, esc)}`).join("<br>") : "Capacity unmeasured · no tiers in this source"}</p>
      <details id="candidateQuestions"><summary>Nine decisions · including 赤井川村 ski-through control 3</summary>
      <ol>${book.guidance.questions.map(([q, a]) => `<li><strong>${esc(q)}</strong> ${esc(a)}</li>`).join("")}</ol></details>
      <details><summary>Reading the evidence</summary>${book.guidance.notes.map((note) => `<p>${esc(note)}</p>`).join("")}</details>
      ${s.alternatives.length ? `<details><summary>Choose one · ${1 + s.alternatives.length} configurations</summary>${[s, ...s.alternatives].map((c) => `<p>${esc(c.id.slice(0, 12))} · ${fmt(c.median)} m · ${c.map.parcels.map((p) => esc(p.地番)).join(", ")}</p>`).join("")}</details>` : ""}
      <a href="../data/snowrecon_candidate_book.csv">Lookup CSV</a> · <a href="snowrecon_edmund_decisions.md">Decision sheet</a>
    </div>`;
  }
  // Attach only to the existing Plot Swipe Leaflet instance. The standard
  // toolbar, pin persistence, notes, room sync and swipe actions stay in charge.
  L.Map.addInitHook(function () {
    if (this.getContainer().id !== "snowMap") return;
    this.whenReady(() => {
      const s = this._snowRow?.candidate;
      if (s) overlays(this, s);
    });
  });
  async function overlays(map, s) {
    const ll = (p) => [p[1], p[0]],
      m = s.map,
      style = SnowReconMap.STYLE;
    const lots = L.featureGroup(
      m.parcels.map((p) =>
        L.geoJSON(p.geometry, {
          style: { ...style.parcel, weight: 2, fillOpacity: 0.06 },
        }).bindTooltip(document.createTextNode(p.地番), {
          permanent: true,
          direction: "center",
          className: "book-lot",
        }),
      ),
    ).addTo(map);
    const fit = () =>
      map.fitBounds(lots.getBounds(), { padding: [18, 18], animate: false });
    const fitButton = document.getElementById("snowFit");
    fitButton.addEventListener("click", fit);
    const timer = setTimeout(fit, 120);
    const controller = new AbortController();
    map.once("unload", () => {
      clearTimeout(timer);
      controller.abort();
      fitButton.removeEventListener("click", fit);
    });
    const rays = L.featureGroup();
    for (const [k, d] of Object.entries(s.view.dsm)) {
      const color = d.clear ? "#68fd91" : "#ff7269";
      L.polyline([ll(s.view.gsi.observer), ll(book.targets[k])], {
        color,
        weight: 3,
        dashArray: "6 4",
        className: "book-ray",
      })
        .bindTooltip(k)
        .addTo(rays);
      if (d.block)
        L.circleMarker(ll(d.block), { color, radius: 4 })
          .bindTooltip(k + " · " + d.at_m + " m")
          .addTo(rays);
    }
    const layers = { Lots: lots, "DSM rays": rays };
    if (m.cat?.length)
      layers.Cat = L.polyline(m.cat.map(ll), style.route).addTo(map);
    if (m.track)
      layers["Graded return"] = L.geoJSON(m.track, {
        style: style.returnTrack,
      }).addTo(map);
    if (m.natural)
      layers["Natural return"] = L.geoJSON(m.natural, {
        style: style.returnLine,
      });
    if (m.tbar?.length)
      layers["Straight lift"] = L.polyline(
        m.tbar.map(ll),
        s.flag ? { color: "#ff7269", dashArray: "8 5" } : style.tbar,
      );
    if (s.access.point)
      layers.Road = L.polyline([ll(s.low), ll(s.access.point)], {
        color: "#64d5ff",
      }).addTo(map);
    const controls = L.control
      .layers({}, layers, { position: "topright" })
      .addTo(map);
    let data = s.layers;
    if (data.file) {
      try {
        data = await (
          await fetch(data.file, { signal: controller.signal })
        ).json();
      } catch (e) {
        if (!controller.signal.aborted)
          document
            .getElementById("snowLegend")
            .append(" · route layers pending");
        return;
      }
    }
    if (!data.features || controller.signal.aborted) return;
    for (const [key, label] of Object.entries({
      returnPitch: "Return pitch",
      liftFit: "Lift fit",
      liftGap: "Lift gap",
    })) {
      controls.addOverlay(
        L.geoJSON(
          data.features.filter((f) => f.properties.layer === key),
          {
            style: (f) => ({
              weight: 3,
              color:
                key === "liftGap"
                  ? "#ff8aea"
                  : key === "liftFit"
                    ? "#62ff8f"
                    : ["#79baff", "#a6e38c", "#28f270", "#ffc24a", "#ff5054"][
                        f.properties.band
                      ] || "#4df482",
            }),
          },
        ),
        label,
      );
    }
  }
  return {
    load,
    get rows() {
      return rows;
    },
    resolve,
    picker,
    heading,
    evidence,
  };
})();
