// Exercise the same registry and local storage as test_snowrecon_map.js.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const docs=path.resolve(__dirname,'../docs');
const ids=['HB-026','HB-029','HB-032','HB-033','HB-034'];
const keys=['returnPitch','liftFit','liftGap'];

test('Only five decision sites gain the three optional layers',()=>{
  const data=new Map();
  const sandbox={URLSearchParams,console,setTimeout,clearTimeout,localStorage:{
    getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)
  }};
  sandbox.window=sandbox;
  vm.createContext(sandbox);
  for(const script of ['snowrecon_map','snowrecon_route_layers','snowrecon_route_layers']){
    vm.runInContext(fs.readFileSync(path.join(docs,script+'.js'),'utf8'),sandbox);
  }
  const api=sandbox.SnowReconMap;
  for(const key of keys){
    const found=api.LAYERS.filter(l=>l.key===key);
    assert.equal(found.length,1);
    assert.ok(found[0].legend.every(x=>x.text && x.swatch.color));
    for(const id of ids) assert.ok(found[0].available({snowrecon_id:id}));
    assert.equal(found[0].available({snowrecon_id:'HB-031'}),false);
  }
  const state=api.readLayers();
  assert.ok(!state.layers.some(k=>keys.includes(k)));
  api.saveLayers({...state,preset:'custom',custom:keys,layers:keys});
  assert.deepEqual([...api.readLayers().layers],keys);
  assert.deepEqual([...api.readLayers('#snowrecon-decisions?layers=liftFit').layers],['liftFit']);
});

let chromium;
try {({chromium}=require('playwright'));} catch(e){if(e.code!=='MODULE_NOT_FOUND') throw e;}
test('Decision map toggles, persistence, zoom and 375px / desktop layout',{skip:!chromium},async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    const page=await browser.newPage({viewport:{width:375,height:812},hasTouch:true});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    const shots=process.env.ROUTE_SHOTS;
    await page.route('**/*',r=>{
      const u=new URL(r.request().url());
      if(u.host!=='land.test') return shots && r.request().resourceType()==='image'?r.continue():r.fulfill({body:''});
      const f=path.resolve(docs,'.'+u.pathname);
      return f.startsWith(docs+path.sep)&&fs.existsSync(f)?r.fulfill({path:f}):r.fulfill({status:404});
    });
    await page.addInitScript(()=>localStorage.setItem('snowrecon_view_v1','slides'));
    const open=async id=>{
      await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-decisions',{waitUntil:'domcontentloaded'});
      await page.locator('#snowEvidence').click();
      await page.locator('#decisionPanel .snow-toolbar [aria-expanded=false]').click();
      await page.locator('.rl-tools').waitFor();
    };
    for(const width of [375,1280]){
      await page.setViewportSize({width,height:width===375?812:900});
      for(const id of ids){
        await open(id);
        const panel=page.locator('#decisionPanel');
        const map=panel.locator('.lift-map');
        const count=()=>map.locator('.leaflet-overlay-pane path').count();
        const before=await count();
        const lines=panel.locator('[data-layer="rays"]');
        assert.equal(await lines.getAttribute('aria-pressed'),'false');
        await lines.click();
        assert.ok(await count()>before);
        await lines.click();
        assert.equal(await count(),before);
        for(const key of keys){
          const toggle=panel.locator('.rl-tools [data-layer="'+key+'"]');
          assert.equal(await toggle.getAttribute('aria-pressed'),'false');
          await toggle.click();
          await panel.locator('[data-evidence="'+key+'"] .rl-scale').waitFor();
          assert.ok(await count()>before);
          if(key==='returnPitch') assert.equal(await map.locator('.rl-start').count(),2);
          assert.ok(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth));
          if(shots && (key==='returnPitch'|| (key==='liftGap'&&id==='HB-033') || (key==='liftFit'&&id==='HB-032'))){
            await map.locator('.leaflet-tile-loaded').first().waitFor();
            await page.waitForTimeout(1400);
            await panel.evaluate(el=>{
              el.scrollTop+=el.querySelector('.lift-map').getBoundingClientRect().top-el.getBoundingClientRect().top-6;
            });
            await page.screenshot({path:path.join(shots,id+'-'+width+'.png')});
          }
          await toggle.click();
          assert.equal(await count(),before);
        }
        console.log(width,id,'pitch, field, gap OK');
      }
    }
    await page.locator('.rl-tools [data-layer="liftFit"]').click();
    await page.reload({waitUntil:'domcontentloaded'});
    await page.locator('#snowEvidence').click();
    await page.locator('#decisionPanel .snow-toolbar [aria-expanded=false]').click();
    await page.locator('[data-evidence="liftFit"] .rl-scale').waitFor();
    await page.locator('.lift-map .leaflet-control-zoom-in').click();
    assert.equal(await page.locator('.rl-tools [data-layer="liftFit"]').getAttribute('aria-pressed'),'true');
    await page.goto('https://land.test/index.html?plot=HB-026#snowrecon-returns',{waitUntil:'domcontentloaded'});
    await page.locator('#snowLayers').click();
    assert.equal(await page.locator('#snowLiftFit').getAttribute('aria-pressed'),'true');
    await page.locator('#snowLiftFit').click();
    assert.equal(await page.locator('#snowLiftFit').getAttribute('aria-pressed'),'false');
    await page.goto('https://land.test/index.html?plot=HB-033#snowrecon-decisions?layers=liftGap',{waitUntil:'domcontentloaded'});
    await page.locator('#snowEvidence').click();
    await page.locator('#decisionPanel .snow-toolbar [aria-expanded=false]').click();
    await page.locator('[data-evidence="liftGap"] .rl-scale').waitFor();
    assert.match(await page.locator('[data-evidence="liftGap"]').innerText(),/HB-033/);

    await page.goto('https://land.test/snowrecon_candidate_book.html?evidence=1#R93-1a6410910877');
    const views=page.getByRole('button',{name:'View lines',exact:true});
    const best=page.getByRole('button',{name:'Best points',exact:true});
    const paths=page.locator('#map path[stroke="#ff645c"], #map path[stroke="#55f991"]');
    await views.waitFor();
    assert.equal(await views.getAttribute('aria-pressed'),'false');
    assert.equal(await best.getAttribute('aria-pressed'),'false');
    assert.equal(await paths.count(),0);
    await views.click();
    assert.ok(await paths.count()>0);
    await best.click();
    await page.selectOption('#pick',{index:1});
    await page.locator('#toggles button[aria-pressed="false"]').filter({hasText:'View lines'}).waitFor();
    assert.equal(await best.getAttribute('aria-pressed'),'false');
    assert.equal(await paths.count(),0);
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
});
