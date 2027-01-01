// Each row defines the maximum, unit, explanation and fixed fraction of credit.
// Round each contribution once, then add integer tenths (including the ceiling).
const ramp=(low,high)=>x=>(x-low)/(high-low);
export const criteria=[
  ['road','Road distance',20,'m','Full through 100 m, zero at 1,500 m. Winter plowing is unverified.',ramp(1500,100)],
  ['vertical','Vertical above snow floor',15,'m','Zero at 100 m, full at 500 m of usable drop.',ramp(100,500)],
  ['back','Easy way back',15,'m','Continuous 15–25° return drop, full at 600 m.',ramp(0,600)],
  ['mix','15–35° terrain',4,'%','Full when at least 60% of the land is in this range.',ramp(0,60)],
  ['steep','Steep share',4,'%','Full at no terrain above 35°, zero at 30% or more.',ramp(30,0)],
  ['run','Longest steep section',4,'m','Full through 50 m above 35°, zero at 200 m.',ramp(200,50)],
  ['depth','Snow depth',8,'cm','Mapped normal depth, full at 150 cm.',ramp(0,150)],
  ['storm','Storm refill',4,'days','Full at 3 days or sooner, zero at 15 days.',ramp(15,3)],
  ['cat','Cat route',7,'m/km','Full at 150 m of vertical per round-trip kilometre. Where only one-way length is given, divide relief by twice that length.',ramp(0,150)],
  ['lift','Surface lift',3,'','Full for a feasible surface lift.',Number],
  ['days','Days of fresh tracks',6,'days','Four riders × six laps daily without refill. Full at five days. Documented 12-rider estimates scale by 12/4.',ramp(0,5)],
  ['lots','Lots to buy',4,'lots','Four points for one lot, one less for each additional lot.',ramp(5,1)],
  ['same','Same recorded owner',2,'','Full for a confirmed match. A single lot needs no match.',Number],
  ['view','Setting · view',2,'','Full for a reported clear sight line or mountain view.',Number],
  ['adjacent','Setting · public land',2,'','Full for mapped public land next door.',Number]
];
const number=(...xs)=>xs.find(Number.isFinite);
const flag=(...xs)=>xs.find(x=>typeof x==='boolean');
export function score(values){
  let earned=0,missing=0;
  const parts=criteria.map(([key,label,max,unit,why,fraction])=>{
    const x=values[key],known=Number.isFinite(x)||typeof x==='boolean';
    const ticks=known?Math.round(10*max*Math.max(0,Math.min(1,fraction(x)))):0;
    earned+=ticks;
    if(!known) missing+=max;
    const value=!known?'unknown':typeof x==='boolean'?(key==='same'&&values.lots===1?'single lot':x?'yes':'no'):
      +x.toFixed(2)+' '+(key==='lots'&&x===1?'lot':unit);
    return {key,label,max,why,value,points:ticks/10,known};
  });
  return {parts,total:earned/10,ceiling:(earned+10*missing)/10};
}

// The private model and the published rider-lap conversion are in
// snowrecon_us_gates.py and snowrecon_policy_report.py. Never substitute
// pilot_capacity_days (gross terrain) for above-floor private capacity.
function privateDays(r,v,tier){
  const id=r.snowrecon_id||'';
  const direct=number(v.private_days,v.calibration?.models?.private_tracked?.days_without_refill,
    v.calibration?.gates?.capacity?.value,v.active_capacity_days,v.days_without_refill,v.days,
    id.startsWith('WEC-')?v.capacity_days:null,id.startsWith('WY-')?v.capacity:null);
  if(direct!=null) return direct;
  if(v.assumptions?.laps_per_day===6 && [4,12].includes(v.assumptions.riders) && Number.isFinite(v.capacity_days))
    return v.capacity_days*v.assumptions.riders/4;
  const commercial=v.capacityRiders===12||r.batch||v.hb||
    ['orid','ruby','japan','montana'].includes(r.deck);
  const twelve=number(r.cf==='Japan'?tier?.capacity_days:null,commercial?v.capacity_days:null);
  return twelve==null?undefined:twelve*3;
}

