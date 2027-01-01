"""Render a small standalone field summary. The full row audit downloads on demand."""

import json
from pathlib import Path

P = Path("docs/snowrecon_b71_r15.json")


def render(d):
    thin = {
        k: d[k]
        for k in ("totals", "trio", "five", "notes", "public", "frontier", "log", "incompleteRoads")
    }
    thin["waiting"] = d["remaining"][:100]
    thin["towns"] = {k: x["after"] for k, x in d["towns"].items()}
    thin["survey"] = {h: x for h, x in d["survey"].items() if h == x["minimal"]}
    thin["roadKeys"] = len(d["roadKeys"])
    thin["y"] = {}
    for x in d["yuzawa"]["rows"].values():
        thin["y"][x["verdict"]] = thin["y"].get(x["verdict"], 0) + 1
    from snowrecon_dossiers import navigation
    return navigation(P.with_suffix(".html"), TEMPLATE.replace(
        "__REPORT__", json.dumps(thin, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    ))


TEMPLATE = """<!doctype html>
<html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Honshu · field survey 15</title>
<style>
*{box-sizing:border-box}body{background:#f6f5ef;color:#142f34;margin:auto;max-width:960px;font:16px/1.55 system-ui;overflow-wrap:anywhere;padding:20px}
header{border-top:5px solid #075851;padding:15px 0}small,b,button{font-weight:650}small{letter-spacing:.07em;color:#416156}h1,h2{font:normal 2.4em/1.15 Georgia,serif;margin:.4em 0}h2{font-size:1.6em}h3{margin:0 0 .5em}nav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:20px}
button{border:1px solid #759691;color:#14534f;background:white;border-radius:22px;padding:12px 16px;cursor:pointer}button[aria-pressed=true]{color:white;background:#075851}article{border:1px solid #d1dcd5;background:#fff;padding:18px;border-radius:14px;margin:12px 0}
.row{display:flex;gap:10px;justify-content:space-between;padding:8px 0;border-bottom:1px solid #e2e8e6;font-variant-numeric:tabular-nums}.row b{text-align:right}summary{cursor:pointer;color:#075851;padding:10px 0}a{color:#075851}footer{margin-top:2em;font-size:.92em}p{margin:.65em 0}code{font-size:.83em}details{margin-top:5px}
</style>
<header><small>SNOWRECON　/　HONSHU　15</small><h1>Land after the forest cut</h1>655,757 lot combinations · survey only</header>
<nav></nav><main></main>
<footer><a href=snowrecon_b71_r15.json download>Complete audit and source hashes (JSON)</a> · <a href=snowrecon_b71_r14.html>Previous survey</a><p>Unresolved items are listed with the sources tried.</p></footer>
<script type=application/json id=data>__REPORT__</script>
<script>
const d=JSON.parse(document.querySelector('#data').textContent), f=d.five, t=d.totals, entries=Object.entries
const row=(a,b)=>'<div class=row><span>'+a+'</span><b>'+b+'</b></div>', list=x=>entries(x).map(([a,b])=>row(a,b.toLocaleString('en-US'))).join('')
const card=(a,b)=>'<article><h3>'+a+'</h3>'+b+'</article>', more=(a,b)=>'<details><summary>'+a+'</summary>'+b+'</details>'
const names={airstrip:'Airstrip',public:'Public airport',airline:'Airline airport',major:'Major airport',centre:'Nearest centre','50k':'50k+ centre','100k':'100k+ centre'}
const travel=x=>more('Getting there · straight-line km',entries(x.travel).map(([k,[n,r]])=>row(names[k],n+' · '+r.toFixed(2))).join(''))
const refs=x=>x.sources.map(n=>'<a href="'+d.public.find(r=>r.name===n).url+'">'+n+'</a>').join(' · ')
const table=x=>entries(x).map(([k,v])=>row(k,v)).join('')
const site=id=>'<span data-site="'+id+'"></span>'
const layers={
'Completeness':()=>card('Before replay',list(t.before))+card('After replay',list(t.after)+'<p>The three survey-pass rows cover existing sites in Uonuma and Nishikawa. No new independent site qualified. Thirteen road-review rows share nine measured shapes and reduce to two minimal sets. Another 13 rows are beyond 1,000 m but lack an exact road distance. These count as unresolved.</p>')+
card('Last gate reached',list(t.gate)+more('Reasons',list(t.reasons))+'<p>Area and inset bounds → native relief → Run 140 lift → CR-B return → live base snow → shrink → public road. Permitted land is checked before measuring. Later gates stay untested after a stop.</p>')+
card('Survey limits','Keep public overlaps through 5 m in both depth and width per source. Remove only offending parts. Only one vertical miss through 5 m can qualify, and every other gate must clear. The 西川町 return was 0.4635334423620634 m short. A gain miss of 0.08199247826877354 m also exceeded cross-slope by 3.961632424146986°, so it failed. No terrain fills.' )+
card('Coverage','No Hokkaido lots. Zero overlap with Run 163. '+entries(d.towns).map(([k,v])=>more(k,list(v)+'<a href="snowrecon_b71_r12_'+k+'.json.gz">Source rows</a>')).join('')),
'Key log':()=>card('Yuzawa first','The first 61 corrected keys cover 65 additional Akinomiya cases, counted separately. The full batch supplied the last requested key for 16,310 census rows. Of 1,500 responses, 728 were complete, 247 partial and 525 empty.'+list(d.y))+
card('Native DEM · '+d.log.length+' keys',d.roadKeys+' road keys. Completion counts mean the last requested input, including empty responses. Each row gives census completions and demand. The first 61 also show Yuzawa completions.'+
Array.from({length:Math.ceil(d.log.length/50)},(_,i)=>more('Batch '+(i+1),d.log.slice(50*i,50*i+50).map((x,j)=>row(x.key+' '+x.belt,x.censusCompleted+' / '+x.censusDemand+(50*i+j<61?' · '+x.completed+' Y':''))).join(''))).join(''))+
card('Still needed · first 100', 'Ranked by immediate completions, then demand. Full order in the audit.'+d.waiting.map(([u,n,c])=>row(u,c+' / '+n)).join('')),
'魚沼':()=>card('魚沼市 · five lots',site(f.id)+'<b>'+f.status+'</b><p>The lift gains '+f.lift.gain_m+' m. The median return is '+f.median+' m. A confirmed public road lies '+f.road+' m from the base. Winter service and the right to reach that road remain unresolved.</p>Historical protection overlap 167.4247231352381 m², width 2.837257811503391 m. Projecting before intersection gives width 2.8372670453559046 m and depth 2.8151348372564033 m. Both methods keep the strip.'+travel(f))+
[d.trio,f].map(x=>card(x.group.length+' lots · approach',site(x.id)+row('Median return',x.median+' m')+row('Road',x.road+' m')+x.segments.slice(-2).map(s=>row(s.kind,s.metres+' m')).join('')+more('Access and winter service',x.segments.map(s=>row(s.kind+' '+(s.way||''),s.access+' / '+s.winter)).join('')))).join('')+
d.notes.map(x=>card(x.topic+' · '+x.status,x.detail+'<p>'+refs(x)+'</p>')).join('')+card('Within 15 km',f.areas.map(([r,n])=>row(n,r.toFixed(2)+' m')).join('')),
'Frontier':()=>'<h2>Closest native misses</h2>Ranked by the fraction of the threshold missed. Travel starts at the measured base or the marked reference point.'+d.frontier.map((x,i)=>card((i+1)+' · '+x.k+' · '+x.reason,site(x.shape)+row('Shortfall or excess',x.margin+' '+x.unit)+row('Measured',x.actual+' '+x.unit)+row('Limit',x.limit+' '+x.unit)+row('Source row',x.row)+'<p>'+x.basis+'</p>'+travel(x))).join(''),
'Surveys':()=>'<h2>Minimal measured sets</h2><p>The newly tested Uonuma piece shrinks to the existing three lots. It adds no independent site. This view shows minimal sets from this replay. The 魚沼 tab preserves the original unrounded approach. The micrometre grid used to combine trimmed pieces changes the trio road measurement by less than one millionth of a metre.</p>Road review is never a lead. The normal gate requires a confirmed public road within 1,000 m. Grouping and registry checks remain unresolved. No requests made. A steep section is a warning where the cat route and a descent avoid it.'+
(entries(d.survey).length?entries(d.survey).sort(([,a],[,b])=>Number(a.mapped.inside)-Number(b.mapped.inside)).map(([h,x])=>card(x.k+' · '+x.status,site(h)+'<code>'+h+'</code>'+row('Retained lots',x.retained.length)+row('Neighbours within 5 m',Object.keys(x.perimeter).length)+row('Lift gain',x.lift.gain_m+' m')+row('Median return',x.median+' m')+row('Road',x.distance+' m')+row('Road excess',x.excess+' m')+row('Return p25',x.p25+' m')+row('CR-B votes',x.votes+' of 16')+row('Snow at base',x.snow.cm+' cm')+row('Vertical discretion',x.discretion+' m')+row('Buildings · site / ring',x.mapped.buildings.join(' / '))+more('Operating-area screen',x.mapped.areas.map(([r,n])=>row(n,r.toFixed(2)+' m')).join('')+row('Mapped development · site / ring',x.mapped.development.join(' / ')))+row('Cat route',x.hazard.cat.feasible?'mapped':'unresolved')+row('Peak steep share',Math.max(...x.hazard.stats.map(a=>a.share))*100+'%')+row('Longest steep run',Math.max(...x.hazard.stats.map(a=>a.longest))+' m')+more('A4 exposure',entries(x.hazard.segments).map(([k,v])=>row(k+' release area',v.raw.releaseM2+' m²')).join(''))+'<p>Run 150 checks mapped routes. Winter access, assessed value, sale, easements and deed restrictions remain unresolved. A4 is a terrain screen. Missing tiles or an open catchment leave avalanche exposure unresolved. See the audit for each route and neighbour.</p>'+travel(x))).join(''):'<p>No new minimal measured sets.</p>')+
card('Road bounds','The next unmeasured tile prevents an exact distance or penalty. These sets remain unresolved in the audit.'+entries(d.incompleteRoads).map(([h,x])=>more(x.k+' · '+x.status,site(h)+'<code>'+h+'</code>'+row('At least',x.lower+' m')+row('Minimum excess',x.excessBound+' m')+travel(x))).join(''))}
function show(label){document.querySelector('main').innerHTML=layers[label]();document.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.textContent===label))}
for(const k of Object.keys(layers)){let b=document.createElement('button');b.textContent=k;b.onclick=()=>show(k);document.querySelector('nav').append(b)}
show('Completeness')
</script></html>
"""
if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
