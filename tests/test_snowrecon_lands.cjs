const test=require('node:test');
const assert=require('node:assert/strict');
const {criteria,score,option,lands,sameLand,blockReason}=require('../docs/snowrecon_lands.js');

test('the same fixed weights produce exactly the displayed tenths',()=>{
  assert.equal(criteria.reduce((n,[,,max])=>n+max,0),100);
  const full={road:100,vertical:500,back:600,mix:60,steep:0,run:50,depth:150,storm:3,
    cat:150,lift:true,days:5,lots:1,same:true,view:true,adjacent:true};
  assert.equal(score(full).total,100);
  assert.equal(score({}).total,0);
  assert.equal(score({}).ceiling,100);
  assert.equal(score({road:1500,vertical:100,back:0}).ceiling,50);
  assert.equal(score({road:800,vertical:300,back:300}).total,25);
  assert.equal(score({mix:30,steep:15,run:125}).total,6);
  for(const input of [full,{}, {road:749.45,vertical:254.83,days:3.14,lift:false}]){
    const result=score(input);
    assert.equal(result.total,result.parts.reduce((sum,p)=>sum+Math.round(p.points*10),0)/10);
    assert.equal(result.ceiling,result.total+result.parts.filter(p=>!p.known).reduce((n,p)=>n+p.max,0));
    assert.ok(result.parts.filter(p=>!p.known).every(p=>p.value==='unknown'&&p.points===0));
  }
});
const row=(id,parcel,road_m,flags={})=>option({cf:'USA',snowrecon_id:id},{parcel,road_m,area:'Lewis, WA',...flags});
test('fixed anchor stops chains and sorts failed options last even with a better score',()=>{
  const a=row('A','1+2',110),b=row('B','2 + 3',200),c=row('C','3+4',300);
  const failed=row('D','2',0,{gates:{floor:{pass:false}}});
  const resort=row('E','7',0,{resort_owned:true});
  assert.deepEqual(lands([failed,c,b,resort,a]).map(g=>g.map(o=>o.r.snowrecon_id)),[['A','B','D'],['C'],['E']]);
  assert.ok(blockReason({cf:'Japan',doyu_pct:20},{}));
  assert.ok(blockReason({cf:'Japan'},{jp_base:false}));
  assert.ok(blockReason({cf:'USA'},{owner_type:'resort/club'}));
  assert.match(blockReason({cf:'USA'},{skiAreas:[{pct:100}]}),/overlap.*unverified/);
  assert.equal(blockReason({cf:'USA'},{resort_status:'clear',skiAreas:[{pct:100}]}),'');
  assert.match(blockReason({cf:'USA'},{resort_status:'owned'}),/ownership/);
});
const rect=(x,y,w,h)=>[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]].map(p=>p.map(t=>t/111320));
const shape=(rings,cf='Japan')=>option({cf,plotGeometry:{type:'Polygon',coordinates:rings}},{});
test('material polygon overlap excludes holes, edge slivers and different countries',()=>{
  const a=shape([rect(0,0,100,100),rect(10,10,60,60)]);
  for(const x of [95,97,100,101])assert.equal(sameLand(a,shape([rect(x,0,50,50)])),false);
  assert.ok(sameLand(a,shape([rect(94,0,50,50)])));
  assert.ok(!sameLand(a,shape([rect(20,20,20,20)])));
  assert.ok(!sameLand(a,shape([rect(80,80,20,20)],'USA')));
  assert.ok(!sameLand(row('A','1',0),row('B','11',0)));
});
test('raw relief alone, unverified ownership and missing measurements are not evidence',()=>{
  const o=option({cf:'Japan'},{drop:600,lot_count:2});
  assert.equal(o.facts.vertical,undefined);
  assert.equal(o.facts.same,undefined);
  assert.equal(o.total,3);
  assert.equal(o.ceiling,99);
});

test('rule 4 retains the raw steep gate and only waives it for a routed review',()=>{
  const {rows}=require('../docs/snowrecon_us/owner-blocks/layouts.json');
  const source=rows.find(r=>r.snowrecon_id==='MT-4794AFC2C63919B1');
  assert.equal(source.tier,'steep terrain review');
  assert.equal(blockReason({},source),'');
  assert.equal(source.gates.steep.pass,false);
  assert.match(blockReason({},{...source,cat_clear:false}),/steep/);
  assert.match(blockReason({},{...source,gates:{...source.gates,road:false}}),/road/);
  const hits=require('../docs/snowrecon_us/owner-windows/ski-areas.json');
  for(const skiAreas of Object.values(hits))
    assert.match(blockReason({},{tier:'pass',skiAreas}),/overlap.*unverified/);
});