export function measurements(r,v,count){
  const snow=v.snow?.['G02-22'], tier=v.capacity?.find?.(x=>x.tier===0);
  const lift=v.layers?.lift, cat=v.cat, km=number(cat?.km,v.cat_km);
  const drop=number(v.relief_1a,v.relief,v.drop,v.relief_m);
  const floorClear=v.floorOK===true || snow?.verdict==='pass' ||
    (Number.isFinite(v.snow?.required_cm)&&v.snow.current_cm>=v.snow.required_cm) || v.snow_margin>=0 && Number.isFinite(v.snow_margin);
  const targets=v.view_targets??v.view?.clear??r.view_targets;
  return {
    road:number(v.road_m,v.gates?.road_m,v.osm_road_m,v.gates?.road?.value,r.osm_road_m,r.metrics?.road_public_m,r.metrics?.road_m),
    vertical:number(v.vert_above_snowline_m,v.calibration?.vert_above_floor_m,v.vertical_m,v.above_m,
      v.activeVertical,floorClear?drop:null),
    back:number(v.return_15_25_m,v.return_m,v.median,v.gates?.intermediate?.value),
    mix:number(v.pct_15_35,v.pct_15_25!=null&&v.pct_25_35!=null?v.pct_15_25+v.pct_25_35:null),
    steep:number(v.pct_35p,v.pct_35_plus,v.pct_ge35,r.deck==='bitterroot'?v.steep:null),
    run:number(v.steep_max_run_m,v.steep_run_m,
      r.cf==='Japan'&&r.review?v.steep:null,v.sweep?v.gates?.steep:null),
    depth:number(snow?.cm,v.snow?.current_cm,v.plot_mesh_cm,r.metrics?.snow_cm,r.cf==='Japan'&&v.snow_point?v.cm:null),
    storm:number(v.storm,v.storm_days,v.pilot_storm_days,tier?.storm_days),
    cat:cat?.feasible===false?0:number(cat?.round_trip_m_per_km,v.lap_per_km,km>0&&drop!=null?drop/(2*km):null),
    lift:flag(v.tbar_ok,v.tbar?.feasible,v.tbar,v.lift,lift?.reason?false:lift?.clear),
    days:privateDays(r,v,tier),
    lots:count,same:count===1?true:flag(v.same_owner,v.basis==='same_owner'?true:null),
    view:flag(r.metrics?.yotei_view==='yes'?true:null,Array.isArray(targets)?targets.length>0:null,v.jp_view,Number.isFinite(v.view_rays)?v.view_rays>0:null),
    adjacent:flag(v.public_adjacent,v.usfs_adjacent||v.blm_adjacent?true:null)
  };
}

// Keep the evidence types separate. A connected patch can cross a saddle.
// Historic gate decisions stay available independently of the scored facts.
export const precedence=[
  'Fresh tracks: exact-layout lidar capacity for four riders wins over earlier models. The same six laps per day apply to all options.',
  'Vertical: use the exact layout’s lidar drop above the floor, then V2 routed drop where the floor clears, then the local above-floor estimate or floor-cleared relief.',
  'Return: CR-B in both countries. Continuous downhill 10 m chords at 15° to under 25°, followed by a connected, non-climbing runout under 35° to the base. Require 150 m median and 135 m lower quartile. Single lidar routes are lower bounds. Unknowns earn zero.',
  'Alternative bases need a 3 ha base, agreement on at least 75% of grids, a road within 1 km and connected mapped cat routes up to 25° from road to base to summit. Score the same station throughout.',
  'Road: use the layout audit or nearest mapped line to the plot area. Intersections count as zero. Context lists include eligible tracks. A point-only fallback may overstate distance. Winter access is unverified.',
  'Steepness: prefer exact-layout lidar, then V2 steep share, then mapped terrain. Use the lidar slope mix where measured. Percentages and sustained run lengths are independent. A measured zero counts.'
];
const older='older estimate, not rechecked';
const lidar='lidar measurement';
const routed='V2 route estimate · not lidar';
const mapped='current mapped measurement · not lidar';
function roadSource(r,v){
  const access=v.accessMeasurement;
  if(access){
    const label={osm_line:'OSM line',context_line:'saved OSM line',
      point:'road point fallback · line unavailable',legacy:older}[access.basis];
    return [label,access.kind,access.basis==='legacy'?'':mapped].filter(Boolean).join(' · ');
  }
  if(v.routeRoad) return 'road point fallback · line unavailable · not lidar';
  if(v.scoreEvidence?.lidar?.source==='sweetgrass') return 'Sweet Grass audit · TIGER · '+mapped;
  if(!r.review&&['west-us','bitterroot'].includes(r.deck)||r.snowrecon_id?.startsWith('WEC-')) return 'TIGER · '+mapped;
  if(r.review||r.edge||v.hb||Number.isFinite(v.road_m)) return 'layout audit · '+mapped;
  return v.osm_road_m!=null?older:'source unknown';
}
export function resolveMeasurements(r,v,count){
  const facts=measurements(r,v,count),sources={};
  const evidence=v.scoreEvidence||{};
  const patch=v.patchReturn;
  const jpLidar=r.cf==='Japan'&&(v.terrain_basis==='dem1a'||r.edge||Number.isFinite(v.median));
  const original=v.patchReturn!=null||v.activeVertical!=null||v.dem||v.v2Route;
  const terrain=r.snowrecon_id?.startsWith('WEC-')?'USGS 3DEP · 20 m screen · not lidar':
    r.review||['west-us','bitterroot'].includes(r.deck)?'current terrain screen · not lidar':
    original?older:'source unknown';
  for(const key of ['vertical','back','run','steep','mix']){
    if(Number.isFinite(facts[key])) sources[key]=terrain;
  }
  if(Number.isFinite(facts.road)) sources.road=roadSource(r,v);
  if(Number.isFinite(facts.days)) sources.days=v.v2Route||r.cf==='Japan'&&v.capacity?.find?.(x=>x.tier===0)?
    'V2 capacity · not lidar':r.review||v.calibration||v.hb?'layout capacity model':'source unknown';
  if(jpLidar){
    for(const key of ['vertical','run']) if(sources[key]) sources[key]=lidar;
  }
  if(v.v2Route){
    if(Number.isFinite(v.v2Route.drop)&&v.floorOK===true){
      facts.vertical=v.v2Route.drop;
      sources.vertical=routed;
    }
    if(Number.isFinite(v.v2Route.return_m)){
      facts.back=v.v2Route.return_m;
      sources.back=routed;
    }
  }
  if(patch!=null && !Number.isFinite(v.v2Route?.return_m)){
    facts.back=undefined;
    sources.back='continuous descent unknown';
  }
  if(Number.isFinite(evidence.natural)){
    facts.back=evidence.natural;
    sources.back=lidar;
  }
  if(Number.isFinite(evidence.share)){
    facts.steep=evidence.share;
    sources.steep='V2 terrain estimate · not lidar';
  }
  for(const key of ['vertical','back','steep','run','mix','days']){
    const x=evidence.lidar?.[key];
    if(Number.isFinite(x)){
      facts[key]=x;
      sources[key]=lidar;
    }
  }
  if(evidence.lidar?.source==='sweetgrass'){
    for(const key of ['road','cat']){
      if(!Number.isFinite(evidence.lidar[key])) continue;
      facts[key]=evidence.lidar[key];
      sources[key]=key==='cat'?'Sweet Grass lidar route':roadSource(r,v);
    }
  }
  const drop=v.v2Route?.drop;
  const routeDrop=Number.isFinite(drop)&&sources.vertical!==routed?drop:undefined;
  return {facts,sources,preferred:evidence.lidar?.preferred,patch,patchSource:jpLidar?lidar:older,routeDrop,roadKind:v.accessMeasurement?.kind,
    survey:lidarVerdict(v,sources,jpLidar)};
}

