"""Render a small standalone field summary. The full row audit downloads on demand."""

import json
from pathlib import Path

P = Path("docs/snowrecon_b71_r16.json")


def render(data):
    from snowrecon_dossiers import navigation

    return navigation(P.with_suffix(".html"), _render(data))


def _render(d):
    thin = {k: d[k] for k in ("counts", "survey", "five", "public", "frontier", "pending")}
    z = d["zone"]
    thin["pending"] = [
        {k: x[k] for k in ("group", "k", "median", "p25", "lower", "travel")}
        | {"subsets": [t["group"] for t in x["smaller"] if t.get("verdict") == "unresolved (road)"]}
        for x in d["pending"].values()
    ]
    thin.update(
        single=next(x for x in d["pending"].values() if len(x["group"]) == 1),
        examples=z["examples"],
        countsZone=z["counts"],
        rows=d["rings"]["rows"],
        log=d["plan"]["log"],
        ranked=d["plan"]["ranked"][:20],
        towns={k: v["counts"] for k, v in d["towns"].items()},
        originals=[
            dict(
                q,
                road=z["controls"][q["shape"]][1],
                outcome=z["results"][
                    next(j for j, (group, _) in enumerate(z["groups"]) if set(group) == set(q["group"]))
                ],
            )
            for q in z["roots"]
        ],
        minimal=[r for r in z["baseline"].values() if "hazard" in r],
    )
    return TEMPLATE.replace(
        "__REPORT__", json.dumps(thin, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    )


TEMPLATE = """<!doctype html>
<html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Honshu · field survey 16</title>
<style>
*{box-sizing:border-box}body{background:#f6f5ef;color:#142f34;margin:auto;max-width:960px;font:16px/1.55 system-ui;overflow-wrap:anywhere;padding:20px}
header{border-top:5px solid #075851;padding:15px 0}small,b,button{font-weight:650}small{letter-spacing:.07em;color:#416156}h1,h2{font:normal 2.4em/1.15 Georgia,serif;margin:.4em 0}h2{font-size:1.6em}h3{margin:0 0 .5em}nav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:20px}
button{border:1px solid #759691;color:#14534f;background:white;border-radius:22px;padding:12px 16px;cursor:pointer}button[aria-pressed=true]{color:white;background:#075851}article{border:1px solid #d1dcd5;background:#fff;padding:18px;border-radius:14px;margin:12px 0}
.row{display:flex;gap:10px;justify-content:space-between;padding:8px 0;border-bottom:1px solid #e2e8e6;font-variant-numeric:tabular-nums}.row b{text-align:right}summary{cursor:pointer;color:#075851;padding:10px 0}a{color:#075851}footer{margin-top:2em;font-size:.92em}p{margin:.65em 0}code{font-size:.83em}details{margin-top:5px}
</style>
<header><small>SNOWRECON　/　HONSHU　16</small><h1>Can the lift start closer to a road?</h1>西川町 · 961 combinations · no corridor pass</header>
<nav></nav><main></main>
<footer><a href=snowrecon_b71_r16.json download>Complete audit and source hashes (JSON)</a> · <a href=snowrecon_b71_r15.html>Previous survey</a><p>Unresolved items are listed with the sources tried.</p></footer>
<script type=application/json id=data>__REPORT__</script>
<script>
const d=JSON.parse(document.querySelector("#data").textContent),entries=Object.entries
const row=(a,b)=>'<div class=row><span>'+a+'</span><b>'+b+'</b></div>', list=x=>entries(x).map(([a,b])=>row(a,b.toLocaleString('en-US'))).join('')
const card=(a,b)=>'<article><h3>'+a+'</h3>'+b+'</article>', more=(a,b)=>'<details><summary>'+a+'</summary>'+b+'</details>'
const names={airstrip:'Airstrip',public:'Public airport',airline:'Airline airport',major:'Major airport',centre:'Nearest centre','50k':'50k+ centre','100k':'100k+ centre'}
const travel=x=>more('Getting there · straight-line km',entries(x.travel).map(([k,[n,r]])=>row(names[k],n+' · '+r.toFixed(2))).join(''))
const lots=x=>x.join(' · '), vals=Object.values
const metric=(x,g)=>row('Actual / limit',x.actual+' / '+x.limit)+row('Shortfall or excess',x.margin+(['pitch','cross','downhill lift pitch'].includes(g)?'°':' '+(x.unit||'m')))
const layers={
'Corridor':()=>card('The original lifts still need road review','The 13 combinations share nine shapes. Their closest possible starts on the search grid were still outside the corridor. Every one still starts more than 1 km from a confirmed public road. Moving the start closer and adding adjoining lots yielded no qualifying lift.'+list(d.countsZone)+'<p>Road means no lattice start inside the corridor. The other 136 combinations stopped before the return or snow test. No lift qualified for a smaller subset search.</p>')+
d.originals.map(q=>more('Row '+q.row+' · '+lots(q.group),row('Original road distance',q.road+' m')+row('Corridor stop',q.outcome[1])+row('Margin to mapped gate',q.outcome[2]+(['cross','pitch'].includes(q.outcome[1])?'°':' m')))).join('')+
card('Survey limits','All confirmed road tiles within 1 km were checked. Outside it, the audit distinguishes a measured gap to the mapped network from the lower bound to unseen roads. Lots cut by public land were measured in separate pieces. Narrow overlaps through 5 m in both dimensions stayed intact.'),
'Line':()=>entries(d.examples).map(([g,x])=>card(g+' · '+lots(x.group),row('Starts inside',x.valid)+row('Closest mapped road',x.distance+' m')+row('Lattice point',x.point.join(', '))+(x.fit?metric(x.fit,g)+row('Road at tested start',x.fit.proof.m+' m')+row('Start → top',x.fit.line.map(p=>p.join(', ')).join(' → ')):'No lift start in the corridor.')+travel(x))).join('')+card('Vertical discretion','Only one vertical shortfall through 5 m can qualify. Both return statistics must be within 5 m. The Nishikawa control is 0.4635334423620634 m below 150 m. Pitch, cross-slope, clearance, length, average slope, road, snow and area get no allowance.'),
'Road':()=>card('200 road keys','Seven earlier lower bounds now have exact distances. Six remain unresolved. Road review is never a lead. A penalty is the measured excess over 1,000 m.')+vals(d.rows).map(x=>card(x.k+' · '+x.verdict,row('Lots',lots(x.group))+row('Previous lower bound',x.before+' m')+row(x.distance?'Proven distance':'At least',x.lower+' m')+(x.distance?row('Penalty',x.penalty+' m'):'')+travel(x))).join('')+card('Aomori · one lot behind 154 combinations','The single lot by itself met the terrain and snow checks. The road tile at the base is missing, so distance, winter service and access rights remain unresolved. No road penalty can be calculated.'+row('Survey lot index',d.single.group[0])+row('Median return',d.single.median+' m')+row('Lower quartile',d.single.p25+' m')+row('Votes',d.single.votes+' / 16')+row('Missing key',d.single.roads[0].needed)+travel(d.single))+card('New terrain results','These shapes still need road evidence. A shared lot can account for many combinations. Smaller terrain survivors also need road proof. No lead or pass.')+d.pending.map(x=>more(x.k+' · '+lots(x.group)+' · unresolved',row('Public road',x.lower?'At least '+x.lower+' m':'Base tile unavailable')+row('Median / p25',x.median+' / '+x.p25+' m')+row('Smaller terrain survivors',x.subsets.map(lots).join(' / ')||'None proven')+travel(x))).join(''),
'Runout':()=>card('Two original minimal sets','These routes describe the original road reviews. Slopes above 35° are a warning and penalty. Run 143 screens potential release areas above each segment. Unmapped terrain and avalanche risk remain unresolved.')+d.minimal.map(x=>card(lots(x.retained),row('Road',x.distance+' m')+row('Run 150 cat route',x.hazard.cat.feasible?'mapped':'unresolved')+row('Peak steep share',Math.max(...x.hazard.stats.map(a=>a.share))*100+'%')+row('Longest steep section',Math.max(...x.hazard.stats.map(a=>a.longest))+' m')+entries(x.hazard.segments).map(([k,v])=>row(k+' release area',v.raw.releaseM2+' m²')).join('')+travel(x))).join(''),
'Bound census':()=>card('246,595 sets',list(d.counts)+'<p>42,168 sets qualified for scheduling. Across those sets, 13,245 distinct pieces had complete response lists, including empty replies. A single set may have several pieces. Missing evidence on a second piece keeps the set unresolved.</p><p>Only a 300 m inset span and 140 m of coarse relief put a piece in the queue. The 140–145 m band stays eligible. A coarse gap means no complete pinned elevation rectangle. The 1,175 distinct pieces at 140 to under 145 m stayed eligible. Span and relief deferrals remain unresolved. Only native DEM1A can decide terrain.</p>')+entries(d.towns).map(([k,v])=>more(k,list(v))).join(''),
'Key log':()=>card('1,500 native keys','The former-resort priority had no outstanding qualified set. Iwate came first, then northern Tohoku. An empty response closes a request list but supplies no elevation. 981 tiles were complete, 244 partial and 275 empty. Counts below show immediate completions / demand. The audit ranks the remaining 4,401 keys.')+Array.from({length:15},(_,i)=>more('Batch '+(i+1),d.log.slice(i*100,i*100+100).map(t=>row(t.key+' · '+t.belt,t.completed+' / '+t.demand)).join(''))).join('')+card('Next 20 keys',d.ranked.map(([u,c,n])=>row(u,c+' / '+n)).join('')),
'Frontier':()=>card('20 nearest measured misses','Distinct shapes ordered by relative margin. Travel starts at the measured point or the indicated reference.')+d.frontier.map((x,i)=>card((i+1)+' · '+x.k+' · '+x.reason,row('Lots',lots(x.group))+metric(x,x.reason)+row('Reference',x.basis)+travel(x))).join(''),
'魚沼':()=>card('Survey passes only','The three measured shapes share a three-lot core. Each has unresolved access rights, winter service and title. No registry check requested. Operating resorts, clubs, subdivision interests, buildings, value, easements and sale status still require verification before any lead.')+vals(d.survey).map(x=>card('Survey pass · '+lots(x.retained),row('Gain',x.lift.gain_m+' m')+row('Median return',x.median+' m')+row('Road',x.distance+' m')+travel(x))).join('')+
card('Earlier five-lot baseline',row('Lots',lots(d.five.group))+row('Gain',d.five.lift.gain_m+' m')+row('Median return',d.five.median+' m')+row('Road',d.five.road+' m')+travel(d.five))+
card('Free evidence · all four records','The city explains road use applications (doc4). This gives no right to cross the gap. The prefectural snow guidance, facilities and contract documents (doc5, 18, 20, 21) do not establish plowing to the bases. The hazard map and Route 352 notice (doc1, 88) do not settle Route 70 access. The Nishikawa index and regional winter notices (doc85, 25, 87) concern separate controls. No proof of title or continuous winter access was found.'+d.public.map(x=>row(x.name,'<a href="'+x.url+'">Public source</a>')).join(''))}
function show(label){document.querySelector('main').innerHTML=layers[label]();document.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.textContent===label))}
for(const k of Object.keys(layers)){let b=document.createElement('button');b.textContent=k;b.onclick=()=>show(k);document.querySelector('nav').append(b)}
show('Corridor')
</script></html>
"""
if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
