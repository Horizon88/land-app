from snowrecon_r160 import *
def available():
 files=load("files")
 dir=m.few.b.routes.CACHE/'gsi_rdcl'
 for p in (dir/'16').glob('*/*.geojson'):
  if p.is_file():files.setdefault(str(p.relative_to(dir).with_suffix('')),p)
 return files
def network(keys,files):
 m.rdcl_file=files.__getitem__;m.roads.cache_clear()
 pieces=[];refs=[]
 for k in sorted(keys):
  if k not in files:continue
  for g,label in m.roads(k):
   pieces.append(g);refs.append((k,label))
 return sh.STRtree(pieces),refs
def check():
 a,g,ids,r,s,keys=load("first"); files=available()
 tree,refs=network(keys,files)
 for k,z in g.items():
  b=z.buffer(-10);seg=tree.geometries[tree.nearest(b)]
  a[k]['minRoad']=b.distance(seg)
 print(collections.Counter(round(x['minRoad'],-2) for x in a.values()),min(x['minRoad'] for x in a.values()))
 for k in ['赤井川村','留寿都村','壮瞥町']:
  rows=read(inp.R158)['rows']
  print(k,min(a[i]['minRoad'] for i in a if a[i]['original'] and a[i]['original'][0].startswith('158/') and rows[a[i]['original'][0][4:]]['town']==k))
if __name__=='__main__':check()
def rank(x):
 return (x.get('band',-1),not x.get('view'),-(x.get('bound') or 0),not 15<=(x.get('grade') or 0)<=25,x['count'])
def census():
 a,g,ids,r,s,keys,skip,seen=load('blocks')
 for i in list(g):
  if not np.isfinite(a[i]["spanBound"]):
   del g[i]
   a[i].update(spanBound=0,stop="inset span",margin=300)
 seq=sorted(g,key=lambda i:rank(a[i]))
 files=available()
 todo=set(keys)-set(files)
 print('missing',len(todo),'available',len(keys)-len(todo),flush=True)
 queue=[];by={}
 for i in seq:
  ks=roadkeys(g[i])
  by[i]=ks
 save("ordered",seq)
 save("by",by)
 lookup=sorted(set(itertools.chain(*ids.values())))
 idx={k:j for j,k in enumerate(lookup)}
 record=dict(rows=a,order=seq,skipped=seen,reserved=skip,ring=r,stops=s,ids=lookup,members={i:[idx[k] for k in group] for i,group in ids.items()})
 print(len(seq),len(lookup),flush=True)
 write("docs/snowrecon_r160_census.json",record)