test('steep lengths, terrain percentages and snow depth keep their source units',()=>{
  const b=option({cf:'USA',deck:'bitterroot'},{steep:42.8,plot_mesh_cm:121});
  assert.equal(b.facts.steep,42.8);
  assert.equal(b.facts.run,undefined);
  assert.equal(b.parts.find(p=>p.key==='run').points,0);
  assert.equal(b.facts.depth,121);
  assert.equal(option({cf:'USA'},{steep:true}).facts.run,undefined);
  assert.equal(option({cf:'Japan',review:{}},{steep:44}).facts.run,44);
  assert.equal(option({cf:'USA'},{steep_run_m:105}).facts.run,105);
});

test('capacity compares four riders, never falls back to gross pilot days',()=>{
  const days=(r,v)=>option(r,v).facts.days;
  assert.equal(days({deck:'bitterroot'},{capacity_days:2,private_days:2}),2);
  assert.equal(days({deck:'west-us'},{pilot_capacity_days:2}),undefined);
  assert.equal(days({deck:'west-us'},{pilot_capacity_days:2,calibration:{gates:{capacity:{value:1.3}}}}),1.3);
  assert.equal(days({deck:'montana'},{capacity_days:1.25}),3.75);
  assert.equal(days({cf:'Japan',review:{}},{capacity:[{tier:0,capacity_days:0.45}]}),1.35);
  assert.equal(days({review:{}},{capacity_days:1.25}),undefined);
  assert.equal(days({}, {days:7.8}),7.8);
});

test('local parcel IDs have jurisdictions and different identity systems allow interior matching',()=>{
  const a=row('A','42',0);
  assert.ok(!sameLand(a,row('B','42',0,{area:'Lewis, ID'})));
  assert.ok(!sameLand(a,row('B','42',0,{area:'King, WA'})));
  const jp=(x,p)=>option({cf:'Japan',plotGeometry:{type:'Polygon',coordinates:[rect(x,0,100,100)]}},
    {town:'町',refs:[p]});
  const hashed=jp(0,{hash:'a'});
  assert.ok(sameLand(hashed,jp(90,{所在:'字',地番:'1'})));
  assert.ok(!sameLand(hashed,jp(95,{所在:'字',地番:'1'})));
  assert.ok(!sameLand(hashed,jp(0,{hash:'b'})));
});

test('operating footprints and use status are separate from proximity and ownership',()=>{
  const data=require('../docs/snowrecon_story.json');
  const story=require('../docs/snowrecon_story.js').storyBlock(data,String);
  const japan={cf:'Japan'};
  for(const id of ['SR-OG058','SR-OG035'])
    assert.match(blockReason(japan,story.skiArea(id)),/Mapped ski-area overlap/);
  assert.equal(story.skiArea('SR-OSA-B01').formerStatus,'abandoned');
  for(const id of ['SR-OSA-B01','HON-018','HON-013'])
    assert.equal(blockReason(japan,story.skiArea(id)),'');
  assert.match(blockReason({land_status:'operating resort or private club land'},{}),/Operating resort/);
  const o=row('A','42',0,{land_status:'owner not checked'});
  assert.equal(o.blocked,'');
  assert.match(require('../docs/snowrecon_lands.js').panel([o],o,1,()=>'',String),/owner not checked/);
});

test('boundary and no-clear concerns cannot waive independent failures or clearing inside forest',()=>{
  const edge=require('../docs/snowrecon_honshu_edge.json').card;
  const o=option({cf:'Japan',edge},{});
  assert.deepEqual(o.labels,['622-2','622-1']);
  assert.equal(o.blocked,'');
  assert.match(o.concern,/2.11 m/);
  const jp={cf:'Japan',hoan_pct:1};
  const through={jp_skithru:true,jp_base:true};
  assert.equal(blockReason(jp,through),'');
  assert.match(option(jp,through).concern,/no clearing/);
  assert.match(blockReason(jp,{...through,clearing:true}),/Protection/);
  assert.match(blockReason({...jp,kokuyu_pct:1},through),/National/);
  assert.equal(blockReason(jp,{jp_base:false,overlap_width_m:5}),'');
  assert.match(blockReason(jp,{tier:'sliver_review',overlap_width_m:5.1}),/Protection/);
  assert.match(blockReason(jp,{tier:'sliver_review',gates:{road:false}}),/road/);
});

