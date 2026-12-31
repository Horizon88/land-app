from snowrecon_r151 import *
import snowrecon_r146 as terrain

def check():
    q=controls()
    a=read(inp.R149)
    toy=[x['trial']['base'] for x in read(inp.HOK_B71_R3)['cards'] if 'trial' in x]
    pts=[(x['point'],x['z']) for x in toy]+[(x['point'],x['line']['base_m']) for x in a['choices'].values()]
    values=depths([opp.snow.mesh_code(*p[::-1]) for p,z in pts])
    for i,(p,z) in enumerate(pts):
        v=snow(p,z,"Shiribeshi",values)
        print(i,v,flush=True)
        if i<len(toy):
            assert v==toy[i] and v['mesh']['G02-12']==91 and v["live"]=="fail"
        else:assert v['strict']
        q[str(i)]=v
    b=terrain.controls()
    g=sh.union_all([sh.geometry.shape(a["parcels"][i]["geometry"]) for i in a["lots"]])
    b["3555227"]=terrain.bound(terrain.coarse(g))
    print(b,flush=True)
    assert all(x["relief"]>=145 and x["gain"]>=80 and x["length"]>=300 and x["angle"]>=8 for x in b.values())
    native=terrain.native_controls()
    assert native==read(inp.R147)['controls']
    dump(T/'controls',dict(snow=q,bounds=b,native=native))

if __name__=="__main__":check()
