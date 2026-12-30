"""Synthetic EDID and read-only local display metadata smoke."""
import subprocess,json,tempfile,sys
from pathlib import Path
exe=sys.argv[1]
fixture=Path(__file__).resolve().parents[1]/'examples/synthetic.edid'
subprocess.run([exe,'--self-test'],check=True)
d=json.loads(subprocess.check_output([exe,'edid','--file',str(fixture),'--json']))
assert d['valid'] and d['manufacturer']=='ABC' and d['product_code']==0x1234
assert d['declared_timings'][0]['width']==1920
assert 'serial' not in json.dumps(d)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'bad.edid';p.write_bytes(fixture.read_bytes()[:-1])
    r=subprocess.run([exe,'edid','--file',str(p),'--json'],capture_output=True)
    assert r.returncode==1 and not json.loads(r.stdout)['valid']
    out=Path(td)/'report.json'
    r=subprocess.run([exe,'live','--output',str(out)],capture_output=True)
    assert r.returncode in (0,1)
    doc=json.loads(out.read_bytes());print('Local display status:',doc['status'],len(doc['outputs']))
    assert subprocess.run([exe,'edid','--file',str(fixture),'--output',str(out)],capture_output=True).returncode==2
print('Synthetic EDID/CLI/new-only export checks passed')