test('mapped cat and west descent suffice for steep review even with a steep return',()=>{
  const v={gates:{steep:false},failed:['steep'],return_clear:false,
    sustained_cells_touched:{cat:0,return:2,west_descent:0}};
  assert.equal(blockReason({},v),'');
  assert.match(blockReason({},{...v,failed:['steep','floor']}),/floor/);
  assert.match(blockReason({},{...v,cat_clear:false}),/steep/);
});

test('prefer exact measurements in either direction, including zero',()=>{
  const {resolveMeasurements}=require('../docs/snowrecon_lands.js');
  const v={activeVertical:110,floorOK:true,return_15_25_m:299,patchReturn:299,
    v2Route:{drop:195.2,return_m:0},pct_35p:2.51,steep_max_run_m:45,
    scoreEvidence:{share:1.11}};
  const jp={cf:'Japan'};
  const {facts,sources}=resolveMeasurements(jp,v);
  assert.deepEqual([facts.vertical,facts.back,facts.steep,facts.run],[195.2,0,1.11,45]);
  assert.match(sources.back,/V2/);
  assert.equal(score(facts).parts.find(p=>p.key==='back').known,true);
  const unknown=resolveMeasurements(jp,{...v,v2Route:null});
  assert.equal(unknown.facts.back,undefined);
  assert.match(unknown.sources.vertical,/older estimate/);
  const exact=resolveMeasurements(jp,{...v,scoreEvidence:{natural:56.75}});
  assert.equal(exact.facts.back,56.75);
  const lidar={vertical:200,back:160,run:0,steep:0,failed:['intermediate']};
  const audit={...v,scoreEvidence:{lidar}};
  const measured=resolveMeasurements({cf:'USA'},audit);
  assert.deepEqual(Object.keys(lidar).slice(0,4).map(k=>measured.facts[k]),[200,160,0,0]);
  assert.match(blockReason({},audit),/lidar.*return/);
});

test('highlight labels require a geometry match, independent of parcel order',()=>{
  const a={type:'Point',coordinates:[1,1]}, b={type:'Point',coordinates:[2,2]};
  const v={parcel:'A + B',parcel_shapes:[b,a]};
  const r={cf:'USA'};
  const neutral=option(r,v);
  assert.deepEqual(neutral.outlineLabels,[null,null]);
  const matched=option(r,{...v,outlineRecords:[{parcel:'B',geometry:b},{parcel:'A',geometry:a}]});
  assert.deepEqual(matched.highlights,[a,b]);
  assert.deepEqual(matched.outlineLabels,['A','B']);
});

test('published evidence is specific to the same option and measurement type',()=>{
  const data=require('../docs/snowrecon_score_sources.json');
  const v2=require('../docs/snowrecon_v2.json');
  assert.deepEqual(Object.keys(data.v2Steep).sort(),Object.keys(v2.matches).sort());
  assert.equal(data.v2Steep['B3-01'],1.11);
  assert.equal(data.v2Steep['B3-06'],0.88);
  assert.equal(data.continuous['R93-1a6410910877'],56.75);
  assert.equal(data.lidar['HON-012'].back,133);
  assert.equal(data.lidar['HON-012'].vertical,undefined);
  for(const id of ['SR-OSA-B01','MP-01','N44-04']){
    assert.equal(v2.matches[id],undefined);
    assert.equal(v2.rows.some(r=>r.snowrecon_id===id),false);
    assert.equal(data.continuous[id],undefined);
  }
  assert.equal(data.lidar['WEC-41017-1710000000103'],undefined);
  for(const id of ['IDS-43N07E020200','IDS-43N07E100200','NW-MT-56439508101010000']){
    assert.ok(data.lidar[id].back<150);
    assert.ok(data.lidar[id].failed.includes('intermediate'));
  }
});

