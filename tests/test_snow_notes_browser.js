// Run with node --test tests/test_snow_notes_browser.js
// Drives Plot Swipe startup, typing, pin save, Connect, listener, acknowledgement and reload.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const {spawn} = require('node:child_process');

const ROOT = path.join(__dirname, '..');
const DOCS = path.join(ROOT, 'docs');
const FAKE = fs.readFileSync(path.join(__dirname, 'fixtures/fake-firebase.js'));
const MP_U = 'https://www.google.com/maps?q=42.43014,140.96628#MP-01';
const MP2_U = 'https://www.google.com/maps?q=43.67894,141.37592#MP-02';
const KEY = Buffer.from(MP_U, 'utf8').toString('base64').replace(/[/+=]/g, c => ({'/':'_','+':'-','=':''}[c]));
const KEY2 = Buffer.from(MP2_U, 'utf8').toString('base64').replace(/[/+=]/g, c => ({'/':'_','+':'-','=':''}[c]));
const PIN_A = {id:'a', slideIndex:0, x:0.2, y:0.2, text:'A', src:'img/snowrecon/MP-01-slope.jpg'};

function chromePath(){
  return [process.env.CHROME_PATH, '/usr/local/bin/google-chrome', '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium'].find(p => p && fs.existsSync(p));
}

function mime(file){
  if(file.endsWith('.html')) return 'text/html; charset=utf-8';
  if(file.endsWith('.js')) return 'application/javascript';
  if(file.endsWith('.css')) return 'text/css';
  if(file.endsWith('.json')) return 'application/json';
  if(file.endsWith('.png')) return 'image/png';
  if(file.endsWith('.jpg') || file.endsWith('.jpeg')) return 'image/jpeg';
  if(file.endsWith('.svg')) return 'image/svg+xml';
  return 'application/octet-stream';
}

function startServer(){
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent((req.url || '/').split('?')[0]);
    if(url === '/fake-firebase.js'){
      res.writeHead(200, {'Content-Type':'application/javascript'});
      res.end(FAKE);
      return;
    }
    const rel = url === '/' ? '/index.html' : url;
    const file = path.normalize(path.join(DOCS, rel));
    if(!file.startsWith(DOCS)){ res.writeHead(403); res.end(); return; }
    fs.readFile(file, (err, body) => {
      if(err){ res.writeHead(404); res.end(); return; }
      if(rel === '/index.html'){
        body = Buffer.from(body.toString('utf8')
          .replace('https://www.gstatic.com/firebasejs/10.12.2/firebase-app-compat.js', '/fake-firebase.js')
          .replace('https://www.gstatic.com/firebasejs/10.12.2/firebase-database-compat.js', '/fake-firebase.js'));
      }
      res.writeHead(200, {'Content-Type': mime(file)});
      res.end(body);
    });
  });
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server)));
}

async function waitJson(url, tries=40){
  for(let i=0;i<tries;i++){
    try{ return await (await fetch(url)).json(); }catch(e){ await new Promise(r => setTimeout(r, 100)); }
  }
  throw new Error('chrome debugger not ready');
}

async function attach(wsUrl){
  const ws = new WebSocket(wsUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const pending = new Map();
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if(msg.id && pending.has(msg.id)){
      const p = pending.get(msg.id); pending.delete(msg.id);
      if(msg.error) p.rej(new Error(JSON.stringify(msg.error))); else p.res(msg.result);
    }
  };
  const send = (method, params={}) => new Promise((res, rej) => {
    const n = ++id; pending.set(n, {res, rej});
    ws.send(JSON.stringify({id:n, method, params}));
    setTimeout(() => { if(pending.has(n)){ pending.delete(n); rej(new Error('cdp timeout '+method)); } }, 10000);
  });
  await send('Runtime.enable'); await send('Page.enable');
  const evaled = async expression => {
    const r = await send('Runtime.evaluate', {expression, returnByValue:true, awaitPromise:true});
    if(r.exceptionDetails) throw new Error((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text);
    return r.result.value;
  };
  return {send, evaled, close:() => ws.close()};
}

async function ready(tab){
  // The card is drawn before the photo loads. Pin gestures need its fitted bounds.
  const deadline=Date.now()+45000;
  while(Date.now()<deadline){
    await new Promise(r => setTimeout(r, 100));
    try{
      if(await tab.evaled(`(()=>{
        const slides=document.getElementById('snowViewSlides');
        if(slides && !document.getElementById('snowNote')) slides.click();
        return !!(window.__fake && document.getElementById('snowNote') &&
          document.getElementById('triPhoto')?.naturalWidth && parseFloat(document.getElementById('snowPins')?.style.width)>0);
      })()`)) return;
    }catch(e){ /* A reload may still be replacing the execution context. */ }
  }
  const detail=await tab.evaled(`document.getElementById('_loadmsg')?.textContent || document.getElementById('triPhoto')?.src`);
  throw new Error('Plot Swipe card or photo not ready: '+detail);
}

function sharedRoom(){
  return {rooms:{A:{snowNotes:{[KEY]:{id:'MP-01', u:MP_U, note:'shared', pins:[PIN_A], ts:10}}}}};
}

async function withBrowser(t, run){
  const chrome = chromePath();
  if(!chrome){ t.skip('Chrome is not installed'); return; }
  const server = await startServer();
  const port = server.address().port;
  const origin = 'http://127.0.0.1:' + port;
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'snow-notes-'));
  const debugPort = 9300 + Math.floor(Math.random()*200);
  const proc = spawn(chrome, ['--headless=new', '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--remote-debugging-port='+debugPort, '--user-data-dir='+profile, 'about:blank'], {stdio:'ignore'});
  t.after(() => {
    try{ proc.kill('SIGKILL'); }catch(e){}
    try{ server.close(); }catch(e){}
    try{ fs.rmSync(profile, {recursive:true, force:true}); }catch(e){}
  });
  const version = await waitJson('http://127.0.0.1:'+debugPort+'/json/version');
  const browserWs = new WebSocket(version.webSocketDebuggerUrl);
  await new Promise((res, rej) => { browserWs.onopen = res; browserWs.onerror = rej; });
  let browserId = 0;
  const browserSend = (method, params={}) => new Promise((res, rej) => {
    const n = ++browserId;
    const onmsg = ev => {
      const msg = JSON.parse(ev.data);
      if(msg.id===n){ browserWs.removeEventListener('message', onmsg); if(msg.error) rej(new Error(JSON.stringify(msg.error))); else res(msg.result); }
    };
    browserWs.addEventListener('message', onmsg);
    browserWs.send(JSON.stringify({id:n, method, params}));
    setTimeout(() => { browserWs.removeEventListener('message', onmsg); rej(new Error('browser timeout '+method)); }, 10000);
  });

  async function openTab(clear){
    const created = await browserSend('Target.createTarget', {url:'about:blank'});
    await new Promise(r => setTimeout(r, 150));
    const pages = (await (await fetch('http://127.0.0.1:'+debugPort+'/json/list')).json()).filter(p => p.type==='page');
    const page = pages.find(p => p.id===created.targetId) || pages[pages.length-1];
    const tab = await attach(page.webSocketDebuggerUrl);
    tab.targetId = created.targetId;
    await tab.send('Page.navigate', {url: origin+'/index.html?t='+Date.now()+Math.random()+'#snowrecon-multiparcel'});
    await ready(tab);
    if(clear){
      await tab.evaled(`localStorage.clear(); sessionStorage.clear();`);
      await tab.send('Page.reload', {ignoreCache:true});
      await ready(tab);
    }
    return tab;
  }
  async function connect(tab, room='A'){
    await tab.evaled(`{ document.getElementById('syncChip').click(); document.getElementById('syncConfig').value=JSON.stringify({databaseURL:'https://x.example', projectId:'https://x.example'}); document.getElementById('syncRoom').value=${JSON.stringify(room)}; document.getElementById('syncConnect').click(); document.getElementById('syncClose').click(); }`);
    await new Promise(r => setTimeout(r, 900));
  }
  async function paste(tab, text){
    await tab.evaled(`{ const area=document.getElementById('snowNote'); area.value=${JSON.stringify(text)}; area.dispatchEvent(new Event('input')); area.blur(); }`);
  }
  async function typeChars(tab, text){
    await tab.evaled(`{ const area=document.getElementById('snowNote'); area.value=''; for(const ch of ${JSON.stringify(text)}){ area.value += ch; area.dispatchEvent(new Event('input')); } }`);
  }
  async function addPin(tab, label){
    await ready(tab);
    await tab.evaled(`(()=>{
      const stage=document.getElementById('snowStage');
      const toggle=document.getElementById('snowPinMode');
      if(!toggle.classList.contains('on')) toggle.click();
      const rect=document.getElementById('triPhoto').getBoundingClientRect();
      const point={bubbles:true, clientX:rect.left+rect.width*0.42, clientY:rect.top+rect.height*0.42, pointerId:1};
      stage.dispatchEvent(new PointerEvent('pointerdown', point));
      stage.dispatchEvent(new PointerEvent('pointerup', point));
      stage.dispatchEvent(new MouseEvent('click', point));
      const editor=document.getElementById('snowPinText');
      if(!editor) throw new Error('Pin editor did not open');
      editor.value=${JSON.stringify(label)};
      document.getElementById('snowPinSave').click();
    })()`);
    await new Promise(r => setTimeout(r, 200));
  }
  async function noteState(tab){
    return tab.evaled(`({note:(document.getElementById('snowNote')||{}).value||'', pins:[...document.querySelectorAll('.snow-pin')].map(p=>p.textContent||''), stored:JSON.parse(localStorage.getItem('snowrecon_notes_v1')||'{}')['MP-01']||null, local:JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']||null, room:(window.__fake.data.rooms&&window.__fake.data.rooms.A&&window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]||null, writes:(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body&&w.body.note)})`);
  }

  async function closeTab(tab){
    tab.close();
    await browserSend('Target.closeTarget', {targetId:tab.targetId});
  }
  try{ await run({openTab, closeTab, connect, paste, typeChars, addPin, noteState}); }
  finally{ browserWs.close(); }
}

