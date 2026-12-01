"""Fixed-protocol posterior-law refinement, with unchanged scoring references."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','HIGHS_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import importlib.util,json,sys,argparse
P=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('causal_runner',P/'experiments/exp44_causal_trajectory/run.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
from aicdr.causal_trajectory import SignatureServiceLaw
runner.O=P/'results/exp49_request_posterior';runner.O.mkdir(exist_ok=True)
runner.HERE=HERE;runner.TrajectoryServiceLaw=SignatureServiceLaw
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--only',default='');a=ap.parse_args()
    protocol=json.loads((HERE/'protocol.json').read_text());timing=[]
    for cfg in protocol['candidate_specs']:
        if a.only and cfg['name'] not in a.only.split(','):continue
        timing.append(runner.worker(cfg));runner.dump(runner.O/'fit_timing.json',dict(timing=timing,workers=1,threads=1))
    runner.score()