test('same-layout lidar replaces the four-rider values, displays shortfalls and sorts failures last',()=>{
  const {panel,compare}=require('../docs/snowrecon_lands.js');
  const {lidar}=require('../docs/snowrecon_score_sources.json');
  const cards=[];
  for(const [id,height,back,run,days,status,warning] of [
    ['NW-MT-56439508101010000',550.37,120.39,15,3.279,'failed',/29\.6 m short/],
    ['IDS-43N07E020200',579.65,141.13,69,4.149,'failed',/8\.9 m short/],
    ['IDS-43N07E100200',500.98,118.03,101.82,4.145,'failed',/32\.0 m short.*1\.8 m over/],
    ['NW-ID-RP57N03W030001A',467.8,261.61,58.15,5.243,'passed',/Passed lidar check/]
  ]){
    const o=option({cf:'USA',snowrecon_id:id,deck:'west-us'},
      {private_days:10,return_15_25_m:425,steep_max_run_m:28,scoreEvidence:{lidar:lidar[id]}});
    const f=o.facts;
    assert.deepEqual([f.vertical,f.back,f.run].map(x=>+x.toFixed(2)),[height,back,run]);
    assert.equal(+f.days.toFixed(3),days);
    assert.equal(o.sources.days,'lidar measurement');
    assert.equal(o.survey.status,status);
    assert.equal(!!o.blocked,status==='failed');
    assert.match(panel([o],o,1,()=>'',String),warning);
    cards.push(o);
  }
  assert.equal(cards.sort(compare)[0].survey.status,'passed');
});

test('V2 links render measured zeros and keep unverified snow-floor drop separate',()=>{
  const {panel}=require('../docs/snowrecon_lands.js');
  const {matches}=require('../docs/snowrecon_v2.json');
  for(const [id,drop,back] of [['MT-O101',246.1,228.7],['B3-06',56.9,34.7],['B3-01',195.2,0]]){
    const us=id==='MT-O101';
    const o=option({cf:us?'USA':'Japan',snowrecon_id:id},
      {floorOK:us?null:true,v2Route:matches[id],patchReturn:299});
    assert.equal(o.facts.vertical,us?undefined:drop);
    assert.equal(o.routeDrop??o.facts.vertical,drop);
    assert.equal(o.facts.back,back);
    assert.equal(o.survey.status,'none');
    const html=panel([o],o,1,()=>'',String);
    assert.match(html,/No lidar check/);
    assert.ok(html.includes('return '+back+' m'));
    assert.ok(html.includes(drop+' m'));
  }
});

test('a mapped road is never attributed to a lidar terrain survey',()=>{
  const {lidar}=require('../docs/snowrecon_score_sources.json');
  for(const id of ['MT-4794AFC2C63919B1','WEC-41017-1710000000103','R93-1a6410910877']){
    const o=option({snowrecon_id:id,review:{},cf:id.startsWith('R93')?'Japan':'USA'},
      {road_m:120,vertical_m:200,scoreEvidence:{lidar:lidar[id]}});
    assert.match(o.sources.road,/current mapped measurement · not lidar/);
    if(id.startsWith('WEC')) assert.match(o.sources.vertical,/3DEP.*not lidar/);
  }
});

test('Sweet Grass recommendation belongs only to the connected Base + East layout',()=>{
  const {lidar}=require('../docs/snowrecon_score_sources.json');
  const id='MB-40111708101010000-40111709101010000';
  const o=option({snowrecon_id:id,cf:'USA'},{scoreEvidence:{lidar:lidar[id]}});
  assert.equal(o.preferred,true);
  assert.equal(o.survey.status,'passed');
  assert.deepEqual(['vertical','back','days','road','cat'].map(k=>+o.facts[k].toFixed(2)),
    [417.23,442.45,5.32,0,192.86]);
  assert.equal(lidar['MB-40111709101010000'],undefined);
  assert.equal(lidar['MB-40111717101010000'],undefined);
  assert.equal(lidar['MT-4794AFC2C63919B1'].preferred,false);
  const west=option({cf:'USA'},{scoreEvidence:{lidar:lidar['MB-40111707101010000']}});
  assert.match(west.survey.label,/1357.4 m over 1000 m/);
});

const areas=require('../docs/snowrecon_search_areas.json');
const {wholeFacts,searchOnly}=require('../docs/snowrecon_lands.js');
function north(id){
  const surveyArea=areas[id];
  return option({cf:'Japan',snowrecon_id:id,deck:'north44',surveyArea,
    metrics:{road_public_m:91,vertical_m:256,parcel_count_main:1}},wholeFacts(surveyArea));
}