test('Plot Swipe draft boundaries', {timeout:720000}, async t => withBrowser(t, async ({openTab, closeTab, connect, paste, addPin, noteState}) => {
  const disconnect = tab => tab.evaled(`document.getElementById('syncDisconnect').click()`);
  const removePin = tab => tab.evaled(`document.querySelector('#snowPinList .snow-pinrow button:last-child').click()`);
  async function reload(tab){
    await tab.send('Page.reload', {ignoreCache:true});
    await ready(tab);
  }
  async function copy(tab){
    return tab.evaled(`(async ()=>{
      let text;
      Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{writeText:async value=>{ text=value; }}});
      await document.getElementById('snowCopyNotes').onclick();
      return JSON.parse(text).plots['MP-01'] || null;
    })()`);
  }
  function fields(record){
    return record && [record.note, (record.pins||[]).map(p=>p.text)];
  }
  async function checkUpload(tab, room, expected){
    const {writes, saved}=await tab.evaled(`(()=>{
      const room=${JSON.stringify(room)}, key=${JSON.stringify(KEY)};
      return {writes:__fake.writes.filter(w=>w.path==='rooms/'+room+'/snowNotes/'+key).map(w=>w.body),
        saved:__fake.data.rooms?.[room]?.snowNotes?.[key] || null};
    })()`);
    assert.deepEqual({first:fields(writes[0]), final:fields(saved)}, {first:expected, final:expected});
  }
  await t.test('switching rooms and reloading offline keeps a pin-only save isolated', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'A only');
    await addPin(tab, 'A pin');
    await connect(tab);
    await checkUpload(tab, 'A', ['A only', ['A pin']]);
    await connect(tab, 'B');
    assert.equal(await copy(tab), null);
    await disconnect(tab);
    await reload(tab);
    await addPin(tab, 'C');
    await connect(tab, 'B');
    await checkUpload(tab, 'B', ['', ['C']]);
    await connect(tab);
    assert.deepEqual(fields(await copy(tab)), ['A only', ['A pin']]);
  });
  await t.test('first Sync excludes another tab’s discarded local text and pin', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'private');
    await addPin(one, 'private pin');
    await addPin(two, 'C');
    await paste(one, '');
    await removePin(one);
    assert.deepEqual(fields(await copy(one)), ['', ['C']]);
    await connect(two);
    await checkUpload(two, 'A', ['', ['C']]);
  });
  await t.test('closing and reopening recovers saved offline edits', async t=>{
    const tab=await openTab(true);
    await connect(tab);
    await disconnect(tab);
    await paste(tab, 'offline');
    await addPin(tab, 'my pin');
    const expected=['offline', ['my pin']];
    assert.deepEqual(fields(await copy(tab)), expected);
    await closeTab(tab);
    const reopened=await openTab(false);
    t.after(()=>closeTab(reopened));
    assert.deepEqual(fields(await copy(reopened)), expected);
    await connect(reopened);
    await checkUpload(reopened, 'A', expected);
  });
  await t.test('a live tab keeps its local fields when its peer syncs and reloads', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'private');
    await addPin(one, 'private pin');
    await addPin(two, 'C');
    await reload(two);
    await connect(two);
    await checkUpload(two, 'A', ['', ['C']]);
    await reload(one);
    assert.deepEqual(fields(await copy(one)), ['private', ['private pin']]);
    await connect(one, 'B');
    await checkUpload(one, 'B', ['private', ['private pin']]);
  });
  await t.test('a tab cannot recover a live draft, even if it inherits the session ID', async t=>{
    const owner=await openTab(true);
    t.after(()=>closeTab(owner));
    await connect(owner);
    await disconnect(owner);
    await paste(owner, 'still editing');
    const other=await openTab(false);
    t.after(()=>closeTab(other));
    assert.equal(await copy(other), null);
    const token=await owner.evaled(`sessionStorage.getItem('snow_tab_id')`);
    await other.evaled(`sessionStorage.setItem('snow_tab_id', ${JSON.stringify(token)})`);
    await reload(other);
    assert.equal(await copy(other), null);
    await connect(other);
    assert.equal((await noteState(other)).room, null);
    assert.deepEqual(fields(await copy(owner)), ['still editing', []]);
  });
  await t.test('pagehide retries a failed queue flush without losing the last edit', async t=>{
    const tab=await openTab(true);
    await connect(tab);
    await disconnect(tab);
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(key, value){
        if(key==='snowrecon_note_queue_v1'){
          Storage.prototype.setItem=set;
          throw new DOMException('full', 'QuotaExceededError');
        }
        return set.call(this, key, value);
      };
    }`);
    await paste(tab, 'last edit');
    assert.match(await tab.evaled(`document.getElementById('snowSaved').textContent`), /Not saved/);
    await tab.evaled(`window.dispatchEvent(new PageTransitionEvent('pagehide'))`);
    assert.match(await tab.evaled(`localStorage.getItem('snowrecon_note_queue_v1')`), /last edit/);
    await closeTab(tab);
    const reopened=await openTab(false);
    t.after(()=>closeTab(reopened));
    assert.deepEqual(fields(await copy(reopened)), ['last edit', []]);
  });
  await t.test('reload during first Connect replays only staged edits over the room', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'mine');
    await tab.evaled(`__fake.data=${JSON.stringify(sharedRoom())}; __fake.holds['rooms/A/snowNotes']=true;`);
    await connect(tab);
    await reload(tab);
    await checkUpload(tab, 'A', ['mine', ['A']]);
    assert.deepEqual(fields(await copy(tab)), ['mine', ['A']]);
  });
  await t.test('a failed local transfer cannot publish room A into room B', async t=>{
    for(const key of ['snowrecon_note_queue_v1', 'snowrecon_notes_local_v1']){
      const tab=await openTab(true);
      t.after(()=>closeTab(tab));
      await paste(tab, 'only A');
      await addPin(tab, 'only A pin');
      await tab.evaled(`{
        const set=Storage.prototype.setItem;
        Storage.prototype.setItem=function(name, value){
          if(name===${JSON.stringify(key)}){
            Storage.prototype.setItem=set;
            throw new DOMException('full', 'QuotaExceededError');
          }
          return set.call(this, name, value);
        };
      }`);
      await connect(tab);
      await checkUpload(tab, 'A', ['only A', ['only A pin']]);
      await connect(tab, 'B');
      assert.equal(await copy(tab), null);
      await disconnect(tab);
      await reload(tab);
      await addPin(tab, 'C');
      await connect(tab, 'B');
      await checkUpload(tab, 'B', ['', ['C']]);
    }
  });
  await t.test('clearing a denied note keeps the later pin save private to that pin', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}}; __fake.rejectWrites=true;`);
    await connect(tab);
    await paste(tab, 'discard');
    await new Promise(r => setTimeout(r, 1800));
    await disconnect(tab);
    await paste(tab, '');
    assert.equal(await copy(tab), null);
    await tab.evaled(`__fake.rejectWrites=false; __fake.writes=[];`);
    await connect(tab);
    assert.equal((await noteState(tab)).note, '');
    assert.equal(await copy(tab), null);
    assert.equal((await tab.evaled(`(__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).length`)), 0);
    await addPin(tab, 'C');
    await checkUpload(tab, 'A', ['', ['C']]);
  });
  await t.test('closing during first Connect recovers the saved note and pin', async t=>{
    const tab=await openTab(true);
    await paste(tab, 'held');
    await addPin(tab, 'held pin');
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}}; __fake.holds['rooms/A/snowNotes']=true;`);
    await connect(tab);
    await closeTab(tab);
    const reopened=await openTab(false);
    t.after(()=>closeTab(reopened));
    await reopened.evaled(`__release('rooms/A/snowNotes')`);
    await new Promise(r => setTimeout(r, 900));
    const expected=['held', ['held pin']];
    assert.deepEqual(fields(await copy(reopened)), expected);
    await connect(reopened);
    await checkUpload(reopened, 'A', expected);
  });
  await t.test('closing after a room switch still recovers the earlier room draft', async t=>{
    const tab=await openTab(true);
    await connect(tab);
    await disconnect(tab);
    await paste(tab, 'offline A');
    await addPin(tab, 'A pin');
    await connect(tab, 'B');
    await disconnect(tab);
    await closeTab(tab);
    const reopened=await openTab(false);
    t.after(()=>closeTab(reopened));
    await connect(reopened);
    await checkUpload(reopened, 'A', ['offline A', ['A pin']]);
  });
  await t.test('offline reload applies only this tab’s queued edits', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`__fake.data=${JSON.stringify(sharedRoom())};`);
    await connect(one);
    await connect(two);
    await disconnect(two);
    await removePin(one);
    await new Promise(r => setTimeout(r, 500));
    await disconnect(one);
    await paste(two, 'newer');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['newer', []]);
  });
  await t.test('offline reload keeps a peer note when this tab only added a pin', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`__fake.data=${JSON.stringify(sharedRoom())};`);
    await connect(one);
    await connect(two);
    await disconnect(two);
    await paste(one, 'current');
    await new Promise(r => setTimeout(r, 500));
    await disconnect(one);
    await addPin(two, 'C');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['current', ['A', 'C']]);
  });
  await t.test('clearing a denied note stays cancelled when a peer pin is queued', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one);
    await connect(two);
    await disconnect(two);
    await addPin(two, 'peer');
    await one.evaled(`__fake.rejectWrites=true;`);
    await paste(one, 'discard');
    await new Promise(r => setTimeout(r, 1800));
    await disconnect(one);
    await paste(one, '');
    assert.equal(await copy(one), null);
    await one.evaled(`__fake.rejectWrites=false; __fake.writes=[];`);
    await connect(one);
    assert.equal((await noteState(one)).note, '');
    assert.equal((await one.evaled(`(__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)}) && w.body && w.body.note==='discard').length`)), 0);
    await addPin(one, 'C');
    const saved=await one.evaled(`__fake.data.rooms.A.snowNotes[${JSON.stringify(KEY)}] || null`);
    assert.ok(saved && saved.note!=='discard' && (saved.pins||[]).some(p => p.text==='C'), JSON.stringify(saved));
  });
  await t.test('a matching room read does not erase another tab’s local note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'shared');
    await addPin(one, 'local B');
    await two.evaled(`__fake.data=${JSON.stringify(sharedRoom())};`);
    await connect(two);
    await reload(one);
    assert.deepEqual(fields(await copy(one)), ['shared', ['local B']]);
    await connect(one, 'B');
    await checkUpload(one, 'B', ['shared', ['local B']]);
  });
  async function failStorage(tab, key, times, skip=0){
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      let left=${times}, skip=${skip};
      Storage.prototype.setItem=function(name, value){
        if(name===${JSON.stringify(key)} && skip--<=0){
          if(--left===0) Storage.prototype.setItem=set;
          throw new DOMException('full', 'QuotaExceededError');
        }
        return set.call(this, name, value);
      };
    }`);
  }
  const queueKey='snowrecon_note_queue_v1', localKey='snowrecon_notes_local_v1';
  for(const [key, times] of [[localKey, 1], [queueKey, 1], [localKey, 2]]){
    await t.test(`discarded text stays out of B after ${times} failed writes to ${key}`, async t=>{
      const tab=await openTab(true);
      t.after(()=>closeTab(tab));
      await paste(tab, 'discard A');
      await addPin(tab, 'keep A');
      await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}}; __fake.holds['rooms/A/snowNotes']=true;`);
      await failStorage(tab, key, times);
      await connect(tab);
      await paste(tab, 'updated A');
      await tab.evaled(`__release('rooms/A/snowNotes')`);
      await new Promise(r => setTimeout(r, 700));
      await checkUpload(tab, 'A', ['updated A', ['keep A']]);
      await connect(tab, 'B');
      await disconnect(tab);
      await reload(tab);
      await addPin(tab, 'C');
      await connect(tab, 'B');
      await checkUpload(tab, 'B', ['', ['C']]);
    });
  }
  for(const key of [localKey, queueKey]){
    await t.test(`Sync stops and the draft survives reload when ${key} stays full`, async t=>{
      const tab=await openTab(true);
      t.after(()=>closeTab(tab));
      await paste(tab, 'local');
      await addPin(tab, 'local pin');
      await failStorage(tab, key, Infinity);
      await connect(tab);
      assert.match(await tab.evaled(`document.getElementById('syncStatusLine').textContent`), /Sync stopped/);
      assert.equal(await tab.evaled(`localStorage.getItem('fb_room') || localStorage.getItem('snow_notes_pending')`), null);
      assert.deepEqual((await noteState(tab)).writes, []);
      await reload(tab);
      assert.deepEqual(fields(await copy(tab)), ['local', ['local pin']]);
      await paste(tab, 'updated');
      await connect(tab);
      await checkUpload(tab, 'A', ['updated', ['local pin']]);
    });
  }
  await t.test('a pin acknowledgement leaves another tab’s matching local note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'shared');
    await addPin(one, 'local B');
    await two.evaled(`__fake.data=${JSON.stringify(sharedRoom())};`);
    await connect(two);
    await addPin(two, 'room C');
    await checkUpload(two, 'A', ['shared', ['A', 'room C']]);
    assert.deepEqual(fields((await noteState(one)).local), ['shared', ['local B']]);
    await reload(one);
    assert.deepEqual(fields(await copy(one)), ['shared', ['local B']]);
    await connect(one, 'B');
    await checkUpload(one, 'B', ['shared', ['local B']]);
  });
  for(const interrupted of [false, true]){
    await t.test(`canceling a staged pin preserves peer fields after ${interrupted?'interrupted':'normal'} cleanup`, async t=>{
      const one=await openTab(true), two=await openTab(false);
      t.after(()=>closeTab(one));
      await paste(one, 'private');
      await addPin(one, 'private pin');
      await addPin(two, 'C');
      await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}}; __fake.holds['rooms/A/snowNotes']=true;`);
      if(interrupted) await failStorage(two, localKey, 1, 1);
      await connect(two);
      if(interrupted) assert.ok((await noteState(one)).local.staged);
      await disconnect(two);
      await removePin(two);
      await two.evaled(`__release('rooms/A/snowNotes')`);
      assert.deepEqual(await two.evaled(`JSON.parse(localStorage.getItem('${queueKey}'))`), {});
      assert.deepEqual((await noteState(two)).writes, []);
      await closeTab(two);
      const local=(await noteState(one)).local;
      assert.equal(local.staged, undefined);
      assert.deepEqual(fields(local), ['private', ['private pin']]);
      await reload(one);
      assert.deepEqual(fields(await copy(one)), ['private', ['private pin']]);
      await connect(one, 'B');
      await checkUpload(one, 'B', ['private', ['private pin']]);
    });
  }
  await t.test('the Sync panel shows this tab’s live room', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await connect(one, 'A');
    await connect(two, 'B');
    const panel=await one.evaled(`{document.getElementById('syncChip').click(); ({room:document.getElementById('syncRoom').value, status:document.getElementById('syncStatusLine').textContent})}`);
    assert.equal(panel.room, 'A');
    assert.match(panel.status, /Connected/);
    await one.evaled(`document.getElementById('syncClose').click()`);
    await paste(one, 'room A note');
    await new Promise(r => setTimeout(r, 500));
    await checkUpload(one, 'A', ['room A note', []]);
    assert.equal(await two.evaled(`(__fake.data.rooms.B && __fake.data.rooms.B.snowNotes && __fake.data.rooms.B.snowNotes[${JSON.stringify(KEY)}]) || null`), null);
  });
  await t.test('first Sync keeps the note that replaced a failed local write', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'superseded');
    await failStorage(tab, 'snowrecon_notes_local_v1', 1);
    await paste(tab, 'current');
    assert.deepEqual(fields(await copy(tab)), ['current', []]);
    await connect(tab);
    await checkUpload(tab, 'A', ['current', []]);
  });
  await t.test('a later pin save still syncs a note whose first write failed', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await failStorage(tab, 'snowrecon_notes_local_v1', 1);
    await paste(tab, 'mine');
    await addPin(tab, 'C');
    await reload(tab);
    assert.deepEqual(fields(await copy(tab)), ['mine', ['C']]);
    await connect(tab);
    await checkUpload(tab, 'A', ['mine', ['C']]);
  });
  await t.test('a stopped transfer comes back after storage recovers', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'saved');
    await addPin(tab, 'saved pin');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      let localWrites=0;
      Storage.prototype.setItem=function(name, value){
        if(name==='snowrecon_notes_local_v1'){
          localWrites+=1;
          if(localWrites>1) throw new DOMException('full', 'QuotaExceededError');
        } else if(name!=='snowrecon_notes_local_v1'){
          throw new DOMException('full', 'QuotaExceededError');
        }
        return set.call(this, name, value);
      };
    }`);
    await connect(tab);
    assert.match(await tab.evaled(`document.getElementById('syncStatusLine').textContent`), /Sync stopped/);
    await reload(tab);
    assert.deepEqual(fields(await copy(tab)), ['saved', ['saved pin']]);
    await connect(tab);
    await checkUpload(tab, 'A', ['saved', ['saved pin']]);
  });
  await t.test('a duplicate tab cannot publish a live draft without Web Locks', async t=>{
    const owner=await openTab(true);
    t.after(()=>closeTab(owner));
    await owner.evaled(`Object.defineProperty(navigator, 'locks', {configurable:true, value:undefined})`);
    await connect(owner);
    await disconnect(owner);
    await paste(owner, 'still editing');
    const other=await openTab(false);
    t.after(()=>closeTab(other));
    const token=await owner.evaled(`sessionStorage.getItem('snow_tab_id')`);
    await other.evaled(`sessionStorage.setItem('snow_tab_id', ${JSON.stringify(token)})`);
    await other.send('Page.addScriptToEvaluateOnNewDocument', {source:`Object.defineProperty(navigator, 'locks', {configurable:true, get(){ return undefined; }});`});
    await reload(other);
    assert.equal(await copy(other), null);
    await connect(other);
    assert.equal((await noteState(other)).room, null);
    assert.deepEqual(fields(await copy(owner)), ['still editing', []]);
  });
  await t.test('a legacy offline pin rename still syncs after upgrade', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`__fake.data=${JSON.stringify(sharedRoom())};`);
    await connect(tab);
    await disconnect(tab);
    await tab.evaled(`{
      const scope='https://x.example\\nA';
      const queue={[scope]:{'MP-01':{noteEdited:false, note:'', pinsEdited:true, addedPins:[], removedIds:[], pinTexts:[{id:'a', text:'redacted'}], rev:2, id:'MP-01'}}};
      localStorage.setItem('snowrecon_note_queue_v1', JSON.stringify(queue));
      const notes=JSON.parse(localStorage.getItem('snowrecon_notes_v1')||'{}');
      if(notes['MP-01']){ notes['MP-01'].pins=(notes['MP-01'].pins||[]).map(p=>p.id==='a'?Object.assign({}, p, {text:'redacted'}):p); delete notes['MP-01'].unsynced; delete notes['MP-01'].tab; }
      localStorage.setItem('snowrecon_notes_v1', JSON.stringify(notes));
    }`);
    await reload(tab);
    await connect(tab);
    const saved=await tab.evaled(`__fake.data.rooms.A.snowNotes[${JSON.stringify(KEY)}]`);
    assert.ok(saved && (saved.pins||[]).some(p => p.text==='redacted'), JSON.stringify(saved));
  });
  await t.test('an acknowledged room A transfer stays out of room B after cleanup fails', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'A only');
    await addPin(tab, 'A pin');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      let localWrites=0;
      Storage.prototype.setItem=function(name, value){
        if(name==='snowrecon_notes_local_v1'){
          localWrites+=1;
          if(localWrites>1) throw new DOMException('full', 'QuotaExceededError');
        }
        if(name==='snowrecon_note_base_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.call(this, name, value);
      };
    }`);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(tab);
    await new Promise(r => setTimeout(r, 500));
    await reload(tab);
    await connect(tab, 'B');
    const writes=await tab.evaled(`(__fake.writes||[]).filter(w=>String(w.path).includes('rooms/B/snowNotes')).map(w=>w.body)`);
    assert.ok(!writes.some(body => body && (body.note==='A only' || (body.pins||[]).some(p => p.text==='A pin'))), JSON.stringify(writes));
  });
  await t.test('first Sync does not publish text or pins cleared while storage failed', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'discarded');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
      Storage.prototype.setItem=function(name, value){
        if(name==='snowrecon_notes_local_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.call(this, name, value);
      };
    }`);
    await paste(tab, '');
    await tab.evaled(`window.__snowRestore()`);
    assert.equal(await copy(tab), null);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    const saved=await tab.evaled(`(__fake.data.rooms && __fake.data.rooms.A && __fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}] || null`);
    assert.ok(!saved || saved.note!=='discarded', JSON.stringify(saved));
  });
  await t.test('a text-only save keeps a legacy pin through first Sync', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`localStorage.setItem('snowrecon_notes_v1', JSON.stringify({'MP-01':{id:'MP-01', u:${JSON.stringify(MP_U)}, note:'old', pins:[{id:'a', slideIndex:0, x:0.2, y:0.2, text:'A', src:'img/snowrecon/MP-01-slope.jpg'}], ts:10}}));`);
    await reload(tab);
    await paste(tab, 'changed');
    await reload(tab);
    assert.deepEqual(fields(await copy(tab)), ['changed', ['A']]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['changed', ['A']]);
  });
  await t.test('the Sync panel shows this tab’s Firebase project', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`{ document.getElementById('syncChip').click(); document.getElementById('syncConfig').value=JSON.stringify({databaseURL:'https://x.example', projectId:'https://x.example'}); document.getElementById('syncRoom').value='A'; document.getElementById('syncConnect').click(); document.getElementById('syncClose').click(); }`);
    await new Promise(r => setTimeout(r, 900));
    await two.evaled(`{ document.getElementById('syncChip').click(); document.getElementById('syncConfig').value=JSON.stringify({databaseURL:'https://y.example', projectId:'https://y.example'}); document.getElementById('syncRoom').value='A'; document.getElementById('syncConnect').click(); document.getElementById('syncClose').click(); }`);
    await new Promise(r => setTimeout(r, 900));
    const cfg=await one.evaled(`{document.getElementById('syncChip').click(); document.getElementById('syncConfig').value}`);
    assert.match(cfg, /x\.example/);
    assert.doesNotMatch(cfg, /y\.example/);
  });
  await t.test('another plot acknowledgement does not hide a stopped transfer', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'saved');
    await addPin(tab, 'saved pin');
    const owner=await tab.evaled(`sessionStorage.getItem('snow_tab_id')`);
    await tab.evaled(`localStorage.setItem('snowrecon_note_base_v1', JSON.stringify({'https://x.example\\nA':{'MP-02':{rev:2, acks:{[${JSON.stringify(owner)}]:2}}}}))`);
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      let localWrites=0;
      Storage.prototype.setItem=function(name, value){
        if(name==='snowrecon_notes_local_v1'){
          localWrites+=1;
          if(localWrites>1) throw new DOMException('full', 'QuotaExceededError');
        } else if(name!=='snowrecon_notes_local_v1'){
          throw new DOMException('full', 'QuotaExceededError');
        }
        return set.call(this, name, value);
      };
    }`);
    await connect(tab);
    await reload(tab);
    assert.deepEqual(fields(await copy(tab)), ['saved', ['saved pin']]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['saved', ['saved pin']]);
  });
  await t.test('offline reload shows the confirmed text and keeps deleted pins out of Copy notes', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'original');
    await addPin(tab, 'original pin');
    const legacy=await tab.evaled(`(()=>{
      const local=JSON.parse(localStorage.getItem('snowrecon_notes_local_v1'));
      delete local['MP-01'].owners;
      return JSON.stringify(local);
    })()`);
    await connect(tab);
    await paste(tab, 'changed');
    await removePin(tab);
    assert.deepEqual(fields((await noteState(tab)).room), ['changed', []]);
    assert.equal((await noteState(tab)).local, null);
    // Upgrade from a build that kept a stale local snapshot after Sync.
    await tab.evaled(`localStorage.setItem('snowrecon_notes_local_v1', ${JSON.stringify(legacy)})`);
    await disconnect(tab);
    await reload(tab);
    assert.deepEqual({editor:(await noteState(tab)).note, copy:fields(await copy(tab))},
      {editor:'changed', copy:['changed', []]});
  });
  await t.test('Sync keeps a newer draft saved by another tab', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'cleared later');
    await paste(one, '');
    await paste(two, 'newer from tab 2');
    await one.evaled(`document.getElementById('triSkip').click()`);
    await ready(one);
    await paste(one, 'MP-02 note');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one);
    const kept=await two.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']`);
    assert.equal(kept && kept.note, 'newer from tab 2');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['newer from tab 2', []]);
  });
  await t.test('cleared text stays cleared after Connect and reload', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'old text');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, '');
    await tab.evaled(`window.__snowRestore()`);
    assert.equal(await copy(tab), null);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await reload(tab);
    assert.equal(await copy(tab), null);
  });
  await t.test('a pin added while storage failed survives first Sync', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'kept note');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await addPin(tab, 'unsaved pin');
    await tab.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(tab)), ['kept note', ['unsaved pin']]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    assert.deepEqual(fields(await copy(tab)), ['kept note', ['unsaved pin']]);
  });
  await t.test('the Sync panel names the room that stayed connected', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(tab, 'A');
    await tab.evaled(`__fake.rejectNotes=true;`);
    await connect(tab, 'B');
    const panel=await tab.evaled(`{document.getElementById('syncChip').click(); ({room:document.getElementById('syncRoom').value, status:document.getElementById('syncStatusLine')?.textContent||''})}`);
    assert.equal(panel.room, 'B');
    assert.match(panel.status, /room “B”/);
  });
  await t.test('a second room receives only the pin this tab added', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'A-note');
    await addPin(two, 'B-pin');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const payload=await two.evaled(`(()=>{
      const writes=(__fake.writes||[]).filter(w=>String(w.path).includes('rooms/B/snowNotes')).map(w=>w.body);
      return {writes, saved:__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null};
    })()`);
    assert.equal(payload.saved && payload.saved.note || '', '');
    assert.deepEqual((payload.saved && payload.saved.pins || []).map(p=>p.text), ['B-pin']);
    assert.ok(payload.writes.every(body=>!body || body.note!=='A-note'), JSON.stringify(payload.writes));
  });
  await t.test('first Sync publishes a note that never reached disk', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, 'only in memory');
    await tab.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(tab)), ['only in memory', []]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['only in memory', []]);
  });
  await t.test('first Sync keeps a recoverable pin when a peer saved newer text', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'baseline');
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await addPin(one, 'recoverable pin');
    await one.evaled(`window.__snowRestore()`);
    await paste(two, 'peer text');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one);
    const saved=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.deepEqual((saved && saved.pins || []).map(p=>p.text), ['recoverable pin']);
  });
  await t.test('a slide note update leaves an open map pin draft', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one);
    await connect(two);
    await one.evaled(`document.getElementById('snowViewMap').click()`);
    await one.evaled(`document.getElementById('snowFullMap').click()`);
    await one.evaled(`document.getElementById('snowPinBtn').click()`);
    await one.evaled(`(()=>{
      const map=document.getElementById('snowMap');
      const rect=map.getBoundingClientRect();
      map.dispatchEvent(new MouseEvent('click', {bubbles:true, clientX:rect.left+rect.width/2, clientY:rect.top+rect.height/2}));
    })()`);
    await new Promise(r=>setTimeout(r, 400));
    await one.evaled(`{ const input=document.querySelector('.snow-pin-input'); if(!input) throw new Error('pin editor missing'); input.value='draft label'; input.dispatchEvent(new Event('input')); }`);
    await two.evaled(`document.getElementById('triSkip').click()`);
    await ready(two);
    await paste(two, 'other plot');
    await new Promise(r=>setTimeout(r, 500));
    const draft=await one.evaled(`({full:!!document.querySelector('.snow-stage.full'), label:document.querySelector('.snow-pin-input')?.value||''})`);
    assert.equal(draft.full, true);
    assert.equal(draft.label, 'draft label');
  });
  await t.test('the Sync panel distinguishes a notes read that is still loading', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}}; __fake.holds['rooms/A/snowNotes']=true;`);
    await tab.evaled(`{ document.getElementById('syncChip').click(); document.getElementById('syncConfig').value=JSON.stringify({databaseURL:'https://x.example', projectId:'https://x.example'}); document.getElementById('syncRoom').value='A'; document.getElementById('syncConnect').click(); }`);
    await new Promise(r=>setTimeout(r, 900));
    await tab.evaled(`document.getElementById('syncChip').click()`);
    const loading=await tab.evaled(`document.getElementById('syncStatusLine').textContent`);
    assert.match(loading, /Reading plot notes/);
    assert.doesNotMatch(loading, /could not be read/);
    await tab.evaled(`__release('rooms/A/snowNotes')`);
    await new Promise(r=>setTimeout(r, 500));
    const done=await tab.evaled(`document.getElementById('syncStatusLine').textContent`);
    assert.doesNotMatch(done, /could not be read/);
    assert.doesNotMatch(done, /Reading plot notes/);
  });
  await t.test('a tab that undid its only edit does not publish another tab’s note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'A only');
    await addPin(two, 'temp pin');
    await removePin(two);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const leaked=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(leaked, null);
  });
  await t.test('a failed pin save does not take another tab’s note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'A only');
    await two.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await addPin(two, 'B only');
    await two.evaled(`window.__snowRestore()`);
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const saved=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(saved && saved.note || '', '');
    assert.deepEqual((saved && saved.pins || []).map(p=>p.text), ['B only']);
  });
  await t.test('first Sync does not republish a pin deleted while storage failed', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'keep');
    await addPin(tab, 'gone');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await removePin(tab);
    await tab.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(tab)), ['keep', []]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['keep', []]);
  });
  await t.test('first Sync publishes a replacement note after a saved clear', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'old');
    await paste(tab, '');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, 'new');
    await tab.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(tab)), ['new', []]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['new', []]);
  });
  await t.test('saving another plot does not revert an unsaved note', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'first');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, 'revised');
    await tab.evaled(`window.__snowRestore()`);
    await tab.evaled(`document.getElementById('triSkip').click()`);
    await ready(tab);
    await paste(tab, 'MP-02 note');
    await tab.evaled(`document.getElementById('snowBack').click()`);
    await ready(tab);
    assert.deepEqual(fields(await copy(tab)), ['revised', []]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['revised', []]);
  });
  await t.test('first Sync publishes an untouched legacy note', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`localStorage.removeItem('snowrecon_notes_local_v1'); localStorage.setItem('snowrecon_notes_v1', JSON.stringify({'MP-01':{id:'MP-01', u:${JSON.stringify(MP_U)}, note:'legacy', pins:[], ts:10}}));`);
    await reload(tab);
    assert.deepEqual(fields(await copy(tab)), ['legacy', []]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['legacy', []]);
  });
  await t.test('a pin save does not publish another tab’s replacement note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'old A');
    await reload(two);
    await paste(two, 'private B');
    await addPin(one, 'A pin');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const roomA=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(roomA && roomA.note || '', '');
    assert.deepEqual((roomA && roomA.pins || []).map(p=>p.text), ['A pin']);
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const roomB=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(roomB && roomB.note, 'private B');
  });
  await t.test('first Sync does not resurrect another tab’s confirmed deletion', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'gone');
    await addPin(one, 'gone pin');
    await reload(two);
    await removePin(two);
    await paste(two, '');
    assert.equal(await copy(two), null);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const saved=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(saved, null);
  });
  await t.test('first Sync keeps a pin label saved while storage failed', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await addPin(tab, 'old label');
    await tab.evaled(`document.querySelector('#snowPinList .snow-pinrow .pick').click()`);
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await tab.evaled(`{ const editor=document.getElementById('snowPinText'); editor.value='new label'; document.getElementById('snowPinSave').click(); }`);
    await tab.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(tab)), ['', ['new label']]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['', ['new label']]);
  });
  await t.test('a later pin save keeps an unsaved note revision', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'first');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, 'revised');
    await tab.evaled(`window.__snowRestore()`);
    await tab.evaled(`document.getElementById('triSkip').click()`);
    await ready(tab);
    await paste(tab, 'MP-02 note');
    await tab.evaled(`document.getElementById('snowBack').click()`);
    await ready(tab);
    await addPin(tab, 'kept pin');
    assert.deepEqual(fields(await copy(tab)), ['revised', ['kept pin']]);
    await tab.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(tab);
    await checkUpload(tab, 'A', ['revised', ['kept pin']]);
  });
  await t.test('a note-only edit does not publish another tab’s pin label', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await addPin(one, 'old');
    await reload(two);
    await two.evaled(`document.querySelector('#snowPinList .snow-pinrow .pick').click()`);
    await two.evaled(`{ const editor=document.getElementById('snowPinText'); editor.value='B only'; document.getElementById('snowPinSave').click(); }`);
    await paste(one, 'A note');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const roomA=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(roomA && roomA.note, 'A note');
    assert.deepEqual((roomA && roomA.pins || []).map(p=>p.text), []);
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const roomB=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.deepEqual((roomB && roomB.pins || []).map(p=>p.text), ['B only']);
  });
  await t.test('first Sync does not restore a pin another tab deleted', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'keep');
    await addPin(one, 'gone pin');
    await reload(two);
    await removePin(two);
    assert.deepEqual(fields(await copy(two)), ['keep', []]);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const saved=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.deepEqual((saved && saved.pins || []).map(p=>p.text), []);
    assert.equal(saved && saved.note, 'keep');
  });
  await t.test('first Sync publishes a replacement note that failed to save', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'old A');
    await reload(two);
    await two.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(two, 'new B');
    await two.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(two)), ['new B', []]);
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const saved=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(saved && saved.note, 'new B');
  });
  await t.test('recovering a failed note keeps another tab’s saved pin', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'first');
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, 'revised');
    await one.evaled(`window.__snowRestore()`);
    await addPin(two, 'B pin');
    await addPin(one, 'A pin');
    await reload(two);
    const draft=await two.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']`);
    assert.equal(draft && draft.note, 'revised');
    assert.deepEqual((draft && draft.pins || []).map(p=>p.text).sort(), ['A pin', 'B pin']);
  });
  await t.test('an unsaved plot still says it was not saved after another plot saves', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'first');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, 'revised');
    await tab.evaled(`window.__snowRestore()`);
    await tab.evaled(`document.getElementById('triSkip').click()`);
    await ready(tab);
    await paste(tab, 'MP-02 note');
    await tab.evaled(`document.getElementById('snowBack').click()`);
    await ready(tab);
    const status=await tab.evaled(`document.getElementById('snowSaved').textContent`);
    assert.match(status, /Not saved/);
  });
  await t.test('a recovered replacement note stays out of the other tab’s room', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'old A');
    await reload(two);
    await two.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(two, 'private B');
    await two.evaled(`window.__snowRestore()`);
    await addPin(two, 'B pin');
    await reload(one);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const roomA=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.notEqual(roomA && roomA.note, 'private B');
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}, B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const roomB=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(roomB && roomB.note, 'private B');
  });
  await t.test('a later pin save keeps a note cleared while storage failed', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await paste(tab, 'erase me');
    await addPin(tab, 'keep');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(tab, '');
    await tab.evaled(`window.__snowRestore()`);
    await addPin(tab, 'later');
    assert.deepEqual(fields(await copy(tab)), ['', ['keep', 'later']]);
  });
  await t.test('first Sync publishes a pin rename that failed to save', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await addPin(one, 'old A');
    await reload(two);
    await two.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await two.evaled(`document.querySelector('#snowPinList .snow-pinrow .pick').click()`);
    await two.evaled(`{ const editor=document.getElementById('snowPinText'); editor.value='private B'; document.getElementById('snowPinSave').click(); }`);
    await two.evaled(`window.__snowRestore()`);
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const saved=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.deepEqual((saved && saved.pins || []).map(p=>p.text), ['private B']);
  });
  await t.test('recovering a note does not undo a peer pin rename', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await addPin(one, 'original');
    await reload(two);
    await two.evaled(`document.querySelector('#snowPinList .snow-pinrow .pick').click()`);
    await two.evaled(`{ const editor=document.getElementById('snowPinText'); editor.value='revised B'; document.getElementById('snowPinSave').click(); }`);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, 'A note');
    await one.evaled(`window.__snowRestore()`);
    await addPin(one, 'A pin');
    await reload(two);
    const draft=await two.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']`);
    assert.ok((draft && draft.pins || []).some(p=>p.text==='revised B'), JSON.stringify(draft));
  });
  await t.test('a map-only deck mounts after leaving Slides', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await tab.evaled(`document.getElementById('snowViewSlides')?.click()`);
    await tab.evaled(`{ const country=document.getElementById('snowCountry'); country.value='USA'; country.dispatchEvent(new Event('change')); }`);
    await new Promise(r=>setTimeout(r, 1500));
    await tab.evaled(`{ const region=document.getElementById('snowRegionTab'); region.value='orid'; region.dispatchEvent(new Event('change')); }`);
    await new Promise(r=>setTimeout(r, 1500));
    const mounted=await tab.evaled(`!!document.querySelector('#snowMap.leaflet-container .leaflet-control-zoom')`);
    assert.equal(mounted, true);
  });
  await t.test('a recovered note stops saying storage is full after Sync', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'old A');
    await two.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(two, 'new B');
    await two.evaled(`window.__snowRestore()`);
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    await ready(two);
    const status=await two.evaled(`document.getElementById('snowSaved')?.textContent||''`);
    assert.doesNotMatch(status, /Not saved/);
  });
  await t.test('a recovered pin rename keeps the pin geometry', async t=>{
    const tab=await openTab(true);
    t.after(()=>closeTab(tab));
    await addPin(tab, 'old');
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await tab.evaled(`document.querySelector('#snowPinList .snow-pinrow .pick').click()`);
    await tab.evaled(`{ const editor=document.getElementById('snowPinText'); editor.value='renamed'; document.getElementById('snowPinSave').click(); }`);
    await tab.evaled(`window.__snowRestore()`);
    await paste(tab, 'plot note');
    const pin=await tab.evaled(`(JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']||{}).pins?.[0]||null`);
    assert.equal(pin && pin.text, 'renamed');
    assert.equal(typeof pin.x, 'number');
    assert.equal(typeof pin.slideIndex, 'number');
    await reload(tab);
    assert.deepEqual(fields(await copy(tab)), ['plot note', ['renamed']]);
  });
  await t.test('first Sync keeps a note after a peer saves only a pin', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, 'tab 1 note');
    await one.evaled(`window.__snowRestore()`);
    await addPin(two, 'peer pin');
    assert.deepEqual(fields(await copy(one)), ['tab 1 note', []]);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const saved=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(saved && saved.note, 'tab 1 note');
  });
  await t.test('first Sync persists a cleared note when a pin remains', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(one, 'original');
    await addPin(two, 'peer pin');
    await reload(one);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, '');
    await one.evaled(`window.__snowRestore()`);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const draft=await one.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']||null`);
    assert.notEqual(draft && draft.note, 'original');
  });
  await t.test('a slide note update leaves a map-only pin draft open', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await two.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one);
    await connect(two);
    await one.evaled(`document.getElementById('snowViewSlides')?.click()`);
    await one.evaled(`{ const country=document.getElementById('snowCountry'); country.value='USA'; country.dispatchEvent(new Event('change')); }`);
    await new Promise(r=>setTimeout(r, 1500));
    await one.evaled(`{ const region=document.getElementById('snowRegionTab'); region.value='orid'; region.dispatchEvent(new Event('change')); }`);
    await new Promise(r=>setTimeout(r, 1500));
    await one.evaled(`document.getElementById('snowFullMap').click()`);
    await one.evaled(`document.getElementById('snowPinBtn').click()`);
    await one.evaled(`(()=>{
      const map=document.getElementById('snowMap');
      const rect=map.getBoundingClientRect();
      map.dispatchEvent(new MouseEvent('click', {bubbles:true, clientX:rect.left+rect.width/2, clientY:rect.top+rect.height/2}));
    })()`);
    await new Promise(r=>setTimeout(r, 400));
    await one.evaled(`{ const input=document.querySelector('.snow-pin-input'); if(!input) throw new Error('pin editor missing'); input.value='draft label'; input.dispatchEvent(new Event('input')); }`);
    await paste(two, 'slide note');
    await new Promise(r=>setTimeout(r, 500));
    const draft=await one.evaled(`({full:!!document.querySelector('.snow-stage.full'), label:document.querySelector('.snow-pin-input')?.value||'', map:!!document.querySelector('#snowMap.leaflet-container .leaflet-control-zoom')})`);
    assert.equal(draft.full, true);
    assert.equal(draft.label, 'draft label');
    assert.equal(draft.map, true);
  });
  await t.test('an older failed clear does not erase a peer’s newer note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(two, 'first B');
    await addPin(two, 'B pin');
    await reload(one);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, '');
    await one.evaled(`window.__snowRestore()`);
    await paste(two, 'replacement B');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['replacement B', ['B pin']]);
  });
  await t.test('first Sync keeps a note after a peer adds and removes a pin', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, 'kept note');
    await one.evaled(`window.__snowRestore()`);
    await addPin(two, 'temp pin');
    await removePin(two);
    assert.deepEqual(fields(await copy(one)), ['kept note', []]);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await checkUpload(one, 'A', ['kept note', []]);
    assert.deepEqual(fields(await copy(one)), ['kept note', []]);
  });
  await t.test('first Sync persists a deleted pin when a peer note remains', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(two, 'peer note');
    await addPin(one, 'gone pin');
    await reload(one);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await removePin(one);
    await one.evaled(`window.__snowRestore()`);
    assert.deepEqual(fields(await copy(one)), ['peer note', []]);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['peer note', []]);
  });
  await t.test('first Sync does not upload text after a peer clears the note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(two, 'old');
    await reload(one);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, 'failed replacement');
    await one.evaled(`window.__snowRestore()`);
    await paste(two, '');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const saved=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.notEqual(saved && saved.note, 'failed replacement');
  });
  await t.test('adding a pin does not restore text cleared while storage failed', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(two, 'old');
    await reload(one);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, '');
    await one.evaled(`window.__snowRestore()`);
    await addPin(two, 'new pin');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['', ['new pin']]);
  });
  await t.test('a later peer note edit does not republish a deleted pin', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(two, 'note');
    await addPin(one, 'gone pin');
    await reload(one);
    await reload(two);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await removePin(one);
    await one.evaled(`window.__snowRestore()`);
    await paste(two, 'changed note');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const saved=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.deepEqual((saved && saved.pins || []).map(p=>p.text), []);
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['changed note', []]);
  });
  await t.test('a local pin save keeps a newer saved note', async t=>{
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(two, 'old');
    await reload(one);
    await one.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    await paste(one, 'older failed edit');
    await one.evaled(`window.__snowRestore()`);
    await paste(two, 'newer peer text');
    await addPin(one, 'A pin');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['newer peer text', ['A pin']]);
  });
  async function withFailedDraftWrites(tab, action){
    await tab.evaled(`{
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(name){
        if(name==='snowrecon_notes_local_v1' || name==='snowrecon_notes_v1') throw new DOMException('full', 'QuotaExceededError');
        return set.apply(this, arguments);
      };
      window.__snowRestore=()=>{ Storage.prototype.setItem=set; };
    }`);
    try{ await action(); }finally{ await tab.evaled('window.__snowRestore()'); }
  }
  async function renamePin(tab, label){
    await tab.evaled(`{
      document.querySelector('#snowPinList .snow-pinrow .pick').click();
      document.getElementById('snowPinText').value=${JSON.stringify(label)};
      document.getElementById('snowPinSave').click();
    }`);
  }
  async function freshTabs(t){
    const one=await openTab(true), two=await openTab(false);
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    return [one, two];
  }
  async function checkNoUpload(tab){
    const {writes, room}=await noteState(tab);
    assert.deepEqual(writes, []);
    assert.equal(room, null);
    assert.equal(await copy(tab), null);
  }
  for(const failed of [false, true]){
    await t.test(failed ? 'first Sync respects a peer clear after a failed replacement' : 'first Sync does not republish a note a peer cleared', async t=>{
      const [one, two]=await freshTabs(t);
      await paste(one, 'previous text');
      await addPin(two, 'B pin');
      await reload(two);
      if(failed) await withFailedDraftWrites(one, ()=>paste(one, 'failed replacement'));
      await paste(two, '');
      assert.deepEqual(fields((await noteState(two)).local), ['', ['B pin']]);
      await connect(one);
      await checkNoUpload(one);
      await reload(two);
      assert.deepEqual(fields(await copy(two)), ['', ['B pin']]);
    });
  }
  await t.test('clearing text keeps an unrelated new pin through first Sync', async t=>{
    const [one, two]=await freshTabs(t);
    await paste(two, 'previous text');
    await reload(one);
    await withFailedDraftWrites(one, ()=>addPin(one, 'A pin'));
    await paste(two, '');
    assert.deepEqual(fields(await copy(one))[1], ['A pin']);
    await connect(one);
    await checkUpload(one, 'A', ['', ['A pin']]);
    assert.deepEqual(fields(await copy(one)), ['', ['A pin']]);
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['', ['A pin']]);
  });
  await t.test('first Sync does not overwrite a newer saved pin label', async t=>{
    const [one, two]=await freshTabs(t);
    await addPin(two, 'original');
    await reload(one);
    await withFailedDraftWrites(one, ()=>renamePin(one, 'older A'));
    assert.deepEqual(fields(await copy(one)), ['', ['older A']]);
    await renamePin(two, 'newer B');
    assert.deepEqual(fields((await noteState(two)).local), ['', ['newer B']]);
    await connect(one);
    await checkNoUpload(one);
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['', ['newer B']]);
  });
  await t.test('saving a note keeps a pin a peer has since renamed', async t=>{
    const [one, two]=await freshTabs(t);
    await addPin(two, 'original');
    await reload(one);
    await withFailedDraftWrites(one, ()=>removePin(one));
    assert.equal(await copy(one), null);
    await renamePin(two, 'newer B');
    assert.deepEqual(fields((await noteState(two)).local), ['', ['newer B']]);
    await paste(one, 'A note');
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['A note', ['newer B']]);
  });
  await t.test('recovering a failed rename does not transfer ownership of a newer peer pin', async t=>{
    const [one, two]=await freshTabs(t);
    await addPin(two, 'original');
    await reload(one);
    await withFailedDraftWrites(one, ()=>renamePin(one, 'older A'));
    await renamePin(two, 'newer B');
    await paste(one, 'A note');
    assert.deepEqual(fields((await noteState(one)).local), ['A note', ['newer B']]);
    await connect(one);
    await checkUpload(one, 'A', ['A note', []]);
    await reload(two);
    assert.deepEqual(fields(await copy(two)), ['', ['newer B']]);
  });
  await t.test('a pin-only transfer keeps another tab’s saved note', async t=>{
    const three=await openTab(true), one=await openTab(false), two=await openTab(false);
    t.after(()=>closeTab(three));
    t.after(()=>closeTab(one));
    t.after(()=>closeTab(two));
    await paste(three, 'room C note');
    await three.evaled(`__fake.data={rooms:{C:{snowNotes:{}}}};`);
    await connect(three, 'C');
    await paste(one, 'new private text');
    await addPin(two, 'B pin');
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const roomB=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(roomB && roomB.note || '', '');
    assert.deepEqual((roomB && roomB.pins || []).map(p=>p.text), ['B pin']);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await checkUpload(one, 'A', ['new private text', []]);
  });
  await t.test('first Sync publishes a note saved after an earlier transfer', async t=>{
    const [one, two]=await freshTabs(t);
    await paste(two, 'room B note');
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    await withFailedDraftWrites(one, ()=>paste(one, 'later unsaved text'));
    assert.deepEqual(fields(await copy(one)), ['later unsaved text', []]);
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    await checkUpload(one, 'A', ['later unsaved text', []]);
  });
  await t.test('a later pin save does not upload a superseded note', async t=>{
    const [one, two]=await freshTabs(t);
    await paste(two, 'old');
    await reload(one);
    await withFailedDraftWrites(one, ()=>paste(one, 'failed A'));
    await paste(two, 'new B');
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    const roomB=await two.evaled(`__fake.data.rooms?.B?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.equal(roomB && roomB.note, 'new B');
    await addPin(one, 'A pin');
    const draft=await one.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}')['MP-01']||null`);
    assert.notEqual(draft && draft.note, 'failed A');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const roomA=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.notEqual(roomA && roomA.note, 'failed A');
  });
  await t.test('concurrent saves on different plots keep both notes', async t=>{
    const [one, two]=await freshTabs(t);
    await two.evaled(`document.getElementById('triSkip').click()`);
    await ready(two);
    await Promise.all([
      one.evaled(`{ const area=document.getElementById('snowNote'); area.value='plot one'; area.dispatchEvent(new Event('input')); }`),
      two.evaled(`{ const area=document.getElementById('snowNote'); area.value='plot two'; area.dispatchEvent(new Event('input')); }`)
    ]);
    const draft=await one.evaled(`(()=>{ const out=JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||'{}'); for(let i=0;i<localStorage.length;i++){ const key=localStorage.key(i); if(key && key.indexOf('snowrecon_notes_local_v1:')===0) out[key.slice('snowrecon_notes_local_v1:'.length)]=JSON.parse(localStorage.getItem(key)||'null'); } return out; })()`);
    assert.equal(draft['MP-01'] && draft['MP-01'].note, 'plot one');
    assert.equal(draft['MP-02'] && draft['MP-02'].note, 'plot two');
  });
  await t.test('a stale tab does not overwrite a newer saved note', async t=>{
    const [one, two]=await freshTabs(t);
    await paste(one, 'original');
    await reload(two);
    await paste(one, 'peer revision');
    await two.evaled(`{ const area=document.getElementById('snowNote'); area.focus(); area.value=area.value+'!'; area.dispatchEvent(new Event('input')); }`);
    await reload(one);
    assert.deepEqual(fields(await copy(one)), ['peer revision', []]);
  });
  await t.test('a pin-only transfer does not revive text a peer cleared', async t=>{
    const [one, two]=await freshTabs(t);
    await paste(two, 'old');
    await reload(one);
    await withFailedDraftWrites(one, ()=>paste(one, 'failed A'));
    await addPin(two, 'B pin');
    await paste(two, '');
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    await addPin(one, 'A pin');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const roomA=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.notEqual(roomA && roomA.note, 'failed A');
  });
  await t.test('a note-only transfer does not revive a pin a peer deleted', async t=>{
    const [one, two]=await freshTabs(t);
    await addPin(two, 'original');
    await reload(one);
    await withFailedDraftWrites(one, ()=>renamePin(one, 'older A'));
    await removePin(two);
    await paste(two, 'B note');
    await two.evaled(`__fake.data={rooms:{B:{snowNotes:{}}}};`);
    await connect(two, 'B');
    await paste(one, 'A note');
    await one.evaled(`__fake.data={rooms:{A:{snowNotes:{}}}};`);
    await connect(one, 'A');
    const roomA=await one.evaled(`__fake.data.rooms?.A?.snowNotes?.[${JSON.stringify(KEY)}]||null`);
    assert.deepEqual((roomA && roomA.pins || []).map(p=>p.text), []);
  });
}));

