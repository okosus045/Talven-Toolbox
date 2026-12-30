"""Native CLI validation and explicit local-only redacted capture."""
import json,subprocess,sys,tempfile
from pathlib import Path
exe=sys.argv[1]
subprocess.run([exe,'--self-test'],check=True)
for selection in ['0','65536','1-130','80,','2-1']:
    assert subprocess.run([exe,'inspect','--ports',selection],capture_output=True).returncode==2
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'local.json'
    result=subprocess.run([exe,'inspect','--ports','54321','--protocol','tcp','--redacted','--output',str(p)],capture_output=True)
    assert result.returncode in (0,1)
    doc=json.loads(p.read_text())
    assert doc['redacted'] and doc['ports'][0]['port']==54321
    assert all(x['port']==54321 and x['protocol']=='tcp' and 'local_address' not in x and 'pid' not in x and 'owner' not in x for x in doc['observations'])
    before=p.read_bytes()
    assert subprocess.run([exe,'inspect','--ports','54321','--protocol','tcp','--redacted','--output',str(p)],capture_output=True).returncode==2
    assert p.read_bytes()==before
    print('Local-only CLI capture result:',doc['coverage'])
print('CLI validation/redaction/new-only export checks passed')
