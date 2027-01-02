import {screenLand as globalScreen,resortLast,resort} from './snowrecon_us/land-status.js';
import rule10 from './snowrecon_us/rule10-us34/cards.js';
export {resortLast};
export {rule10Notice} from './snowrecon_us/rule10-us34/notice.js';

export function screenLand(tab,v) {
  globalScreen(tab,v);
  const review=rule10[v.snowrecon_id||v.id];
  // Local evidence can block a lead but never clear the national screen.
  if(review?.land_status===resort) v.land_status=resort;
  return v;
}
export {landNotice,landLabel} from './snowrecon_us/land-status.js';

// Shards stay outside the listing inventory and the verified planner lanes.
export const regions = {
  'b71-largelot':'Japan · Large parcel survey',
  'b71-formerski':'Honshu · Former ski areas',
  'hok-b71':'Hokkaido · Steep belt survey',
  'r145':'Hokkaido · Snow agreement misses',
  'r161':'Hokkaido · Corridor growth',
  'r170':'Hokkaido · Public sources',
  'r169':'Hokkaido · Public map check',
  'r168':'Hokkaido · Archive coverage',
  'r167':'Hokkaido · Fresh corridor',
  'r166':'Hokkaido · Road currency',
  'r165':'Hokkaido · Native routes',
  'r164':'Hokkaido · Terrain evidence',
  'r163':'Hokkaido · Native coverage',
  'r162':'Hokkaido · Relief first',
  'r160':'Hokkaido · Within 1 km',
  'r159':'Japan · Coverage audit',
  'r158':'Road review with penalty',
  'r157':'Hokkaido lift resolution',
  'r156':'Hokkaido adjoining lots',
  'r155':'Hokkaido archive review',
  'r154':'Native coverage review',
  'r153':'Northern Tohoku and Hokkaido',
  'r152':'Hokkaido · Deferred blocks',
  'r151':'Hokkaido · Outer band survey',
  'r149':'Hokkaido · Akaigawa road review',
  'otaru-r143':'Hokkaido · Snow and access survey',
  'r179':'Hokkaido · terrain atlas',
  'r178':'Hokkaido · native corridors',
  'r177':'Hokkaido · return bounds',
  'r176':'Hokkaido · terrain gaps',
  'r175':'Hokkaido · Sapporo snow survey',
  'r174':'Hokkaido · Cached road corridors',
  'r173':'Hokkaido · Otaru approaches',
  'r171':'Hokkaido · Site index',
  'yubari-ring':'Yubari · MOJ lots',
  'sapporo-verified':'Sapporo · Whole lots',
  'furano-verified':'Furano · MOJ lots',
  'sweetgrass':'Hokkaido · Adjoining lots',
  alaska:'Alaska',
  'verified-fringe':'Hokkaido · Audited lots',
  'discretion-sweep':'Hokkaido · Discretion survey',
  'furano-amx':'Furano · AMX audit pending',
  'backlog-106':'Lift growth · Run 109',
  'furano-followup':'Biei · operating review',
  'backlog-105':'Yoichi · Run 108',
  'top-picks':'Hokkaido · Top picks', 'fringe':'Rusutsu fringe · Run 99',
  'capacity-new-sites':'Storm capacity · Run 103', 'rankoshi-resume':'Rankoshi · Run 98',
  'furano-roads':'Furano roads · Run 97', ashibetsu:'Ashibetsu · Run 100',
  'nv-sweep':'Nevada high ground', 'pnw-recovery':'Pacific Northwest · recovery',
  'or-gaps':'Douglas County, OR', 'mtidwy-recovery':'MT / ID / WY · recovery',
  'mt-assemblies-3':'Montana · return extensions',
  'mt-assemblies-2':'Montana assemblies · wave 2',
  'orwa-assemblies-2':'Eastern Oregon & Washington · assemblies 2',
  'pnw-assemblies':'Pacific Northwest · assemblies',
  'orwa-assemblies-3':'OR / WA · return extensions',
  'pnw-sweep':'Pacific Northwest', 'id-sweep':'Idaho high ground',
  'fs-edge':'Forest edges · ID, WY, UT, OR, NV, MT and WA',
  'owner-blocks':'Montana · connected parcels', 'owner-windows':'Montana · extended search',
  clearwater:'Clearwater', 'swan-bigbelt':'Swan & Big Belts',
  'bigbelt-seam':'Big Belt seam', swmt:'Southwest Montana',
  'central-mt':'Central Montana', garnet:'Garnet', 'wy-ranch':'Wyoming ranch',
  wyoming:'Wyoming & Idaho backups', payette:'Payette', plateaus:'Utah plateaus',
  'south-cascades':'South Cascades', carson:'Carson', utah:'Utah',
  'central-cascades':'Central Cascades', 'wa-west':'Western Washington',
  'warners-east-cascades':'Warners & East Cascades', 'east-or':'Eastern Oregon',
  colorado:'Colorado'
};
const japan = new Set(['discretion-sweep','backlog-106','backlog-105','capacity-new-sites','rankoshi-resume','ashibetsu','furano-roads','top-picks','fringe','decisions','landsale','japan','bst','returns','verify-doyu',
  'hokkaido-batch','resort-belt','hokkaido-screen','honshu','clearable','north44',
  'multiparcel','rankoshi','snowrecon-furano']);
