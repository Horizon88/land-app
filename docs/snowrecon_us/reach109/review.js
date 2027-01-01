'use strict'
const $=s=>document.querySelector(s)
const dec=x=>x==null?'—':x.toFixed(2)
const row=(id,values)=>$(id).insertAdjacentHTML('beforeend','<tr>'+values.map(x=>'<td>'+x+'</td>').join('')+'</tr>')
const files='layouts stops capacity short lots bounds variants roads south exposure hazard upper-neighbours upper-boundary land operating irs record title listings travel native status map requests disk'.split(' ')
$('#links').innerHTML=files.map(k=>'<a href="'+k+'.json">'+k+'</a>').join(' · ')
async function data(k){
 const r=await fetch(k+'.json')
 if(!r.ok)throw Error(k)
 return r.json()
}
async function show(){
 const [m,layouts,capacity,bounds,lots,exp,short,original,south,stops]=await Promise.all(
  'map layouts capacity bounds lots exposure short-cells original-cells south stops'.split(' ').map(data))
 for(const [k,v] of Object.entries(lots.lots))row('#lots',[k.slice(6,8),dec(v.road_m),dec(v.inside_length_m),dec(v.clear_length_m)])
 for(const s of south.segments)row('#winter',[s.class,dec(s.length_m),s.winter])
 for(const s of stops)row('#stops',[s.drop_m,s.road_m.toFixed(3),-s.short_m])
 for(const k of ['short','original'])for(const [target,v] of Object.entries(exp.results[k].stats))
  row('#targets',[k+' · '+target,v.above,dec(v.max_drop_m)+' m'])
 for(const [k,v] of Object.entries(layouts).sort((a,b)=>Number(!a[1].best)-Number(!b[1].best)||a[1].lots.length-b[1].lots.length)){
  const article=document.createElement('article')
  const cap=capacity[k],b=bounds[k],pt=v.fit
  const title=v.lots.map(i=>i.slice(6,8)).join(' + ')
  const best=v.best||v.inside
  article.innerHTML='<b>'+title+'</b> · '+(v.best?'Road gate clears':'Road gate fails')+
   '<p>'+best.drop_m+' m drop within range · '+best.road_m+' m to road'+
   (cap?'<br>'+cap.days.toFixed(3)+' days · '+dec(cap.steep_pct)+'% steep · '+dec(cap.longest_m)+' m longest<br>Private lower bound · '+(b.nearest_private_m==null?'no contact':b.nearest_private_m+' m'):'<br>Best anywhere '+v.longest.drop_m+' m · '+(150-v.longest.drop_m)+' m short')+'</p>'+
   '<a href="https://www.google.com/maps?q='+pt.lat+','+pt.lon+'">Map pin ↗</a>'+
   '<details><summary>Lots, floor and travel</summary><p>'+v.lots.join('<br>')+'</p><p>Floor '+pt.floor_m+' m · '+pt.n+' stations · r² '+pt.r2+
   (v.closest?'<br>Closest qualifying endpoint '+v.closest.road_m+' m · drop '+v.closest.drop_m+' m':'')+
   '</p><p>'+['Airstrip','Public airport','Airline airport','Major airport','Town','City ≥50k','City ≥100k'].map((label,i)=>label+' '+v.travel[['strip','public','airline','major','town','city50k','city100k'][i]]+' km').join('<br>')+'</p></details>'
  const nav=document.createElement('nav'),store='reach109:'+k
  function sync(){for(const b of nav.children)b.setAttribute('aria-pressed',String(localStorage.getItem(store)===b.textContent))}
  for(const label of ['Keep','Pass']){
   const b=document.createElement('button')
   b.textContent=label
   b.onclick=()=>{if(localStorage.getItem(store)===label)localStorage.removeItem(store);else localStorage.setItem(store,label);sync()}
   nav.append(b)
  }
  sync()
  article.append(nav)
  $('#cards').append(article)
 }
 function detail(){
  const cells=$('#which').value==='short'?short:original
  $('#cell').max=cells.length
  const c=cells[Number($('#cell').value)-1]
  $('#detail').textContent=c?'Pixel '+c.x+', '+c.y+' · '+dec(c.slope)+'° slope · '+dec(c.aspect)+'° aspect clockwise from grid north · '+c.canopy+'% canopy. '+Object.entries(c.hits).map(([k,h])=>k+' segment '+h.segment+', '+dec(h.along_m)+' m along, '+dec(h.drop_m)+' m signed drop').join('. '):'Choose 1–'+cells.length
 }
 $('#cell').oninput=detail
 $('#which').onchange=()=>{$('#cell').value=1;detail()}
 detail()
 const image=new Image()
 image.src='../mt96/terrain.webp'
 await image.decode()
 const ctx=$('canvas').getContext('2d')
 let view=0
 const tabs=[...document.querySelectorAll('#views button')]
 function draw(){
  const [x,y,w]=[[540,2950,590],[1120,2060,940],[-450,-360,4620]][view]
  const unit=w/350
  ctx.setTransform(1100/w,0,0,1100/w,-1100*x/w,-1100*y/w)
  ctx.clearRect(x,y,w,w)
  ctx.drawImage(image,0,0,m.w,m.h)
  function line(points,color,width,dash=[]){
   ctx.beginPath()
   points.forEach(([i,j],index)=>index?ctx.lineTo(i,j):ctx.moveTo(i,j))
   ctx.strokeStyle=color;ctx.lineWidth=width*unit;ctx.setLineDash(dash.map(v=>v*unit));ctx.stroke()
  }
  function text(msg,i,j){
   ctx.setLineDash([]);ctx.fillStyle='#173630';ctx.strokeStyle='white';ctx.lineWidth=3*unit;ctx.font='bold '+13*unit+'px system-ui'
   ctx.strokeText(msg,i,j);ctx.fillText(msg,i,j)
  }
  for(const [k,p] of Object.entries(m.lots))if(['03','04','09'].includes(k.slice(6,8)))line(p[0],'#445949',1)
  if(view===2){
   for(const road of [...m.roads,m.south])line(road,'#995900',3)
   for(const p of m.easement)line(p,'#038cb7',3)
   line(m.routes.internal,'#999',1.7)
   line(m.alternatives.short,'#403e33',2.3)
   line([m.stops[0],m.south[0]],'#ae1646',2,[3,3])
   text('784 m gap',1300,3620)
   text('04',1050,1040);text('09',370,2440);text('03',2350,1260)
  }
  for(const mode of view===2?['short','original']:[view?'original':'short']){
   const cells=mode==='short'?short:original
   const descent=mode==='short'?m.short.descent:m.routes.return_line
   const cat=mode==='short'?m.short.cat:m.routes.cat
   const stats=exp.results[mode].stats
   if(view!==2){
    for(const c of cells)line(c.path.map(i=>[i%exp.width+.5,Math.floor(i/exp.width)+.5]),'#7d389240',.6)
    ctx.fillStyle='#ae1646'
    for(const c of cells)ctx.fillRect(c.x,c.y,1.5*unit,1.5*unit)
   }
   for(const [target,path,color]of [['return',descent,'#007560'],['cat',cat,'#154dbe']]){
    if(target==='cat'&&!$('#cat').checked)continue
    for(const i of Object.keys(stats[target].segments))line(path.slice(+i,+i+2),'#cb6604',8)
    line(path,color,2.6,target==='cat'?[4,3]:[])
   }
   if(view!==2)text('Base',cat[0][0]-24*unit,cat[0][1]-10*unit)
  }
  const len=[100,100,500][view]
  line([[x+12*unit,y+334*unit],[x+12*unit+len,y+334*unit]],'#173630',2)
  text(len+' m',x+12*unit,y+326*unit)
  text('↑ N',x+12*unit,y+24*unit)
  $('#caption').textContent=['Short return on 09. The 325 source cells drain toward 14 return segments.','The original return has six exposed segments. The light grey track in the approach view is the original proposal.','The dark route avoids mapped easements. The grey line is the original proposal. Blue marks the NCED edge.'][view]
  tabs.forEach((el,i)=>el.setAttribute('aria-pressed',String(i===view)))
 }
 tabs.forEach((el,i)=>el.onclick=()=>{view=i;draw()})
 $('#cat').onchange=draw
 draw()
}
show().catch(e=>{$('#caption').textContent='Could not load evidence. See files below.';console.error(e)})
