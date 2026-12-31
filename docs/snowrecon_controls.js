// The control rails sit outside Leaflet's gesture surface, even in full screen.
window.SnowControls = (() => {
  const sources = {
    parks: [
      {label:'National Park (NPS)', color:'#60f387',
       url:'https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2'},
      {label:'National Forest (USFS proclaimed)', color:'#b9ed62', simplify:false,
       url:'https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/EDW_ProclaimedForestBoundaries_v1/FeatureServer/0'}
    ],
    stateLand: [
      {label:'State-owned · PAD-US 4.1 fee lands', color:'#e597ff', where:"Own_Type='STAT'",
       url:'https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Fee_Managers_PADUS/FeatureServer/0'}
    ],
    japan: [{kinds:[
      {label:'国立公園 · MLIT A10 2010', color:'#60f387'},
      {label:'国定公園 · MLIT A10 2010', color:'#ffad66'}
    ]}]
  };

  let japanParks;
  async function boundaries(source, target, bounds, signal) {
    if (!source.url) {
      if (japanParks) return japanParks;
      const response = await fetch('parcel_context/parks-jp.geojson.gz', {signal});
      if (!response.ok) throw Error('MLIT unavailable');
      const bytes = new Uint8Array(await response.arrayBuffer());
      const stream = new Blob([bytes]).stream();
      const data = await new Response(bytes[0] === 31 && bytes[1] === 139
        ? stream.pipeThrough(new DecompressionStream('gzip')) : stream).json();
      if (!data.features?.length) throw Error('Empty park archive');
      return japanParks = data;
    }
    const params = new URLSearchParams({
      geometry:bounds.toBBoxString(), geometryType:'esriGeometryEnvelope',
      inSR:4326, outSR:4326, spatialRel:'esriSpatialRelIntersects',
      where:source.where || '1=1', outFields:'OBJECTID', returnGeometry:true, f:'geojson'
    });
    // ArcGIS can return null USFS polygons when generalization is requested.
    if (source.simplify !== false) params.set('maxAllowableOffset', 180 / (256 * 2 ** target.getZoom()));
    const response = await fetch(source.url+'/query?'+params, {signal});
    const data = await response.json();
    if (!response.ok || !Array.isArray(data.features) || data.exceededTransferLimit ||
        data.properties?.exceededTransferLimit || data.features.some(f => !f.geometry)) throw Error('Incomplete boundaries');
    return data;
  }

  // Each source keeps its last successful layer and the envelope it covers.
  // Leave that layer on the map until its replacement is ready.
  function boundaryLayer(target, source, key, legend, dashed) {
    const symbols = source.kinds || [source];
    const notes = symbols.map(symbol => {
      const item = document.createElement('span');
      item.className = 'snow-symbol land-symbol';
      item.style.setProperty('--land-color', symbol.color);
      if (dashed) item.classList.add('dashed');
      legend.append(item);
      return item;
    });
    function status(suffix) {
      notes.forEach((item,i) => item.textContent = symbols[i].label + suffix);
    }
    let enabled, layer, coverage, pending, request, timer;
    function cancel() {
      clearTimeout(timer);
      request?.abort();
      pending = null;
    }
    async function load(bounds) {
      request = new AbortController();
      const {signal} = request;
      status(' · loading');
      try {
        const data = await boundaries(source, target, bounds, AbortSignal.any([signal, AbortSignal.timeout(15000)]));
        if (signal.aborted) return;
        const filter = source.kinds ? ({bbox:[w,s,e,n]}) =>
          bounds.intersects([[s-.25,w-.25],[n+.25,e+.25]]) : undefined;
        const next = L.geoJSON(data, {pane:'landBoundaries', interactive:false, filter,
          style:feature => ({
            className:'land-'+key, weight:2.5, fillOpacity:.14, dashArray:dashed ? '7 4' : null,
            color:source.kinds ? symbols[Number(feature.properties.kind)-1].color : source.color
          })});
        next.addTo(target);
        layer?.remove();
        layer = next;
        coverage = bounds;
        status('');
      } catch {
        if (!signal.aborted) status(' · unavailable');
      } finally {
        if (!signal.aborted) pending = null;
      }
    }
    function refresh(immediate) {
      if (!enabled) return;
      const view = target.getBounds();
      if (coverage?.contains(view)) {
        cancel();
        status('');
        return;
      }
      if (pending?.contains(view)) return;
      cancel();
      const bounds = pending = view.pad(.75);
      if (immediate) load(bounds);
      else timer = setTimeout(() => load(bounds), 180);
    }
    target.on('moveend', () => refresh(false));
    target.once('unload', cancel);
    return on => {
      if (enabled === on) return;
      enabled = on;
      notes.forEach(item => item.hidden = !on);
      if (on) {
        layer?.addTo(target);
        refresh(true);
      } else {
        cancel();
        layer?.remove();
      }
    };
  }

  // A restored preference must not start network requests on page load.
  let activated = false;
  function landControls(target, stage, legend, japan, honshu = false) {
    const api = window.SnowReconMap;
    const quick = stage.querySelector('.map-quick');
    const pane = target.createPane('landBoundaries');
    pane.style.zIndex = 380;
    pane.style.pointerEvents = 'none';
    const updates = [];
    for (const [key,label] of [['parks','National parks'],['stateLand','State land']]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'btn';
      button.dataset.land = key;
      button.textContent = label;
      quick.append(button);
      if (japan && key === 'stateLand') {
        button.disabled = true;
        button.title = honshu ? 'Prefectural forest' : 'Hokkaido prefectural forest';
        button.innerHTML = '<span>State land · '+(honshu ? '県有林' : '道有林')+'<small>not available here</small></span>';
        continue;
      }
      const entries = japan ? sources.japan : sources[key];
      const layers = entries.map((source,i) => boundaryLayer(target, source, key, legend, i > 0));
      function update() {
        const on = api.readLayers('')[key];
        button.setAttribute('aria-pressed', String(on));
        for (const show of layers) show(on && activated);
      }
      button.onclick = () => {
        api.toggleLand(key);
        update();
      };
      updates.push(update);
    }
    const sync = () => updates.forEach(update => update());
    stage.addEventListener('snow-layers-changed', sync);
    function activate() {
      activated = true;
      sync();
    }
    stage.addEventListener('click', activate, {once:true});
    target.once('dragstart', activate);
    stage.addEventListener('wheel', activate, {once:true, passive:true});
    sync();
  }

  function theme(stage, state) {
    if (!stage) return;
    stage.dataset.background = state.base;
    const wasVisible = !stage.classList.contains('hide-parcels');
    stage.classList.toggle('hide-parcels', !state.parcels);
    if (wasVisible !== state.parcels) stage.dispatchEvent(new Event('parcel-visibility'));
    stage.querySelector('#snowParcels')?.setAttribute('aria-pressed', String(state.parcels));
  }

  function sheet(stage, target) {
    const panel = stage.querySelector('.map-sheet');
    const opener = stage.querySelector('[aria-expanded]');
    const full = stage.querySelector('.map-expand, #snowFullMap');
    function resize() {
      requestAnimationFrame(() => {
        if (!stage.isConnected) return;
        target.invalidateSize({animate:false});
        if (!stage.classList.contains('full')) {
          const last = panel.hidden ? full : panel;
          let body = stage.closest('.snow-body, #snowrecon-discretion');
          if (body && getComputedStyle(body).overflowY === 'visible') body = body.closest('.triage-card');
          if (body) {
            const footer = stage.closest('.triage-card')?.querySelector('.snow-actions');
            const bottom = Math.min(body.getBoundingClientRect().bottom, footer?.getBoundingClientRect().top ?? innerHeight);
            const delta = Math.min(last.getBoundingClientRect().bottom - bottom + 6,
              stage.getBoundingClientRect().top - body.getBoundingClientRect().top);
            if (delta > 0) body.scrollTop += delta;
          }
        }
      });
    }
    function toggle(open) {
      panel.hidden = !open;
      opener.setAttribute('aria-expanded', String(open));
      resize();
    }
    opener.onclick = () => toggle(panel.hidden);
    panel.querySelector('.map-close, #snowLayerDone').onclick = () => toggle(false);
    panel.onkeydown = e => e.stopPropagation();
    full.onclick = () => {
      const on = stage.classList.toggle('full');
      full.textContent = on ? 'Exit' : 'Full screen';
      full.setAttribute('aria-label', on ? 'Exit full screen' : 'Full screen');
      resize();
    };
  }

  // Read-only evidence and discretion views share the Swipe layer preferences.
  function preview(target, photo, topo, slope, parcels, fit, keys) {
    const api = window.SnowReconMap;
    const el = target.getContainer();
    const stage = document.createElement('div');
    stage.className = 'map-deck map-review';
    el.before(stage);
    stage.innerHTML = `
      <div class="map-quick">
        <div class="map-bases" role="group" aria-label="Map background">
          <button data-base="sat">Satellite</button><button data-base="topo">Topo</button>
        </div>
        <button data-layer="slope">Steepness</button><button data-layer="parcels" title="Other cadastral plots">Other plots</button>
      </div>
      <div class="snow-toolbar">
        <button aria-expanded="false">More layers</button><button class="map-fit">Fit</button>
        <button class="map-expand">Full screen</button>
      </div>
      <section class="map-sheet" hidden>
        <header><strong>Map layers</strong><button class="map-close">Close</button></header>
      </section>`;
    stage.querySelector('.snow-toolbar').before(el);
    const panel = stage.querySelector('.map-sheet');
    if (keys) {
      panel.append(keys);
    } else {
      const point = target.getCenter();
      const region = document.createElement('button');
      region.textContent = 'Region';
      region.onclick = () => target.setView(point, 10);
      panel.append(region);
    }
    const legend = document.createElement('small');
    legend.className = 'snow-key land-legend';
    stage.append(legend);
    landControls(target, stage, legend, true);
    let state = api.readLayers();
    const buttons = stage.querySelectorAll('.map-quick button:not([data-land])');
    function render() {
      theme(stage, state);
      if (state.parcels) target.fire("showparcels");
      const steep = state.layers.includes('slope');
      for (const [layer,on] of [[photo,state.base==='sat'],[topo,state.base==='topo'],[slope,steep],[parcels,state.parcels]]) {
        if (on) layer.addTo(target);
        else target.removeLayer(layer);
      }
      for (const b of buttons) {
        const on = b.dataset.base ? b.dataset.base===state.base : b.dataset.layer==='slope' ? steep : state.parcels;
        b.setAttribute('aria-pressed', String(on));
      }
    }
    for (const b of buttons) b.onclick = () => {
      // Route evidence also writes layer preferences while this view is open.
      state = api.readLayers('');
      if (b.dataset.base) state = {...state,base:b.dataset.base};
      else if (b.dataset.layer==='parcels') state = {...state,parcels:!state.parcels};
      else {
        const layers = state.layers.includes('slope') ? state.layers.filter(k=>k!=='slope') : [...state.layers,'slope'];
        state = {...state,layers,custom:layers,preset:'custom'};
      }
      api.saveLayers(state);
      render();
    };
    stage.querySelector('.map-fit').onclick = fit;
    sheet(stage,target);
    render();
    target.invalidateSize({animate:false});
    fit();
  }
  return {theme, sheet, preview, landControls};
})();
