from common import *
import time,subprocess
while not (O/'market_recovery/manifest.json').exists():time.sleep(3)
for script,args in [('credit_frontier.py',['all']),('canonical_statistics.py',[]),('paid_risk.py',[])]:
 subprocess.run([sys.executable,str(Path(__file__).with_name(script)),*args],cwd=P,check=True)
dump(O/'frontier_complete.json',dict(score_sha256=sha(O/'credit_frontier/score_manifest.json'),statistics_sha256=sha(O/'statistics/manifest.json')))
