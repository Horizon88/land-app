"""Freeze the previous ledgers and the B72 approach parcels, without attributes."""
import hashlib,json,sys
from pathlib import Path

FILE=Path("scripts/snowrecon_hok_b71_r4_scope.json")
PRIOR=[Path("scripts/snowrecon_hok_b71"+s+".json") for s in ("_exclusions","_r2_scope","_r3_scope")]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def excluded():
    s=json.loads(FILE.read_bytes())
    assert s["prior"]==[sha(p) for p in PRIOR]
    a,b,c=[json.loads(p.read_bytes()) for p in PRIOR]
    assert len(a["lots"])==48249
    return set(a["lots"])|set(b["lots"])|set(c["members"])|set(c["contacts"])|set(c["strict"])|set(s["approach"])|set(s["access150"])
if __name__=="__main__":
    p=Path(sys.argv[1])
    d=json.loads(p.read_bytes())
    out=dict(prior=[sha(f) for f in PRIOR],run149=sha(p),head="3f3fb2ecc45cadb1d5dcf14d26650c3c3c197687",approach=sorted(d["parcels"]))
    raw=Path(sys.argv[2]).read_bytes()
    out.update(run150=hashlib.sha256(raw).hexdigest(),head150='55ce0e153d32cc1e39bdbec8a1b9e2922a74b20a',access150=sorted(json.loads(raw)['parcels']))
    FILE.write_text(json.dumps(out,separators=(",",":"))+"\n")
