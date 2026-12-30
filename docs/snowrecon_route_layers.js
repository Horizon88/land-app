// Run 91. Optional map evidence only. The shared planner owns the saved layer keys.
(function (global) {
  'use strict';
  const api = global.SnowReconMap;
  if (!api || api.LAYERS.some(l => l.key === 'returnPitch')) return;
  const ids = new Set(['HB-026','HB-032','HB-033','HB-034','HB-029']);
  const pitch = [
    ['<8°','#a9c1fa'], ['8–15°','#50dafa'], ['15–25°','#55f79d'],
    ['25–35°','#ffc35a'], ['>35°','#ff617a']
  ];
  const reasons = {fit:'#55f79d', pitch:'#ff718d', cross:'#efabff', clearance:'#ffd35c', no_pair:'#a4b5ce'};
  const alignment = '#00d6ff';
  const specs = [
    ['returnPitch','Return pitch',pitch],
    ['liftFit','Lift fit',Object.entries(reasons).map(([k,c])=>[k==='no_pair'?'No data':k,c])],
    ['liftGap','Lift gap',[['Alignment',alignment],['Pitch outside limits',reasons.pitch],['Clearance gap',reasons.clearance]]]
  ];
  const cache = new Map();
  function load(file) {
    if (!cache.has(file)) cache.set(file,fetch(file).then(r=>{
      if (!r.ok) throw Error(file);
      return r.json();
    }).catch(e=>{cache.delete(file);throw e;}));
    return cache.get(file);
  }
  const fixed = n=>n.toFixed(1);
  function routeRow(title,r) {
    const bar = r.percent.map((p,i)=>`<i style="width:${p}%;background:${pitch[i][1]}"></i>`).join('');
    return `<div class="rl-row"><b>${title}</b> · ${fixed(r.vertical)} m drop · ${Math.round(r.length)} m long
      <div class="rl-bar">${bar}</div><span>${fixed(r.percent[1])}% at 8–15° · ${fixed(r.percent[2])}% at 15–25°<br>Longest continuous 15–25° drop · ${fixed(r.longest)} m</span></div>`;
  }
  function description(key,site) {
    const r=site.routes,l=site.lift;
    if (key==='returnPitch') return `<b>Share of vertical by pitch</b>${routeRow('N · Natural',r.natural)}${routeRow('G · Graded',r.graded)}
      <small>Dashed M0 patch · ${fixed(r.m0_m)} m relief on 3 m DEM1A. Pitch measured along each route every 10 m.</small>`;
    const verdict = l.reason ? 'First limit · '+l.reason : `Straight lift fits (${l.source.split('+')[0]})`;
    const head=`<b>${verdict}</b> · ${l.length_m} m · +${l.gain_m} m<br>`;
    const terrain=`Peak ${l.max_deg}° (+${l.pitch_margin}° over 30°) · reverse pitch ${l.reversal}° · cross-slope ${l.cross_deg}° (+${l.cross_margin}° over 8°)`;
    if(key==='liftFit') return head+(l.reason?terrain:`Peak ${l.max_deg}° · cross-slope ${l.cross_deg}°`)+`
      <small>${l.source} · ${l.profiles.toLocaleString('en')} profiles. Stubs show the best direction at each of ${l.bottoms} eligible starts. Full line shows the recorded attempt.</small>`;
    if(!l.reason) return head+`No extra land needed for this fit. <small>${l.source} · modeled alignment only. Engineering and access remain unverified.</small>`;
    if(!l.gap) return head+`Terrain, not land. ${terrain}<small>Pitch sampled every ${l.step_m} m. Adding land leaves these grades unchanged.</small>`;
    const gap=l.gap;
    const parcels=gap.lots.length ? '<span class="rl-lots"></span>'
      : 'No adjacent numbered MOJ 2026 lots cover the gap.';
    return head+`${gap.area_m2} m² outside the base at 10 m clearance. ${parcels}<small>${terrain}. A wider base alone cannot fix the lift.</small>`;
  }
  function draw(key,data) {
    const layers=L.featureGroup(), starts=new Set();
    for(const f of data.features) {
      const p=f.properties;
      if(p.layer!==key) continue;
      let style,tip;
      if(p.route==='M0') {
        style={color:pitch[2][1],opacity:.85,weight:1.6,fillOpacity:.12,dashArray:'4 3'};
      } else if(p.route) {
        style={color:pitch[p.band][1],weight:p.route==='natural'?7:5,lineCap:'butt'};
        if(!starts.has(p.route)) {
          starts.add(p.route);
          const icon=L.divIcon({className:'rl-start',html:p.route==='natural'?'N':'G',iconSize:[18,18],iconAnchor:[9,19]});
          L.marker(L.GeoJSON.coordsToLatLng(f.geometry.coordinates[0]),{icon,interactive:false,keyboard:false}).addTo(layers);
        }
        tip=p.route+' · '+p.degrees.toFixed(1)+'° · '+p.length.toFixed(1)+' m';
      } else if(p.kind==='bottom') {
        style={color:reasons[p.reason||'fit'],weight:3,opacity:.88};
        tip=p.reason||'Fits';
      } else if(p.kind==='pitch') {
        style={color:reasons.pitch,weight:7};
        tip=p.degrees+'°';
      } else if(p.kind==='best') {
        style={color:key==='liftGap'?alignment:reasons[p.reason||'fit'],weight:5};
      } else {
        style={color:reasons.clearance,weight:4,fillOpacity:.7};
      }
      if(style.weight>=5) L.geoJSON(f,{interactive:false,style:{...style,color:'#091922',weight:style.weight+3,opacity:.8}}).addTo(layers);
      const shape=L.geoJSON(f,{interactive:!!tip,style}).addTo(layers);
      if(p.kind==='uncovered') shape.eachLayer(part=>{
        L.circleMarker(part.getBounds().getCenter(),{radius:10,weight:2,color:reasons.clearance,fill:false,interactive:false}).addTo(layers);
      });
      if(tip) shape.bindTooltip(tip);
    }
    return layers;
  }
  function bind(target,id,key,slot) {
    let group,active=false,removed=false;
    target.once('unload',()=>{removed=true;slot.remove();});
    return async on=>{
      active=on;
      slot.hidden=!on;
      if(!on) {
        if(group) target.removeLayer(group);
        return;
      }
      if(group) {group.addTo(target);return;}
      slot.textContent='Loading terrain evidence…';
      try {
        const [report,data]=await Promise.all([load('snowrecon_route_layers.json'),load('snowrecon_route_layers/'+id+'.geojson')]);
        if(!active || removed || group) return;
        const legend=specs.find(s=>s[0]===key)[2];
        slot.innerHTML='<div class="rl-scale"></div>'+description(key,report.sites[id]);
        const lots=slot.querySelector('.rl-lots');
        if(lots) lots.textContent=report.sites[id].lift.gap.lots.map(p=>p['所在']+' '+p['地番']).join(' · ');
        const scale=slot.firstChild;
        scale.append(id);
        for(const [label,color] of legend) {
          const el=document.createElement('span');
          el.style.setProperty('--tone',color);
          el.textContent=label;
          scale.append(el);
        }
        group=draw(key,data).addTo(target);
      } catch {
        slot.textContent='Evidence unavailable. Toggle to retry.';
      }
    };
  }
  function box(key) {
    const slot=document.createElement('div');
    slot.className='rl-readout';
    slot.hidden=true;
    slot.dataset.evidence=key;
    slot.setAttribute('aria-live','polite');
    return slot;
  }
  for(const [key,label,scale] of specs) api.LAYERS.push({
    key,label,group:'Route review',
    available:r=>ids.has(api.plotId(r)),
    legend:scale.map(([text,color])=>({text:text.replace('<','&lt;'),swatch:{color}})),
    bind(target,id) {
      const slot=box(key);
      document.getElementById('snowLegend').before(slot);
      return bind(target,id,key,slot);
    }
  });
  if(!global.L?.Map) return;
  const css=document.createElement('style');
  css.textContent=`
    .rl-start{border-radius:50%;border:1px solid white;color:white;background:#102432;font:bold 11px/16px system-ui;text-align:center}
    .rl-tools{display:flex;gap:5px;margin:8px 0}
    .rl-tools button{min-height:38px;flex:1;border:1px solid #406076;border-radius:8px;background:#122534;color:#cfe2ef;font:600 13px system-ui;cursor:pointer}
    .rl-tools button[aria-pressed=true]{background:#153d3c;color:#91ffce;border-color:#63dbba}
    .rl-readout{font:13px/1.45 system-ui;font-variant-numeric:tabular-nums;background:#102432;color:#ebf5fc;border:1px solid #305166;border-radius:10px;margin:6px 0;padding:10px;text-align:left}
    .rl-readout small{display:block;color:#b2c9d8;margin-top:6px;font-size:12px}
    .rl-scale{display:flex;gap:3px 6px;flex-wrap:wrap;margin-bottom:7px;font-size:11px}
    .rl-scale span:before{content:"";display:inline-block;height:9px;width:9px;background:var(--tone);border-radius:3px;margin-right:4px}
    .rl-bar{height:5px;display:flex;overflow:hidden;border-radius:8px;margin:4px 0}
    .rl-row{margin-top:7px}.rl-row span{color:#9feac6}
  `;
  document.head.append(css);
  // Decision maps have their own fixed layer list. Capture only their Leaflet
  // instances, without changing the planner or the shared preview renderer.
  const maps=new WeakMap();
  L.Map.addInitHook(function(){maps.set(this.getContainer(),this);});
  const mount=api.mountDecision;
  api.mountDecision=function(panel,row,capacity){
    mount(panel,row,capacity);
    if(!ids.has(row.id)) return;
    const container=panel.querySelector('.lift-map'), target=maps.get(container);
    if(!target) return;
    const controls=document.createElement('div');
    controls.className='rl-tools';
    (panel.querySelector(".map-sheet") || container.parentElement).append(controls);
    let previous=controls;
    for(const [key,label] of specs) {
      const slot=box(key);
      previous.after(slot);
      previous=slot;
      const toggle=bind(target,row.id,key,slot);
      const button=document.createElement('button');
      button.type='button';
      button.dataset.layer=key;
      button.textContent=label;
      const show=on=>{
        button.setAttribute('aria-pressed',String(on));
        toggle(on);
      };
      show(api.readLayers().layers.includes(key));
      button.onclick=()=>{
        const state=api.readLayers('');
        const layers=state.layers.filter(k=>k!==key);
        const on=button.getAttribute('aria-pressed')!=='true';
        if(on) layers.push(key);
        api.saveLayers({...state,preset:'custom',layers,custom:layers});
        show(on);
      };
      controls.append(button);
    }
  };
})(typeof window==='undefined'?global:window);
