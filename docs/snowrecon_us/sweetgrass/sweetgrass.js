// This comparison never changes the plot or the key used for votes and pins.
let evidence;
const url = new URL('./sweetgrass.json', import.meta.url);
const title = s => s.charAt(0).toUpperCase()+s.slice(1);
const label = r => r.lots.length===5 ? 'All five' : r.lots.map(title).join(' + ');
const verdict = {confirmed_with_steep_review:'steep terrain review',confirmed:'Clears R0',fails_on_lidar:'Fails R0',boundary_review:'Boundary review',weakened:'Discretion only'};
const units = {floor:'m',vertical:'m',intermediate:'m',capacity:'days',road:'m'};
const names = {floor:'Above floor',vertical:'Relief',intermediate:'Return',road:'Road',capacity:'Capacity'};
const section = id => id.slice(4,7).replace(/^0+/,'')+'N '+id.slice(9,12).replace(/^0+/,'')+'E §'+id.slice(-3,-1);
function exposure(v) {
  return v.overhead ? v.area_m2+' m² of steep ground feeds this line from up to '+v.max_rise_m+' m above.'
    : 'No steep cells drain onto this line in the measured window.';
}
function load() {
  evidence ||= fetch(url).then(r=>{if(!r.ok) throw Error('Sweet Grass');return r.json();})
    .catch(error=>{evidence=null;throw error;});
  return evidence;
}

export async function reviewRow(){
  const {card,rows,lots,same_private}=await load();
  const r=rows[card.sweetGrass];
  const width=Math.max(...r.lots.flatMap(k=>lots[k].strips.map(s=>s.max_depth_m)));
  return {...card,measurements:{...r,outlineRecords:Object.values(lots),same_owner:same_private||undefined},summary:[
    card.tier+' · Base + North + West · '+(card.m2/10000).toFixed(2)+' ha',
    'Base lot · deed limits and recording unverified. See the land checks beside the map.',
    r.vertical_m+' m above floor · 15–25° return '+r.return_line.length_m.toFixed(2)+' m long · '+r.return_m+' m drop',
    '25° to below 35° '+card.pct_25_35.toFixed(2)+'% · ≥35° '+card.pct_ge35.toFixed(2)+'% of clipped terrain',
    'Raw steep gate '+r.gates.steep.value+' vs '+r.gates.steep.threshold+' · longest >35° run '+r.steep_max_run_m+' m on north vs 100 m',
    'Base + west comparison · '+rows['base-west'].steep_max_run_m.toFixed(2)+' m vs 100 m',
    'Road '+r.road_m.toFixed(2)+' m · winter access unknown · PAD-US strips excluded up to '+width.toFixed(3)+' m wide',
    'Avalanche exposure · '+exposure(r.return_exposure)+' West descent has overhead steep terrain. This is not a safety assessment.'
  ]};
}

