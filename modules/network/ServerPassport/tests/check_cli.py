"""Offline-only checks. Never run capture for public test endpoints."""
import json,subprocess,tempfile,sys
from pathlib import Path
exe=sys.argv[1]
folder=Path(__file__).resolve().parents[1]/'examples'
subprocess.run([exe,'--self-test'],check=True)
d=json.loads(subprocess.check_output([exe,'compare',str(folder/'before.synthetic.json'),str(folder/'after.synthetic.json'),'--json']))
s=json.dumps(d)
assert 'ssh_key_set_changed_verify_independently' in s and 'certificate_changed' in s and 'public_ip_set_changed' in s
assert '8.8.8.8' not in s and 'example.com' not in s and 'aaaaaaaaaa' not in s
for target in ['x=127.0.0.1:443','x=192.168.1.1:443','x=[fe80::1]:443','x=0x7f000001:443']:
    assert subprocess.run([exe,'capture','--https',target],capture_output=True).returncode==2
with tempfile.TemporaryDirectory() as td:
    path=Path(td)/'report.json'
    args=[exe,'compare',str(folder/'before.synthetic.json'),str(folder/'after.synthetic.json'),'--export',str(path)]
    subprocess.run(args,capture_output=True,check=True)
    assert subprocess.run(args,capture_output=True).returncode==2
    assert subprocess.run([exe,'compare',str(path),str(path)],capture_output=True).returncode==2
print('Offline CLI comparison/privacy/refused-private and export checks passed; no network contact')
