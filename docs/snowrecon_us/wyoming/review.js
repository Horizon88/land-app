'use strict';
const el = id => document.getElementById(id);
const map = L.map('map', {zoomSnap: .1, zoomAnimation:false, attributionControl:false, maxZoom:17});
const group = L.featureGroup().addTo(map);
L.control.scale({imperial:false}).addTo(map);
const number = n => n == null ? 'Unverified' : n.toLocaleString('en-US',{maximumFractionDigits:2});
const metres = n => n == null ? 'Unverified' : number(n)+' m';
const yes = flag => flag ? 'Yes' : 'No';
let rows, visible, index, limits;
function metric(label,value) {
  const line = document.createElement('div');
  line.className='row';
  const key=document.createElement('span');
  key.textContent=label;
  const content=document.createElement('strong');
  content.textContent=value;
  line.append(key,content);
  el('metrics').append(line);
}
function render(i) {
  index=i;
  const v=visible[i];
  const backup=v.area.endsWith(', ID');
  history.replaceState(null,'','#'+v.id);
  el('prev').disabled=i===0;
  el('next').disabled=i===visible.length-1;
  el('position').textContent=(i+1)+' of '+visible.length;
  el('decision').className=backup?'unknown':'';
  el('decision').textContent=backup?'Idaho backup · Ownership unverified':'Rejected · '+({floor:'Snow floor',return:'Return route',road:'Road access'})[v.binding_gate];
  el('name').textContent=v.zone+' · '+v.area;
  el('keys').textContent=v.parcel;
  el('reason').textContent=backup
    ? (v.floor_m==null?'Snow floor and capacity also remain unverified.':'Terrain lead only. The county feed lacks ownership classification.')
    : v.binding_gate==='floor'
      ? (v.ski_ac===0?'No 15–35° ski terrain above the snow floor.':v.above_m+' m of vertical above the snow floor.')
      : v.binding_gate==='return' ? v.return_m+' m of continuous 15–25° return.' : v.road_m+' m to a mapped road.';
  el('metrics').replaceChildren();
  metric('Area',number(v.acres)+' ac');
  metric('Gross relief',metres(v.drop));
  metric('Snow floor',metres(v.floor_m));
  metric('Vertical above floor',metres(v.above_m));
  metric('15–25° return',v.return_m==null?'Not tested':metres(v.return_m));
  metric('Mapped road',metres(v.road_m));
  metric('Public edge within 50 m',[v.usfs?'USFS':'',v.blm?'BLM':''].filter(Boolean).join(' + ')||'Neither USFS nor BLM');
  metric('Storm interval',number(v.storm)+' days');
  if (v.cat!=null) {
    metric('Four-rider capacity',v.capacity==null?'Unverified':number(v.capacity)+' days');
    metric('Cat / T-bar / tracked',[v.cat,v.lift,v.tracked].map(yes).join(' / '));
  }
  el('location').textContent=v.lat.toFixed(6)+', '+v.lon.toFixed(6)+' · '+v.station;
  el('extra').textContent='Minimum relief '+limits.minimum_vertical_m+' m · Minimum return '+limits.minimum_return_m+' m. The '+limits.discretion_margin_m+' m exception requires all other gates to pass. '+(backup?'':'Later gates were not assessed.');
  group.clearLayers();
  const [w,s,e,n]=v.bounds;
  L.imageOverlay(v.id+'.png',[[s,w],[n,e]]).addTo(group);
  const style={color:'#ffffff',weight:1.6,opacity:1,fill:false};
  L.geoJSON({type:'MultiLineString',coordinates:v.neighbors},{style,interactive:false}).addTo(group);
  const lots=L.geoJSON(v.parcels,{style:{...style,weight:5},interactive:false}).addTo(group);
  L.geoJSON(v.parcels,{style:{color:'#22d3ee',weight:2.5,fillOpacity:.13},interactive:false}).addTo(group);
  map.fitBounds(lots.getBounds().pad(.24),{animate:false});
}
function filter(zone,id) {
  visible=rows.filter(v=>zone?v.zone===zone:v.area.endsWith(', WY'));
  render(Math.max(0,visible.findIndex(v=>v.id===id)));
}
fetch('screen.json').then(r=>r.json()).then(data=>{
  rows=data.rows;
  limits=data.thresholds;
  const wy=rows.filter(v=>v.area.endsWith(', WY'));
  el('summary').textContent=wy.length+' Wyoming options failed early gates. '+(rows.length-wy.length)+' Idaho backup leads remain unverified. These records are excluded from the shortlist.';
  for(const [zone,z] of Object.entries(data.zones)){
    const tr=el('counts').insertRow();
    for(const value of [zone,z.n,number(z.floor_m),z.queried,z.screened,z.relief_options,z.rejected.road,z.rejected.floor,z.rejected.return,z.evaluated]){
      tr.insertCell().textContent=value;
    }
    const items=rows.filter(v=>v.zone===zone);
    if(items.length) el('zone').add(new Option(zone+' · '+items[0].area.split(', ')[1]+' ('+items.length+')',zone));
  }
  const target=rows.find(v=>v.id===location.hash.slice(1));
  el('zone').value=target?.area.endsWith(', ID')?target.zone:'';
  el('zone').onchange=()=>filter(el('zone').value);
  el('prev').onclick=()=>render(index-1);
  el('next').onclick=()=>render(index+1);
  document.addEventListener('keydown',event=>{
    if(event.target.tagName==='SELECT'||el('map').contains(event.target)) return;
    if(event.key==='ArrowLeft') el('prev').click();
    if(event.key==='ArrowRight') el('next').click();
  });
  filter(el('zone').value,target?.id);
}).catch(e=>{el('summary').textContent='Screen unavailable. Reload to retry.';console.error(e);});
