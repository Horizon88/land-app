"""Frozen Hokkaido lots and former-ski reservations."""
from snowrecon_r156_discretion import *
import snowrecon_r156 as land
from snowrecon_r145 import groups
from scipy.spatial.distance import pdist
from collections import Counter

prior156=read(inp.R156)
scope157=read("scripts/snowrecon_r157_scope.json")
pool={**gs,**load("geom01205")}
c4=read(T/"r4_census")

def union(members):
    return sh.union_all([pool[i] for i in members])

def subsets(i):
    members=set(c4["groups"][int(i)])
    e={j:set() for j in members}
    for a,b in c4["edges"]:
        if a in members and b in members:
            e[a].add(b)
            e[b].add(a)
    return {few.c.digest(union(lots)):lots for lots in (sorted(c4["ids"][j] for j in v) for v in groups(e))}

def reserves():
    hulls=windows()
    return sh.STRtree([*hulls.geometries,*(local(sh.Point(x["point"])) for x in read(T/"seeds")["seeds"])])

def freeze():
    tree=reserves()
    all_lots=set(i for v in scope157["growth"].values() for i in v)
    out={}
    for i,v in scope157["blocks"].items():
        g=local(union(v))
        town=gs if i=="8003" else load("geom01205")
        arr=local(np.array(list(town.values())))
        contacts=sorted(set(np.array(list(town))[sh.STRtree(arr).query(g,predicate="dwithin",distance=5)])-set(v))
        all_lots.update(v+contacts)
        sets=subsets(i)
        print(i,len(contacts),Counter(map(len,sets.values())))
        out[i]=dict(contacts=contacts,sets=sets)
    gaps={k:local(pool[k]).distance(tree.geometries[tree.nearest(local(pool[k]))]) for k in all_lots}
    print("min",min(gaps.values()),len(all_lots))
    assert min(gaps.values())>3000
    dump("scripts/snowrecon_r157_subsets.json",dict(blocks=out,reserve=gaps,intersection=[]))
    land.gs={k:pool[k] for k in all_lots}
    land.masks()

if __name__=="__main__":freeze()
