"""Metadata-only integration smoke; do not invoke --tone."""
import subprocess,json,tempfile,sys
from pathlib import Path
exe=sys.argv[1]
subprocess.run([exe,'--self-test'],check=True)
assert subprocess.run([exe,'--bad'],capture_output=True).returncode==2
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'audio.json'
    r=subprocess.run([exe,'--json','--show-device-names','--output',str(p)],capture_output=True)
    assert r.returncode in (0,1)
    doc=json.loads(p.read_bytes())
    assert all(not {'label','id','name','path'}&set(e) for e in doc['endpoints'])
    assert subprocess.run([exe,'--output',str(p)],capture_output=True).returncode==2
    print('Local audio metadata:',doc['backend'],doc['complete'],len(doc['endpoints']))
print('CLI metadata/redacted new-only export checks passed; no playback')
