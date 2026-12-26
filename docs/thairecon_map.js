// Separate from Plot Swipe so exploring a listing never records a swipe.
(() => {
  const route = () => /^#thairecon(?:=([^&?]*))?$/i.exec(location.hash);
  const direct = !!route();
  window.ThaiRecon = { direct };
  const groups = { featured: 'Featured', millionaires_mile: "Millionaire’s Mile", other: 'Other plots' };
  const precision = {
    dol_landsmaps_parcel: 'DOL LandsMaps parcel location',
    listing_pin: 'Listing pin · parcel unconfirmed',
    listing_or_estate_pin: 'Listing or estate-level pin',
    estate_exact: 'Estate-level pin',
    estate_headland: 'Approximate · estate headland',
    listing_exact: 'Exact listing pin',
    nearby_approx: 'Approximate · nearby location',
    estate_approx: 'Approximate · estate-level pin'
  };
  const verdict = {
    cliff_edge: 'Direct cliff-edge / waterfront',
    road_setback: 'Road setback · NOT direct beachfront',
    road_or_buffer_setback: 'Road or buffer setback',
    unverified: 'Waterfront unverified'
  };
  const verdictLabel = key => Object.hasOwn(verdict, key) ? verdict[key] : verdict.unverified;
  const root = document.createElement('dialog');
  root.id = 'thaiRecon';
  root.setAttribute('aria-label', 'Thai Recon');
  root.innerHTML = `
    <div class="tr-bar">
      <a href="#" id="trExit">← Listings</a><strong>Thai Recon</strong>
      <button class="btn" id="trFit">Fit plot</button>
      <button class="btn" id="trAll">Show all Thailand</button>
      <button class="btn" id="trFull">Full screen</button>
    </div>
    <div class="tr-layout">
      <div id="trMap" aria-label="Thai plot map"></div>
      <section>
        <div class="tr-nav">
          <button class="btn" id="trPrev">← Prev</button>
          <span id="trCount"></span>
          <button class="btn primary" id="trNext">Next →</button>
        </div>
        <article aria-live="polite">Loading plots…</article>
        <div class="tr-filter"><strong>Plot list</strong><select aria-label="Filter plot list by region"></select></div>
        <div id="trList"></div>
      </section>
    </div>`;
  document.body.append(root);
  const $ = selector => root.querySelector(selector);
  const list = $('#trList'), filter = $('select'), card = $('article');
  let map, plots, selected, loading;

  function element(tag, text, className = '') {
    const el = document.createElement(tag);
    el.textContent = text;
    el.className = className;
    return el;
  }

  function link(label, url) {
    const a = element('a', label + ' ↗');
    if (/^https?:\/\//i.test(url)) a.href = url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  function renderCard(p) {
    const number = value => value?.toLocaleString('en-US') ?? '—';
    const facts = element('dl', '');
    function row(label, value) {
      facts.append(element('dt', label), element('dd', value));
    }
    row('Size', `${number(p.rai)} rai / ${number(p.area_sqm)} sqm`);
    row('Asking price', `${number(p.ask_thb)} THB`);
    if (p.ask_usd != null) row('USD equivalent', number(p.ask_usd) + ' USD');
    row('Unit price', number(p.price_per_sqm_thb) + ' THB/sqm');
    if (p.treasury_thb_per_sq_wah != null) row('Treasury rate', number(p.treasury_thb_per_sq_wah) + ' THB/sq wah');
    if (p.treasury_total_thb != null) row('Treasury total', number(p.treasury_total_thb) + ' THB');
    if (p.ask_to_treasury_multiple != null) row('Ask / Treasury', number(p.ask_to_treasury_multiple) + '×');
    if (p.competing_price_thb != null) row('Competing ask', number(p.competing_price_thb) + ' THB');
    card.replaceChildren(
      element('small', [p.code, p.kind, groups[p.group]].join(' · ')),
      element('h2', p.title), element('div', [p.area, p.region].filter(Boolean).join(', ')),
      element('strong', verdictLabel(p.waterfront_verdict), p.waterfront_verdict),
      element('p', p.waterfront_status), facts
    );
    for (const note of [p.price_note, p.area_note, p.competing_price_note]) if (note) card.append(element('p', note));
    if (p.competing_price_url) card.append(link('Competing listing', p.competing_price_url));
    card.append(element('p', precision[p.coord_precision] || p.coord_precision, 'tr-pin-note'));
    if (p.boundary_note) card.append(element('p', p.boundary_note));
    if (p.screening_note) card.append(element('p', p.screening_note));
    if (p.listing_url) card.append(link('Open listing', p.listing_url));
  }

  function renderList() {
    list.replaceChildren();
    for (const [key, label] of Object.entries(groups)) {
      const rows = plots.filter(({p}) => p.group === key && (!filter.value || p.region === filter.value));
      if (!rows.length) continue;
      list.append(element('h3', label + ' · ' + rows.length));
      for (const plot of rows) {
        const button = element('button', plot.p.title);
        button.append(element('span', plot.p.code + ' · ' + plot.p.region));
        button.onclick = () => select(plot);
        if (plot === selected) button.setAttribute('aria-current', 'true');
        list.append(button);
      }
    }
    const current = list.querySelector('[aria-current]');
    if (current) list.scrollTop = Math.max(0, current.offsetTop - 36);
  }

  function highlight(plot, active) {
    plot.marker.getElement().classList.toggle('tr-active', active);
    plot.marker.setZIndexOffset(active ? 10000 : 0);
    plot.outline?.setStyle({color: active ? '#ffcc52' : '#56e3da', weight: active ? 4 : 2});
  }

  function select(plot, updateHash = true) {
    if (!plot) return;
    const { p, marker, outline } = plot;
    if (!selected) map.setView(marker.getLatLng(), 17);
    if (selected) {
      selected.marker.unbindTooltip();
      highlight(selected, false);
    }
    selected = plot;
    if (updateHash) history.replaceState(null, '', '#thairecon=' + p.code);
    highlight(plot, true);
    if (filter.value && filter.value !== p.region) filter.value = '';
    renderCard(p);
    renderList();
    $('.tr-layout > section').scrollTop = 0;
    $('#trCount').textContent = (plots.indexOf(plot) + 1) + ' / ' + plots.length;
    map.stop();
    const options = { duration: 0.85, padding: [50, 72], maxZoom: 19 };
    if (outline) map.flyToBounds(outline.getBounds(), options);
    else map.flyTo(marker.getLatLng(), 17, options);
    const label = element('div', p.code);
    label.append(element('div', verdictLabel(p.waterfront_verdict), p.waterfront_verdict));
    const compact = map.getSize().y < 370;
    marker.bindTooltip(label, {
      permanent:true, direction:compact ? 'bottom' : 'top',
      offset:[0, compact ? 14 : -14], className:'tr-label'
    });
  }

  function step(delta) {
    if (selected) select(plots[(plots.indexOf(selected) + delta + plots.length) % plots.length]);
  }

  function initialize(features) {
    map = L.map($('#trMap'), {maxZoom:21, keyboard:false});
    const base = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
    const tiles = '/MapServer/tile/{z}/{y}/{x}';
    // Esri can return a grey placeholder with HTTP 200 at z19 in Thailand.
    const imagery = () => L.tileLayer(base + 'World_Imagery' + tiles, {
      attribution:'Esri World Imagery', maxNativeZoom:18, maxZoom:21
    });
    const satellite = imagery().addTo(map);
    const hybridImage = imagery();
    const labels = L.tileLayer(base + 'Reference/World_Boundaries_and_Places' + tiles, {
      attribution:'Esri Reference', maxNativeZoom:18, maxZoom:21, zIndex:3
    });
    const transportation = L.tileLayer(base + 'Reference/World_Transportation' + tiles, {
      attribution:'Esri Transportation', maxNativeZoom:18, maxZoom:21, zIndex:2
    });
    const hybrid = L.layerGroup([hybridImage, transportation, labels]);
    const roads = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', maxNativeZoom:19, maxZoom:21
    });
    L.control.layers({Satellite:satellite, Hybrid:hybrid, Roads:roads}, {}, {collapsed:false, autoZIndex:false}).addTo(map);
    L.control.scale({imperial:false}).addTo(map);
    let fallbackUsed = false;
    for (const [layer, active, fallback] of [
      [satellite, satellite, roads], [roads, roads, satellite],
      [hybridImage, hybrid, roads], [labels, hybrid, satellite],
      [transportation, hybrid, satellite]
    ]) {
      let errors = 0;
      layer.on('tileload', () => errors = 0);
      layer.on('tileerror', () => {
        if (++errors === 4 && !fallbackUsed && map.hasLayer(active)) {
          fallbackUsed = true;
          map.removeLayer(active);
          fallback.addTo(map);
        }
      });
    }
    plots = features.map(feature => {
      const p = feature.properties;
      const outline = feature.geometry.type === 'Point' ? null :
        L.geoJSON(feature, {style:{color:'#56e3da',weight:2}}).addTo(map);
      const center = outline ? outline.getBounds().getCenter() : L.GeoJSON.coordsToLatLng(feature.geometry.coordinates);
      const marker = L.marker(center, {
        title: p.code + ' · ' + p.title, keyboard:false,
        icon:L.divIcon({className:'tr-pin', iconSize:[16,16]})
      }).addTo(map);
      const plot = { p, marker, outline };
      marker.on('click', () => select(plot));
      outline?.on('click', () => select(plot));
      return plot;
    });
    filter.add(new Option('All regions', ''));
    for (const region of [...new Set(plots.map(({p}) => p.region))].sort()) filter.add(new Option(region, region));
    filter.onchange = renderList;
    $('#trPrev').onclick = () => step(-1);
    $('#trNext').onclick = () => step(1);
    $('#trFit').onclick = () => select(selected);
    $('#trAll').onclick = () => {
      selected.marker.unbindTooltip();
      map.stop().flyToBounds(L.featureGroup(plots.map(plot => plot.outline || plot.marker)).getBounds(),
        {padding:[45,45], duration:1});
    };
    new ResizeObserver(() => map.invalidateSize()).observe($('#trMap'));
  }

  function fullscreen(on) {
    root.classList.toggle('tr-full', on);
    $('#trFull').textContent = on ? 'Exit full screen' : 'Full screen';
    map?.invalidateSize();
  }
  $('#trFull').onclick = () => fullscreen(!root.classList.contains('tr-full'));
  root.oncancel = event => {
    event.preventDefault();
    if (root.classList.contains('tr-full')) fullscreen(false);
    else $('#trExit').click();
  };
  window.addEventListener('keydown', event => {
    if (!root.open) return;
    event.stopPropagation();
    if (event.target === filter || event.altKey || event.metaKey || event.ctrlKey) return;
    if (['ArrowLeft','ArrowRight'].includes(event.key)) {
      event.preventDefault();
      step(event.key === 'ArrowLeft' ? -1 : 1);
    }
  }, true);

  async function syncRoute() {
    if (!route()) {
      if (direct) location.reload();
      else if (root.open) {
        root.close();
        fullscreen(false);
      }
      return;
    }
    if (!root.open) {
      root.showModal();
      $('#trExit').blur();
    }
    try {
      loading ||= fetch('thairecon_plots.geojson').then(response => {
        if (!response.ok) throw Error(response.status);
        return response.json();
      });
      const data = await loading;
      if (!root.open) return;
      if (!map) initialize(data.features);
      map.invalidateSize();
      select(plots.find(({p}) => p.code === route()?.[1]) || plots[0], false);
    } catch (error) {
      loading = null;
      card.textContent = 'Could not load Thai Recon. Reload to retry.';
      console.error(error);
    }
  }
  window.addEventListener('hashchange', syncRoute);
  if (direct) syncRoute();
})();
