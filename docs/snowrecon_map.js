/* Interactive Leaflet map for SnowRecon Plot Swipe cards.
   Relative fetches only, so GitHub Pages and rawcdn.githack both work. */
(function (global) {
  const NOTES_KEY = 'snowrecon_notes_v1';
  const ESRI_SAT = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  const GSI_PHOTO = 'https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg';
  const GSI_STD = 'https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png';
  const GSI_SLOPE = 'https://cyberjapandata.gsi.go.jp/xyz/slopemap/{z}/{x}/{y}.png';
  const OPENTOPO = 'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png';
  const USGS_TOPO = 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}';
  const USGS_HILL = 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSShadedReliefOnly/MapServer/tile/{z}/{y}/{x}';
  const ESRI_HILL = 'https://server.arcgisonline.com/ArcGIS/rest/services/Elevation/World_Hillshade/MapServer/tile/{z}/{y}/{x}';

  let plotsFc = null, parcelsFc = null, loadPromise = null;
  let map = null, currentId = null, pinMode = false, pinSeq = 1;
  let plotLayer = null, neighborLayer = null, pinLayer = null, slopeLayer = null;
  let baseLayer = null, fittedZoom = 14, japan = false;
  let notesCache = null;
  let syncPush = null;

  function loadNotes() {
    if (notesCache) return notesCache;
    try { notesCache = JSON.parse(localStorage.getItem(NOTES_KEY) || '{}') || {}; }
    catch (e) { notesCache = {}; }
    return notesCache;
  }
  function saveNotes() {
    try { localStorage.setItem(NOTES_KEY, JSON.stringify(loadNotes())); } catch (e) {}
  }
  function plotRecord(id) {
    const all = loadNotes();
    if (!all[id]) all[id] = { note: '', pins: [], ts: 0 };
    if (!Array.isArray(all[id].pins)) all[id].pins = [];
    return all[id];
  }
  function plotId(row) {
    return (row && (row.snowrecon_id || row.code)) || '';
  }
  function badge(id) {
    const rec = loadNotes()[id];
    if (!rec) return { pins: 0, note: false, total: 0 };
    const pins = (rec.pins || []).length;
    const note = !!(rec.note && String(rec.note).trim());
    return { pins, note, total: pins + (note ? 1 : 0) };
  }
  function touch(id) {
    const rec = plotRecord(id);
    rec.ts = Date.now();
    saveNotes();
    if (syncPush) try { syncPush(id, rec); } catch (e) {}
    return rec;
  }

  function walkCoords(coords, fn) {
    if (!coords) return;
    if (typeof coords[0] === 'number') { fn(coords[0], coords[1]); return; }
    for (let i = 0; i < coords.length; i++) walkCoords(coords[i], fn);
  }
  function geomBBox(geom) {
    let minX = 180, minY = 90, maxX = -180, maxY = -90, n = 0;
    if (!geom) return null;
    walkCoords(geom.coordinates, (x, y) => {
      n++;
      if (x < minX) minX = x; if (x > maxX) maxX = x;
      if (y < minY) minY = y; if (y > maxY) maxY = y;
    });
    return n ? { minX, minY, maxX, maxY } : null;
  }
  function nearBox(box, lon, lat, pad) {
    if (!box) return false;
    return !(box.maxX < lon - pad || box.minX > lon + pad || box.maxY < lat - pad || box.minY > lat + pad);
  }

  function load() {
    if (loadPromise) return loadPromise;
    loadPromise = Promise.all([
      fetch('snowrecon_plots.geojson', { cache: 'no-cache' }).then(r => r.ok ? r.json() : { features: [] }).catch(() => ({ features: [] })),
      fetch('snowrecon_parcels.geojson', { cache: 'no-cache' }).then(r => r.ok ? r.json() : { features: [] }).catch(() => ({ features: [] }))
    ]).then(([plots, parcels]) => {
      plotsFc = plots && plots.features ? plots : { features: [] };
      parcelsFc = parcels && parcels.features ? parcels : { features: [] };
      return true;
    });
    return loadPromise;
  }

  function findPlot(id) {
    if (!plotsFc || !id) return null;
    return (plotsFc.features || []).find(ft => ft.properties && ft.properties.id === id) || null;
  }

  function satelliteLayer(isJapan) {
    if (isJapan) {
      return L.layerGroup([
        L.tileLayer(ESRI_SAT, { attribution: 'Esri World Imagery', maxZoom: 19 }),
        L.tileLayer(GSI_PHOTO, { attribution: 'GSI seamlessphoto', maxZoom: 18 })
      ]);
    }
    return L.tileLayer(ESRI_SAT, { attribution: 'Esri World Imagery', maxZoom: 19 });
  }
  function topoLayer(isJapan) {
    if (isJapan) return L.tileLayer(GSI_STD, { attribution: 'GSI std', maxZoom: 18 });
    return L.layerGroup([
      L.tileLayer(OPENTOPO, { attribution: '© OpenTopoMap', maxZoom: 17, subdomains: 'abc' }),
      L.tileLayer(USGS_TOPO, { attribution: 'USGS Topo', maxZoom: 16, opacity: 0.85 })
    ]);
  }
  function makeSlope(isJapan) {
    if (isJapan) {
      return L.tileLayer(GSI_SLOPE, { attribution: 'GSI slope', maxZoom: 15, opacity: 0.55 });
    }
    return L.layerGroup([
      L.tileLayer(ESRI_HILL, { attribution: 'Esri hillshade', maxZoom: 16, opacity: 0.45 }),
      L.tileLayer(USGS_HILL, { attribution: 'USGS hillshade', maxZoom: 16, opacity: 0.35 })
    ]);
  }

  function setBase(kind) {
    if (!map) return;
    if (baseLayer) map.removeLayer(baseLayer);
    baseLayer = kind === 'topo' ? topoLayer(japan) : satelliteLayer(japan);
    baseLayer.addTo(map);
    if (slopeLayer && map.hasLayer(slopeLayer)) slopeLayer.bringToFront();
    if (neighborLayer) neighborLayer.bringToFront();
    if (plotLayer) plotLayer.bringToFront();
    const satBtn = document.getElementById('snowSat');
    const topoBtn = document.getElementById('snowTopo');
    if (satBtn) satBtn.classList.toggle('on', kind !== 'topo');
    if (topoBtn) topoBtn.classList.toggle('on', kind === 'topo');
  }

  function numberedIcon(n) {
    return L.divIcon({
      className: 'snow-pin',
      html: '<span><b>' + n + '</b></span>',
      iconSize: [28, 28],
      iconAnchor: [14, 28],
      popupAnchor: [0, -26]
    });
  }

  function pinPopupHtml(pin, editing) {
    const text = (pin.text || '').replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
    if (editing || !pin.text) {
      return '<div class="snow-pin-pop"><div class="snow-pin-n">Pin ' + pin.n + '</div>' +
        '<textarea class="snow-pin-input" rows="3" placeholder="Comment on this spot">' + text + '</textarea>' +
        '<div class="snow-pin-btns"><button type="button" class="btn snow-pin-save">Save</button>' +
        '<button type="button" class="btn snow-pin-del">Delete</button></div></div>';
    }
    return '<div class="snow-pin-pop"><div class="snow-pin-n">Pin ' + pin.n + '</div>' +
      '<div class="snow-pin-text">' + text + '</div>' +
      '<div class="snow-pin-btns"><button type="button" class="btn snow-pin-edit">Edit</button>' +
      '<button type="button" class="btn snow-pin-del">Delete</button></div></div>';
  }

  function bindPinPopup(marker, pin) {
    marker.bindPopup(pinPopupHtml(pin, !pin.text), { closeOnClick: false, autoPan: true, maxWidth: 260 });
    marker.on('popupopen', () => {
      const pop = marker.getPopup();
      const root = pop && pop.getElement();
      if (!root) return;
      const saveBtn = root.querySelector('.snow-pin-save');
      const editBtn = root.querySelector('.snow-pin-edit');
      const delBtn = root.querySelector('.snow-pin-del');
      const input = root.querySelector('.snow-pin-input');
      if (input) setTimeout(() => input.focus(), 30);
      if (saveBtn) saveBtn.onclick = ev => {
        ev.preventDefault(); ev.stopPropagation();
        const rec = plotRecord(currentId);
        const p = rec.pins.find(x => x.id === pin.id);
        if (p) p.text = (input && input.value || '').trim();
        touch(currentId);
        marker.setPopupContent(pinPopupHtml(p || pin, false));
        marker.openPopup();
        refreshBadge();
      };
      if (editBtn) editBtn.onclick = ev => {
        ev.preventDefault(); ev.stopPropagation();
        marker.setPopupContent(pinPopupHtml(pin, true));
        marker.openPopup();
      };
      if (delBtn) delBtn.onclick = ev => {
        ev.preventDefault(); ev.stopPropagation();
        const rec = plotRecord(currentId);
        rec.pins = rec.pins.filter(x => x.id !== pin.id);
        rec.pins.forEach((p, i) => { p.n = i + 1; });
        touch(currentId);
        drawPins();
        refreshBadge();
      };
    });
  }

  function drawPins() {
    if (!map) return;
    if (pinLayer) { map.removeLayer(pinLayer); pinLayer = null; }
    pinLayer = L.featureGroup().addTo(map);
    const rec = plotRecord(currentId);
    pinSeq = 1;
    rec.pins.forEach(pin => {
      pin.n = pin.n || pinSeq;
      pinSeq = Math.max(pinSeq, pin.n + 1);
      const m = L.marker([pin.lat, pin.lon], { icon: numberedIcon(pin.n), keyboard: true, riseOnHover: true });
      bindPinPopup(m, pin);
      pinLayer.addLayer(m);
    });
  }

  function refreshBadge() {
    const el = document.getElementById('snowNoteBadge');
    if (!el || !currentId) return;
    const b = badge(currentId);
    el.hidden = !b.total;
    el.textContent = (b.note ? 'Note' : '') + (b.note && b.pins ? ' · ' : '') + (b.pins ? (b.pins + ' pin' + (b.pins === 1 ? '' : 's')) : '');
  }

  function fitPlot() {
    if (!map) return;
    const ft = findPlot(currentId);
    if (ft && plotLayer) {
      try {
        map.fitBounds(plotLayer.getBounds().pad(0.35), { maxZoom: 16, animate: false });
        fittedZoom = map.getZoom();
        return;
      } catch (e) {}
    }
    const row = map._snowRow;
    if (row && row.lat != null) {
      map.setView([row.lat, row.lon], 14, { animate: false });
      fittedZoom = 14;
    }
  }
  function fitRegion() {
    if (!map) return;
    const z = Math.max(3, (fittedZoom || map.getZoom()) - 4);
    map.setZoom(z);
  }

  function setPinMode(on) {
    pinMode = !!on;
    const btn = document.getElementById('snowPinBtn');
    if (btn) {
      btn.classList.toggle('on', pinMode);
      btn.setAttribute('aria-pressed', pinMode ? 'true' : 'false');
      btn.textContent = pinMode ? 'Click map to pin' : 'Add comment pin';
    }
    if (map) map.getContainer().style.cursor = pinMode ? 'crosshair' : '';
  }

  function dropPin(latlng) {
    const rec = plotRecord(currentId);
    const pin = {
      id: 'p' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
      n: rec.pins.length + 1,
      lat: +latlng.lat.toFixed(6),
      lon: +latlng.lng.toFixed(6),
      text: '',
      ts: Date.now()
    };
    rec.pins.push(pin);
    touch(currentId);
    drawPins();
    refreshBadge();
    pinLayer.eachLayer(m => {
      const ll = m.getLatLng();
      if (Math.abs(ll.lat - pin.lat) < 1e-9 && Math.abs(ll.lng - pin.lon) < 1e-9) m.openPopup();
    });
    setPinMode(false);
  }

  function addNeighbors(row) {
    if (!map) return;
    if (neighborLayer) { map.removeLayer(neighborLayer); neighborLayer = null; }
    neighborLayer = L.featureGroup().addTo(map);
    const lat = row.lat, lon = row.lon;
    const pad = 0.18;
    const current = currentId;
    (plotsFc.features || []).forEach(ft => {
      const id = ft.properties && ft.properties.id;
      if (!id || id === current) return;
      const box = geomBBox(ft.geometry);
      if (!nearBox(box, lon, lat, pad)) return;
      const layer = L.geoJSON(ft, {
        style: { color: '#ffffff', weight: 1.4, opacity: 0.9, fillColor: '#ffffff', fillOpacity: 0.04 },
        onEachFeature: (f, lyr) => {
          const label = (f.properties && (f.properties.label || f.properties.id)) || '';
          lyr.bindTooltip(label, { sticky: true, direction: 'top' });
          lyr.bindPopup('<b>' + label + '</b>');
        }
      });
      neighborLayer.addLayer(layer);
    });
    (parcelsFc.features || []).forEach(ft => {
      const box = geomBBox(ft.geometry);
      if (!nearBox(box, lon, lat, pad)) return;
      const layer = L.geoJSON(ft, {
        style: { color: '#f8fafc', weight: 1, opacity: 0.75, fill: false },
        onEachFeature: (f, lyr) => {
          const label = (f.properties && (f.properties.label || f.properties.chiban || f.properties.code)) || 'parcel';
          lyr.bindTooltip(label, { sticky: true, direction: 'top' });
        }
      });
      neighborLayer.addLayer(layer);
    });
  }

  function addCurrentPlot(row) {
    if (plotLayer) { map.removeLayer(plotLayer); plotLayer = null; }
    const ft = findPlot(currentId);
    if (ft) {
      plotLayer = L.geoJSON(ft, {
        style: { color: '#22d3ee', weight: 3, opacity: 1, fillColor: '#facc15', fillOpacity: 0.22 }
      }).addTo(map);
      plotLayer.bindTooltip(currentId, { permanent: false, direction: 'top' });
    } else if (row.lat != null && row.lon != null) {
      plotLayer = L.featureGroup([
        L.marker([row.lat, row.lon]).bindTooltip(currentId || 'plot')
      ]).addTo(map);
    }
  }

  function bindToolbar() {
    const sat = document.getElementById('snowSat');
    const topo = document.getElementById('snowTopo');
    const slope = document.getElementById('snowSlope');
    const fit = document.getElementById('snowFit');
    const region = document.getElementById('snowRegion');
    const full = document.getElementById('snowFullMap');
    const pinBtn = document.getElementById('snowPinBtn');
    const notes = document.getElementById('snowNotes');
    const exp = document.getElementById('snowExport');
    if (sat) sat.onclick = () => setBase('sat');
    if (topo) topo.onclick = () => setBase('topo');
    if (slope) slope.onclick = () => {
      if (!map) return;
      if (!slopeLayer) slopeLayer = makeSlope(japan);
      if (map.hasLayer(slopeLayer)) { map.removeLayer(slopeLayer); slope.classList.remove('on'); }
      else { slopeLayer.addTo(map); slope.classList.add('on'); }
    };
    if (fit) fit.onclick = fitPlot;
    if (region) region.onclick = fitRegion;
    if (full) full.onclick = () => {
      const wrap = document.getElementById('snowMapStage') || document.getElementById('snowMapWrap');
      if (!wrap) return;
      const on = wrap.classList.toggle('full');
      full.textContent = on ? 'Exit full screen' : 'Full screen';
      setTimeout(() => { try { map.invalidateSize(); } catch (e) {} }, 60);
    };
    if (pinBtn) pinBtn.onclick = () => setPinMode(!pinMode);
    if (notes) {
      notes.value = plotRecord(currentId).note || '';
      let t = null;
      notes.oninput = () => {
        clearTimeout(t);
        t = setTimeout(() => {
          plotRecord(currentId).note = notes.value;
          touch(currentId);
          refreshBadge();
        }, 200);
      };
    }
    if (exp) exp.onclick = () => exportNotes(exp);
    setPinMode(false);
    refreshBadge();
  }

  function exportNotes(btn) {
    const payload = {
      exported_at: new Date().toISOString(),
      plots: loadNotes()
    };
    const text = JSON.stringify(payload, null, 2);
    const done = () => { if (btn) { const old = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = old; }, 1200); } };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
    } else fallbackCopy(text, done);
  }
  function fallbackCopy(text, done) {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); done(); } catch (e) { prompt('Copy notes & pins JSON', text); }
    ta.remove();
  }

  function unmount() {
    setPinMode(false);
    if (map) {
      try { map.remove(); } catch (e) {}
    }
    map = null; plotLayer = null; neighborLayer = null; pinLayer = null;
    slopeLayer = null; baseLayer = null; currentId = null;
    const wrap = document.getElementById('snowMapStage') || document.getElementById('snowMapWrap');
    if (wrap) wrap.classList.remove('full');
  }

  async function mount(row) {
    unmount();
    const el = document.getElementById('snowMap');
    if (!el || !row) return;
    currentId = plotId(row);
    japan = row.cf === 'Japan' || (row.lat != null && row.lat > 20 && row.lon > 120 && row.lon < 150);
    await load();
    map = L.map(el, {
      zoomControl: true,
      scrollWheelZoom: true,
      touchZoom: true,
      doubleClickZoom: true,
      boxZoom: true,
      attributionControl: true
    });
    map._snowRow = row;
    setBase('sat');
    addNeighbors(row);
    addCurrentPlot(row);
    drawPins();
    fitPlot();
    map.on('click', e => {
      if (!pinMode) return;
      dropPin(e.latlng);
    });
    bindToolbar();
    setTimeout(() => { try { map.invalidateSize(); fitPlot(); } catch (e) {} }, 80);
  }

  function applyRemote(remote) {
    if (!remote || typeof remote !== 'object') return;
    const all = loadNotes();
    Object.keys(remote).forEach(id => {
      const v = remote[id];
      if (!v) return;
      const local = all[id];
      if (!local || (v.ts || 0) >= (local.ts || 0)) {
        all[id] = { note: v.note || '', pins: Array.isArray(v.pins) ? v.pins : [], ts: v.ts || 0 };
      }
    });
    saveNotes();
    if (map && currentId) {
      const notes = document.getElementById('snowNotes');
      if (notes && document.activeElement !== notes) notes.value = plotRecord(currentId).note || '';
      drawPins();
      refreshBadge();
    }
  }

  function setSync(pushFn) { syncPush = pushFn; }

  function exportObject() {
    return { exported_at: new Date().toISOString(), plots: loadNotes() };
  }

  global.SnowReconMap = {
    load, mount, unmount, plotId, badge, loadNotes, applyRemote, setSync, exportObject, NOTES_KEY
  };
})(window);