test('Esashi measures the whole cadastral lot, not the 215 ha scan',()=>{
  const x=north('N44-10');
  assert.deepEqual(x.labels,['歌登毛登別 1548-1']);
  assert.equal(x.r.surveyArea.window.type,'Polygon');
  assert.equal(Math.round(x.r.surveyArea.area/10000),1068);
  assert.deepEqual([x.facts.road,x.facts.vertical,x.facts.back,x.facts.steep,x.facts.run],[3.31,406,138.43,8.16,63]);
  assert.deepEqual([x.total,x.ceiling],[62.3,79.3]);
  assert.match(x.blocked,/11.57 m short/);
  assert.equal(x.survey.status,'partial');
  assert.equal(north('N44-19').r.surveyArea.geometry.type,'MultiPolygon');
});

test('search windows never earn points or absorb lot votes and sort above blocked lands',()=>{
  const x=north('N44-04'),y=north('N44-10');
  assert.equal(x.searchOnly,true);
  assert.deepEqual(x.facts,{});
  assert.equal(x.total,0);
  assert.equal(x.outlines.length,0);
  assert.equal(x.r.surveyArea.window.type,'Polygon');
  assert.equal(searchOnly({deck:'honshu',t:'OSM footprint, not a parcel'}),true);
  assert.equal(searchOnly({deck:'resort-belt',resolution:'parcel'}),false);
  const held={...x,resort:'operating'};
  assert.deepEqual(lands([held,x,y]).map(g=>g[0]),[x,y,held]);
  const sets=lands(Object.keys(areas).filter(k=>k.startsWith('N44-')).map(north));
  assert.equal(sets.length,14);
  assert.deepEqual(sets.find(g=>g.length===2).map(o=>o.r.snowrecon_id).sort(),['N44-03','N44-12']);
  assert.equal(sets.filter(g=>g[0].searchOnly).length,3);
});

test('full precision forest intersections retain the five metre boundary rule',()=>{
  for(const id of ['SR-OSA-B01','MP-01']){
    const f=areas._forest[id];
    const reason=blockReason({cf:'Japan'},{forestRecheck:f,hoan_pct:f.hoan,kokuyu_pct:f.kokuyu});
    assert.equal(reason,id==='MP-01'?'':'Protection forest');
  }
});

test('North44 publishes only geometry and parcel references for lots and keeps holes',()=>{
  const cards=require('../data/snowrecon_decks.json').cards.filter(r=>r.deck==='north44');
  assert.equal(cards.length,15);
  for(const row of cards){
    const area=areas[row.snowrecon_id];
    assert.deepEqual(area.lots.map(l=>l.label),row.metrics.chiban_main);
    for(const lot of area.lots){
      assert.deepEqual(Object.keys(lot).sort(),['geometry','key','label']);
      assert.deepEqual(Object.keys(lot.geometry).sort(),['coordinates','type']);
      assert.equal(lot.key.split('/').slice(1).join(' ').trim(),lot.label);
    }
  }
  assert.equal(areas['N44-06'].geometry.coordinates.length,4);
  assert.equal(areas['N44-24'].window.coordinates.length,4);
});

test('whole-lot zoning and land use stay independent of window values and scoring',()=>{
  const a=areas['N44-10'], v=wholeFacts(a);
  assert.equal(v.permits.nouyouchi_pct.toFixed(5),'1.22741');
  assert.equal(v.permits.farmland_ha.toFixed(3),'0.163');
  assert.equal(v.permits.forestplan_ha.toFixed(2),'1065.29');
  assert.equal(v.permits.rinchi_permit,true);
  assert.equal(v.permits.permit_profile,'standard');
  assert.equal(v.permits.toshi,false);
  assert.deepEqual([v.jp_landuse.status,v.jp_landuse.water_m2,v.jp_landuse.dam_point],['none',0,false]);
  assert.match(north('N44-10').blocked,/Near miss · return 138.43 m · 11.57 m short of 150 m/);
  assert.match(north('N44-19').blocked,/snow floor · Near miss · return 147.26 m/);
  assert.equal(wholeFacts(areas['N44-04']).permits,undefined);
  const plots=Object.values(areas).filter(a=>a.lots?.length);
  assert.equal(plots.filter(a=>a.permits.rinchi_permit).length,12);
  assert.equal(plots.filter(a=>a.permits.nouyouchi_pct>0.05).length,5);
  assert.equal(plots.filter(a=>a.landuse.status==='notice').length,2);
  const blocked={...a,terrain:{...a.terrain,back:180},landuse:{...a.landuse,status:'blocked',water_block:true}};
  const result=option({cf:'Japan',surveyArea:blocked},wholeFacts(blocked));
  assert.match(result.blocked,/protected land/);
});

