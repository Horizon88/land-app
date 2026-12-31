// Replay the app and its inventory harness directly from one Git tree.
const {execFileSync}=require('node:child_process');
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const pairMode=process.argv.includes('--pair');
const sha=pairMode?'e7261957af1217f586c0c3fa9113ff40795737a4':'20774632434aaad65d9e6d280806e36a6c632b4c';
const blob=file=>execFileSync('git',['show',sha+':'+file],{maxBuffer:180*1024*1024});
async function rank(){
  const harness=blob('scripts/research_inventory.cjs').toString();
  const facts=harness.slice(harness.indexOf('function facts('),harness.indexOf('const fs =')).trim();
  const body=harness.slice(harness.indexOf('const groups={},lists='),harness.indexOf('return {report,top,validation,tabs,largest}')).replace('${process.argv.includes("--lands")}','true');
  assert.ok(body.includes('landRank.lands(leaders.filter'));
  const src=blob('docs/index.html').toString().replace('function snowCatalog(){',()=>`
    window.top5=async()=>{
      ${facts}
      await ensureR2();
      for(const tab of ['decisions',...Object.keys(reviews.regions)])await reviewDecks.ensure(tab);
      ${body}
      const usa=leaders.filter(o=>o.r.cf==='USA');
      const single='WEC-41017-1710000000103', pair='WEC-41017-1710000000101-1710000000103';
      const choices=snowCatalog().flatMap(t=>t.rows).filter(r=>r.snowrecon_id===pair).map(rankedOption);
      const pairMode=${pairMode};
      if(pairMode && choices.length!==1)throw Error('Expected one pair, got '+choices.length);
      const selected=pairMode?[...usa.filter(o=>![single,pair].includes(o.r.snowrecon_id)),choices[0]]:usa;
      const ranked=landRank.lands(selected).map(([o])=>o);
      const rows=ranked.filter(o=>o.r.land_status!=='operating resort or private club land'&&!['owned','operating'].includes(o.resort)).slice(0,5);
      return {ranking:top.USA,...(pairMode?{version:2,pair:{id:pair,score:choices[0].total,rank:ranked.indexOf(choices[0])+1,blocked:choices[0].blocked},scenario:'Replace the Deschutes single with the same-owner pair before grouping US leaders'}:{}),sites:rows.map((o,i)=>({rank:i+1,id:o.r.snowrecon_id,lots:o.labels,score:o.total,tab:snowCatalog().find(t=>t.rows.includes(o.r))?.id}))};
    };
    function snowCatalog(){`);
  const browser=await chromium.launch({channel:'chrome'});
  try{
    const p=await browser.newPage();
    const files=new Set(execFileSync('git',['ls-tree','-r','--name-only',sha,'docs','data'],{maxBuffer:20*1024*1024}).toString().split('\n'));
    const errors=[];
    p.on('pageerror',e=>{console.error(e.message);errors.push(e.message)});
    await p.route('**/*',route=>{
      const u=new URL(route.request().url());
      if(u.origin!=='https://land.test')return route.abort();
      if(u.pathname==='/index.html')return route.fulfill({body:src,contentType:'text/html'});
      if(/^\/vendormarker-(icon|shadow)\.png$/.test(u.pathname))return route.abort();
      const file=u.pathname==='/data/snowrecon_us_r2_route_detail.json'?u.pathname.slice(1):'docs'+decodeURIComponent(u.pathname);
      if(!files.has(file)){console.error(file);errors.push(file);return route.fulfill({status:404});}
      return route.fulfill({body:blob(file),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.json')?'application/json':'application/octet-stream'});
    });
    await p.goto('https://land.test/index.html#snowrecon',{timeout:120000});
    await p.waitForSelector('#snowRegionTab',{timeout:120000});
    const result=await p.evaluate(()=>window.top5());
    assert.deepEqual(errors,[]);
    const previous=require('../docs/snowrecon_us/top5-dd/top5.json');
    if(pairMode){
      result.previous=previous.sha;
      result.changes=previous.sites.map(r=>({id:r.id,prior:r.rank,actual:result.ranking.findIndex(([id])=>id===r.id)+1||null,scenario:result.sites.find(s=>s.id===r.id)?.rank??null}));
    }
    if(process.argv.includes('--check'))assert.deepEqual({sha,...result},pairMode?require('../docs/snowrecon_us/top5-pair/top5.json'):previous);
    else console.log(JSON.stringify({sha,...result}));
  }finally{await browser.close();}
}
rank().catch(e=>{console.error(e);process.exitCode=1});
