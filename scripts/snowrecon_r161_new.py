"""Full newly proven land census, independent of the previous hold list."""
from snowrecon_r161_finish import *
from collections import Counter,defaultdict
def scope():
 d,s,c,gs,codes,r,base=context()
 b=read(inp.HOK_B71_CENSUS);outer=read(inp.R151_CENSUS);inner=read(inp.HOK_B71_R4_CENSUS)
 reserved=set(read(inp.R159)['lane']['members'])|excluded()
 eligible=(set(inner["ids"])|set(outer["ids"])|{k for k,x in b["lots"].items() if x["stop"] in PUBLIC or not x["stop"]}|{k for k,x in outer["lots"].items() if x.get("stop") in PUBLIC})-reserved
 known={k for k in files if k.startswith("16/")}
 new=set(base["newRoad"])
 tiles=sh.STRtree([box(k) for k in sorted(new)])
 ids=sorted(eligible & gs.keys());arr=local(np.array([gs[k] for k in ids]));hits=np.unique(tiles.query(arr,predicate="dwithin",distance=1000)[0])
 print(len(ids),len(hits),Counter(codes[ids[j]] for j in hits),flush=True)
 used=set(new);rows={}
 for j in hits:
  k=ids[j];p=arr[j]
  needed=[key for key in roadkeys(p) if p.distance(box(key))<=1000]
  lost=set(needed)-known;used.update(set(needed)&known)
  rows[k]=dict(town=codes[k],area=p.area,band=10*int(min(m.belt.distances(gs[k]).values())//10),missing=sorted(lost),added=sorted(new.intersection(needed)))
 print('proof',Counter(x['town'] for x in rows.values() if not x['missing']),flush=True)
 tree,refs=network(used,files);save('wholeNetwork',(tree,refs))
 for k,x in rows.items():
  p=local(gs[k]);j=tree.nearest(p);dist=p.distance(tree.geometries[j])
  x.update(observed=dist,tile=refs[j][0])
  if x['missing']:x.update(reason='missing road tiles')
  elif dist>1000:x.update(reason='outside corridor',margin=dist-1000)
  else:x.update(reason='recheck')
 print('inside',Counter(x['town'] for x in rows.values() if x['reason']=='recheck'),flush=True)
 write(T/'wholeScope',dict(rows=rows,pins={k:sha(files[k].read_bytes()) for k in sorted(used)}))
PUBLIC={'hoan','kokuyu','A45'}
if __name__=='__main__':scope()

def public_checks():
 d,s,c,gs,codes,r,base=context()
 masks={name:sh.STRtree(load(name)) for name in PUBLIC}
 rows=read(T/'wholeScope')['rows']
 ids={k for k,v in rows.items() if v['reason']=='recheck'}|set(r['growth']['contacts'])
 out={}
 for k in sorted(ids):
  g=gs[k];p=local(g)
  zones={}
  for name,t in masks.items():
   idx=t.query(g,predicate='intersects')
   if len(idx):zones[name]=local(sh.union_all([v.intersection(g.envelope.buffer(.001)) for v in t.geometries.take(idx)]))
  raw,details=permitted_footprint(p,zones)
  out[k]=dict(sources=details,lost=p.difference(raw).area)
 print(len(out),Counter(bool(x['lost']) for x in out.values()),flush=True)
 write(T/'public',out)

def landcheck():
 d,s,c,gs,codes,r,base=context()
 maps=load('mapdata')
 trees={k:sh.STRtree(v) for k,v in maps.items() if k!='ski'}
 trees['resort']=sh.STRtree([v for name,v in maps['ski']])
 pub=read(T/'public');q=read(T/'wholeScope');rows=q['rows']
 for k,x in pub.items():
  p=gs[k];v=x['map']={}
  for tag,t in trees.items():
   hits=t.query(p,predicate='intersects')
   cut=sh.union_all([h.intersection(p) for h in t.geometries.take(hits)])
   if not cut.is_empty:
    w=local(cut);v[tag]=dict(area=w.area,length=w.length,count=len(hits))
  stops=[tag for tag in ('building','winter','resort','lift','piste') if tag in v and (tag!='building' or v[tag]['area']>0)]
  if x['lost']>1e-6:stops.append('wide public overlap')
  x['stops']=stops
  if k in rows and rows[k]['reason']=='recheck':
   rows[k]['reason']='eligible' if not stops else 'land stop'
 q['overlay']=pub
 print(Counter((x['town'],x['reason']) for x in rows.values()),flush=True)
 write(T/'pre',q)

def graph():
 d,s,c,gs,codes,r,base=context()
 q=read(T/'pre');ids=sorted(k for k,v in q['rows'].items() if v["reason"]=="eligible")
 arr=local(np.array([gs[k] for k in ids]));index=sh.STRtree(arr)
 adj=defaultdict(set)
 for i,j in index.query(arr,predicate='intersects').T:
  if i>=j:continue
  a,b=arr[i],arr[j];z=a.intersection(b)
  if a.boundary.intersection(b.boundary).length>0 or (z.area and 2*z.area/z.length<=5):
   adj[int(i)].add(int(j));adj[int(j)].add(int(i))
 seen=set();blocks=[]
 for i in range(len(ids)):
  if i in seen:continue
  group=set();todo=[i]
  while todo:
   j=todo.pop()
   if j in group:continue
   group.add(j);todo.extend(adj[j]-group)
  seen.update(group);blocks.append(sorted(group))
 print('blocks',len(blocks),Counter(map(len,blocks)).most_common(12),max(map(len,blocks)),flush=True)
 levels=[]
 for block in blocks:
  level={(i,) for i in block}
  for n in range(1,6):
   levels.extend(sorted(level))
   if n<5:level={tuple(sorted((*x,v))) for x in level for j in x for v in adj[j] if v not in x}
  print(len(levels),len(block),flush=True) if len(block)>50 else None
 print('total',len(levels),flush=True)
 save('graph',(ids,arr,adj,blocks,levels))

OUT='docs/snowrecon_r161_land.json'
def history(ids,groups,gs,d,s,c,r):
 from snowrecon_crb_belt import fingerprint
 from pathlib import Path
 import re,subprocess
 lookup={k:i for i,k in enumerate(ids)}
 match=defaultdict(set);pins={};counts=Counter()
 def add(label,group):
  if not 1<=len(group)<=5:return
  counts[label]+=1
  if all(k in lookup for k in group):match[tuple(sorted(lookup[k] for k in group))].add(label)
 def get(name):return read('docs/snowrecon_'+name+'.json')
 names=['tbar_road','free_base','snow_r141','otaru_r142','otaru_r143','hok_b71']+['r'+str(i) for i in range(144,161)]+['b71_r'+str(i) for i in range(6,12)]
 hashes=defaultdict(set)
 for name in names:
  for path in sorted(Path('docs').glob('snowrecon_'+name+'*.json')):
   blob=path.read_bytes();pins[path.name]=sha(blob)
   for h in re.findall(rb'"(?:shape|fingerprint|shape_hash)":"([a-f0-9]{64})"',blob):hashes[h.decode()].add(name)
 for suffix in ('','_forest','_growth','_ledger'):
  path='snowrecon_b71_r12'+suffix+'.json';pins[path]=sha(subprocess.check_output(['git','show',LANE+':docs/'+path]))
 assert not excluded().intersection(ids)
 for name,source in [('r145','r145'),('r146','r145'),('hok_b71','hok_b71')]:
  index=sorted(k for k,v in get(source+'_census')['lots'].items() if not v['stop'])
  for row in get(name)['ledger']:
   add(name,[index[j] for j in (row[0] if name=='r146' else row['group'])])
 a=get('r147')
 for row in a['cases'].values():add('r147',[a['graph']['ids'][i] for i in row['group']])
 a=get('r151_census')
 for i in get('r151')['results']:add('r151',a['rows'][int(i)]['members'])
 a=get('hok_b71_r4_census')
 for name in ('hok_b71_r4_ledger','r152','r153','r154','r155','r159'):
  for key in get(name)['rows' if name.startswith('hok') else 'results']:
   if str(key).isdigit() or re.fullmatch('H[0-9]+',key):
    add(name,[a['ids'][i] for i in a['groups'][int(key.lstrip('H'))]])
 for row in get('hok_b71_r5_ledger')['trials']:add('hok_b71_r5',[a['ids'][i] for i in row['group']])
 for name,field in [('r156','sets'),('r157','rows'),('r159','subsets')]:
  for row in get(name)[field].values():add(name,row['lots'])
 for h in get('r158')['shapes']:hashes[h].add('r158')
 a=get('b71_r10_ledger')
 for row in get('b71_r10_census')['order']+a['growth']:
  if row['k'] in a['members']:add('b71_r10',[a['members'][row['k']][str(i)] for i in row['group']])
 for k,v in d['results'].items():
  if 'bound' in v or k in d['trials'] or v.get('terrain') is not None:add('r160',[c['ids'][i] for i in c['members'][k]])
 for v in s['outcomes'].values():
  if v.get('bound') is not None:add('r160_slivers',v['members'])
 for v in r['growth']['rows']+r['rows']:
  if 'bound' in v:add('r161 recheck',v['members'])
 for i,k in enumerate(ids):
  for h in [k,fingerprint(gs[k]),m.r.gid(gs[k])]:
   for name in hashes.get(h,[]):match[(i,)].add(name)
 save('historicHashes',dict(hashes))
 valid=set(groups).intersection(match)
 print('duplicates',len(valid),counts,flush=True)
 return dict(sources=pins,indexed=dict(counts),shapeHashes=len(hashes),duplicates=[dict(group=g,prior=sorted(match[g])) for g in sorted(valid)],scope='Runs 139–160 and B71 published products. Lanes 2/3 are path surveys. No standalone lane 11 product found. Lane 12 excludes its Run 160 reservation. Rechecks are separate from new measurements.')
def freeze_land():
 d,s,c,gs,codes,r,base=context()
 ids,arr,adj,blocks,groups=load('graph');q=read(T/'pre')
 hist=history(ids,groups,gs,d,s,c,r)
 tree,refs=load('wholeNetwork')
 atlas={};towns=read(inp.R159)['towns'];bands=defaultdict(list);cells={}
 for i,k in enumerate(ids):
  x=q['rows'][k];bands[x['town']+'/'+str(x['band'])].append(i)
  w,b,e,n=gs[k].bounds
  for u in range(int((w-100)*80),int((e-100)*80)+1):
   for v in range(int(b*120),int(n*120)+1):
    code=m.opp.snow.mesh_code((v+.5)/120,100+(u+.5)/80)
    cells[code]=sh.box(100+u/80,v/120,100+(u+1)/80,(v+1)/120)
 depths=m.depths(set(cells))['G02-12']
 mask=local(sh.union_all([p for k,p in cells.items() if (depths.get(k) or 0)>=159.41]))
 for tag,idx in bands.items():
  z=sh.union_all(arr[idx]);seg=tree.geometries[tree.query(z,predicate='dwithin',distance=1000)]
  clip=z.intersection(sh.union_all(sh.buffer(seg,1000,quad_segs=128)))
  atlas[tag]=dict(name=towns[tag[:5]]['name'],lots=len(idx),ha=clip.area/1e4,snowHa=clip.intersection(mask).area/1e4)
 print(atlas,flush=True);save('snowMask',mask)
 q.update(history=hist,ids=ids,atlas=atlas,blocks=blocks,edges=[[i,j] for i in sorted(adj) for j in sorted(adj[i]) if i<j],sizes=Counter(map(len,groups)),pool=70998)
 write(OUT,q)
