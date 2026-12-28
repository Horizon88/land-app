// Run 92 is a read-only comparison. No planner filters, ranks or verdicts are written.
(() => {
  'use strict';
  const root = document.getElementById('snowrecon-discretion');
  const api = window.SnowReconMap;
  const url = new URL(location.href);
  const initial = url.searchParams.get('discretion');
  let map, report, focus;
  const fmt = n => n == null ? '—' : n.toFixed(2);
  const names = {median:'Median return',p25:'Lower-quartile return',relief:'Relief',
    graded_3m:'Graded return · 3 m',graded_5m:'Graded return · 5 m'};
  const styles = document.createElement('style');
  styles.textContent = `
    #snowrecon-discretion{position:fixed;inset:0;z-index:1000000;background:#080f18;overflow:auto;overscroll-behavior:contain;color:#edf5fa;font:14px/1.44 system-ui;font-variant-numeric:tabular-nums}
    #snowrecon-discretion .dr-shell{max-width:660px;margin:auto;padding:0 14px 28px}
    #snowrecon-discretion .dr-line{display:flex;align-items:center;justify-content:space-between;gap:8px}
    #snowrecon-discretion .dr-top{position:sticky;top:0;background:#0d1721;padding:10px 0;z-index:1100}
    #snowrecon-discretion button,#snowrecon-discretion select{font:600 13px system-ui;min-height:42px;color:inherit;background:#172939;border:1px solid #385164;border-radius:9px;padding:7px 10px;cursor:pointer}
    #snowrecon-discretion button:focus-visible,#snowrecon-discretion select:focus-visible{outline:2px solid #8ce5dd}
    #snowrecon-discretion select{width:100%;margin:9px 0}
    #snowrecon-discretion .dr-top strong{font-size:17px}
    #snowrecon-discretion .dr-meta{color:#adc1d1;font-size:12px}
    #snowrecon-discretion .dr-sites{display:flex;gap:7px;overflow:auto;margin:12px 0}
    #snowrecon-discretion .dr-sites button{flex:1;white-space:nowrap}
    #snowrecon-discretion .dr-sites [aria-pressed=true]{border-color:#82d7ca;background:#163a3a;color:#acf5e4}
    #snowrecon-discretion .dr-card{background:#132130;padding:13px;border-radius:14px;border:1px solid #30495e}
    #snowrecon-discretion .dr-tier{display:inline-block;font-size:12px;font-weight:650;color:#ffdb90;background:#44341f;padding:4px 8px;border-radius:6px}
    #snowrecon-discretion .dr-value{font-size:26px;line-height:1.22;letter-spacing:-.6px;margin:4px 0}
    #snowrecon-discretion .dr-map{height:213px;border-radius:9px;margin:10px 0}
    #snowrecon-discretion .dr-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0}
    #snowrecon-discretion .dr-grid div{background:#0c1825;border-radius:8px;padding:8px}
    #snowrecon-discretion small{display:block;color:#aec2d4;font-size:12px}
    #snowrecon-discretion summary{cursor:pointer;padding:12px 0;font-weight:600}
    #snowrecon-discretion a{color:#94eadc}
    #snowrecon-discretion .leaflet-container a{color:#193147}
    #snowrecon-discretion p{margin:8px 0}
  `;
  document.head.append(styles);
  function el(parent, tag, text, cls) {
    const e=document.createElement(tag);
    if(cls) e.className=cls;
    if(text!=null) e.textContent=text;
    parent.append(e);
    return e;
  }
  function dispose() {
    map?.remove();
    map=null;
  }
  function close() {
    dispose();
    root.hidden=true;
    root.replaceChildren();
    const u=new URL(location.href);
    u.searchParams.delete('discretion');
    history.replaceState(history.state,'',u);
    focus?.focus();
  }
  function render(groups, current, row) {
    dispose();
    root.replaceChildren();
    root.scrollTop=0;
    const box=el(root,'div',null,'dr-shell');
    const top=el(box,'div',null,'dr-line dr-top');
    el(top,'strong',`Discretion (≤ ${report.margin} m)`);
    const back=el(top,'button','Close ×');
    back.onclick=close;
    el(box,'p','Pending acceptance · P1, P2, snow floor and registry decisions remain open.','dr-meta');
    const tabs=el(box,'div',null,'dr-sites');
    for(const [key,items] of groups) {
      const tab=el(tabs,'button',items[0].town+' · '+items.length+' options');
      tab.setAttribute('aria-pressed',String(current===key));
      tab.onclick=()=>render(groups,key,items[0]);
    }
    if(!row) { el(box,'p','No audited candidates in this review.'); return; }
    const u=new URL(location.href);
    u.searchParams.set('discretion',row.fingerprint);
    history.replaceState(history.state,'',u);
    const choices=groups.get(current);
    const card=el(box,'section',null,'dr-card');
    const line=el(card,'div',null,'dr-line');
    el(line,'span',row.tier==='unverified'?'Unverified snow':row.tier==='discretion'?'Included by discretion':'Conditional candidate','dr-tier');
    el(line,'span',row.fingerprint.slice(0,12),'dr-meta');
    const select=el(card,'select');
    select.setAttribute('aria-label','Whole-lot alternatives');
    const changes={'edge drop':'Drop edge lot','uphill add':'Add uphill lot','downhill add':'Add downhill lot'};
    for(const r of choices){
      const title=changes[r.change]|| (r.source==='Run 78 base 33'?'Base 33':'Recorded assembly');
      const choice=el(select,'option',`${title} · ${r.count} lots · ${r.fingerprint.slice(0,8)}`);
      choice.selected=r===row;
    }
    select.onchange=()=>render(groups,current,choices[select.selectedIndex]);
    const m=row.misses[0];
    el(card,'small',m?names[m.cutoff]:'Median return');
    el(card,'h2',fmt(m?.value??row.values.median)+' m','dr-value');
    el(card,'div',m?`${fmt(m.shortfall)} m under ${fmt(m.minimum)} m`:'Within all vertical cutoffs');
    if(row.tier==='unverified') el(card,'p','Snow floor pending acceptance · excluded from lookup.','dr-tier');
    const plot=el(card,'div',null,'dr-map');
    map=L.map(plot,{scrollWheelZoom:false});
    api.satelliteLayer(true).addTo(map);
    const slope=api.makeSlope(api.STYLE.steep.color).addTo(map);
    const lotShape=(id,inner)=>L.geoJSON(report.map_lots[id],{
      interactive:false,
      style:{...api.STYLE.base,className:inner?'dr-lot':'dr-neighbor',weight:inner?1.7:1,opacity:inner?1:.65,fill:false}
    });
    for(const id of row.neighbors) lotShape(id,false).addTo(map);
    for(const lot of row.lots) lotShape(lot.fingerprint,true).addTo(map);
    const area=L.geoJSON(row.geometry,{style:{color:api.STYLE.base.color,weight:3,fillColor:'#7de3ce',fillOpacity:.22}});
    map.fitBounds(area.getBounds(),{padding:[9,9]});
    area.addTo(map);
    L.circleMarker([...row.point].reverse(),{radius:6,color:'white',weight:2,fillColor:'#f9b64d',fillOpacity:1}).bindTooltip('Road measurement point').addTo(map);
    const toggle=el(card,'button','Steepness · on');
    toggle.style.borderColor=api.STYLE.steep.color;
    toggle.setAttribute('aria-pressed','true');
    toggle.onclick=()=>{
      const on=!map.hasLayer(slope);
      if(on) slope.addTo(map); else map.removeLayer(slope);
      toggle.setAttribute('aria-pressed',String(on));
      toggle.textContent='Steepness · '+(on?'on':'off');
    };
    const grid=el(card,'div',null,'dr-grid');
    for(const [name,value] of [
      ['Relief / p25',fmt(row.values.relief)+' / '+fmt(row.values.p25)+' m'],
      ['Road / steep run',fmt(row.road_m)+' / '+fmt(row.steep)+' m'],
      ['G02-12 / G02-22', ['G02-12','G02-22'].map(k=>fmt(row.snow[k].cm)).join(' / ')+' cm'],
      ['Needs',row.needs.join(' + ')||'Acceptance']]){
      const cell=el(grid,'div'); el(cell,'small',name);el(cell,'b',value);
    }
    el(card,'p',Object.entries(row.km).map(([k,v])=>k[0].toUpperCase()+k.slice(1)+' '+fmt(v)).join(' · ')+' km','dr-meta');
    const v=row.view;
    el(card,'p','View · '+(v?.targets?.join(', ')||(v && Object.values(v.margins).every(x=>x!=null)?'No clear sight line':'Not fully measured')));
    el(card,'p','Audited MOJ lots · '+(row.gates.tbar?'Lift fits':'Lift flag')+' · '+(row.gates.cat===true?'Cat route feasible':row.gates.cat===false?'Cat route blocked':'Cat route unknown'),'dr-meta');
    if(row.tier==='unverified') return back.focus({preventScroll:true});
    const more=el(card,'details');
    el(more,'summary','Parcel references · '+row.count);
    for(const lot of row.lots) el(more,'p',lot['所在']+' '+lot['地番']+' · '+fmt(lot.area_m2)+' m²');
    el(box,'p','Choose one alternative per site. Overlapping trims share lots. No live tier changes.','dr-meta');
    const link=el(box,'a','Open base point in GSI');
    link.href='https://maps.gsi.go.jp/#17/'+row.point[1]+'/'+row.point[0]+'/&base=seamlessphoto';
    link.target='_blank';
    link.rel='noopener';
    back.focus({preventScroll:true});
  }
  async function open(id) {
    focus=document.activeElement;
    root.hidden=false;
    root.textContent='Loading terrain evidence…';
    try {
      if(!report) {
        const res=await fetch('snowrecon_discretion.json');
        if(!res.ok) throw Error();
        report=await res.json();
      }
      if(root.hidden) return;
      const groups=new Map();
      for(const r of report.records.filter(x=>['conditional','discretion','unverified'].includes(x.tier))) {
        const key=r.parent||r.outline;
        if(!groups.has(key)) groups.set(key,[]);
        groups.get(key).push(r);
      }
      const first=[...groups.values()].flat().find(r=>r.fingerprint===id)||groups.values().next().value?.[0];
      render(groups,first?.parent||first?.outline,first);
    } catch (err) { console.warn('Discretion review unavailable',err);
      root.textContent='Review unavailable. ';
      el(root,'button','Close').onclick=close;
    }
  }
  root.addEventListener('keydown',e=>{
    e.stopPropagation();
    if(e.key==='Escape') close();
    if(e.key!=='Tab') return;
    const items=root.querySelectorAll('button, select, a[href], summary, [tabindex="0"]');
    const first=items[0], last=items[items.length-1];
    if(e.shiftKey && e.target===first) {e.preventDefault();last.focus();}
    if(!e.shiftKey && e.target===last) {e.preventDefault();first.focus();}
  });
  const observer=new MutationObserver(()=>{
    const deck=document.getElementById('capAreas');
    if(!deck || document.getElementById('dr-open')) return;
    const button=document.createElement('button');
    button.id='dr-open';
    button.className='btn';
    button.textContent='Discretion · pending acceptance';
    button.onclick=()=>open();
    deck.after(button);
  });
  const attach=()=>observer.observe(document.getElementById('triageCard'),{childList:true});
  window.addEventListener('pagehide',()=>observer.disconnect());
  window.addEventListener('pageshow',attach);
  attach();
  if(initial!==null) open(initial);
})();
