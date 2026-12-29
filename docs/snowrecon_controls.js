// The control rails sit outside Leaflet's gesture surface, even in full screen.
window.SnowControls = (() => {
  function theme(stage, state) {
    if (!stage) return;
    stage.dataset.background = state.base;
    stage.classList.toggle('hide-parcels', !state.parcels);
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
        <button data-layer="slope">Steepness</button><button data-layer="parcels">Parcels</button>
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
    let state = api.readLayers();
    const buttons = stage.querySelectorAll('.map-quick button');
    function render() {
      theme(stage, state);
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
  return {theme, sheet, preview};
})();