test('Honshu edge uses the two full Tsukioka parcel polygons',()=>{
  const e=require('../docs/snowrecon_honshu_edge.json').card;
  assert.equal(e.id,'HON-EDGE-01');
  assert.equal(e.registry,'hold');
  assert.deepEqual(e.lots.map(p=>[p.地番,p.geometry.type]),[['622-2','Polygon'],['622-1','Polygon']]);
});

test('Deschutes lidar follow-up changes the header only for the measured option',()=>{
  const {panel}=require('../docs/snowrecon_lands.js');
  const notes=require('../docs/snowrecon_us/lidar-ept.json');
  const id='WEC-41017-1710000000103';
  const o=option({snowrecon_id:id,cf:'USA'},{parcel:'1710000000103'});
  const original=JSON.stringify(o);
  const html=panel([o],o,1,()=>'',String,notes[id][0]);
  assert.match(html,/land-lidar">DOGAMI 3 ft lidar/);
  assert.doesNotMatch(html,/No lidar check/);
  assert.equal(JSON.stringify(o),original);
  assert.match(panel([o],o,1,()=>'',String,'Pending'),/No lidar check/);
});

test('CR-B gates every country, including measured zero and uncertain route bounds',()=>{
  const {returnCheck,liveOption,eligible,priority,listNotice}=require('../docs/snowrecon_lands.js');
  for(const cf of ['Japan','USA']){
    const make=(id,c)=>liveOption(option({cf,snowrecon_id:id},{crb:c,return_m:450,road_m:0}),c);
    const pass=make('pass',{back:150,q:135,road:950});
    const pending=make('pending',{}),fail=make('zero',{back:0,q:0});
    const low=make('low',{back:149.99,bound:true}),club=make('club',{hold:true,back:400,q:350});
    assert.equal(returnCheck({back:151,q:134.99}),false);
    assert.equal(returnCheck({back:150,bound:true}),true);
    assert.equal(pending.facts.back,undefined);
    assert.equal(fail.facts.back,0);
    assert.ok(!low.blocked&&!eligible(low));
    assert.ok(fail.blocked&&club.blocked&&eligible(pass));
    assert.match(listNotice([fail,club]),/all blocked/);
    const rows=[club,fail,low,pending,pass];
    for(const subset of [rows,rows.slice(0,4),rows.filter(o=>o!==pending)]){
      const heads=lands(subset).map(g=>g[0]);
      assert.deepEqual(heads.map(priority),subset.map(priority).sort());
      assert.equal(heads.at(-1),club);
    }
  }
});
test('published cross-list eligibility and same-base CR-B facts',()=>{
  const {liveOption,eligible}=require('../docs/snowrecon_lands.js');
  const data=require('../docs/snowrecon_live_crb.json');
  const map=require('../docs/snowrecon_live_map.json');
  for(const [key,[priority,label,,,back,bound]] of Object.entries(map)){
    if(priority===0) assert.ok(back>=150,key);
    if(priority>=3) assert.equal(label,'Not a lead',key);
    if(bound&&back<150) assert.ok(priority>0,key);
  }
  assert.equal(map['japan:B3-01'][0],0);
  for(const id of ['PF-021','SR-OSA-B01','E01-04','PF-195'])
    assert.equal(map['japan:'+id][1],'Not a lead');
  const id='R93-1a6410910877',record=data['Japan:'+id];
  assert.equal(record.back,0);
  const o=liveOption(option({cf:'Japan',snowrecon_id:id},{road_m:119.83,return_m:56.75}),record);
  assert.ok(eligible(o));
  assert.deepEqual([o.facts.back,o.facts.road,o.facts.vertical].map(n=>n.toFixed(2)),['178.36','310.75','195.04']);
  assert.match(o.baseNote,/Recorded base .*fails · 0 m/);
});