test('Plot Swipe notes survive local typing, reload, Connect, listener and acknowledgement', {timeout: 480000}, async t => withBrowser(t, async ({openTab, connect, paste, typeChars, addPin, noteState}) => {
  const tab1 = await openTab(true);
  await typeChars(tab1, 'private');
  await addPin(tab1, 'local pin');
  let state = await noteState(tab1);
  assert.equal(state.note, 'private');
  assert.ok(state.stored && state.stored.note==='private' && (state.stored.pins||[]).some(p => p.text==='local pin'), JSON.stringify(state.stored));
  await tab1.send('Page.reload', {ignoreCache:true});
  await ready(tab1);
  state = await noteState(tab1);
  assert.equal(state.note, 'private');
  assert.ok((state.stored && state.stored.pins || []).some(p => p.text==='local pin'), JSON.stringify(state));
  await paste(tab1, '');
  await tab1.send('Page.reload', {ignoreCache:true});
  await ready(tab1);
  state = await noteState(tab1);
  assert.equal(state.note, '');
  assert.ok(!state.stored || state.stored.deleted || !state.stored.note, JSON.stringify(state.stored));

  const tab2 = await openTab(true);
  const tab3 = await openTab(false);
  await paste(tab3, 'private');
  await addPin(tab3, 'local pin');
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab3.send('Page.reload', {ignoreCache:true});
  await ready(tab3);
  state = await noteState(tab3);
  assert.equal(state.note, 'private');
  assert.ok((state.local && state.local.pins || state.stored && state.stored.pins || []).some(p => p.text==='local pin'), JSON.stringify(state));
  await tab2.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await paste(tab3, 'private');
  await tab3.send('Page.reload', {ignoreCache:true});
  await ready(tab3);
  await new Promise(r => setTimeout(r, 800));
  const leaked = await tab3.evaled(`(window.__fake.data.rooms && window.__fake.data.rooms.A && window.__fake.data.rooms.A.snowNotes || {})[${JSON.stringify(KEY)}] || null`);
  const tab2room = await tab2.evaled(`(window.__fake.data.rooms && window.__fake.data.rooms.A && window.__fake.data.rooms.A.snowNotes || {})[${JSON.stringify(KEY)}] || null`);
  assert.ok(!leaked || !leaked.note, JSON.stringify(leaked));
  assert.ok(!tab2room || !tab2room.note, JSON.stringify(tab2room));

  await tab2.evaled(`localStorage.clear(); sessionStorage.clear(); window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  await tab3.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await tab3.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await tab2.evaled(`window.__fake.writes=[]; const data=window.__fake.data; data.rooms.A.snowNotes[${JSON.stringify(KEY2)}]={id:'MP-02', u:${JSON.stringify(MP2_U)}, note:'peer', pins:[], ts:20}; window.__fake.data=data;`);
  await new Promise(r => setTimeout(r, 400));
  await addPin(tab3, 'C');
  state = await noteState(tab3);
  assert.equal(state.note, 'unfinished');
  assert.ok((state.stored && state.stored.pins || []).some(p => p.text==='C') || state.pins.some(p => String(p).includes('C')), JSON.stringify(state));
  await connect(tab3);
  await new Promise(r => setTimeout(r, 500));
  const afterReconnect = await tab3.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(afterReconnect && afterReconnect.note, 'unfinished');

  await tab2.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  await tab3.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await tab3.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await addPin(tab2, 'C');
  await new Promise(r => setTimeout(r, 500));
  const pinUpload = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.notEqual(pinUpload && pinUpload.note, 'unfinished');
  assert.ok(pinUpload && (pinUpload.pins||[]).some(p => p.text==='C'), JSON.stringify(pinUpload));
  state = await noteState(tab3);
  assert.equal(state.note, 'unfinished');
  await tab3.send('Page.reload', {ignoreCache:true});
  await ready(tab3);
  state = await noteState(tab3);
  assert.equal(state.note, 'unfinished');
  await connect(tab3);
  await new Promise(r => setTimeout(r, 600));
  const restored = await tab3.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(restored && restored.note, 'unfinished');
  assert.ok(restored && (restored.pins||[]).some(p => p.text==='C'), JSON.stringify(restored));

  await tab2.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  await tab3.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await tab3.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab2.evaled(`window.__fake.holdWrites=true; window.__fake.writes=[];`);
  await paste(tab2, 'live');
  await tab2.evaled(`const room=window.__fake.data.rooms.A.snowNotes; Object.keys(window.__fake.listeners||{}).forEach(p=>(window.__fake.listeners[p]||[]).forEach(fn=>fn({val:()=>JSON.parse(JSON.stringify(window.__fake.data.rooms.A.snowNotes))})));`);
  await paste(tab3, 'unfinished');
  await tab2.evaled(`window.__ackWrites();`);
  await new Promise(r => setTimeout(r, 600));
  const ackNotes = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body&&w.body.note)`);
  assert.ok(!ackNotes.includes('unfinished'), JSON.stringify(ackNotes));

  await tab2.evaled(`document.getElementById('syncDisconnect').click(); localStorage.removeItem('fb_config'); localStorage.removeItem('fb_room');`);
  await tab3.evaled(`localStorage.clear(); sessionStorage.clear();`);
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())}; window.__fake.holds['rooms/A/snowNotes']=true;`);
  await connect(tab2);
  await paste(tab3, 'unfinished');
  await tab2.evaled(`window.__release('rooms/A/snowNotes');`);
  await new Promise(r => setTimeout(r, 700));
  const readNotes = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body&&w.body.note)`);
  const readRoom = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.ok(!readNotes.includes('unfinished'), JSON.stringify(readNotes));
  assert.notEqual(readRoom && readRoom.note, 'unfinished');

  async function resetPair(){
    await tab2.evaled(`localStorage.clear(); sessionStorage.clear();`);
    await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
    await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  }

  await resetPair();
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await addPin(tab2, 'C');
  await new Promise(r => setTimeout(r, 500));
  const emptyUpload = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.notEqual(emptyUpload && emptyUpload.note, 'unfinished', JSON.stringify(emptyUpload));
  assert.ok(emptyUpload && (emptyUpload.pins||[]).some(p => p.text==='C'), JSON.stringify(emptyUpload));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await addPin(tab3, 'private pin');
  await paste(tab2, 'live');
  await new Promise(r => setTimeout(r, 500));
  const liveUpload = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(liveUpload && liveUpload.note, 'live');
  assert.ok(!(liveUpload.pins||[]).some(p => p.text==='private pin'), JSON.stringify(liveUpload));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await tab2.evaled(`const data=window.__fake.data; const rec=data.rooms.A.snowNotes[${JSON.stringify(KEY)}]; rec.pins=(rec.pins||[]).concat([{id:'d', slideIndex:0, x:0.6, y:0.6, text:'D', src:'img/snowrecon/MP-01-slope.jpg'}]); rec.ts=Date.now()+1000; window.__fake.data=data; const room=data.rooms.A.snowNotes; Object.keys(window.__fake.listeners||{}).forEach(p=>(window.__fake.listeners[p]||[]).forEach(fn=>fn({val:()=>JSON.parse(JSON.stringify(room))})));`);
  await new Promise(r => setTimeout(r, 400));
  const sawD = await tab2.evaled(`[...document.querySelectorAll('#snowPinList button, #snowPinList span, #snowPinList div')].some(el => /· D$/.test((el.textContent||'').trim()))`);
  assert.ok(sawD, 'tab 1 should receive peer pin D before the offline pin save');
  await addPin(tab3, 'C');
  state = await noteState(tab3);
  assert.equal(state.note, 'unfinished');
  await connect(tab3);
  await new Promise(r => setTimeout(r, 600));
  const peerPin = await tab3.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(peerPin && peerPin.note, 'unfinished');
  assert.ok(peerPin && (peerPin.pins||[]).some(p => p.text==='D') && (peerPin.pins||[]).some(p => p.text==='C'), JSON.stringify(peerPin));

  await resetPair();
  await paste(tab2, 'private');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await paste(tab3, '');
  await tab2.evaled(`document.getElementById('triSkip').click();`);
  await new Promise(r => setTimeout(r, 200));
  await paste(tab2, 'other plot');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  const cleared = await tab3.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_v1')||'{}')`);
  assert.ok(!cleared['MP-01'] || cleared['MP-01'].deleted || !cleared['MP-01'].note, JSON.stringify(cleared['MP-01']));
  assert.equal(cleared['MP-02'] && cleared['MP-02'].note, 'other plot');

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await addPin(tab3, 'private pin');
  await tab2.evaled(`window.__fake.writes=[];`);
  await connect(tab2);
  await new Promise(r => setTimeout(r, 600));
  const reconnectWrite = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!reconnectWrite.some(body => body && (body.note==='unfinished' || (body.pins||[]).some(p => p.text==='private pin'))), JSON.stringify(reconnectWrite));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await addPin(tab2, 'C');
  await new Promise(r => setTimeout(r, 500));
  await addPin(tab2, 'E');
  await new Promise(r => setTimeout(r, 500));
  const queueAfter = await tab2.evaled(`JSON.parse(localStorage.getItem('snowrecon_note_queue_v1')||'{}')`);
  const queueText = JSON.stringify(queueAfter);
  assert.ok(queueText.includes('unfinished'), queueText);
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  state = await noteState(tab3);
  assert.equal(state.note, 'unfinished');
  await connect(tab3);
  await new Promise(r => setTimeout(r, 600));
  const afterSecond = await tab3.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(afterSecond && afterSecond.note, 'unfinished');
  assert.ok(afterSecond && (afterSecond.pins||[]).some(p => p.text==='C') && (afterSecond.pins||[]).some(p => p.text==='E'), JSON.stringify(afterSecond));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())}; window.__fake.holdWrites=true;`);
  await connect(tab2);
  await tab2.evaled(`{ const area=document.getElementById('snowNote'); area.value=''; for(const ch of 'live'){ area.value += ch; area.dispatchEvent(new Event('input')); } }`);
  await tab2.evaled(`window.__ackWrites();`);
  await new Promise(r => setTimeout(r, 500));
  state = await noteState(tab2);
  assert.equal(state.note, 'live');

  await resetPair();
  await paste(tab2, 'private');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await paste(tab3, '');
  await addPin(tab2, 'C');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  const pinClear = await tab3.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_v1')||'{}')['MP-01']`);
  assert.ok(pinClear && !(pinClear.note||'').includes('private'), JSON.stringify(pinClear));
  assert.ok(pinClear && (pinClear.pins||[]).some(p => p.text==='C'), JSON.stringify(pinClear));

  await resetPair();
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab2, 'private A');
  await connect(tab2);
  await new Promise(r => setTimeout(r, 400));
  await tab3.evaled(`document.getElementById('syncChip').click(); document.getElementById('syncConfig').value=JSON.stringify({apiKey:'k', databaseURL:'https://x.example', projectId:'https://x.example'}); document.getElementById('syncRoom').value='B'; document.getElementById('syncConnect').click(); document.getElementById('syncClose').click();`);
  await new Promise(r => setTimeout(r, 900));
  await addPin(tab3, 'C');
  await new Promise(r => setTimeout(r, 500));
  const roomB = await tab3.evaled(`(window.__fake.data.rooms.B && window.__fake.data.rooms.B.snowNotes||{})[${JSON.stringify(KEY)}] || null`);
  assert.equal(roomB && roomB.note, '');
  assert.ok(roomB && (roomB.pins||[]).some(p => p.text==='C'), JSON.stringify(roomB));
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab3.evaled(`document.getElementById('syncChip').click(); document.getElementById('syncConfig').value=JSON.stringify({apiKey:'k', databaseURL:'https://x.example', projectId:'https://x.example'}); document.getElementById('syncRoom').value='B'; document.getElementById('syncConnect').click(); document.getElementById('syncClose').click();`);
  await new Promise(r => setTimeout(r, 900));
  const roomBAgain = await tab3.evaled(`(window.__fake.data.rooms.B && window.__fake.data.rooms.B.snowNotes||{})[${JSON.stringify(KEY)}] || null`);
  assert.equal(roomBAgain && roomBAgain.note, '');
  assert.ok(roomBAgain && (roomBAgain.pins||[]).some(p => p.text==='C') && !(roomBAgain.note||'').includes('private'), JSON.stringify(roomBAgain));

  await resetPair();
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'unfinished');
  await addPin(tab3, 'private pin');
  await tab2.evaled(`window.__fake.writes=[];`);
  await connect(tab2);
  await new Promise(r => setTimeout(r, 600));
  const republish = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!republish.some(body => body && (body.note==='unfinished' || (body.pins||[]).some(p => p.text==='private pin'))), JSON.stringify(republish));

  await resetPair();
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{${JSON.stringify(KEY)}:{id:'MP-01', u:${JSON.stringify(MP_U)}, note:'valuable', pins:[], ts:10}}}}}; window.__fake.holds['rooms/A/snowNotes']=true;`);
  await connect(tab2);
  await paste(tab2, 'draft');
  await paste(tab2, '');
  await tab2.evaled(`window.__release('rooms/A/snowNotes');`);
  await new Promise(r => setTimeout(r, 600));
  const keptValuable = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(keptValuable && keptValuable.note, 'valuable');
  assert.ok(!keptValuable.deleted, JSON.stringify(keptValuable));

  await resetPair();
  await addPin(tab2, 'C');
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())}; window.__fake.holds['rooms/A/snowNotes']=true;`);
  await connect(tab2);
  await paste(tab2, 'mine');
  await tab2.evaled(`window.__release('rooms/A/snowNotes');`);
  await new Promise(r => setTimeout(r, 700));
  const firstSync = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(firstSync && firstSync.note, 'mine');
  assert.ok(firstSync && (firstSync.pins||[]).some(p => p.text==='C') && (firstSync.pins||[]).some(p => p.text==='A'), JSON.stringify(firstSync));

  await resetPair();
  await addPin(tab2, 'A');
  await paste(tab3, 'B');
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  const mergedLocal = await tab2.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||localStorage.getItem('snowrecon_notes_v1')||'{}')['MP-01']`);
  assert.equal(mergedLocal && mergedLocal.note, 'B');
  assert.ok(mergedLocal && (mergedLocal.pins||[]).some(p => p.text==='A'), JSON.stringify(mergedLocal));

  await resetPair();
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab2, 'private');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab3.evaled(`window.__fake.writes=[]; window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab3);
  await new Promise(r => setTimeout(r, 600));
  const loadedWrite = await tab3.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!loadedWrite.some(body => body && body.note==='private'), JSON.stringify(loadedWrite));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab2.evaled(`window.__fake.holds['rooms/A/snowNotes']=true; window.__fake.writes=[];`);
  await connect(tab2);
  await paste(tab3, 'private draft');
  await addPin(tab2, 'C');
  await tab2.evaled(`window.__release('rooms/A/snowNotes');`);
  await new Promise(r => setTimeout(r, 700));
  const connectEdit = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!connectEdit.some(body => body && body.note==='private draft'), JSON.stringify(connectEdit));
  assert.ok(connectEdit.some(body => body && (body.pins||[]).some(p => p.text==='C')), JSON.stringify(connectEdit));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab2.evaled(`{ const area=document.getElementById('snowNote'); area.value=''; for(const ch of 'hello'){ area.value += ch; area.dispatchEvent(new Event('input')); } }`);
  assert.equal(await tab2.evaled(`document.getElementById('snowNote').value`), 'hello');
  await addPin(tab2, 'C');
  assert.equal(await tab2.evaled(`document.getElementById('snowNote').value`), 'hello');
  await paste(tab2, 'new text');
  await paste(tab2, '');
  await addPin(tab2, 'E');
  const clearedPin = await tab2.evaled(`document.getElementById('snowNote').value`);
  assert.equal(clearedPin, '');

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await addPin(tab2, 'C');
  await paste(tab2, 'draft');
  await paste(tab2, 'shared');
  await tab2.evaled(`const data=window.__fake.data; const rec=data.rooms.A.snowNotes[${JSON.stringify(KEY)}]; rec.note='peer'; rec.pins=(rec.pins||[]).concat([{id:'d', slideIndex:0, x:0.6, y:0.6, text:'D', src:'img/snowrecon/MP-01-slope.jpg'}]); rec.ts=Date.now()+1000; window.__fake.data=data;`);
  await connect(tab2);
  await new Promise(r => setTimeout(r, 700));
  const reverted = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(reverted && reverted.note, 'peer');
  assert.ok(reverted && (reverted.pins||[]).some(p => p.text==='C') && (reverted.pins||[]).some(p => p.text==='D'), JSON.stringify(reverted));

  await resetPair();
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab2, 'private');
  await addPin(tab2, 'private pin');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab3.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}}; window.__fake.holds['rooms/A/snowNotes']=true; window.__fake.writes=[];`);
  await connect(tab3);
  await paste(tab2, '');
  await tab3.evaled(`window.__release('rooms/A/snowNotes');`);
  await new Promise(r => setTimeout(r, 500));
  await addPin(tab3, 'C');
  await new Promise(r => setTimeout(r, 500));
  const afterForeignPin = await tab3.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!afterForeignPin.some(body => body && (body.note==='private' || (body.pins||[]).some(p => p.text==='private pin'))), JSON.stringify(afterForeignPin));
  assert.ok(afterForeignPin.some(body => body && (body.pins||[]).some(p => p.text==='C')), JSON.stringify(afterForeignPin));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab3, 'private');
  await addPin(tab2, 'C');
  await tab2.evaled(`window.__fake.writes=[]; window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await new Promise(r => setTimeout(r, 600));
  const offlinePin = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!offlinePin.some(body => body && body.note==='private'), JSON.stringify(offlinePin));
  assert.ok(offlinePin.some(body => body && (body.pins||[]).some(p => p.text==='C')), JSON.stringify(offlinePin));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab2.evaled(`const data=window.__fake.data; const rec=data.rooms.A.snowNotes[${JSON.stringify(KEY)}]; rec.note='peer'; rec.pins=(rec.pins||[]).concat([{id:'d', slideIndex:0, x:0.6, y:0.6, text:'D', src:'img/snowrecon/MP-01-slope.jpg'}]); rec.ts=Date.now()+1000; window.__fake.data=data; const room=data.rooms.A.snowNotes; Object.keys(window.__fake.listeners||{}).forEach(p=>(window.__fake.listeners[p]||[]).forEach(fn=>fn({val:()=>JSON.parse(JSON.stringify(room))})));`);
  await new Promise(r => setTimeout(r, 400));
  await addPin(tab3, 'C');
  await tab2.evaled(`{ const data=window.__fake.data; const rec=data.rooms.A.snowNotes[${JSON.stringify(KEY)}]; rec.note='later'; rec.pins=(rec.pins||[]).filter(p=>p.id!=='d'); rec.ts=Date.now()+2000; window.__fake.data=data; const room=data.rooms.A.snowNotes; Object.keys(window.__fake.listeners||{}).forEach(p=>(window.__fake.listeners[p]||[]).forEach(fn=>fn({val:()=>JSON.parse(JSON.stringify(room))}))); }`);
  await new Promise(r => setTimeout(r, 400));
  await connect(tab3);
  await new Promise(r => setTimeout(r, 700));
  const laterRoom = await tab3.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(laterRoom && laterRoom.note, 'later');
  assert.ok(laterRoom && (laterRoom.pins||[]).some(p => p.text==='C') && !(laterRoom.pins||[]).some(p => p.text==='D'), JSON.stringify(laterRoom));

  await resetPair();
  await paste(tab2, 'old');
  await addPin(tab2, 'A');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab3.evaled(`document.querySelector('#snowPinList button.btn') && [...document.querySelectorAll('#snowPinList button')].find(b=>b.textContent==='Delete').click()`);
  await new Promise(r => setTimeout(r, 200));
  await paste(tab2, 'new');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  const keptDelete = await tab3.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||localStorage.getItem('snowrecon_notes_v1')||'{}')['MP-01']`);
  assert.equal(keptDelete && keptDelete.note, 'new');
  assert.ok(!keptDelete || !(keptDelete.pins||[]).some(p => p.text==='A'), JSON.stringify(keptDelete));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await connect(tab3);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await tab3.evaled(`document.getElementById('syncDisconnect').click();`);
  await addPin(tab2, 'C');
  await paste(tab3, 'private');
  await addPin(tab2, 'E');
  assert.equal(await tab2.evaled(`document.getElementById('snowNote').value`), 'shared');
  await tab2.evaled(`window.__fake.writes=[]; window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await new Promise(r => setTimeout(r, 700));
  const secondPin = await tab2.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  const secondRoom = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.ok(!secondPin.some(body => body && body.note==='private'), JSON.stringify(secondPin));
  assert.equal(secondRoom && secondRoom.note, 'shared');
  assert.ok(secondRoom && (secondRoom.pins||[]).some(p => p.text==='C') && (secondRoom.pins||[]).some(p => p.text==='E'), JSON.stringify(secondRoom));

  await resetPair();
  await tab2.evaled(`window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab2, 'private');
  await addPin(tab2, 'private pin');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await addPin(tab3, 'C');
  await tab3.evaled(`window.__fake.writes=[]; window.__fake.data={rooms:{A:{snowNotes:{}}}};`);
  await connect(tab3);
  await new Promise(r => setTimeout(r, 700));
  const adopted = await tab3.evaled(`(window.__fake.writes||[]).filter(w=>String(w.path).includes(${JSON.stringify(KEY)})).map(w=>w.body)`);
  assert.ok(!adopted.some(body => body && (body.note==='private' || (body.pins||[]).some(p => p.text==='private pin'))), JSON.stringify(adopted));
  assert.ok(adopted.some(body => body && (body.pins||[]).some(p => p.text==='C')), JSON.stringify(adopted));

  await resetPair();
  await tab2.evaled(`window.__fake.data=${JSON.stringify(sharedRoom())};`);
  await connect(tab2);
  await tab2.evaled(`document.getElementById('syncDisconnect').click();`);
  await paste(tab2, 'mine');
  await tab2.evaled(`{ const jump=[...document.querySelectorAll('#snowPinList button')].find(b=>(b.textContent||'').includes('· A')); if(jump) jump.click(); }`);
  await new Promise(r => setTimeout(r, 200));
  await tab2.evaled(`if(document.getElementById('snowPinText')){ document.getElementById('snowPinText').value='draft'; document.getElementById('snowPinSave').click(); }`);
  await tab2.evaled(`{ const jump=[...document.querySelectorAll('#snowPinList button')].find(b=>(b.textContent||'').includes('draft')); if(jump) jump.click(); }`);
  await new Promise(r => setTimeout(r, 200));
  await tab2.evaled(`if(document.getElementById('snowPinText')){ document.getElementById('snowPinText').value='A'; document.getElementById('snowPinSave').click(); }`);
  await tab2.evaled(`const data=window.__fake.data; const rec=data.rooms.A.snowNotes[${JSON.stringify(KEY)}]; rec.pins=(rec.pins||[]).map(p=>p.id==='a'?Object.assign({}, p, {text:'peer label'}):p); rec.ts=Date.now()+1000; window.__fake.data=data;`);
  await tab2.evaled(`window.__fake.writes=[];`);
  await connect(tab2);
  await new Promise(r => setTimeout(r, 700));
  const renamed = await tab2.evaled(`(window.__fake.data.rooms.A.snowNotes||{})[${JSON.stringify(KEY)}]`);
  assert.equal(renamed && renamed.note, 'mine');
  assert.ok(renamed && (renamed.pins||[]).some(p => p.text==='peer label'), JSON.stringify(renamed));

  await resetPair();
  await addPin(tab2, 'A');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  await tab3.evaled(`[...document.querySelectorAll('#snowPinList button')].find(b=>b.textContent==='Delete').click()`);
  await new Promise(r => setTimeout(r, 200));
  await paste(tab2, 'new');
  await tab3.send('Page.reload', {ignoreCache:true}); await ready(tab3);
  const blankDelete = await tab3.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||localStorage.getItem('snowrecon_notes_v1')||'{}')['MP-01']`);
  assert.equal(blankDelete && blankDelete.note, 'new');
  assert.ok(!blankDelete || !(blankDelete.pins||[]).some(p => p.text==='A'), JSON.stringify(blankDelete));

  await resetPair();
  await paste(tab2, 'valuable');
  await addPin(tab3, 'C');
  await tab2.send('Page.reload', {ignoreCache:true}); await ready(tab2);
  const keptNote = await tab2.evaled(`JSON.parse(localStorage.getItem('snowrecon_notes_local_v1')||localStorage.getItem('snowrecon_notes_v1')||'{}')['MP-01']`);
  assert.equal(keptNote && keptNote.note, 'valuable');
  assert.ok(keptNote && (keptNote.pins||[]).some(p => p.text==='C'), JSON.stringify(keptNote));

  tab1.close(); tab2.close(); tab3.close();
}));
