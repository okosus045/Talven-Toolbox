"""Synthetic compare and local-only capture/export smoke."""
import subprocess,json,tempfile,sys
from pathlib import Path
exe=sys.argv[1]
folder=Path(__file__).resolve().parents[1]/'examples'
subprocess.run([exe,'--self-test'],check=True)
d=json.loads(subprocess.check_output([exe,'compare',str(folder/'before.synthetic.json'),str(folder/'after.synthetic.json')]))
assert d['comparable'] and len(d['added'])==len(d['removed'])==1
assert '192.0.2.' not in json.dumps(d) and 'private-demo' not in json.dumps(d)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'report.json'
    result=subprocess.run([exe,'snapshot','--export',str(p)],capture_output=True)
    assert result.returncode in (0,1)
    doc=json.loads(p.read_bytes());assert not doc['identifiers']
    assert subprocess.run([exe,'snapshot','--export',str(p)],capture_output=True).returncode==2
    assert subprocess.run([exe,'compare',str(p),str(p)],capture_output=True).returncode==2
    print('Local route capture:',doc['backend'],doc['status'],doc['coverage'])
print('Comparison privacy/export CLI checks passed')
