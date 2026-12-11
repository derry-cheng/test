#!/usr/bin/env python3
"""Fresh full-panel verification; preserve all original research outputs."""
from common import *
import importlib.util,time,inspect
R=O/'reverified_core';R.mkdir(exist_ok=True)
def load(name):
 file=P/'experiments/revision_20261209'/f'{name}.py'
 spec=importlib.util.spec_from_file_location(name,file);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 return mod

def main():
 start=time.perf_counter();audit=load('audit_evidence');audit.O=R
 audit.main()
 # Retain the original conic audit implementation; replace only its input and
 # output directory globals in a separately stored generated driver.
 original=P/'experiments/revision_20261209/conic_audit.py'
 text=original.read_text().replace("O=P/'results/revision_20261209/conic_certificates'","O=P/'results/revision_r4/reverified_core/conic_certificates'").replace("P/'results/revision_20261209/evidence/electrical_verification.csv'","P/'results/revision_r4/reverified_core/electrical_verification.csv'")
 saved=Path(__file__).with_name('conic_rebuild_core.py');saved.write_text(text)
 import subprocess
 subprocess.run([sys.executable,str(saved)],cwd=P,check=True)
 dump(R/'reproduction_manifest.json',dict(source_audit_sha256=sha(P/'experiments/revision_20261209/audit_evidence.py'),original_conic_driver_sha256=sha(original),active_conic_driver_sha256=sha(saved),electrical_audit_sha256=sha(R/'electrical_verification.csv'),conic_summary_sha256=sha(R/'conic_certificates/summary.json'),elapsed_seconds=time.perf_counter()-start,original_results_overwritten=False,optimizations_rerun=False))
 print('Complete original panel and conic evidence freshly reconstructed',flush=True)
if __name__=='__main__':main()
