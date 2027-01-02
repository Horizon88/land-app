(() => {
  const KEY = '__fake_firebase_db_v1';
  const state = window.__fake = window.__fake || {holds:{}, waiters:{}, data:{}, writes:[], listeners:{}, apps:[]};
  const channel = typeof BroadcastChannel==='function' ? new BroadcastChannel(KEY) : null;
  function clone(v){ return v==null ? v : JSON.parse(JSON.stringify(v)); }
  function load(){
    try{
      const raw=localStorage.getItem(KEY);
      if(raw) return JSON.parse(raw) || {};
    }catch(e){}
    return {};
  }
  let cache = {};
  function save(data){
    cache = data || {};
    try{ localStorage.setItem(KEY, JSON.stringify(cache)); }catch(e){}
  }
  function sync(){ cache = load(); return cache; }
  try{
    const seed=sessionStorage.getItem('seedRoom');
    if(seed) save(JSON.parse(seed));
    else sync();
  }catch(e){}
  function get(path){
    return path.split('/').filter(Boolean).reduce((o,k)=>o && o[k], sync());
  }
  function setPath(path, val){
    const data = sync();
    const parts = path.split('/').filter(Boolean);
    let o = data;
    parts.forEach((k,i)=>{
      if(i===parts.length-1){
        if(val===undefined) delete o[k];
        else o[k]=clone(val);
      } else o = o[k] || (o[k]={});
    });
    save(data);
  }
  function notify(path){
    if(state.notifying) return;
    state.notifying=true;
    try{
      Object.keys(state.listeners).forEach(p=>{
        if(!path || p===path || path.startsWith(p+'/') || p.startsWith(path+'/')){
          (state.listeners[p]||[]).forEach(fn=>fn({val:()=>clone(get(p))}));
        }
      });
    }finally{ state.notifying=false; }
  }
  if(channel){
    channel.onmessage = ev => {
      if(!ev || !ev.data || ev.data.path==null) return;
      sync();
      notify(ev.data.path || '');
    };
  }
  function finishWrite(path, body){
    state.writes.push({path, body: clone(body)});
    setPath(path, body);
    notify(path);
    if(channel) channel.postMessage({path});
    if(state.holdWrites) return new Promise(resolve=>{(state.writeWaiters||(state.writeWaiters=[])).push(()=>resolve({committed:true, snapshot:{val:()=>clone(get(path))}}));});
    return Promise.resolve({committed:true, snapshot:{val:()=>clone(get(path))}});
  }
  window.__ackWrites = () => {
    state.holdWrites=false;
    (state.writeWaiters||[]).splice(0).forEach(fn=>fn());
  };
  function ref(path){
    return {
      once(){
        if(state.rejectNotes && path.endsWith('/snowNotes')) return Promise.reject(new Error('notes denied'));
        return new Promise(resolve=>{
          const fire=()=>resolve({val:()=>clone(get(path)) || null});
          if(state.holds[path]) (state.waiters[path]||(state.waiters[path]=[])).push(fire);
          else setTimeout(fire, 0);
        });
      },
      on(ev, fn){ (state.listeners[path]||(state.listeners[path]=[])).push(fn); setTimeout(()=>fn({val:()=>clone(get(path))||null}), 0); },
      off(){ state.listeners[path]=[]; },
      child(k){ return ref(path+'/'+k); },
      set(body){ return finishWrite(path, body); },
      transaction(fn){
        state.lastTx={path, fn};
        state.txCount=(state.txCount||0)+1;
        if(state.rejectWrites) return Promise.reject(new Error('permission denied'));
        const next=fn(clone(get(path)) || null);
        if(next===undefined) return Promise.resolve({committed:false, snapshot:{val:()=>clone(get(path))}});
        return finishWrite(path, next).then(()=>({committed:true, snapshot:{val:()=>clone(get(path))}}));
      },
      remove(){ setPath(path, undefined); notify(path); if(channel) channel.postMessage({path}); return Promise.resolve(); }
    };
  }
  const apps = state.apps;
  window.firebase = {
    apps,
    initializeApp(cfg){ const app={options:cfg, database(){ return { ref }; }, delete(){ apps.length=0; return Promise.resolve(); }}; apps.push(app); return app; },
    app(){ return apps[0]; },
    database(){ return { ref }; }
  };
  window.__release = (path) => {
    state.holds[path]=false;
    (state.waiters[path]||[]).splice(0).forEach(fn=>fn());
  };
  Object.defineProperty(state, 'data', {
    configurable: true,
    get(){ return sync(); },
    set(v){ save(v || {}); notify(''); if(channel) channel.postMessage({path:''}); }
  });
})();