// Only a completed gate decision is a pass or failure. Terrain measurements
// alone (including Japan's natural-route profiles) do not certify all gates.
function lidarVerdict(v,sources,jpLidar){
  const a=v.scoreEvidence?.lidar;
  const misses=a?.failed?.filter(k=>!v.crb||k!=='intermediate').filter(k=>k!=='steep'||!steepReview(v));
  const checks={
    road:['Road',a?.road,1000,'m'],intermediate:['Return',a?.back,150,'m'],floor:['Above floor',a?.vertical,150,'m'],
    capacity:['Fresh tracks',a?.days,3,'days'],steep:['Steep run',a?.run,100,'m']
  };
  const gaps=keys=>keys.map(key=>{
    const [name,x,limit,unit]=checks[key]||[];
    if(!Number.isFinite(x)) return key;
    const digits=unit==='days'||Math.abs(limit-x)<.1?2:1;
    const gap=Math.abs(limit-x).toFixed(digits);
    return name+' '+x.toFixed(digits)+' '+unit+' · '+gap+' '+unit+
      (key==='steep'||key==='road'?' over ':' short of ')+limit+' '+unit;
  }).join(' · ');
  if(misses?.length) return {status:'failed',label:'Failed lidar check · '+gaps(misses)};
  if(v.crb&&a?.failed?.includes('intermediate')) return {status:'partial',label:'Lidar terrain checked · return superseded by CR-B'};
  if(a?.status==='weakened'){
    const keys=Object.keys(checks).filter(k=>(!v.crb||k!=='intermediate')&&k!=='steep'&&checks[k][1]<checks[k][2]);
    return {status:'review',label:'Lidar check · discretion only · '+gaps(keys)};
  }
  if(a?.status?.startsWith('confirmed')||a?.failed?.length&&misses.length===0){
    const review=a.status==='confirmed_with_steep_review'||steepReview(v);
    return {status:'passed',label:review?'Passed lidar with steep terrain review':'Passed lidar check'};
  }
  if(jpLidar||Object.values(sources).includes(lidar))
    return {status:'partial',label:'Lidar measurements · no full lidar verdict'};
  return {status:'none',label:'No lidar check'};
}

// Never pair an independently sorted ID array with polygon positions.
function outlineNames(outlines,parcels){
  const labels=new Map();
  for(const p of parcels||[]){
    const label=p.地番||p.parcel;
    if(!p.geometry||!label) continue;
    const key=JSON.stringify(p.geometry);
    labels.set(key,labels.has(key)?null:label);
  }
  return outlines.map(g=>labels.get(JSON.stringify(g))||null);
}

// Accept an adjudicated status from the ownership screen. A mapped use
// warning is a provisional hold, never evidence of the identity of the owner.
export function resortStatus(r,v){
  if(r.resort_owned===true||v.resort_owned===true||['resort','club','resort/club'].includes(v.owner_type??r.owner_type))
    return 'owned';
  const use=r.land_status??v.land_status;
  if(use==='operating resort or private club land') return 'operating';
  if(use==='no resort or club evidence') return 'clear';
  if(v.operatingInside) return 'overlap';
  const status=r.resort_status??v.resort_status;
  if(['owned','clear','overlap'].includes(status)) return status;
  return v.skiAreas?.some(hit=>hit.pct>0)?'overlap':'unknown';
}

export function steepReview(v){
  if(v.scoreEvidence?.lidar?.status==='confirmed_with_steep_review') return true;
  const hits=v.sustained_cells_touched;
  const descent=v.return_clear===true||hits?.return===0||hits?.west_descent===0||hits?.descent===0;
  const avoids=v.cat_clear!==false&&(v.cat_clear===true||hits?.cat===0)&&descent;
  const raw=v.gates?.steep===false||v.gates?.steep?.pass===false||v.steep_sustained===true||
    v.failed?.includes?.('steep');
  return v.avoidance?.verdict==='steep_warning' || (avoids&&raw) ||
    ((v.tier==='steep terrain review'||v.steep_review===true||v.check?.steep_review===true)&&
      v.cat_clear!==false&&(v.return_clear!==false||hits?.west_descent===0));
}

