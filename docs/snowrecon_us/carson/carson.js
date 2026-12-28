'use strict';
(async () => {
  const el = id => document.getElementById(id);
  const response = await fetch('index.json');
  if (!response.ok) throw new Error('Carson data unavailable');
  const {rows,screened} = await response.json();
  const map = L.map('snowMap');
  const imagery = SnowReconMap.satelliteLayer(false).addTo(map);
  const topo = SnowReconMap.topoLayer(false);
  const slope = SnowReconMap.makeSlope().addTo(map);
  const shapes = L.featureGroup().addTo(map);
  const region = el('region'), tier = el('tier');
  const storageKey = 'snowrecon_carson_keeps_v1';
  let kept = new Set();
  try { kept = new Set(JSON.parse(localStorage.getItem(storageKey) || '[]')); } catch {}
  for (const area of [...new Set(rows.map(v => v.area))].sort()) {
    region.add(new Option(area, area));
  }
  for (const [name, counts] of Object.entries(screened)) {
    const tr = el('coverage').querySelector('tbody').insertRow();
    const shown = rows.filter(v=>v.area.startsWith(name+' · ')).length;
    for (const value of [name, counts.records, counts.singles, counts.pairs, counts.routed, shown])
      tr.insertCell().textContent = value;
  }
  for (const option of tier.options)
    if (option.value && option.value !== 'kept') option.disabled = !rows.some(v=>v.tier===option.value);
  const query = new URLSearchParams(location.search);
  const plot = query.get('plot');
  const passes = rows.filter(v => v.passed);
  const report = el('passes');
  report.querySelector('summary').textContent = passes.length+' terrain passes · '+passes.filter(v=>v.resort_control).length+' existing resort controls';
  for (const v of passes) {
    const tr = report.querySelector('tbody').insertRow();
    const link = document.createElement('a');
    link.href = '?plot='+encodeURIComponent(v.snowrecon_id)+'#snowrecon-carson';
    link.textContent = v.parcel;
    tr.insertCell().append(link);
    for (const value of [
      v.resort_control ? 'Diamond Peak control' : 'Investigate', v.area.split(' · ')[1].split(',')[0],v.lat,v.lon,(v.m2/4046.8564224).toFixed(1),
      v.drop,v.floor_m,v.vert_above_snowline_m,v.return_15_25_m,
      v.road_m,[v.usfs_adjacent && 'USFS',v.blm_adjacent && 'BLM'].filter(Boolean).join(' + ') ||
        (v.public_adjacent ? 'Other' : 'None'),
      v.cat.km,v.tracked.feasible?'Yes':'No',v.lift?'Yes':'No',v.private_days.toFixed(2),v.pilot_storm_days
    ]) tr.insertCell().textContent = value;
  }
  let deck = rows, index = Math.max(0, rows.findIndex(v => v.snowrecon_id === plot));
  function shortfallNote(v) {
    if (!['discretion','unverified'].includes(v.tier)) return '';
    const missed = Object.keys(v.gates).find(k => v.gates[k] === false);
    if (!missed) return '';
    const [label, value] = {
      intermediate:['return',v.return_15_25_m],
      vertical:['relief',v.drop],
      floor:['above-floor vertical',v.vert_above_snowline_m]
    }[missed];
    // Preserve the decimal precision of the reported measurement.
    const digits = (String(value).split('.')[1] || '').length;
    const shortfall = (150-value).toFixed(digits);
    const reason = v.tier === 'discretion' ? 'included by discretion' : 'still unverified';
    return `<div>${label} ${value} m — ${shortfall} m under 150 m, ${reason}</div>`;
  }
  const route = r => r.feasible ? r.km+' km' : 'no route';
  function show(step = 0) {
    shapes.clearLayers();
    el('prev').disabled = el('next').disabled = deck.length < 2;
    el('keep').disabled = !deck.length;
    el('position').textContent = '';
    el('keep').textContent = '☆ Keep';
    el('keep').setAttribute('aria-pressed', 'false');
    if (!deck.length) {
      el('card').textContent = 'No plots match. Choose another window or tier.';
      return;
    }
    index = (index + step + deck.length) % deck.length;
    const v = deck[index];
    const saved = kept.has(v.snowrecon_id);
    el('keep').setAttribute('aria-pressed', String(saved));
    el('keep').textContent = saved ? '★ Kept' : '☆ Keep';
    el('position').textContent = (index+1)+' of '+deck.length;
    v.parcel_shapes.forEach((geometry, i) => {
      const layer = L.geoJSON(geometry, {style:{...SnowReconMap.STYLE.parcel, weight:1.35, fillOpacity:0.06}});
      const label = document.createElement('span');
      label.textContent = v.parcel.split(' + ')[i];
      layer.bindTooltip(label).addTo(shapes);
    });
    map.fitBounds(shapes.getBounds(), {padding:[14,14], animate:false, maxZoom:16});
    L.geoJSON(v.neighbors, {interactive:false, style:{
      ...SnowReconMap.STYLE.parcel, weight:1.35, className:'carson-neighbor', fill:false
    }}).addTo(shapes).bringToBack();
    const agencies = [v.usfs_adjacent && 'USFS',v.blm_adjacent && 'BLM'].filter(Boolean);
    const edge = agencies.join(' + ') || (v.public_adjacent ? 'Other fee land' : 'No mapped public land');
    const floor = v.floor_m == null ? 'Unverified' : v.floor_m+' ± '+v.se_m+' m';
    const days = v.private_days == null ? 'Unknown' : v.private_days.toFixed(2)+' days';
    const above = v.vert_above_snowline_m == null ? 'Unknown' : v.vert_above_snowline_m+' m';
    const title = v.binding_gate ? ' · '+v.binding_gate : '';
    el('card').innerHTML = `
      <header><mark class="${v.tier}">${v.tier}${title}</mark><b>${v.area}</b></header>
      <p>${v.resort_control ? 'Existing ski area · Diamond Peak control only. Excluded from new leads.' : 'Terrain only · verify private title and winter access before pursuing.'}</p>
      ${shortfallNote(v)}<h2>${v.parcel}</h2>
      <small>${(v.m2/4046.8564224).toFixed(1)} acres · ${v.lat}, ${v.lon}</small>
      <dl>
        <div><dt>Relief</dt><dd>${v.drop} m</dd></div>
        <div><dt>Above snow line</dt><dd>${above}</dd></div>
        <div><dt>15–25° return</dt><dd>${v.return_15_25_m} m</dd></div>
        <div><dt>Road distance</dt><dd>${v.road_m} m</dd></div>
        <div><dt>4-rider capacity</dt><dd>${days}</dd></div>
        <div><dt>Storm interval</dt><dd>${v.pilot_storm_days} days</dd></div>
      </dl>
      <p>Snow line ${floor} · ${v.floor_stations} stations · ${v.floor_verdict}</p>
      <p>${edge} within 50 m · TIGER road proximity only</p>
      <p>Cat ${route(v.cat)} · Tracked ${route(v.tracked)} · T-bar ${v.lift?'possible':'no'}</p>
      <p>3DEP ${v.low}–${v.high} m · longest run above 35° ${v.steep_max_run_m} m</p>
      <small>SNOTEL ${v.station} · ${v.station_km} km away · 12 riders across whole site ${v.pilot_capacity_days} days</small>`;
    const url = new URL(location.href);
    url.searchParams.set('plot', v.snowrecon_id);
    history.replaceState(null,'',url);
  }
  function filter() {
    deck = rows.filter(v => (!region.value || v.area===region.value) &&
      (!tier.value || (tier.value==='kept' ? kept.has(v.snowrecon_id) : v.tier===tier.value)));
    index = 0;
    show();
  }
  region.onchange = tier.onchange = filter;
  el('keep').onclick = () => {
    const id = deck[index].snowrecon_id;
    kept.has(id) ? kept.delete(id) : kept.add(id);
    try { localStorage.setItem(storageKey,JSON.stringify([...kept])); }
    catch { el('keep').title = 'Unavailable after reload'; }
    tier.value==='kept' ? filter() : show();
  };
  el('prev').onclick = () => show(-1);
  el('next').onclick = () => show(1);
  el('topo').onclick = () => {
    const on = !map.hasLayer(topo);
    map.removeLayer(on ? imagery : topo);
    map.addLayer(on ? topo : imagery);
    el('topo').setAttribute('aria-pressed',String(on));
  };
  el('slope').onclick = () => {
    map.hasLayer(slope) ? map.removeLayer(slope) : map.addLayer(slope);
    el('slope').setAttribute('aria-pressed',String(map.hasLayer(slope)));
  };
  show();
  if (query.get('report')==='passes') {
    report.open = true;
    report.scrollIntoView();
  }
})().catch(() => {
  document.getElementById('card').textContent = 'Could not open Carson plots. Reload to retry.';
});
