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
    japan: [{label:'国立公園 / 国定公園 · MLIT A10 2010', color:'#60f387'}]
  };

  let japanParks;
  async function boundaries(source, target, signal) {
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
      geometry:target.getBounds().toBBoxString(), geometryType:'esriGeometryEnvelope',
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

  // A restored preference must not start network requests on page load.
  let activated = false;
  function landControls(target, container, japan) {
    const api = window.SnowReconMap;
    const section = document.createElement('fieldset');
    section.innerHTML = '<legend>Land boundaries</legend>';
    container.append(section);
    const pane = target.createPane('landBoundaries');
    pane.style.zIndex = 380;
    pane.style.pointerEvents = 'none';
    const updates = [];
    for (const [key,label] of [['parks','National parks'],['stateLand','State land']]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'btn snow-layer';
      button.dataset.land = key;
      button.innerHTML = '<b>'+label+'</b><span class="snow-key"></span>';
      section.append(button);
      const legend = button.lastChild;
      if (japan && key === 'stateLand') {
        button.disabled = true;
        legend.textContent = '道有林 · not available here';
        continue;
      }
      const entries = japan ? sources.japan : sources[key];
      const layers = L.layerGroup().addTo(target);
      let enabled, request, timer;
      const notes = entries.map(source => {
        const item = document.createElement('span');
        item.style.borderLeft = '4px solid '+source.color;
        item.style.paddingLeft = '5px';
        legend.append(item);
        return item;
      });
      function stop() {
        clearTimeout(timer);
        request?.abort();
        layers.clearLayers();
      }
      function refresh() {
        stop();
        request = new AbortController();
        const {signal} = request;
        entries.forEach(async (source,i) => {
          const note = notes[i];
          note.textContent = source.label+' · loading';
          try {
            const data = await boundaries(source, target, AbortSignal.any([signal, AbortSignal.timeout(15000)]));
            if (signal.aborted) return;
            // Keep the nationwide archive in memory, project only nearby parks.
            const view = target.getBounds().pad(.5);
            const filter = japan ? ({bbox:[w,s,e,n]}) =>
              view.intersects([[s-.25,w-.25],[n+.25,e+.25]]) : undefined;
            L.geoJSON(data, {pane:'landBoundaries', interactive:false, filter,
              style:{className:'land-'+key, color:source.color, weight:2.5,
                fillOpacity:.14, dashArray:i ? '7 4' : null}}).addTo(layers);
            note.textContent = source.label;
          } catch {
            if (!signal.aborted) note.textContent = source.label+' · unavailable';
          }
        });
      }
      function update() {
        const on = api.readLayers('')[key];
        button.setAttribute('aria-pressed', String(on));
        if (enabled === (on && activated)) return;
        enabled = on && activated;
        if (enabled) refresh();
        else {
          stop();
          entries.forEach((s,i) => notes[i].textContent = s.label);
        }
      }
      button.onclick = () => {
        api.toggleLand(key);
        update();
      };
      target.on('moveend', () => {
        if (!enabled || (japan && !japanParks)) return;
        stop();
        timer = setTimeout(refresh, 180);
      });
      target.once('unload', stop);
      updates.push(update);
    }
    const sync = () => updates.forEach(update => update());
    const stage = container.closest('.map-deck');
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
    landControls(target, panel, true);
    let state = api.readLayers();
    const buttons = stage.querySelectorAll('.map-quick button');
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