export function forestReview(r,v){
  if(r.cf!=='Japan') return {};
  const tier=r.edge?.tier??v.tier??v.gate??r.tier;
  const width=number(r.edge?.forest?.depth_upper_m,v.overlap_width_m,r.overlap_width_m);
  const boundary=width!=null?width<=5:['boundary_review','sliver_review'].includes(tier);
  const natural=v.needs?.includes('allow_skithrough')||r.skithru_parcels?.length>0||
    v.lane==='base+skithrough'||v.jp_skithru===true||r.skithru===true;
  const throughOnly=natural&&(v.jp_base===true||r.base_clear===true)&&
    v.clearing!==true&&r.clearing!==true;
  const concerns=[];

  for(const [k,label] of [['kokuyu','National'],['hoan','Protection'],['doyu','Prefectural']]){
    if(!(r[k+'_pct']>0||v[k+'_pct']>0)) continue;
    const depth=number(v[k+'_width_m'],r[k+'_width_m']);
    if(k==='hoan'&&throughOnly) concerns.push('Protection forest · natural ski-through only, no clearing');
    else if(v.forestRecheck?.[k+'_boundary']??(depth!=null?depth<=5:boundary)) concerns.push(label+' forest · boundary review');
    else return {blocked:label+' forest'};
  }
  if(!concerns.length&&boundary) concerns.push('Forest boundary review'+(width!=null?' · '+width.toFixed(2)+' m':''));
  if(v.jp_landuse?.status==='blocked'||(!concerns.length&&v.jp_base===false))
    return {blocked:'Forest or protected land'};
  if(!concerns.length&&(v.needs?.includes('allow_skithrough')||r.skithru_parcels?.length))
    concerns.push('Ski-through only · no clearing');
  return {concern:concerns.join(' · ')};
}

export function blockReason(r,v){
  const status=resortStatus(r,v);
  if(status==='owned') return 'Resort or club ownership';
  if(status==='operating') return 'Operating resort or private club land';
  if(status==='overlap') return 'Mapped ski-area overlap · ownership unverified';
  const forest=forestReview(r,v);
  if(forest.blocked) return forest.blocked;
  const exempt=key=>(v.crb&&['return','intermediate','return_m'].includes(key))||(key==='steep'&&steepReview(v))||(key==='jp_base'&&forest.concern);
  const misses=v.scoreEvidence?.lidar?.failed;
  if(misses && (!misses.length||misses.some(k=>!exempt(k)))){
    const labels={intermediate:'return',floor:'above-floor vertical',steep:'steepness'};
    return 'Failed lidar check'+(misses.length?' · '+misses.filter(k=>!exempt(k)).map(k=>labels[k]||k).join(', '):'');
  }
  if(v.failure) return v.failure;
  if(v.miss?.metric&&!exempt(v.miss.metric)) return 'Below '+v.miss.metric+' requirement';
  if(v.snow?.['G02-22']?.verdict==='fail') return 'Snow floor';
  const failures=Array.isArray(v.failed)?v.failed.filter(k=>!exempt(k)):[];
  if(failures.length) return 'Failed checks · '+failures.join(', ');
  const failed=Object.entries(v.gates||{})
    .filter(([key,g])=>(g===false||g?.pass===false) && !exempt(key))
    .map(([key])=>key);
  if(failed.length) return 'Failed '+failed.join(', ').replaceAll('_',' ')+' checks';
  if(r.rejected||v.tier==='fail'||v.passed===false&&v.tier==='near')
    return 'Failed screen · '+(v.binding_gate||v.shortfall?.gate||'reason unknown');
  return '';
}

