// A standalone decision surface. Leave live deck membership and filters alone.
(() => {
  // A hash change may remove the card before a zoom transition ends.
  L.Map.mergeOptions({zoomAnimation:false});
  const maps=new WeakMap();
  L.Map.addInitHook(function(){maps.set(this.getContainer(),this);});
  const root=document.getElementById('content');
  const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
  const labels={otaru:'Otaru & Furubira','kiroro-side':'Kiroro side','niseko-registry':'Niseko belt · registry only'};
  const switches={'mesh_src=G02-22':'Current normals',tbar_flag:'T-bar optional',return_graded:'Grading',
    discretion:'Discretion','verify-doyu':'Registry required'};
  const needs=s=>s.needs.filter(k=>k!=='mesh_src=G02-22' && k!=='discretion')
    .map(k=>switches[k]).join(' · ') || (s.miss?'Return exception':'No extra switches');
  const gates={floor:'Snow floor',return:'Return',coverage:'Incomplete DEM',geometry:'Geometry',
    cat:'Cat route',road:'Road',steep:'Sustained steep slope',corridor:'Trim search',limit:'Budget limit',
    relief:'Relief',repeat:'Repeat',shared_lot:'Shared lot',audit:'Audit',passed:'Find',discretion:'Discretion',unverified:'Unverified'};
  const breakdown=x=>Object.entries(x.gates).map(([key,n])=>esc(gates[key]||key)+' '+n).join(' · ');
  function summary({sites,groups}){
    const towns=Object.values(groups).flatMap(g=>Object.entries(g.towns));
    const total=k=>towns.reduce((n,[,x])=>n+x.inputs[k],0);
    const counts=[['Deferred',total('records')],['Measured',total('measured')],['Full DEM',total('full')],['Finds',sites.filter(s=>s.tier==='conditional').length],
      ['Discretion',sites.filter(s=>s.tier==='discretion').length]];
    const pending=Object.values(groups).flatMap(g=>g.rows.flatMap(r=>[r,...(r.trims||[])]
      .filter(t=>t.gate==='unverified' && t.miss)
      .map(t=>`<li>${esc(r.town)} · ${esc(t.outline.slice(0,12))} · ${esc(t.miss.metric)} ${t.miss.measured_m} m · ${t.miss.shortfall_m} m under ${t.miss.cutoff_m} m · snow unverified</li>`)));
    root.innerHTML=`<div class="tag">Run 93 · G02-22</div><h1>Hokkaido search results</h1>
      <p>Only outlines deferred in Run 90. Snow checks use 1991–2020 normals. Live policy is unchanged.</p>
      <div class="counts">${counts.map(([k,v])=>`<div><b>${v}</b>${k}</div>`).join('')}</div>
      <h2>Run 93 sites</h2>${sites.map((s,i)=>`<a class="result" href="#${s.id}"><strong>${i+1}. ${esc(s.town)} ${esc(s.map.parcels[0].所在)} ↗</strong>
        ${esc(s.tier)} · ${needs(s)}<br><small>${s.snow['G02-22'].cm} cm · ${s.natural?'Natural':'Graded'} return · Steep run ${s.steep} m</small></a>`).join('') ||
        '<p>No new site cleared the required gates in this search.</p>'}
      ${pending.length?`<h2>Unverified snow</h2><ul>${pending.join('')}</ul>`:''}
      <h2>Deferred outlines</h2><table><thead><tr><th>Town</th><th>In</th><th>DEM1A</th><th>Full</th><th>Left</th></tr></thead>
      <tbody>${Object.entries(groups).map(([key,g])=>`<tr class="group"><th colspan="5">${labels[key]}</th></tr>`+
        Object.entries(g.towns).map(([n,{inputs:x}])=>`<tr><td>${esc(n)}</td><td>${x.records}</td><td>${x.measured}</td><td>${x.full}</td><td>${x.limit}</td></tr>`).join('')).join('')}</tbody></table>
      <p><small>Full means complete elevation coverage. Left counts deferred inputs still at the limit. Extra trims and station tests also use slots.</small></p>
      <h2>Gate results</h2>${towns.map(([n,t])=>`<details><summary>${esc(n)} · ${t.expansions.records} additional trims</summary>
        <p>Original outlines · ${breakdown(t.inputs)}</p>${t.expansions.records?`<p>Additional trims · ${breakdown(t.expansions)}</p>`:''}</details>`).join('')}
      <h2>Earlier decisions</h2><p>Already reviewed sites are excluded from new finds.</p>
      <footer>${['026','032','033','034','029','035'].map(id=>`<a href="index.html?plot=HB-${id}#snowrecon-decisions">HB-${id}</a>`).join(' · ')}</footer>`;
  }
  function card(s){
    const field=(key,value)=>`<div><dt>${key}</dt><dd>${esc(value)}</dd></div>`;
    const m=s.miss;
    const location=s.map.parcels[0].所在;
    const lots=s.map.parcels.map(p=>p.地番);
    const lines=Object.entries(s.view_clear_m).map(([name,v])=>
      name+' '+(v==null?'unverified':s.view_targets.includes(name)?'clear':v>0?'marginal':'blocked')).join(' · ');
    root.innerHTML=`<header><a href="#">← Run 93 sites</a><small>${s.id}</small></header>
      <h1>${esc(s.town)} · ${esc(location)}</h1>
      <b class="warn">${esc(s.tier)}</b> · ${needs(s)}
      <div><small>Run 93 scenario only. Live policy unchanged.</small></div>
      ${m?`<p class="warn">${esc(m.metric)} ${m.measured_m} m · ${m.shortfall_m} m under ${m.cutoff_m} m, included by discretion</p>`:''}
      <p>G02-22 ${s.snow['G02-22'].cm} cm ${s.snow['G02-22'].verdict||'unverified'} · G02-12 ${s.snow['G02-12'].cm} cm ${s.snow['G02-12'].verdict}</p>
      <div class="lift-map" aria-label="Site map"></div><div class="lift-keys"></div>
      <dl>${field('Base lat, lon',s.low[1]+', '+s.low[0])}
      ${field('Lots',lots.join(', '))}
      ${field('Natural return',s.median+' m median · '+s.p25+' m p25')}
      ${field('Graded 3 / 5 m',s.graded.map(v=>v==null?'Unavailable':v+' m').join(' / '))}
      ${field('Relief',s.relief+' m')}${field('Sustained >35°',s.steep+' m')}
      ${field('Road',s.road_m+' m')}${field('Cat route',s.cat_km+' km · '+s.cat_km_per_100m+' km per 100 m · ≤25°')}
      ${field('T-bar',s.reason)}${field('GSI DEM sight lines',lines+' · actual visibility unverified')}
      ${field('Base lifts',Object.entries(s.km).map(([n,v])=>n+' '+v+' km').join(' · '))}
      ${field('Lot audit',s.audit.status)}</dl><h2>MOJ 2026 parcels</h2>
      <ul>${s.map.parcels.map(p=>`<li>${esc(p.所在)} ${esc(p.地番)} · ${p.area_m2} m²</li>`).join('')}</ul>`;
    SnowReconMap.mountDecision(root,s);
    const map=maps.get(root.querySelector('.lift-map'));
    const outlines=L.geoJSON(s.map.outlines,{interactive:false,
      style:{color:'#ffffff',weight:.8,opacity:.85,className:'surrounding-lots'}}).addTo(map);
    const toggle=root.querySelector('[data-layer="parcels"]');
    toggle.addEventListener('click',()=>{
      if(toggle.getAttribute('aria-pressed')==='true') outlines.addTo(map);
      else map.removeLayer(outlines);
    });
  }
  fetch('snowrecon_g02_22_resume.json').then(r=>r.json()).then(data=>{
    const render=()=>{
      SnowReconMap.unmount();
      const site=data.sites.find(s=>s.id===location.hash.slice(1));
      if(site) card(site); else summary(data);
      window.scrollTo(0,0);
    };
    window.addEventListener('hashchange',render);
    render();
  }).catch(()=>{root.textContent='Results unavailable. Reload to retry.';});
})();
