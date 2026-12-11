"""Shared revision paths, deterministic protocol, and bounded process settings."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','HIGHS_NUM_THREADS'):
    os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,datetime
P=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(P/'code/src'),str(P/'vendor'),str(P/'experiments/exp33_spatial_contract')]
O=P/'results/revision_r4';O.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def clean(x):
    import numpy as np
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)):return [clean(v) for v in x]
    if isinstance(x,np.ndarray):return clean(x.tolist())
    if isinstance(x,np.generic):return clean(x.item())
    if isinstance(x,float) and not np.isfinite(x):return None
    return x

def dump(path, obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(clean(obj),indent=2,allow_nan=False)+'\n')

def frozen_protocol():
    path=Path(__file__).with_name('protocol.json')
    return json.loads(path.read_text())
