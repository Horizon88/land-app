"""Return-first screening. Separate the 159 Baker comparisons from Cascades acquisitions."""
from pathlib import Path
from unittest.mock import patch
from collections import Counter, defaultdict
import os,json,math
import numpy as np
from pyproj import Transformer
import snowrecon_eor_edges as old
from snowrecon_eor_edges import ROOT,CACHE,mask,sh,transform,fs,nw,read,save
from snowrecon_rank59 import fit
W=Path(os.getenv('CASCADES_WORK','/tmp/sr71'))
OUT=ROOT/'data/snowrecon_us_cascades'
NAMES='Deschutes Jefferson Linn Lane Douglas Klamath Jackson Hood_River Wasco Clackamas Marion Skamania Klickitat Yakima Lewis Pierce King Kittitas Chelan Okanogan Snohomish Skagit Whatcom'.split()
NAMES=[x.replace('_',' ') for x in NAMES]
project=Transformer.from_crs(4326,32610,always_xy=True).transform
inverse=Transformer.from_crs(32610,4326,always_xy=True).transform
def codes():
 import fiona
 with fiona.open('zip://'+str(CACHE/'us/tl_2025_us_county.zip')) as src:
  ids={r['properties']['NAME']:r['properties']['GEOID'] for r in src if r['properties']['STATEFP'] in ('41','53') and r['properties']['NAME'] in NAMES and (r['properties']['STATEFP']=='41')==(NAMES.index(r['properties']['NAME'])<11)}
 return {ids[n]:n for n in NAMES}
def grid():
 with patch.multiple(mask,COUNTIES=list(codes()),project=project,inverse=inverse,OUT=OUT):
  mask.build()
 s=read(OUT/'stations.json');s.update(crs='EPSG:32610',counties=codes());save(OUT/'stations.json',s)
def recheck_inputs():
 w=W/'eor';w.mkdir(exist_ok=True,parents=True)
 nw.W=old.W=w
 prior=read(old.OUT/'blocks.json')
 ids=sorted({k for key,r in prior['layouts'].items() if r['status']=='boundary_review' for k in key.split('+')})
 url=old.SRC['Baker'][0]
 meta=nw.fetch(w,url,dict(f='json'))
 save(w/'fields',[x['name'] for x in meta['fields']])
 geo={a['MapTaxlot']:transform(old.project,g) for a,g in nw.query(w,url,'MapTaxlot',where='MapTaxlot IN ('+','.join(map(repr,ids))+')')}
 assert set(geo)==set(ids)
 save(w/'fullgeom',{k:p.wkb_hex for k,p in geo.items()})
 old.federal()
 with patch.object(old,'grid_lots',lambda:{}):old.tiles([sh.union_all(list(geo.values()))])

def tile_window(p,inv,w):
 ll=transform(inv,p)
 def surface(_):
  bounds=transform(inv,p.envelope.buffer(55)).bounds
  files=[w/(tile+'.tif') for tile in fs.terrain_files(sh.box(*bounds))]
  a,t=fs.merge(files,bounds=bounds,nodata=np.nan,masked=True)
  return a[0].filled(np.nan),t
 with patch.object(fs,'elevation',surface):
  return fs.window(p,dict(geometry=sh.geometry.mapping(ll),lon=ll.centroid.x,lat=ll.centroid.y))
def proxy(p,inv,w):
 q=transform(inv,p).centroid
 f=fit(q.y,q.x)
 row=dict(fit=f,status='no_R0_floor')
 if not mask.qualifies(f):return row
 z,t,poly,m,_=tile_window(p,inv,w)
 if not m.any():return dict(row,status='no_cell')
 floor=f['floor_m']
 slope=np.degrees(np.arctan(np.hypot(*np.gradient(z,t.a))))
 above=m & (z>=floor)
 line=[]
 if above.any():
  edges=fs.west.rt.links(z,above,poly,t)
  line=fs.west.rt.descent(edges,z,slope,floor)
 hi=float(z[m].max());lo=float(z[m].min())
 vert=max(0,hi-max(lo,floor))
 drop=float(z.flat[line[0]]-z.flat[line[-1]]) if len(line) else None
 return dict(row,vertical_m=vert,proxy_m=drop,end_m=float(z.flat[line[-1]]) if len(line) else None,status='screen_only')

def depth(p,public):
 v=fs.ob.overlap(p,p.intersection(public))
 return dict(area_m2=v['area_m2'],depth_m=v['max_depth_m']) if v else dict(area_m2=0,depth_m=0)

def recheck():
 w=W/'eor';old.W=w
 geo={k:sh.from_wkb(v) for k,v in read(w/'fullgeom').items()}
 if not (w/'fee').exists():
  with patch.object(old,'masks',lambda:{'41001':sh.union_all(list(geo.values())).envelope}):old.prep()
 pad=sh.union_all([sh.from_wkb(g) for _,g in read(w/'fee') if sh.from_wkb(g).intersects(sh.union_all(list(geo.values())).envelope)])
 sma=sh.union_all([transform(old.project,sh.geometry.shape(r['geometry'])) for r in read(w/'corners/sma')])
 lots={k:dict(pad=depth(p,pad),sma=depth(p,sma),county='unknown (taxlot geometry only)') for k,p in geo.items()}
 bad={k for k,r in lots.items() if max(r['pad']['depth_m'],r['sma']['depth_m'])>5}
 print(bad)
 parents={};rows={}
 for key,r in read(old.OUT/'blocks.json')['layouts'].items():
  if r['status']!='boundary_review':continue
  parents[key]={}
  for how in ['drop','trim']:
   kept={k:geo[k] if k not in bad else geo[k].difference(pad.union(sma)) for k in key.split('+') if how=='trim' or k not in bad}
   ids=[]
   for part in sh.get_parts(sh.union_all(list(kept.values()))):
    if not part.area:continue
    group=sorted(k for k,g in kept.items() if part.intersection(g).area>1e-6)
    label=('trim:' if bad.intersection(group) else '')+'+'.join(group)+':'+old.hashlib.sha256(sh.normalize(part).wkb).hexdigest()[:12]
    if label not in rows:rows[label]=dict(proxy(part,old.inverse,w),lots=group,area_m2=part.area,ownership='ownership_unknown',requires_survey=bool(bad.intersection(group)))
    ids.append(label)
   parents[key][how]=ids or ['empty after removal']
 print(len(parents),len(rows),Counter(x['status'] for x in rows.values()),max((x.get('vertical_m',0) for x in rows.values()),default=None))
 save(OUT/'recheck.json',dict(lots=lots,parents=parents,remainders=rows,closure=dict(vertical_misses=167,separations=86),meter=[nw.logs(w),nw.logs(w/'corners')]))
