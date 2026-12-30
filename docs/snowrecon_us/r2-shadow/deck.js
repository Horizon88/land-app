import {routeDetails, routeLine} from './route-detail.js';
// Keep shadow evidence out of the live western deck and qualification checks.
export function register(base, catalog, metrics, verdict, filters, context) {
  const id = 'r2-shadow', badge = 'R2 shadow — not adopted — not a pass';
  const states = ['MT','ID','WA','OR','NV'];
  const listings = [];
  let selected = '', request;
  const format = number => Number.isFinite(number) ? number.toFixed(2) : 'unknown';
  async function readSites() {
    const {readJSON, westernListing, snowValues} = context();
    const routes = await routeDetails(readJSON).catch(() => new Map());
    const summary = await readJSON('snowrecon_us/r2-shadow/summary.json');
    const installed = states.filter(state => Object.hasOwn(summary.states, state));
    const shards = await Promise.all(installed.map(async state => {
      const path = 'snowrecon_us/r2-shadow/'+state.toLowerCase()+'.json';
      const shard = await readJSON(path);
      return (shard?.rows || []).filter(r=>r.shadow_only && !r.superseded_by_r0);
    }));
    shards.flat().sort((a,b)=>a.parcels.length-b.parcels.length).forEach(({geometry,neighbors,...v},i)=>{
      Object.assign(v,{deck:'west-us',deck_rank:i+1,snowHold:true,calibration:{gates:{capacity:{value:null}}}});
      const detail = routes.get(v.snowrecon_id);
      const studyRoutes = detail?.return_line && detail.cat ?
        {ski:detail.return_line.polyline,road:detail.cat.polyline} : undefined;
      listings.push({...westernListing(v),westGeometry:geometry,westNeighbors:neighbors,studyRoutes,r2State:v.state});
      snowValues.set(v.snowrecon_id,{...v,routeDetail:detail});
    });
  }
  function plots(tab) {
    if(tab===id) return listings.filter(r=>!selected || r.r2State===selected);
    return base(tab);
  }
  function tabs() { return [...catalog(),{id,label:'R2 shadow',rows:listings}]; }
  function filter(deck,r) {
    if(!r?.r2State) return filters(deck,r);
    const options=states.filter(s=>listings.some(v=>v.r2State===s)).map(s=>
      '<option '+(s===selected?'selected':'')+'>'+s+'</option>').join('');
    return '<label>State <select id="r2State"><option value="">All states</option>'+options+'</select></label>'+filters(deck,r);
  }
  document.addEventListener('change',e=>{
    if(e.target.id!=='r2State') return;
    selected=e.target.value;
    context().reset();
  });
  function status(r) {
    if(!r.r2State) return verdict(r);
    const v=context().snowValues.get(r.snowrecon_id);
    return '<div class="snow-metrics" id="snowVerdict"><strong>'+badge+'</strong><br>'+
      context().escHtml(v.area)+' · '+v.parcels.length+' lot'+(v.parcels.length===1?'':'s')+
      (v.bitterroot?' · Bitterroot':'')+'</div>';
  }
  function lidarLine(info) {
    if (!info || info.lidar === 'not_checked') return 'Lidar: not checked';
    if (info.lidar === 'holds') return 'Lidar: holds';
    const gates = info.failed.map(g => g === 'intermediate' ? 'return' : g);
    return 'Lidar: fails (' + gates.join(', ') + ', Δ ' + format(info.return_delta_m) + ' m)';
  }
  function details(r,deck) {
    if(!r.r2State) return metrics(r,deck);
    const {escHtml,snowValues}=context(), v=snowValues.get(r.snowrecon_id);
    const d=v.profile_data, miss=d?.shortfall || d?.terrain?.shortfall;
    const evidence=d ? `
      <div>R0 comparison · ${escHtml(d.snow.r0_comparison)} ${d.snow.r0_comparison==='discretion'?' · '+d.snow.r0_vertical_m+' m above floor · '+Math.abs(d.snow.r0_margin_m)+' m under 150 m':''}</div>
      <div>SNODAS diagnostic floor · ${format(d.snow.snodas_floor_m)} m</div>
      <div>Public boundary within 10 m · ${format(d.land.public_contact_m)} m · wilderness ${format(d.land.wilderness_m)} m away</div>
      <div>Nearest published winter service · ${format(d.access.nearest_published_plowed_m)} m straight line. Access unverified.</div>
      <div>Snow depth storm interval · ${format(d.snow.snwd_interval_days)} days · ${d.terrain.view_rays}/16 clear views</div>
      <a download="${escHtml(d.id)}.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(d,null,2))}">Download full dossier</a>` : '';
    return `<details open id="snow-section-checklist"><summary>Snow and terrain evidence</summary><div class="snow-metrics" id="r2Evidence">
      <strong>${badge}</strong><div>${escHtml(v.parcels.join(' · '))}</div>
      <div>R0 fit ${escHtml(v.r0_status || 'unknown')} · R2 floor ${format(v.floor_m)} m · SE ${format(v.se_m)} m</div>
      <div>${v.routeDetail?"Original 10 m screen · ":""}${format(v.vertical_m)} m above R2 floor · ${format(v.return_m)} m intermediate return</div>
      ${miss ? `<div>R2 discretion · ${escHtml(miss.gate)} · ${miss.value} m · ${Math.abs(miss.margin)} m under ${miss.threshold} m</div>` : ''}
      <div>Private tracked · ${format(v.days_without_refill)} days · road ${format(v.road_m)} m</div>
      ${v.bitterroot?'<div>Regional lidar confirmed 0 of 14 other sites. This parcel group was outside that study.</div>':''}
      ${r.tier==='Not a lead'?'':`<div>${v.routeDetail?"Original 10 m R2 result · would pass? ":"Would pass if R2 adopted? "}${escHtml(v.would_pass_if_R2)}</div>`}
      <div class="r2-lidar">${escHtml(lidarLine(v.lidar_v2))}</div>
      ${routeLine(v.routeDetail)}${evidence}</div></details>`;
  }
  return [()=>request ||= readSites().catch(error=>{request=null; throw error;}),plots,tabs,details,status,filter];
}