const closeURL=new URL('./close.json',import.meta.url);
let followup;
async function closePanel(){
  followup ||= fetch(closeURL).then(r=>{if(!r.ok) throw Error('Sweet Grass evidence');return r.json();})
    .catch(()=>{followup=null;return null;});
  const d=await followup;
  if(!d)return '<div>Updated road and title evidence unavailable.</div>';
  const best=d.layouts[d.preferred], patent=d.title.glo['40111708101010000'].rows[0];
  const north=d.layouts['base-north-east'], south=d.layouts['base-east-south'];
  const label=key=>key.split('-').map(title).join(' + ');
  const cases=Object.entries(d.layouts).map(([key,v])=>{
    const margins=Object.entries(v.failed).filter(([k])=>k!=='steep').map(([k,n])=>k+' margin '+n).join(' · ');
    return '<p><b>'+key.split('-').map(title).join(' + ')+'</b> · '+(v.connected?verdict[v.status]:'disconnected diagnostic')+'<br>'+v.vertical_m+' m above floor · '+v.return_m+
      ' m return · '+v.steep_max_run_m+' m steep run · '+v.road_m+' m to road<br>'+v.reason+
      (margins?'<br>'+margins:'')+'</p>';
  }).join('');
  const road=d.route.segments.map(s=>'<li>'+s.length_m.toFixed(1)+' m · '+s.jurisdiction+
    ' · '+s.land+' · winter '+s.winter+' · legal '+s.legal.replaceAll('_',' ')+'</li>').join('');
  const lots=Object.entries(d.neighbors).filter(([,v])=>v.basis!=='benchmark').map(([id,v])=>
    '<li>'+id+' · '+v.acres.toFixed(2)+' acres · '+v.prop_type+' · '+v.basis+'</li>').join('');
  return `<div data-sg-close><strong>Recommended road layout · ${label(d.preferred)}</strong>
    <div>Two same-owner lots clear every R0 gate. Road gap ${best.road_m} m · return ${best.return_m} m · capacity ${best.days} days · longest steep run ${best.steep_max_run_m} m.</div>
    <div>Base + East + South also clears R0. Capacity rises to ${south.days} days with no extra return.</div>
    <div>Steep terrain review · Base + North + East · road gap ${north.road_m} m · ${north.vertical_m} m above floor · return ${north.return_m} m · capacity ${north.days} days · longest steep run ${north.steep_max_run_m} m. The cat loop and return avoid sustained steep cells. Your selected lots stay unchanged.</div>
    <div>No verified public approach. The benchmark has a 749.45 m gap. The first mapped winter service starts 22.86 km along that approach, or 22.11 km from the mapped start on East. Winter access remains unknown.</div>
    <div><a href="${patent.url}" target="_blank" rel="noopener">Forest Service exchange patent ${patent.accession}</a> · signed 16 November 2021 for the base section. Federal reservation flagged, mineral reservation not flagged. Recorded rights unverified.</div>
    <div>Federal historic or cultural easement · ${d.easements.overlap_m2.toFixed(2)} m² on the base, ${d.easements.easement_pct.toFixed(5)}% of the benchmark. Terms unknown. South has an authorized oil and gas lease overlap. Resort and club check pending.</div>
    <details><summary>12 neighbours and 28 lidar comparisons</summary><ul>${lots}</ul>${cases}</details>
    <details><summary>Road segments and unsent requests</summary><ol>${road}</ol>
      <a href="snowrecon_records_requests/sweet_grass_roads.md">County road draft</a> ·
      <a href="snowrecon_records_requests/sweet_grass_recorder.md">Recorder draft</a></details>
    <a href="${closeURL}" download="sweet-grass-evidence.json">Measurements and sources</a></div>`;
}

