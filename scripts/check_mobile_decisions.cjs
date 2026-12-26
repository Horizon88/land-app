// Playwright mobile checks. All requests, including family votes, stay offline.
const { chromium, webkit } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve('docs');
const url = 'https://land.test/';
const hooks = `
  window.testDeck = {
    block(status){ bookScope='test'; bookReads.set('archives',status); },
    stall(){
      bookReads.set('archives','ready'); bookReads.set('picks','ready');
      transactWithBaseline = () => new Promise(()=>{});
      pickRef = archRef = {parent:{}};
    },
    standard(){
      bookScope=''; snowMode=false; triageBg.classList.remove('snow');
      tq=Array.from({length:10},(_,i)=>({u:'https://land.test/'+i,cf:'Test',rg:'Plot',ac:1,usd:100}));
      drawTriage();
    },
    stats(){return tstats;}
  };
`;

async function check(engine) {
  const browser = await engine.launch(engine===chromium ? {channel:'chrome'} : {});
  try {
    const page = await browser.newPage({viewport:{width:375,height:812},isMobile:true,hasTouch:true});
    page.setDefaultTimeout(15000);
    const errors=[];
    page.on('pageerror', e=>errors.push(e.message));
    await page.route('**/*', route=>{
      const req=route.request();
      if(!req.url().startsWith(url)) return route.fulfill({status:200,body:''});
      if(req.url().includes("/family/state.json")) return route.fulfill({json:{votes:{},inbox:[],names:{}}});
      const file=path.resolve(root,'.'+new URL(req.url()).pathname);
      if(!file.startsWith(root+path.sep)||!fs.existsSync(file)) return route.fulfill({status:404});
      if(file===path.join(root,'index.html')) return route.fulfill({contentType:'text/html',
        body:fs.readFileSync(file,'utf8').replace('  function drawTriage(){',hooks+'  function drawTriage(){')});
      return route.fulfill({path:file});
    });
    const cdp=engine===chromium ? await page.context().newCDPSession(page) : null;
    async function center(selector){
      const button=page.locator(selector).first();
      await button.scrollIntoViewIfNeeded();
      return button.evaluate(el=>{
        const r=el.getBoundingClientRect(), x=Math.round(r.left+r.width/2), y=Math.round(r.top+r.height/2);
        if(document.elementFromPoint(x,y)!==el) throw Error('Covered: '+el.outerHTML);
        return {x,y};
      });
    }
    async function tap(selector){
      const {x,y}=await center(selector);
      await page.touchscreen.tap(x,y);
    }
    async function drift(selector,dx,dy){
      const {x,y}=await center(selector);
      if(cdp){
        const send=(type,touchPoints)=>cdp.send('Input.dispatchTouchEvent',{type,touchPoints});
        await send('touchStart',[{x,y}]);
        await send('touchMove',[{x:x+dx,y:y+dy}]);
        await send('touchEnd',[]);
      } else {
        // Playwright WebKit exposes native taps only. Replay the movement
        // sequence against the same DOM handlers and include a ghost click.
        await page.evaluate(({x,y,dx,dy})=>{
          const el=document.elementFromPoint(x,y);
          for(const type of ['touchstart','touchmove','touchend']){
            const point={identifier:1,clientX:type==='touchstart'?x:x+dx,clientY:type==='touchstart'?y:y+dy};
            const e=new Event(type,{bubbles:true,cancelable:true});
            Object.assign(e,{touches:type==='touchend'?[]:[point],changedTouches:[point]});
            el.dispatchEvent(e);
          }
          el.dispatchEvent(new PointerEvent('click',{pointerType:'touch',bubbles:true}));
        },{x,y,dx,dy});
      }
    }
    await page.goto(url+'family/index.html',{waitUntil:'domcontentloaded'});
    await page.locator('[data-role]').first().tap();
    await page.waitForSelector('#stage .card');
    const votes=()=>page.evaluate(()=>Object.values(JSON.parse(localStorage.getItem('plots_votes_'+JSON.parse(localStorage.plots_role))||'{}')).map(v=>v.d));
    await tap('#bKeep');
    await page.locator('#bKeep').evaluate(el=>el.dispatchEvent(
      new PointerEvent('click',{pointerType:'touch',detail:1,bubbles:true})));
    await drift('#bSkip',12,10);
    await drift('#bKeep',20,0);
    await drift('#bSkip',0,-70);
    assert.deepEqual(await votes(),['keep','skip','keep']);
    const pos=await center('#bKeep');
    for(let i=0;i<6;i++){
      await page.touchscreen.tap(pos.x,pos.y);
      await page.waitForTimeout(90);
    }
    assert.deepEqual(await votes(),['keep','skip',...Array(7).fill('keep')]);
    assert.equal(await page.locator('#nKeep').innerText(),'8');
    const skip=await center('#bSkip');
    for(let i=0;i<3;i++){
      await page.touchscreen.tap(skip.x,skip.y);
      await page.waitForTimeout(90);
    }
    assert.deepEqual((await votes()).slice(9),['skip','skip','skip']);
    console.log(engine.name(),'family passed');
    await page.goto(url+'index.html#snowrecon-or-id',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#triKeep');
    await page.evaluate(()=>document.querySelector('#packageBar').style.display='flex');
    await tap('#triKeep');
    await page.locator('#triKeep').evaluate(el=>el.dispatchEvent(
      new PointerEvent('click',{pointerType:'touch',detail:1,bubbles:true})));
    await drift('#triSkip',20,0);
    await drift('#triKeep',12,10);
    await drift('#triSkip',0,-70);
    assert.equal(await page.locator('#snowKept').innerText(),'Kept 2');
    assert.equal(await page.locator('#snowPassed').innerText(),'Passed 1');
    await page.evaluate(()=>testDeck.block('loading'));
    await tap('#triKeep');
    const warning=page.locator('#snowSyncWarning');
    assert.match(await warning.innerText(),/Waiting/);
    await page.evaluate(()=>testDeck.block('failed'));
    await tap('#triSkip');
    assert.match(await warning.innerText(),/Cannot read/);
    await page.evaluate(()=>testDeck.stall());
    await tap('#triKeep');
    await tap('#snowKept');
    await drift('[data-move]',12,10);
    // Move the remaining kept plots as well, including the in-flight one.
    for(let i=0;i<2;i++) await tap('[data-move]');
    assert.match(await warning.innerText(),/pending/);
    assert.ok(await warning.evaluate(el=>el.getBoundingClientRect().bottom>0 && el.getBoundingClientRect().top<innerHeight));
    await tap('#snowListBack');
    assert.equal(await page.locator('#snowPassed').innerText(),'Passed 4');
    console.log(engine.name(),'SnowRecon passed');
    await page.evaluate(()=>testDeck.standard());
    await tap('#triKeep');
    await drift('#triSkip',12,10);
    await drift('#triMaybe',20,0);
    await drift('#triKeep',0,-70);
    assert.deepEqual(await page.evaluate(()=>testDeck.stats()),{keep:1,skip:1,maybe:1});
    assert.deepEqual(errors,[]);
    console.log(engine.name(),'standard triage passed');
  } finally {await browser.close();}
}
(async()=>{for(const engine of [chromium,webkit]){
  if(!process.argv[2] || process.argv[2]===engine.name()) await check(engine);
}})().catch(e=>{console.error(e);process.exitCode=1;});
