"""Local status-only integration smoke, no forced scans."""
import subprocess,json,tempfile,sys
from pathlib import Path
exe=sys.argv[1]
subprocess.run([exe,'--self-test'],check=True)
for args in [['--samples','241'],['--interval','4'],['--samples','1.5']]:
    assert subprocess.run([exe,*args],capture_output=True).returncode==2
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'report.json'
    result=subprocess.run([exe,'--samples','1','--json','--show-identifiers','--output',str(p)],capture_output=True)
    assert result.returncode in (0,1)
    doc=json.loads(p.read_bytes());assert len(doc['samples'])==1
    assert all(not {'ssid','bssid','id','name','interface'}&set(a) for s in doc['samples'] for a in s['adapters'])
    assert subprocess.run([exe,'--samples','1','--output',str(p)],capture_output=True).returncode==2
    print('Local status:',doc['samples'][0]['backend'],doc['samples'][0]['status'])
print('CLI validation/redacted export passed')