export async function attach(map,slot,initial='base') {
  const [data,close]=await Promise.all([load(),closePanel()]);
  const audit=await followup;
  if(!slot.isConnected || !map.getContainer().isConnected) return;
  const panel=document.createElement('section');
  panel.id='sweetGrass';
  panel.className='snow-metrics';
  panel.style.cssText='overflow-wrap:anywhere;line-height:1.5';
  panel.innerHTML=`<strong>Sweet Grass · compare neighbouring lots</strong>
    <div>Votes and pins stay with ${label(data.rows[initial])}. Changing the map only compares terrain.</div>
    <div>Owner type · ${data.same_private?'Private · same recorded owner on all five lots per Montana DNRC cadastral':'Unknown'}</div>
    ${close}
    <div>Land exchange · <a href="${data.sources.exchange}" target="_blank" rel="noopener">USFS South Crazy Mountains Land Exchange, project 56687</a>.
      Reported January 2022 closing and base transfer unverified.</div>
    <div>Deed limits · easement terms unverified. Reported restrictions include a commercial development ban
      except for one recreation cabin and a 1.03-acre no-disturbance reservation. Recording unverified.</div>
    <div>Easement map · <a href="${data.sources.easements.state}" target="_blank" rel="noopener">Montana statewide</a>
      and <a href="${data.sources.easements.mlr}" target="_blank" rel="noopener">Montana Land Reliance</a> ·
      ${data.easement_check.counts.state===0 && data.easement_check.counts.mlr===0?'no mapped easement overlap':'unknown'}.
      These two layers cover conservation easements. PAD-US 4.1 separately maps a federal historic or cultural easement on the base. Its relationship to the reported reservation is unknown.</div>
    <div>Winter road access · ${data.winter_access} at the parcel boundary</div>
    <div>Sale status · ${data.sale_status}</div>
    <label>Map <select style="max-width:100%;font-size:16px;min-height:44px" aria-label="Sweet Grass configuration"></select></label>
    <div data-result></div>
    <a download="sweetgrass.json" href="${url}">Download all measurements and paths</a>`;
  slot.before(panel);
  const select=panel.querySelector('select');
  for(const [key,row] of Object.entries(data.rows)) select.add(new Option(label(row),key));
  select.value=initial;
  const overlay=L.featureGroup().addTo(map);
  function paint(geometry,style){
    return L.geoJSON(geometry,{interactive:false,style}).addTo(overlay);
  }
  function line(route,color,extra){
    if(route) paint({type:'LineString',coordinates:route.polyline},{weight:4,color,...extra});
  }
  function render(zoom){
    overlay.clearLayers();
    const row=data.rows[select.value],land=row.land;
    paint(data.neighbors,{color:'#fff',weight:1,opacity:.65,fill:false});
    const bounds=L.latLngBounds([]);
    for(const [key,lot] of Object.entries(data.lots)){
      const chosen=row.lots.includes(key);
      const polygon=paint(lot.geometry,{className:'sg-lot',color:'#fff',weight:chosen?3:1.5,opacity:chosen?1:.72,fill:false});
      if(chosen) bounds.extend(polygon.getBounds());
      for(const strip of lot.strips) paint(strip.geometry,{className:'sg-strip',weight:3,color:'#ff9945'});
    }
    const review=select.value===data.card.sweetGrass;
    if(review) line(row.loop_cat,'#a283ff',{className:'sg-loop',weight:6,dashArray:'4 4'});
    line(row.return_line,'#00e5c0',{className:'sg-return'});
    const descent=review?data.rows['base-west']:row;
    if(review) line(row.cat,'#56bfff',{className:'sg-cat',dashArray:'10 5'});
    if(descent.descent) line(descent.descent,'#fff176',{className:'sg-into-base',dashArray:'7 6'});
    for(const v of [row.return_exposure,descent.descent_exposure]){
      for(const patch of v?.patches||[]) paint(patch,{className:'sg-overhead',color:'#ff476e',weight:3,fillOpacity:.85});
    }
    if(zoom) map.fitBounds(bounds.pad(.12),{animate:false});
    const misses=Object.entries(row.failed).map(([k,v])=>k==='steep'?
      'Steep run exceeds 100 m by '+(-row.steep_margin_m)+' m':
      names[k]+(k==='road'?' over by ':' short by ')+(-v)+' '+units[k]);
    const sections=Object.entries(land.usfs_sections).map(([id,m])=>section(id)+(m?'':' (corner)'));
    const strips=row.lots.map(key=>{
      const lot=data.lots[key];
      return '<div>'+title(key)+' · '+lot.parcel+' · road '+data.rows[key].road_m+' m<br>'+
        (lot.strips.length?lot.strips.map(s=>'PAD-US strip excluded · '+s.max_depth_m+' m inward · '+s.area_m2+' m² · deepest at '+[...s.deepest_lonlat].reverse().join(', ')).join('<br>'):'No PAD-US overlap')+'</div>';
    });
    panel.querySelector('[data-result]').innerHTML=`
      <strong>${review?data.card.tier:verdict[audit?.layouts[select.value]?.status||row.status]} · ${label(row)}</strong>
      <div>${misses.join('<br>')}</div>
      <div>Teal · best 15–25° return ${row.return_m} m. ${exposure(row.return_exposure)}</div>
      ${review?`<div>Violet dots · cat ascent ${row.loop_cat.length_m.toFixed(2)} m to the return start. Blue dashes · summit cat ascent ${row.cat.length_m.toFixed(2)} m from the foot of the north return. Its upper end differs from the return start. Both cat lines, return and west descent touch no cells in steep runs ≥100 m.</div>`:''}
      ${descent.descent?`<div>Yellow dashes · ${review?"west ":""}descent into base ${descent.descent.vertical_m} m. ${exposure(descent.descent_exposure)}</div>`:''}
      <div>Pink · overhead terrain above 35°. Terrain screening only. No avalanche forecast.</div>
      <div>Orange · disputed boundary strips removed from routes and ski area.</div>
      <details><summary>Gates, boundaries and access</summary>
      <div>R0 floor ${row.floor_m} m · road from group ${row.road_m} m</div>
      <div>Above floor ${row.vertical_m} m · relief ${row.gates.vertical.value} m</div>
      <div>Above 35° · ${row.pct_35p.toFixed(2)}% · longest run ${row.steep_max_run_m} m</div>
      <div>Cat ${row.cat?'yes':'no'} · tracked ${row.tracked?'yes':'no'} · T-bar ${row.tbar.feasible?'yes':'no'} · ${row.days} days</div>
      <div>USFS · ${sections.join(', ')||'no contact'} · roadless overlap ${land.roadless_m2} m² · wilderness overlap ${land.wilderness_m2} m²</div>
      <div>Winter access unknown. Road distance does not establish access.</div>
      ${strips.join('<hr>')}</details>`;
  }
  select.onchange=()=>render(true);
  render(false);
}