japan.add('furano-amx');
japan.add('hok-b71');
japan.add('b71-formerski');
japan.add('b71-largelot');
japan.add('r145');
japan.add('r149');
japan.add('r161');
japan.add('r170');
japan.add('r169');
japan.add('r168');
japan.add('r167');
japan.add('r166');
japan.add('r165');
japan.add('r164');
japan.add('r163');
japan.add('r162');
japan.add('r160');
japan.add('r159');
japan.add('r158');
japan.add('r157');
japan.add('r156');
japan.add('r155');
japan.add('r154');
japan.add('r153');
japan.add('r152');
japan.add('r151');
japan.add('otaru-r143');
japan.add('r179');
japan.add('r178');
japan.add('r177');
japan.add('r176');
japan.add('r175');
japan.add('r174');
japan.add('r173');
japan.add('r171');
japan.add('yubari-ring');
japan.add('sapporo-verified');
japan.add('furano-verified');
japan.add('sweetgrass');
japan.add('verified-fringe');
// Historical lists are scoped to a report link. They stay out of the
// published rankings, research inventory and planner recommendations.
const dossier = globalThis.location?.hash.match(/^#snowrecon-(dossier-([a-z0-9_-]+))(?:\?|$)/);
if(dossier){
  regions[dossier[1]]='Survey archive · '+dossier[2].replace(/[-_]/g,' ');
  if(!dossier[2].startsWith('us-')) japan.add(dossier[1]);
}
export const country = tab => japan.has(tab) ? 'Japan' : tab==='elsewhere' ? 'Other' : 'USA';

japan.add('furano-followup');
function candidate(site, existing) {
  const {id,map,needs}=site;
  const [lon,lat]=site.low || site.center || map.base.coordinates.flat(Infinity);
  const lots=map.parcels;
  const area=[site.town||site.municipality,lots[0].所在,lots.map(p=>p.地番).join(', ')].join(' ');
  const tier=site.tier || (needs.includes('discretion')?'discretion':site.lane==='conditional'||id.startsWith('R93-')?'conditional':'unverified');
  return {snowrecon_id:id,code:id,cf:'Japan',rg:'Hokkaido',lat,lon,a:area,name:area,
    u:existing?.u || `https://www.google.com/maps?q=${lat},${lon}#${id}`,
    m2:lots.reduce((n,p)=>n+p.area_m2,0),plotGeometry:map.base,
    members:lots.map(p=>p.geometry),review:{...site,area,tier}};
}

// Keep the original vote key and parcel evidence. A reduction has its own
// measured geometry. Never carry a parent's terrain or capacity onto it.
export function lotLabel(count,policy){
  const label=count+' lot'+(count===1?'':'s');
  return count>policy.pitch_max_lots
    ? label+' · not pitched (≥ '+(policy.pitch_max_lots+1)+' lots, '+policy.source.split(' ').slice(0,2).join(' ')+')' : label;
}

function byLots(rows,report){
  const results=new Map(report.rows.map(r=>[r.id,r]));
  return rows.map(source=>{
    const result=results.get(source.snowrecon_id);
    const row=result?.site?candidate(result.site,source):source;
    if(result?.site) {
      row.originalReview=source.review;
      if(source.candidate) row.candidate=source.candidate;
    }
    const v=row.review;
    v.lot_count=v.map.parcels.length;
    v.lotLabel=lotLabel(v.lot_count,report.policy);
    if(result){
      const count=result.trials.length;
      v.lotSearch=result.site?'reduced from '+result.original+' lots · pending acceptance':
        result.status==='dem1a_pending'?'Terrain tiles pending':
        result.status==='cap'?'No reduction in '+count+' trials · search capped':
        'No smaller eligible subset passed · '+count+' tested';
    }
    return row;
  }).sort((a,b)=>a.review.lot_count-b.review.lot_count);
}

export function register(base,catalog,{readJSON,westernListing,findListing}) {
  const cache=new Map(), pending=new Map(), notices=new Map();
  // These pages stored bare IDs locally before they had Swipe votes.
  const legacy=new Map();
  for(const tab of ['carson','plateaus','utah']){
    try{
      const ids=JSON.parse(localStorage.getItem('snowrecon_'+tab+'_keeps_v1'));
      if(Array.isArray(ids)&&ids.length) legacy.set(tab,new Set(ids));
    }catch{} // Storage can be unavailable.
  }
  const handles=tab=>tab==='decisions'||Object.hasOwn(regions,tab);
  async function load(tab) {
    if(tab.startsWith('dossier-')){
      const {archive}=await import('./dossiers/rows.js');
      return archive(tab,readJSON,new URLSearchParams(location.search).get('plot'));
    }
    function listingFor(v){
      const failed=v.tier==='fail';
      screenLand(tab,v);
      const listing=westernListing({...v,deck:'west-us',snowrecon_id:v.snowrecon_id||v.id,m2:v.m2??v.acres*4046.856});
      listing.rejected=failed;
      return listing;
    }
    if(tab==='b71-largelot') return (await import('./snowrecon_b71_r10.js')).cards(readJSON);
    if(tab==='b71-formerski') return (await import('./snowrecon_b71_r9.js')).cards(readJSON,false);
    if(tab==='hok-b71') {
      const belt=await import('./snowrecon_hok_b71.js');
      const road=await import('./snowrecon_hok_b71_r2.js');
      const gaps=await import('./snowrecon_hok_b71_r3.js');
      const blocks=await import('./snowrecon_hok_b71_r4.js');
      return [...await belt.cards(readJSON), ...await road.cards(readJSON), ...await gaps.cards(readJSON), ...await blocks.cards(readJSON), ...await (await import('./snowrecon_hok_b71_r5.js')).cards(readJSON), ...await (await import('./snowrecon_b71_r9.js')).cards(readJSON,true)];
    }
    if(tab==='r145') return (await import('./snowrecon_r145.js')).cards(readJSON);
    if(tab==='r161') return (await import('./snowrecon_r161.js')).cards(readJSON);
    if(tab==='r179') return (await import('./snowrecon_r179.js')).cards(readJSON);
    if(tab==='r178') return (await import('./snowrecon_r178.js')).cards(readJSON);
    if(tab==='r177') return (await import('./snowrecon_r177.js')).cards(readJSON);
    if(tab==='r176') return (await import('./snowrecon_r176.js')).cards(readJSON);
    if(tab==='r175') return (await import('./snowrecon_r175.js')).cards(readJSON);
    if(tab==='r174') return (await import('./snowrecon_r174.js')).cards(readJSON);
    if(tab==='r173') return (await import('./snowrecon_r173.js')).cards(readJSON);
    if(tab==='r171') return (await import('./snowrecon_r171.js')).cards(readJSON);
    if(tab==='r170') return (await import('./snowrecon_r170.js')).cards(readJSON);
    if(tab==='r169') return (await import('./snowrecon_r169.js')).cards(readJSON);
    if(tab==='r168') return (await import('./snowrecon_r168.js')).cards(readJSON);
    if(tab==='r167') return (await import('./snowrecon_r167.js')).cards(readJSON);
    if(tab==='r166') return (await import('./snowrecon_r166.js')).cards(readJSON);
    if(tab==='r165') return (await import('./snowrecon_r165.js')).cards(readJSON);
    if(tab==='r164') return (await import('./snowrecon_r164.js')).cards(readJSON);
    if(tab==='r163') return (await import('./snowrecon_r163.js')).cards(readJSON);
    if(tab==='r162') return (await import('./snowrecon_r162.js')).cards(readJSON);
    if(tab==='r160') return (await import('./snowrecon_r160.js')).cards(readJSON);
    if(tab==='r159') return (await import('./snowrecon_r159.js')).cards(readJSON);
    if(tab==='r158') return (await import('./snowrecon_r158.js')).cards(readJSON);
    if(tab==='r157') return (await import('./snowrecon_r157.js')).cards(readJSON);
    if(tab==='r156') return (await import('./snowrecon_r156.js')).cards(readJSON);
    if(tab==='r155') return (await import('./snowrecon_r155.js')).cards(readJSON);
    if(tab==='r154') return (await import('./snowrecon_r154.js')).cards(readJSON);
    if(tab==='r153') return (await import('./snowrecon_r153.js')).cards(readJSON);
    if(tab==='r152') return (await import('./snowrecon_r152.js')).cards(readJSON);
    if(tab==='r151') return (await import('./snowrecon_r151.js')).cards(readJSON);
    if(tab==='r149') {
      const cards=await (await import('./snowrecon_r149.js')).cards(readJSON);
      const access=await readJSON('snowrecon_r150.json');
      for(const card of cards) if(card.snowrecon_id===access.id){
        const x=access.choices.c;
        card.review.amxLines.splice(4,1,
          card.review.amxLines[4].split('Potential avalanche')[0]+'Avalanche model reaches lift, descent and cat route. No modeled reach on the mapped approach. Field assessment required.',
          'Base 624 · Cat route '+x.cat.length.toFixed(2)+' m at up to '+x.cat.maxDegrees.toFixed(2)+'°. Access '+x.access.total.toFixed(2)+' m including off-road connectors. Legal status unknown.');
      }
      return cards;
    }
    if(tab==='otaru-r143') return (await import('./snowrecon_otaru_r143.js')).cards(readJSON);
    if(tab==='yubari-ring') return (await import('./snowrecon_yubari_ring.js')).cards(readJSON);
    if(tab==='sapporo-verified') return (await import('./snowrecon_sapporo_verified.js')).cards(readJSON);
    if(tab==='furano-verified') return (await import('./snowrecon_furano_verified.js')).cards(readJSON);
    if(tab==='sweetgrass') return (await import('./snowrecon_sweetgrass_niseko.js')).cards(readJSON);
    if(tab==='verified-fringe') return (await import('./snowrecon_verified_fringe.js')).cards(readJSON);
    if(tab==='furano-amx') return (await import('./snowrecon_fewlot_furano.js')).cards(readJSON);
    if(tab==='top-picks'){
      const [book,report]=await Promise.all([readJSON('snowrecon_candidate_book_v2.json'),readJSON('snowrecon_lot_min.json'),import('./snowrecon_candidate_book.js')]);
      window.CandidateBook.setBook(book);
      return byLots(book.groups.map(s=>({...candidate(s,findListing(s.id)),candidate:s})),report);
    }
    if(tab==='fringe'){
      // One review identity, including votes and note pins, across both views.
      await ensure('top-picks');
      return plots('top-picks').filter(r=>r.snowrecon_id.startsWith('R99-'));
    }
    if(tab==='discretion-sweep'){
      const {rows,pitch_max_lots}=await readJSON('snowrecon_discretion_sweep.json');
      return rows.filter(r=>r.tier==='discretion' && r.lot_count<=pitch_max_lots).map(r=>{
        const [lon,lat]=r.point, id=r.outline.slice(0,12);
        return {snowrecon_id:id,code:id,cf:'Japan',rg:'Hokkaido',lat,lon,a:r.town,name:r.town,
          u:`https://www.google.com/maps?q=${lat},${lon}#${r.outline}`,m2:r.ha*10000,
          members:r.members,plotGeometry:r.geometry,review:{...r,sweep:true}};
      });
    }
    if(tab==='furano-followup') return (await import('./snowrecon_furano_followup.js')).cards(readJSON);
    if(tab==='backlog-106'){
      const {cards}=await import('./snowrecon_backlog_106.js');
      return byLots(await cards(readJSON,candidate),await readJSON("snowrecon_lot_min.json"));
    }
    if(tab==='capacity-new-sites'){
      // Reuse the source plots and vote URLs. Expanded tiers are evidence only.
      const [report]=await Promise.all([readJSON('snowrecon_capacity_new_sites.json'),ensure('top-picks')]);
      const sites=new Map(plots('top-picks').map(r=>[r.snowrecon_id,r]));
      return Object.entries(report.sites).map(([id,s])=>{
        const entry=sites.get(id);
        const row=entry.review.reduced_from?candidate(entry.originalReview,entry):entry;
        return {...row,candidate:null,review:{...row.review,capacity:s.tiers}};
      });
    }
    if(country(tab)==='Japan'){
      const files={
        'backlog-105':['backlog_105'],
        decisions:['decisions','current_cards'],
        'rankoshi-resume':['rankoshi_resume'],
        'furano-roads':['furano_roads'], ashibetsu:['ashibetsu_g02_22']
      };
      const sources=await Promise.all(files[tab].map(f=>readJSON('snowrecon_'+f+'.json')));
      const rows=sources.flatMap(d=>d.sites||d.cards||d.groups).map(s=>candidate(s,findListing(s.id)));
      return rows.length?byLots(rows,await readJSON('snowrecon_lot_min.json')):rows;
    }
    if(tab==='orwa-assemblies-3'){
      const {totals}=await readJSON('snowrecon_us/orwa-assemblies-3/report.json');
      notices.set(tab,totals.seeds+' seeds · '+totals.routed+' extensions · '+totals.passes+' passes. Rejected examples show the measured routes and failed gates.');
    }
    if(tab==='fs-edge'){
      const [{registerAccess},access,west,montana,deep,north,idCounties,south,...states]=await Promise.all([
        import('./snowrecon_access.js'),readJSON('snowrecon_us/fs-edge/access.json'),
        readJSON('snowrecon_us/fs-edge/ornvut-access.json'),
        readJSON('snowrecon_us/fs-edge/mt/access.json'),readJSON('snowrecon_us/fs-edge/deep-3.json'),
        readJSON('snowrecon_us/fs-edge/wa-north-access.json'),
        readJSON('snowrecon_us/fs-edge/id-counties/access.json'),
        readJSON('snowrecon_us/fs-edge/wa-south/access.json'),
        ...['id','wy','ut','or','nv','mt','co','wa-north','id-counties','wa-south'].map(st=>readJSON('snowrecon_us/fs-edge/'+st+'.json'))
      ]);
      // Each access shard indexes its own points array.
      const plots={...access.plots};
      for(const [id,values] of Object.entries(west.plots)){
        plots[id]=values.map((value,i)=>i%2 ? value : value+access.points.length);
      }
      for(const [id,record] of Object.entries(montana.plots)){
        plots[id]=record.map((value,i)=>i%2 ? value : value+access.points.length+west.points.length);
      }
      const points=[...access.points,...west.points,...montana.points];
      for(const [id,record] of Object.entries(north.plots)){
        plots[id]=record.map((value,i)=>i%2 ? value : value+points.length);
      }
      points.push(...north.points);
      for(const [id,record] of Object.entries(idCounties.plots)){
        plots[id]=record.map((value,i)=>i%2 ? value : value+points.length);
      }
      points.push(...idCounties.points);
      for(const [id,record] of Object.entries(south.plots)){
        plots[id]=record.map((value,i)=>i%2 ? value : value+points.length);
      }
      points.push(...south.points);
      const rows=states.flatMap(s=>s.rows.concat(s.improvements||[]));
      const lidar=await readJSON('snowrecon_us/fs-edge/mt/lidar-complete.json');
      for(const row of rows) if(lidar[row.snowrecon_id]) row.routeCheck=lidar[row.snowrecon_id];
      // #355 predates the Utah shard. Prefer its native card when present.
      const ut=deep.monte_cristo;
      if(!rows.some(v=>v.snowrecon_id===ut.snowrecon_id)){
        rows.push(ut);
        plots[ut.snowrecon_id]=deep.travel.plots[ut.snowrecon_id].map((x,i)=>i%2?x:x+points.length);
        points.push(...deep.travel.points);
      }
      registerAccess(tab,{plots,points});
      notices.set(tab,states.map(state=>state.notice).filter(Boolean).join(' · '));
      return rows.map(row=>deep.lines[row.snowrecon_id]?
        {...row,dd_lines:deep.lines[row.snowrecon_id],dd_date:deep.date}:row).map(v=>({
        ...listingFor(v),review:v,plotGeometry:v.geometry,members:v.parcel_shapes,
        studyRoutes:{ski:v.routeCheck?.descent??v.descent,road:v.routeCheck?.cat??v.cat_line}
      }));
    }
    if(tab==='owner-blocks'||tab==='owner-windows'){
      const states=tab==='owner-blocks'?['id','wy','wa','or','nv','ut','ak']:[];
      const [skiAreas,...shards]=await Promise.all([
        readJSON('snowrecon_us/owner-windows/ski-areas.json'),
        readJSON('snowrecon_us/'+tab+'/layouts.json'),
        ...(tab==='owner-blocks'?[readJSON('snowrecon_us/lidar-id-south-nv.json').catch(()=>({rows:[]}))]:[]),
        ...states.map(state=>readJSON('snowrecon_us/owner-blocks/west/'+state+'/layouts.json'))
      ]);
      const rows=shards.flatMap(s=>s.rows);
      if(tab==='owner-blocks'){
        const close=await readJSON('snowrecon_us/sweetgrass/close.json');
        for(const v of rows) if(close.variants[v.snowrecon_id]) v.sweetEvidence=close.variants[v.snowrecon_id];
        const north=await readJSON('snowrecon_us/owner-blocks/west/id/lidar-north.json');
        rows.push(...north.rows);
        for(const v of rows) v.northLidar=north.lines[v.snowrecon_id];
        const audit=await readJSON('snowrecon_us/lidar-blocks-wywaut.json').catch(()=>({rows:[],lines:{}}));
        rows.push(...audit.rows);
        for(const v of rows) v.blockLidar=audit.lines[v.snowrecon_id] ?? v.blockLidar;
        const {reviewRow}=await import('./snowrecon_us/sweetgrass/sweetgrass.js');
        const audited=await reviewRow();
        const source=rows.find(v=>v.snowrecon_id===audited.snowrecon_id);
        if(source) source.measurements=audited.measurements;
      }
      return rows.map(v=>({
        ...listingFor(v),review:{...v,skiAreas:skiAreas[v.snowrecon_id]},plotGeometry:v.geometry,members:v.parcel_shapes,
        studyRoutes:v.cat_line.length && v.descent.length?{ski:v.descent,road:v.cat_line}:null
      }));
    }
    const file=tab==='central-mt'?'colorado/montana-index':tab==='wyoming'?'wyoming/screen':tab+'/index';
    let data=await readJSON('snowrecon_us/'+file+'.json');
    // This list shares a plot with owner-windows. Keep its existing-use
    // evidence even when Clearwater is opened first from a direct link.
    if(tab==='clearwater'){
      const areas=await readJSON('snowrecon_us/owner-windows/ski-areas.json');
      for(const v of data.rows) v.skiAreas=areas[v.snowrecon_id];
    }
    if(tab==='swan-bigbelt'){
      const blocks=await readJSON('snowrecon_us/broadwater/cards.json');
      for(const row of data.rows) if(blocks[row.snowrecon_id]) row.broadwater=blocks[row.snowrecon_id];
    }
    if(tab==='central-mt'){
      const {reviewRow}=await import('./snowrecon_us/sweetgrass/sweetgrass.js');
      data={...data,rows:[...data.rows,await reviewRow()]};
    }
    if(tab==='wy-ranch'){
      const delta=await readJSON('snowrecon_us/wy-ranch/rescreen.json');
      const windows=new Map(delta.windows.map(w=>[w.name,w]));
      data={...data,rows:[...delta.rows,...data.rows.map(v=>({...v,ranchAudit:windows.get(v.zone)}))]};
      notices.set(tab,'Absaroka rescreen · '+delta.rows.length+' new layouts · '+delta.tier_changes+' changes to existing results');
    }
    if(tab==='wyoming'){
      const snow=await readJSON('snowrecon_us/wyoming/snow-evidence.json');
      data={...data,rows:[...snow.rows,...data.rows]};
    }
    if(tab==='alaska'){
      const parts=await Promise.all(data.shards.map(id=>readJSON('snowrecon_us/alaska/'+id+'.json')));
      for(const part of parts) if(part.lines){
        for(const row of part.rows) row.neighbors={type:'MultiLineString',coordinates:row.neighbor_indices.map(i=>part.lines[i])};
      }
      data={rows:parts.flatMap(part=>part.rows),rejected:parts.flatMap(part=>part.rejected||[])};
      const survey=parts.filter(p=>p.lines).map(p=>p.notice).join(' · ');
      for(const row of data.rows) if(row.terrain_ready) row.survey=survey;
      notices.set(tab,parts.map(part=>part.notice).filter(Boolean).join(' · '));
    }
    const {rows,contexts,extensions,rejected=[],scanned,not_scanned,dem_gap}=data;
    const access=tab==='pnw-assemblies'
      ? await readJSON('snowrecon_us/pnw-assemblies/winter_access.json').catch(()=>null) : null;
    if(tab==='nv-sweep'){
      const elko=await readJSON('snowrecon_us/nv-sweep/r0-newcells.json');
      rows.push(...elko.rows);
      rejected.push(...elko.rejected);
      notices.set(tab,[scanned.length+' cells scanned',not_scanned.length+' cells not scanned',
        dem_gap.length?'elevation requests failed for '+dem_gap.length+(dem_gap.length===1?' cell':' cells'):'',elko.notice].filter(Boolean).join(' · '));
    }
    const order={pass:0,discretion:1};
    const neighbors=['east-or','south-cascades','wa-west','warners-east-cascades'].includes(tab);
    return rows.concat(rejected).map(v=>{
      // Ranks 384 and 459 intersect an operating footprint on both lots. Ownership remains unknown.
      if(['WEC-53037-20-15-08000-0001-20-15-09000-0001','EOR-41063-203143-3502-203159-4200'].includes(v.snowrecon_id)) v.resort_status='overlap';
      const listing=listingFor(v);
      if(tab==='mt-assemblies-2'||tab==='mt-assemblies-3'){
        listing.westNeighbors=contexts[v.seed];
        listing.priorSite=extensions[v.snowrecon_id]?.[0];
      }
      return {...listing,plotGeometry:v.geometry||{type:'GeometryCollection',geometries:v.parcels},
        members:v.parcel_shapes||v.parcels,review:v,
        ...(v.terrain_class && v.descent?.length && v.cat?.length && tab==='alaska'
          ? {studyRoutes:{ski:v.descent,road:v.cat}} : {}),
        winterAccess:access?.paths?.find(p=>p.representative===listing.snowrecon_id),
        neighborFile:neighbors?'snowrecon_us/'+tab+'/neighbors/'+encodeURIComponent(listing.snowrecon_id)+'.json':null,
        legacyKeep:legacy.get(tab)?.has(listing.snowrecon_id),
        rejected:listing.rejected||rejected.includes(v)};
    }).sort((a,b)=>(order[a.review.tier]??2)-(order[b.review.tier]??2));
  }
  function ensure(tab){
    if(!handles(tab)||cache.has(tab)) return;
    if(!pending.has(tab)) pending.set(tab,load(tab).then(rows=>{
      if(country(tab)==='USA'){
        rows.sort(resortLast);
        if(tab==='warners-east-cascades'||tab==='east-or') rows.sort((a,b)=>
          Number(a.review?.resort_status==='overlap')-Number(b.review?.resort_status==='overlap'));
      }
      cache.set(tab,rows);
    }).finally(()=>pending.delete(tab)));
    return pending.get(tab);
  }
  function plots(tab){ return handles(tab)?(cache.get(tab)||[]):base(tab); }
  function tabs(){
    const list=catalog();
    for(const [id,label] of Object.entries(regions)) list.push({id,label,rows:plots(id)});
    return list;
  }
  return {ensure,handles,plots,tabs,legacy,notices};
}

export function summary(r){
  if(r.review?.amxLines) return r.review.amxLines;
  const v=r.review;
  if(v.snowrecon_id?.startsWith('FSE-')){
    const neighbours={
      'FSE-MonteCristo-UT-17B604A7DF525E36':'Neighbour review · 7 contiguous candidates, 29 layouts including the original. All retain steep review and the same 173.411376953125 m lidar return on the comparison grid. SR-39 closes seasonally.',
      'FSE-28-MT-BC5A753D7453A623':'Neighbour review · All 4 adjoining lots are public. No eligible expansion or USGS 1 m coverage.',
      'FSE-32-MT-4143A39BE946148E':'Neighbour review · 2 same-owner neighbours, 4 layouts including the original. No USGS 1 m coverage to verify improvement.'
    }[v.snowrecon_id];
    const lines=[v.area+' · '+v.parcel,
      ...(v.routeCheck?[v.routeCheck.line]:[]),
      ...(neighbours?[neighbours]:[]),
      ...(v.lidar_followup?[v.lidar_followup]:[]),
      (v.tier==='pending_lidar' && v.lidar_class==='no_lidar' ? 'pending lidar (no 1 m coverage)' :
       v.lidar_audit ? 'Published '+v.tier.replaceAll('_',' ') :
        (v.lidar_followup?'Published layout · ':'')+v.tier.replaceAll('_',' ')+' · '+(v.lidar_followup&&v.lidar_class.startsWith('not checked')?'10 m map and metrics':'lidar '+v.lidar_class.replaceAll('_',' ')))+' · block '+v.block_id,
      v.block_basis ? v.lots.length+' lot'+(v.lots.length===1?'':'s')+' · '+v.block_basis+' · title unverified' :
      v.lots.length===1?'Single parcel · title unverified':v.same_owner?'Same-owner block · title unverified':'Contiguity only · ownership unknown'];
    if(v.snowrecon_id==='FSE-12-MT-E0EBF246D0D6F66C')
      lines.push('Easement review · No ground outside mapped easements in 26 small layouts. Public access closed on NCED records. Lift rights unknown.');
    if(v.snowrecon_id==='FSE-6-MT-13EA6937E34E8E9D')
      lines.push('Easement review · No clear layout passed. Best remaining return 153.733154296875 m, road 1,034.43 m, capacity 1.48 days. Lift rights unknown.');
    if(['FSE-309-WA-180C68A6D254C193','FSE-289-WA-A5A35121B8C52BC3'].includes(v.snowrecon_id))
      lines.push('Lidar unavailable · NOAA tile gaps. Pending usable 1 m coverage.');
    if(v.lidar_audit) lines.push(...v.lidar_audit,'Published measurements and mapped routes');
    if(v.block_basis && v.check?.penalty_points) lines.push('Steep terrain penalty · '+v.check.penalty_points+' points');
    if(v.check?.steep_review) lines.push('Steep terrain review · mapped cat and return avoid >35° cells. Avalanche safety unknown.');
    if(v.shortfall){
      const s=v.shortfall;
      lines.push((s.gate==='intermediate'?'Return':s.gate)+' '+s.value+' m · '+(-s.margin)+' m short of '+s.threshold+' m · discretion only');
    }
    if(v.tier==='near') lines.push('Capacity '+(-v.margin)+' days short of '+v.gates.capacity.threshold+' days');
    if(v.lidar_class==='no_lidar') lines.push('No 1 m product in the USGS index · 10 m measurements shown');
    if(v.road_status==='no intersecting road') lines.push('Road reach unverified · no mapped private connection');
    if(v.reason) lines.push('Lidar pending · '+v.reason+' · 10 m measurements shown');
    lines.push('Upper '+v.upper_lot+' · return '+v.return_lot+' · road '+v.road_lot,
      'Above floor '+v.vertical_m+' m · R0 floor '+v.floor_m+' m',
      '15–25° return '+v.return_m+' m · '+v.days.toFixed(2)+' days without refill',
      'Road '+v.road_m+' m · '+v.road_status,
      'Teal descent · dashed gold cat route · longest steep run '+v.steep_max_run_m+' m',
      ...(v.dd_lines ? ['Due diligence · '+v.dd_date, ...v.dd_lines] :
        [(v.own_type==='private'||v.owner_type==='private'?'Source class private. Owner type, ':'Owner type, ')+'exchange and deed limits, easements, winter access and sale status unknown.']));
    if(v.snowrecon_id.includes('-WA-') && v.strips.length) lines.push('Private class unverified · public overlap removed before terrain screening');
    for(const strip of v.strips) lines.push(strip.parcel+' · removed public strip '+(strip.max_width_m!=null?strip.max_width_m+' m wide · ':'')+strip.max_depth_m+' m deep · '+strip.area_m2+' m²');
    return lines;
  }
  if(v.terrain_class && v.snowrecon_id?.startsWith('AKB-')){
    const lines=[v.area+' · '+v.parcel,
      'Unverified · Terrain: '+v.terrain_class+' (return '+v.return_m+' m, '+v.dem+') · snow floor not validated (AK-0)',
      v.site.replaceAll('_',' ')+' · '+v.parcels.length+(v.parcels.length===1?' lot · ':' lots · ')+(v.basis==='same_owner'?'matching recorded names, title unverified':v.basis)+' · '+v.ownership.join(', '),
      'Raw relief '+v.drop+' m · TIGER road '+v.road_m.toFixed(1)+' m · private connection '+(v.private_road_link?'mapped':'unverified'),
      'Teal return · dashed gold cat route · longest steep run '+v.steep_max_run_m.toFixed(2)+' m · ≥35° '+v.pct_ge35.toFixed(1)+'%',
      'Reachable '+v.reachable_ac.toFixed(1)+' ac · terrain-only capacity '+v.dry_days.toFixed(2)+' days · snow capacity unknown'];
    if(v.failed.length) lines.push('Missed terrain gates · '+v.failed.join(', '));
    for(const [gate,short] of Object.entries(v.shortfall_m)) lines.push(gate+' '+short+' m short of 150 m');
    if(v.steep_review) lines.push('Steep terrain review · both mapped lines avoid >35° cells. Avalanche safety unknown.');
    if(v.ownership.includes('native_corporation')) lines.push('Native corporation land · eligibility unresolved');
    for(const strip of v.strips) lines.push('Public strip removed · '+strip.max_depth_m+' m deep · '+strip.area_m2+' m²');
    if(v.area==='Matsu, AK') lines.push('2022 Mat-Su snapshot · current boundaries unverified');
    lines.push('Exchange, restrictions, easements, winter access and sale status unknown');
    return lines;
  }
  if(v.block_basis && v.lidar_class){
    const lines=[v.area+' · '+v.parcel,
      v.tier+' · '+(v.known_site_variant?'known site variant':'new site')+' · '+v.lidar_class,
      v.same_owner?'Same-owner block · title unverified':v.block_basis==='same_owner'?'Single parcel · same-owner search':v.block_basis+' · common ownership unknown'];
    if(v.audit_line) lines.push(v.audit_line);
    if(v.blockLidar) lines.push(v.blockLidar);
    if(v.northLidar) lines.push(v.northLidar);
    if(v.northLidar?v.lidar_class==='confirmed_with_steep_review':!v.gates.steep.pass && v.cat_clear && v.return_clear) lines.push('Steep terrain review · mapped cat and return avoid sustained >35° cells. Avalanche safety unknown.');
    if(v.shortfall) lines.push(v.shortfall.gate+' '+v.shortfall.value+' m · '+(-v.shortfall.margin)+' m short of '+v.shortfall.threshold+' m');
    lines.push((v.currentLidar?'Lidar · ':v.blockLidar?'10 m screen · ':'')+'Above floor '+v.vertical_m+' m · '+(v.crbBound?'CR-B ≥':'15–25° return ')+v.return_m+' m',
      (v.cat_line.length && v.descent.length?'Teal descent · dashed gold cat route · ':'')+'Longest steep run '+v.steep_max_run_m+' m',
      'Upper '+v.upper_lot+' · return '+v.return_lot+' · road '+v.road_lot,
      'R0 floor '+v.floor_m+' m · road '+v.road_m.toFixed(1)+' m · '+v.days.toFixed(2)+' days without refill',
      v.lat.toFixed(6)+', '+v.lon.toFixed(6)+' · '+(v.m2/10000).toFixed(2)+' ha',
      'Mapped roads do not establish winter access.');
    for(const alt of v.discretion_variants) lines.push('Discretion variant · '+alt.parcel+' · vertical '+alt.vertical_m+' m · '+alt.gate+' '+alt.value+' m · '+(-alt.margin)+' m short of '+alt.threshold+' m');
    for(const strip of v.strips) lines.push(strip.parcel+' · PAD-US strip removed · '+strip.max_depth_m+' m deep · '+strip.area_m2+' m²');
    return lines;
  }
  if(v.cat_line && v.descent && typeof v.same_owner==='boolean'){
    const lots=v.parcel_shapes.length;
    const lines=[v.area+' · '+v.parcel,v.tier+' · '+lots+(lots===1?' lot':' lots'),
      lots===1?'Single parcel · title unverified':v.same_owner?'Matching recorded names · title unverified':'Different recorded names · multiple parties may be involved'];
    for(const hit of v.skiAreas||[]){
      const resort=({1254863688:'Big Sky Resort',1461424414:'Yellowstone Club'})[hit.way]||('ski area '+hit.way);
      lines.push('Existing use warning · '+hit.pct.toFixed(2)+'% overlaps mapped '+resort+' (OpenStreetMap). Verify rights and availability.');
    }
    if(v.sweetEvidence) lines.push('Owner type · '+v.sweetEvidence.owner_type.replaceAll('_',' ')+' · No verified public approach. Winter access and sale status unknown. Resort check pending.');
    if(v.sweet_restriction) lines.push('South Crazy exchange · reported commercial development restriction except one recreation cabin. Verify the easement and 1.03-acre reservation.');
    if(v.gates.steep.pass===false && v.cat_clear && v.return_clear) lines.push('Warning · steep terrain review · sustained steep terrain. Mapped cat and return avoid the sustained cells. Avalanche safety unknown.');
    if(v.shortfall) lines.push(v.shortfall.gate+' '+v.shortfall.value+' m · '+(-v.shortfall.margin)+' m short of '+v.shortfall.threshold+' m');
    lines.push('Above floor '+v.vertical_m+' m · '+(v.crbBound?'CR-B ≥':'15–25° return ')+v.return_m+' m',
      '25–35° terrain '+v.pct_25_35.toFixed(2)+'% · exposure ≥35° '+v.pct_35_plus.toFixed(2)+'%',
      'Longest sustained-slope run '+v.steep_max_run_m+' m · 100 m limit',
      (v.cat_line.length && v.descent.length?'Teal return · dashed gold cat route':'Incomplete route evidence')+' · '+v.days.toFixed(2)+' days without refill',
      'R0 floor '+v.floor_m.toFixed(2)+' m · road '+v.road_m.toFixed(1)+' m · winter access unknown',
      v.lat.toFixed(6)+', '+v.lon.toFixed(6)+' · '+(v.m2/10000).toFixed(2)+' ha'+(v.forest?' · within 10 m of USFS':''));
    if(v.tier==='fail') lines.push('Missed gates · '+Object.entries(v.gates).filter(([,g])=>!g.pass).map(([k])=>k).join(', '));
    for(const s of v.strips) lines.push(s.parcel+' · '+(s.layer==='pad'?'PAD-US':'MT public land')+' strip removed · '+s.max_depth_m.toFixed(4)+' m deep · '+s.area_m2.toFixed(3)+' m²');
    lines.push('Mapped easement overlap · state '+v.state_easement_m2.toFixed(1)+' m² · Montana Land Reliance '+v.land_trust_m2.toFixed(1)+' m². Coverage incomplete.');
    if(v.exchange_m2>0) lines.push('East Crazy exchange map overlap '+v.exchange_m2.toFixed(1)+' m² · check disposition');
    if(!v.sweet_restriction) lines.push('Exchange history unverified');
    return lines;
  }
  if(v.sweetGrass) return v.summary;
  if(v.sweep){
    const m=v.vertical, g=v.gates;
    const labels={'mesh_src=G02-22':'G02-22 normals',return_graded:'graded return',tbar_flag:'T-bar exception',
      moj2026_audit:'MOJ 2026 audit','verify-doyu':'prefectural forest check'};
    return [v.lot_count+' lots · '+v.town+' · '+v.ha.toFixed(2)+' ha',
      'Discretion · '+m.metric+' '+Number(m.measured_m).toFixed(2)+' m · '+Number(m.shortfall_m).toFixed(2)+' m short of '+m.cutoff_m+' m',
      'Exact vertical '+m.measured_m+' m · shortfall '+m.shortfall_m+' m',
      'Still needs '+v.needs.filter(n=>n!=='discretion').map(n=>labels[n]||n).join(' · '),
      ...v.shares.map(s=>'Alternative · shares '+s.lots+' lots with Run 115 '+s.hash+' · choose one'),
      'Relief '+v.relief.toFixed(2)+' m · natural median / p25 '+v.median.toFixed(2)+' / '+v.p25.toFixed(2)+' m',
      'Road '+g.road_m.toFixed(2)+' m · sustained steep '+g.steep.toFixed(2)+' m',
      'DEM1A cat route '+v.cat_km.toFixed(3)+' km · maximum '+v.cat_max_grade.toFixed(2)+'°',
      v.lane==='pending_moj'?'AMX geometry only · no lookup until MOJ audit':'Registry status · '+v.lane];
  }
  if(v?.furanoLines)return v.furanoLines;
  const exact=!!r.westNeighbors && v.tier==='discretion';
  const metres=x=>Number.isFinite(x)?(v.ak_region?x.toFixed(1):v.lotLabel?x.toFixed(2):exact?x:Math.round(x))+' m':'unverified';
  const assembly=/^(PNA|OW2|OW3)-/.test(r.snowrecon_id);
  const days=x=>Number.isFinite(x)?x.toFixed(2)+' days':'unverified';
  const lines=[v.area+(v.parcel?' · '+v.parcel:''),v.tier+(v.binding_gate?' · '+v.binding_gate:'')];
  if(v.broadwater) lines.push(...v.broadwater);
  if(v.ranchAudit){
    const a=v.ranchAudit;
    lines.push('Absaroka rescreen · report only',
      'Window snow floor '+a.old_floor_m.toFixed(2)+' → '+a.new_floor_m.toFixed(2)+' m',
      (a.band_m2/1e6).toFixed(2)+' km² in the new band · '+a.eligible_band_parcels.length+' eligible parcels · published tier unchanged');
  }
  if(v.wy_snow){
    const s=v.wy_snow, n=s.nearest, f=s.nearest_fit;
    lines[1]='Terrain-ready · snow unverified';
    lines.push('Snow evidence: no qualifying fit (R0 n='+s.n0+', R2 n='+s.n2+')',
      'Nearest SNTL/COOP with complete winters within 25 km and ±300 m: '+
        (n?n.id+' · '+n.snow_days.toFixed(1)+' vs 113 days ('+n.complete_seasons+' of 10 winters)':'none'));
    if(f) lines.push('Nearest with ten complete seasons · '+f.id+' · '+f.fit_snow_days.toFixed(1)+' vs 113 days');
    lines.push('Highest floor allowing 150 m vertical · '+s.floor_needed_m.toFixed(2)+' m');
  }
  if(v.ak_region){
    if(v.terrain_ready && v.ak_validation!=='validated') lines.push('terrain passes, snow floor not validated (AK-0)');
    if(v.site_id && v.site_id!==r.snowrecon_id) lines.push('Alternative layout for '+v.site_id);
    if(v.private_proxy) lines.push('Taxable parcel · private status unconfirmed');
    if(v.terrain_ready) lines.push('Transport feasible · no sustained slope over 35°');
    if(v.terrain_ready && v.survey) lines.push(v.survey);
    const lots=v.parcels.length;
    lines[0]+=' · '+lots+(lots===1?' lot':' lots');
    if(v.snowrecon_id.startsWith('AK-MSU-')) lines.push('2022 borough parcel snapshot · current boundaries unverified');
    if(v.steep_sustained) lines.push('Sustained slope over 35° · '+metres(v.steep_max_run_m));
    lines.push(v.ak_region+' · R0 '+(v.ak_validation==='validated'?'validated':'unverified'));
    if(v.ownership==='native_corporation') lines.push('Includes Native corporation land · eligibility unresolved');
  }
  if(r.priorSite && v.tier!=='Not a lead') lines.push((v.growth==="return"?"Extension of an earlier pass site":"Extension of an existing #240 pass site")+" · "+r.priorSite);
  const miss=v.miss||v.calibration?.shortfall;
  const gate=miss?.gate||v.shortfall_gate||v.binding_gate;
  if(v.currentLidar){
    lines.push('Lidar · above floor '+metres(v.vert_above_snowline_m)+(v.crbBound?' · CR-B ≥':' · return ')+metres(v.return_15_25_m));
  } else if(miss || v.tier==='discretion'||v.shortfall_m!=null){
    const measured={floor:v.vert_above_snowline_m,vertical:v.drop,intermediate:v.return_15_25_m};
    const value=Number(miss?.measured_m??miss?.value??measured[gate]);
    const cutoff=Number(miss?.cutoff_m??miss?.minimum??miss?.threshold??150);
    const label=miss?.metric||miss?.cutoff||({floor:'Vertical above floor',vertical:'Relief',intermediate:'Return'})[gate];
    if(exact && miss)
      lines.push(label+' '+value+' m · '+(-miss.margin)+' m short of '+cutoff+' m, included by discretion');
    else if((assembly || (v.ak_region && v.tier!=='unverified')) && miss)
      lines.push(`${label} ${value} m · ${-miss.margin} m short of ${cutoff} m`);
    else if(Number.isFinite(value))
      lines.push(`${label} ${value.toFixed(2)} m · ${(cutoff-value).toFixed(2)} m short of ${cutoff} m`);
  }
  if(r.cf==='Japan'){
    if(v.lotLabel) {
      lines[0]=v.lotLabel+(v.lotSearch?' · '+v.lotSearch:'')+' · '+lines[0];
    }
    if(v.shares_lots_with?.length) lines.push('Shared lots · choose one with '+v.shares_lots_with.join(', '));
    if(v.liftGrowth) lines.push(...v.liftGrowth);
    const needs={'mesh_src=G02-22':'G02-22 normals',return_graded:'Graded return',graded:'Graded return',
      'verify-doyu':'Registry check required',tbar_flag:'T-bar exception',Kamikawa:'Kamikawa v2'};
    lines.push(v.needs.map(n=>needs[n]||n).join(' · ')+' · access and ownership unverified',
      'Relief '+metres(v.relief)+' · median connected slope span '+metres(v.median)+' · road '+metres(v.road_m));
    if(v.graded?.some(Number.isFinite)) lines.push('Graded return (3 / 5 m) '+v.graded.map(metres).join(' / '));
    if(Array.isArray(v.capacity)) for(const c of v.capacity)
      lines.push('T'+c.tier+(c.informational?' (context only)':'')+' · capacity '+days(c.capacity_days)+' · refill '+days(c.storm_days));
  } else {
    if(assembly) {
      if(miss?.gate!=='floor') lines.push('Above floor '+v.vert_above_snowline_m+' m');
      if(miss?.gate!=='intermediate') lines.push('Return '+v.return_15_25_m+' m');
    }
    lines.push(r.ac+' acres · '+v.lat.toFixed(5)+', '+v.lon.toFixed(5),
      'Relief '+metres(v.drop)+' · floor '+metres(v.floor_m)+(assembly?'':' · above floor '+metres(v.vert_above_snowline_m??v.above_m)),
      (assembly || (v.ak_region && miss?.gate==='intermediate')?'Road ':'Return '+metres(v.return_15_25_m??v.return_m)+' · road ')+metres(v.road_m)+' · winter access unverified',
      'Private capacity '+days(v.private_days??v.calibration?.models?.private_tracked?.days_without_refill??v.capacity_days)+' · storm interval '+days(v.pilot_storm_days));
    if(v.growth==='return'){
      lines.push('Return extended '+v.extension.map(s=>s.direction+' via '+s.added).join(' · '),
        'USFS boundary within 10 m · '+v.usfs_shared_m+' m'+(v.inholding?' · inholding':''));
    } else if(r.westNeighbors && v.usfs_shared_m!=null)
      lines.push('USFS frontage '+v.usfs_shared_m+' m · '+(v.usfs_adjacent?'USFS within 50 m':'No USFS within 50 m')+(v.inholding?' · inholding':''));
    if(v.pilot_capacity_days!=null) lines.push('Pilot capacity '+days(v.pilot_capacity_days));
    if(v.station) lines.push('Station '+v.station+' · snow line uncertainty ± '+metres(v.se_m));
    if(v.gates && !v.currentLidar) lines.push(Object.entries(v.gates).map(([key,value])=>key+' '+(value==null?'?':value?'✓':'✕')).join(' · '));
  }
  return lines;
}