// Project locally. The intersection must contain a disk of diameter >5 m.
// Signed distance is 1-Lipschitz, so a cell can be discarded when even its
// farthest corner cannot clear both boundaries. Holes use even/odd parity.
function clearance(rings,x,y){
  let inside=false, best=Infinity;
  for(const ring of rings){
    let [a,b]=ring[ring.length-1];
    for(const [c,d] of ring){
      const dx=c-a,dy=d-b;
      if((b>y)!==(d>y)&&x<a+(y-b)*dx/dy) inside=!inside;
      const t=Math.max(0,Math.min(1,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy||1)));
      best=Math.min(best,(x-a-t*dx)**2+(y-b-t*dy)**2);
      a=c;b=d;
    }
  }
  return (inside?1:-1)*Math.sqrt(best);
}
function polygons(g){
  if(g?.type==='GeometryCollection') return g.geometries.flatMap(polygons);
  const shapes=g?.type==='Polygon'?[g.coordinates]:g?.type==='MultiPolygon'?g.coordinates:[];
  return shapes.map(rings=>{
    let left=Infinity,bottom=Infinity,right=-Infinity,top=-Infinity;
    for(const [x,y] of rings[0]){
      left=Math.min(x,left);right=Math.max(x,right);bottom=Math.min(y,bottom);top=Math.max(y,top);
    }
    return {rings,left,right,top,bottom};
  });
}
function overlap(a,b){
  const x=Math.max(a.left,b.left),y=Math.max(a.bottom,b.bottom);
  const scale=111320*Math.cos(y*Math.PI/180);
  const w=(Math.min(a.right,b.right)-x)*scale,h=(Math.min(a.top,b.top)-y)*111320;
  if(w<=5||h<=5) return false;
  const [A,B]=[a,b].map(p=>p.rings.map(ring=>ring.map(([u,v])=>[(u-x)*scale,(v-y)*111320])));
  function search(cx,cy,rx,ry){
    const d=Math.min(clearance(A,cx,cy),clearance(B,cx,cy));
    if(d>2.5+1e-7) return true;
    if(d+Math.hypot(rx,ry)<=2.5||Math.max(rx,ry)<0.05) return false;
    return rx>ry?search(cx-rx/2,cy,rx/2,ry)||search(cx+rx/2,cy,rx/2,ry):
      search(cx,cy-ry/2,rx,ry/2)||search(cx,cy+ry/2,rx,ry/2);
  }
  return search(w/2,h/2,w/2,h/2);
}
// Historic screens and saved IDs refer to the sampling footprint. Never spread
// their terrain, gates or parcel count into a new whole-lot measurement.
export function searchOnly(r){
  return r.review?.dossier || r.review?.formerSki===true || r.deck==='north44'&&!r.surveyArea?.lots.length ||
    r.deck==='honshu'&&r.t==='OSM footprint, not a parcel' ||
    r.deck==='resort-belt'&&!r.resolution;
}
export function wholeFacts(a){
  const {terrain:t,forest:f}=a;
  if(!a.lots.length) return {cf:'Japan'};
  return {cf:'Japan',region:'North44',floor_verdict:t.floor,plot_mesh_cm:t.depth,
    drop:t.relief_m,relief_m:t.relief_m,vertical_m:t.floor==='pass'?t.relief_m:undefined,
    osm_road_m:a.road,osm_road_class:a.kind,return_15_25_m:t.back,
    pct_15_25:t.pct_15_25,pct_25_35:t.pct_25_35,pct_35p:t.pct_35p,
    steep_max_run_m:t.steep_max_run_m,steep_sustained:t.steep_sustained,
    jp_base:['kokuyu','hoan','doyu'].some(k=>f[k]>0&&!f[k+'_boundary'])?false:
      [f.kokuyu,f.hoan,f.doyu].every(x=>x===0)?true:null,
    kokuyu_pct:f.kokuyu,hoan_pct:f.hoan,doyu_pct:f.doyu,forestRecheck:f,
    permits:a.permits,jp_landuse:a.landuse,
    cat:a.routes?.cat,tracked:a.routes?.tracked,lot_count:a.lots.length};
}
function wholeOption(r,v){
  const a=r.surveyArea, t=a.terrain, outlines=a.lots.map(l=>l.geometry);
  const labels=a.lots.map(l=>l.label);
  const facts=measurements({},v,outlines.length);
  const sources={road:'OSM · '+a.kind+' · mapped distance only',depth:'G02-12 at the whole-lot low point'};
  for(const key of ['vertical','back','run','steep','mix']) if(facts[key]!=null) sources[key]=t.dem+' · whole lots';
  if(facts.cat!=null) sources.cat='GSI road-to-summit model · access unverified';
  const resort=resortStatus(r,v);
  const forest=forestReview({cf:'Japan'},v);
  const failures=[];
  if(t.floor==='fail') failures.push('snow floor');
  if(!v.crb&&Number.isFinite(t.back)&&t.back<150){
    // Keep the Hokkaido 10 m return warning and the requested Esashi exception.
    // This describes only the return. Other failures still apply.
    const near=150-t.back<=10 || (r.snowrecon_id==='N44-10'&&t.back===138.43);
    failures.push((near?'Near miss · ':'')+'return '+t.back+' m · '+(150-t.back).toFixed(2)+' m short of 150 m');
  }
  if(t.steep_sustained&&!steepReview(v)) failures.push('steep run '+t.steep_max_run_m+' m');
  if(a.road>1000) failures.push('road beyond 1 km');
  if(v.cat?.feasible===false) failures.push('no cat route');
  const blocked=blockReason({cf:'Japan',resort_status:resort,land_status:r.land_status},
    {...v,failure:failures.join(' · ')});
  const unknown=!v.permits||!v.jp_landuse||v.jp_landuse.status==='unknown'||v.jp_base!==true||t.floor!=='pass'||!Number.isFinite(t.back)||!Number.isFinite(t.steep_max_run_m)||!v.cat?.feasible;
  const survey=t.coverage?{status:'partial',label:'Partial lidar · '+(100*t.coverage).toFixed(3)+'% DEM1A coverage · remaining gaps use DEM10B'}:
    {status:'none',label:'No lidar check'};
  return {r,keys:new Set(a.lots.map(l=>'lot:'+l.key)),kinds:new Set(['lot']),labels,highlights:outlines,
    outlineLabels:labels,outlines,polys:outlines.flatMap(polygons),facts,sources,resort,blocked,survey,
    concern:forest.concern||(!blocked&&unknown?'Whole-lot checks incomplete · unverified':''),
    ...score(facts)};
}
export function option(r,v,geometry){
  if(searchOnly(r)){
    const resort=resortStatus(r,v);
    const blocked=blockReason(r,v);
    return {r,searchOnly:true,keys:new Set(),kinds:new Set(),polys:[],outlines:[],highlights:[],labels:[],
      facts:{},sources:{},resort,blocked,survey:{status:'none',label:'No whole-lot lidar check'},...score({})};
  }
  if(r.surveyArea) return wholeOption(r,v);
  const parcels=v.map?.parcels||r.edge?.lots||r.parcels||v.refs||
    (r.base_parcels&&[...r.base_parcels,...(r.skithru_parcels||[])]);
  const ids=typeof v.parcel==='string'?v.parcel.split('+').map(s=>s.trim()).filter(Boolean):
    v.ids|| (v.parcels?.every?.(s=>typeof s==='string')?v.parcels:null)||
    (r.mt_parcel?.parcels===1?[r.mt_parcel.id]:[]);
  const shapes=r.members||r.parcel_geometries||r.edge?.lots.map(p=>p.geometry)||v.parcel_shapes||v.parcels?.filter?.(g=>g.type)||[];
  const outlines=shapes.length?shapes:[r.plotGeometry||r.westGeometry||geometry].filter(Boolean);
  const recorded=r.metrics?.chiban||r.metrics?.chiban_main||[];
  const count=number(v.lot_count,ids.length||null,r.parcel_count,r.metrics?.parcel_count||null,r.metrics?.parcel_count_main||null,parcels?.length,shapes.length||null,r.mt_parcel?.parcels);
  const hashes=r.cf==='Japan'&&Array.isArray(v.lots)?v.lots.filter(k=>typeof k==='string'&&/^[0-9a-f]{40,64}$/.test(k)):[];
  const labels=ids.length?ids:parcels?.map(p=>p.地番||'unknown')||
    (recorded.length?recorded:hashes.map(h=>'Parcel '+h.slice(0,12)+'… · 地番 unknown'));
  const keys=new Set();
  const area=String(v.area||'').replace(/, Alaska$/,', AK');
  const state=v.state||r.state||area.match(/,\s*([A-Z]{2})$/)?.[1]||
    (r.mt_parcel||r.deck==='bitterroot'?'MT':r.snowrecon_id?.startsWith('WW-53')?'WA':null);
  // Montana geocodes already include the county. Other local numbers
  // require a jurisdiction. Without one, rely on mapped interiors.
  const county=String(v.county||r.county||area.split(',').at(-2)?.split('·').at(-1)||'')
    .replace(/ (County|Co\.)+$/i,'').trim().toUpperCase();
  for(const id of ids){
    if(state==='MT'&&/^\d{17}$/.test(id)) keys.add('parcel:MT/'+id);
    else if(state&&county) keys.add('parcel:'+state+'/'+county+'/'+id);
  }
  // Bare chiban repeat in different districts of the same municipality.
  for(const label of recorded){
    if(r.metrics.municipality && /[一-龥ぁ-んァ-ヶ]/.test(label))
      keys.add('lot:'+r.metrics.municipality+'/'+label.trim().replace(/\s+/g,'/'));
  }
  for(const hash of hashes) keys.add('hash:'+hash);
  const town=v.town||v.municipality||r.municipality;
  for(const p of parcels||[]){
    if(p.hash) keys.add('hash:'+p.hash);
    if(town&&p.所在&&p.地番) keys.add('lot:'+[town,p.所在,p.地番].join('/'));
  }
  const kinds=new Set([...keys].map(k=>k.split(':')[0]));
  const byId=new Map(v.outlineRecords?.map(p=>[p.parcel,p.geometry]));
  const highlights=ids.length&&ids.every(id=>byId.has(id))?ids.map(id=>byId.get(id)):outlines;
  const resolved=resolveMeasurements(r,v,count);
  const {facts}=resolved;
  return {r,keys,kinds,labels,...resolved,highlights,outlineLabels:outlineNames(highlights,v.outlineRecords||parcels),landStatus:r.land_status??v.land_status,
    skiConcern:v.skiConcern,concern:forestReview(r,v).concern||v.skiConcern,outlines,polys:outlines.flatMap(polygons),facts,steepReview:steepReview(v),resort:resortStatus(r,v),blocked:blockReason(r,v),...score(facts)};
}
export function sameLand(a,b){
  if(a.searchOnly||b.searchOnly||!a.r.cf||a.r.cf!==b.r.cf) return false;
  if([...a.keys].some(k=>b.keys.has(k))) return true;
  if([...b.kinds].some(k=>a.kinds.has(k))) return false;
  return a.polys.some(p=>b.polys.some(q=>overlap(p,q)));
}
// A single stored profile proves a minimum, never a maximum. No legacy fallback.
export function returnCheck(c){
  if(c.back==null) return null;
  if(c.bound) return c.back>=150?true:null;
  return c.back>=150 && c.q>=135;
}
export function liveOption(o,record){
  if(o.searchOnly) return o;
  const c=record.alt||record, f=o.facts;
  o.crb=c;
  const num=x=>+x.toFixed(2);
  const loc=b=>b.slice().reverse().map(n=>n.toFixed(6)).join(', ');
  const status=returnCheck(c);
  f.back=c.back;
  o.sources.back=c.bound?'CR-B · single lidar route, lower bound':c.back!=null?'CR-B · lidar grid median':'CR-B unmeasured';
  if('road' in c){
    f.road=c.road;
    o.roadKind=c.kind;
    o.sources.road=record.alt?'Alternative station · mapped road':'Recorded station · OSM';
  }
  if(record.alt){
    for(const key of ['vertical','cat','lift','depth','steep','run','view','storm','days']){
      f[key]=c[key];
      o.sources[key]=key==='depth'?'G02-22':c[key]!=null?'Alternative station survey':'';
    }
    o.routeDrop=null;
    o.baseNote='Conditional alternative · '+loc(c.base)+' · mapped cat legs from road to base and summit. Check snow model (G02-22), surface lift, access rights and winter use. Recorded base '+loc(record.base)+' fails · '+num(record.back)+' m return, road '+num(record.road)+' m.';
  }else o.baseNote=c.base?'Recorded base · '+loc(c.base):c.bound?'Recorded route endpoint · grid search unavailable':'CR-B base unverified';
  if(o.r.surveyArea && Number.isFinite(o.r.surveyArea.terrain.back)){
    const old=o.r.surveyArea.terrain.back;
    o.baseNote+=' · Earlier whole-lot screen only · '+(old<150&&old>=138?'Near miss · ':'')+'return '+old+' m'+(old<150?' · '+num(150-old)+' m short of 150 m':'');
  }
  o.pending=status===null;
  if(record.hold){
    o.resort='operating';
    o.blocked ||= 'Resort or club hold';
  }
  if(record.control) o.blocked ||= 'Archive assembly exceeds five lots · smaller layout unverified';
  if(status===false){
    const gap=c.back<150?num(150-c.back)+' m short of 150 m':'lower quartile below 135 m';
    o.blocked ||= 'CR-B return '+num(c.back)+' m · '+gap;
  }
  if(c.road>1000) o.blocked ||= 'Station beyond 1 km from road';
  o.returnLabel=c.back==null?'CR-B unknown':c.bound?'CR-B ≥'+num(c.back)+' m · single lidar route, lower bound':
    'CR-B '+num(c.back)+' m · lidar median · lower quartile '+num(c.q)+' m · '+(status?'return passes':'return fails');
  Object.assign(o,score(f));
  if(c.bound) o.parts.find(p=>p.key==='back').value='≥'+num(c.back)+' m';
  return o;
}
export const priority=o=>['owned','operating','overlap'].includes(o.resort)?4:o.blocked?3:o.searchOnly?2:o.pending?1:0;
export const eligible=o=>priority(o)===0;
export const category=o=>o.blocked?'Not a lead':o.searchOnly?'Search area':o.pending?'Return unverified':o.crb?.bound?'Lower-bound pass':o.crb?.needs?'Conditional':'CR-B pass';
export function listNotice(heads){
  if(!heads.length||heads.some(eligible)) return '';
  return heads.every(o=>o.blocked)?'No eligible lands · all blocked':'No eligible lands · check unresolved evidence';
}

