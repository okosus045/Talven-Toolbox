"""Public-only synthetic ASN.1 certificate fixture; no private key generated/loaded."""
import json,subprocess,tempfile,sys,hashlib
from pathlib import Path
exe=sys.argv[1]
folder=Path(__file__).resolve().parents[1]/'examples'
pem=folder/'synthetic.pem';der=folder/'synthetic.der'
subprocess.run([exe,'--self-test'],check=True)
d=json.loads(subprocess.check_output([exe,'--file',str(pem),'--date','2025-02-01','--json']))
assert d['sha256_fingerprint']==hashlib.sha256(der.read_bytes()).hexdigest()
assert d['public_key_algorithm']=='RSA' and d['public_key_bits']==2048
assert d['validity_status']=='within-validity-period'
assert 'fixture-private' not in json.dumps(d) and 'test-only' not in json.dumps(d)
r=json.loads(subprocess.check_output([exe,'--file',str(der),'--date','2025-12-31','--json','--reveal']))
assert r['days_remaining_floor']==0 and 'fixture-private.invalid' in json.dumps(r) and 'test-only.invalid' in json.dumps(r)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'bad.pem'
    for b in [pem.read_bytes()*2,der.read_bytes()+b'x',b'-----BEGIN PRIVATE KEY-----\nAA==\n-----END PRIVATE KEY-----\n']:
        p.write_bytes(b);assert subprocess.run([exe,'--file',str(p)],capture_output=True).returncode==2
    out=Path(td)/'report.json'
    args=[exe,'--file',str(pem),'--reveal','--output',str(out)]
    subprocess.run(args,check=True)
    assert 'fixture-private' not in out.read_text()
    assert subprocess.run(args,capture_output=True).returncode==2
print('Synthetic public DER/PEM, expiry, fingerprint, reveal/redaction/bundle/new-only CLI checks passed')