export function compare(a,b){
  return priority(a)-priority(b)||b.total-a.total||
    a.r.snowrecon_id.localeCompare(b.r.snowrecon_id);
}
export function lands(options){
  const result=[];
  for(const o of [...options].sort(compare)){
    // Only the fixed leader can attract another option. No transitive joins.
    const group=result.find(group=>sameLand(group[0],o));
    if(group) group.push(o);
    else result.push([o]);
  }
  return result;
}

// Repeated copies of the same ring can occur hundreds of times in assemblies.
// Deduplicate for display only. Never infer an individual survey from a union.
export function alternatives(group,current){
  const seen=new Set(current.highlights.map(g=>JSON.stringify(g)));
  const context=[];
  for(const o of group){
    if(o===current) continue;
    for(const shape of o.outlines){
      const key=JSON.stringify(shape);
      if(seen.has(key)) continue;
      seen.add(key);
      context.push(shape);
    }
  }
  return context;
}

export function panel(group,current,rank,mark,esc,lidarNote){
  const {r,total,ceiling,parts,blocked}=current;
  // Display the exact option’s follow-up without changing its scoring inputs or group rank.
  const surveyLabel=lidarNote?.startsWith('USGS 1 m · ') || (current.survey.status==='none' && lidarNote?.startsWith('DOGAMI 3 ft lidar'))
    ? lidarNote : current.survey.label;
  if(r.review?.dossier) return `<section class="land-panel"><strong>Not a lead · unranked survey</strong>
    <div>${esc(r.review.amxLines[1])}. See the original report for the verdict.</div></section>`;
  if(current.searchOnly) return `<section class="land-panel search-only">
    <strong>Search area, lot boundaries unknown</strong>
    <div>Unranked · no cadastral outline. No lot or purchase points. Area, forest and terrain for the lot are unknown. Any survey below describes only the search area.</div>
    <div class="land-lidar">${current.survey.label}</div>
    ${blocked?`<div class="land-block">Not a lead · ${esc(blocked)}</div>`:''}</section>`;
  const a=r.surveyArea;
  const pct=n=>n==null?'unknown':n+'%';
  const t=a?.terrain;
  const value=k=>parts.find(p=>p.key===k).value;
  const strength=parts.filter(p=>p.points>0).sort((a,b)=>b.points-a.points)[0];
  const concern=parts.filter(p=>p.max>p.points).sort((a,b)=>(b.max-b.points)-(a.max-a.points))[0];
  const describe=p=>(p.key==='road'&&current.roadKind==='track'?'mapped track distance':p.label.toLowerCase())+' '+p.value;
  const thought=(strength?'Best asset is '+describe(strength):'No measured strengths yet')+
    (blocked?'. '+blocked:current.steepReview?'. Review the '+value('run')+' steep section':concern?'. Check '+describe(concern):'. All criteria met')+'.';
  const size=r=>r.surveyArea?(r.surveyArea.area/10000).toFixed(2)+' ha':Number.isFinite(r.m2??r.area_m2)?+((r.m2??r.area_m2)/10000).toFixed(2)+' ha':'size unknown';
  const choices=group.length>1?`<details class="land-picker" id="landPick">
    <summary>${group.length} options · cyan selection, dashed alternatives</summary>
    <div>${group.map((o,i)=>`<button type="button" data-option="${i}" aria-pressed="${o===current}">
      <b>${esc(o.labels.join(' + ')||'Lot numbers unknown')}</b><br>
      ${o.preferred?'Recommended · Base + East · ':''}${size(o.r)} · ${o.total}/100 ${' · '+category(o)} ${mark(o.r)}
      <br><small>${esc(o.r.snowrecon_id)}</small></button>`).join('')}</div></details>`:'';
  const price=Number.isFinite(r.lp)&&r.lp>0&&r.cur?esc(r.cur)+' '+r.lp.toLocaleString('en-US'):
    Number.isFinite(r.usd)&&r.usd>0?'$'+r.usd.toLocaleString('en-US'):'unknown';
  const type=r.owner_type??r.review?.owner_type??r.review?.own_type??r.review?.ownership;
  const owner=current.resort==='owned'?'resort/club':
    ['private','company','resort','club','resort/club','public'].includes(type)?type:'unknown';
  const available=flag(r.for_sale,r.review?.for_sale);
  const sale=available==null?'unknown':available?'yes':'no';
  return `<section class="land-panel">
    ${a?`<div class="whole-lot"><b>${esc(a.source)} · ${a.lots.length} ${a.lots.length===1?'lot':'lots'}</b> · ${esc(current.labels.join(' + '))}
      <div>National forest ${pct(a.forest.kokuyu)} · protection forest ${pct(a.forest.hoan)} · prefectural forest ${pct(a.forest.doyu)}</div>
      <div>Relief ${t.relief_m==null?'unknown':t.relief_m+' m'} · snow floor ${esc(t.floor||'unknown')} · over 35° ${pct(t.pct_35p)}</div>
      <small>Whole-lot measurements · dashed line shows the search area, not a lot.</small></div>`:''}
    ${choices}
    <details class="land-score"><summary>This option <strong>${total}<small>/100</small></strong> · ${eligible(current)?'Land #'+rank:category(current)}${current!==group[0]?' · best option on this land '+group[0].total:''} · Breakdown</summary>
    ${parts.map(p=>`<div><b>${p.label} · ${p.points}/${p.max}</b> · ${p.value}${current.sources[p.key]?' · '+current.sources[p.key]:''}<br>${p.why}</div>`).join('')}
    </details>
    ${ceiling>total?`<small>Unknowns earn zero · could reach up to ${ceiling}</small>`:''}
    ${blocked?`<div class="land-block"><b>Not a lead</b> · ${esc(blocked)}</div>`:''}
    ${current.crb?'<div class="land-crb">'+esc(current.returnLabel)+'<br>'+esc(current.baseNote)+'</div>':''}
    <div class="land-lidar">${esc(current.crb?(current.survey.status==='none'&&current.crb.back!=null?'Lidar return only · other checks unverified':'Earlier site screen · '+current.survey.label):surveyLabel)}</div>
    ${current.preferred?'<div class="land-review">Recommended road layout · Base + East. Verify the easement and winter access.</div>':''}
    ${current.routeDrop!=null?`<small>V2 routed drop ${current.routeDrop} m · before snow-floor checks</small>`:''}
    ${current.concern?`<div class="land-review">${esc(current.concern)}</div>`:''}
    ${current.landStatus==='owner not checked'?'<div>owner not checked</div>':''}
    ${current.steepReview?`<div class="land-review"><b>Steep terrain review</b> · Mapped cat and ski routes avoid sustained slopes over 35°. The raw steepness gate still fails. Avalanche safety is unknown.</div>`:''}
    <div><b>What I think</b> · ${esc(thought)}</div>
    <div>${size(r)} · vertical ${value('vertical')} · return ${value('back')} · road ${value('road')}</div>
    <small>${['vertical','back','road','run'].filter(k=>current.sources[k]).map(k=>(k==='back'?'return':k==='run'?'steep run':k)+' · '+current.sources[k]).join(' / ')}</small>
    ${current.patch!=null?`<div><small>Connected slope span ${+current.patch.toFixed(2)} m · ${current.patchSource}. This does not prove a continuous descent and earns no return points.</small></div>`:''}
    ${current.highlights.length>1?`<label class="land-picker">
      <select id="landLot" aria-label="Highlight a lot within this option">
        <option value="">Show all selected lots</option>
        ${current.highlights.map((g,i)=>`<option value="${i}">Highlight ${current.outlineLabels[i]?esc(current.outlineLabels[i])+' · ':'outline '}${i+1} of ${current.highlights.length}</option>`).join('')}
      </select><small>Map highlight only. Scores and votes apply to the selected option.</small></label>`:''}
    <small>Owner type ${owner} · For sale ${sale} · Price ${price} · neither scored</small>
    <details><summary>How scoring works</summary>
      The best eligible option sets the land rank. Failed sites come last. Each option must share a lot or overlap the lead by more than 5 m. Keep saves this land. Pass applies only to this option. Distances and other numeric scales change linearly between limits. Unknowns add only to the possible ceiling.
      ${precedence.map(line=>`<div>${line}</div>`).join('')}
      ${parts.map(p=>`<div><b>${p.label} · ${p.max} points</b><br>${p.why}</div>`).join('')}
    </details></section>`;
}
