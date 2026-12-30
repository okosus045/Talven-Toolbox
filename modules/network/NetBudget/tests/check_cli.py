"""Portable integration check; pass path to native binary."""
import json,subprocess,sys
from pathlib import Path
exe=sys.argv[1]
fixture=Path(__file__).resolve().parents[1]/'examples/manual.synthetic.csv'
subprocess.run([exe,'--self-test'],check=True)
doc=json.loads(subprocess.check_output([exe,'analyze',str(fixture),'--counter-bits','32','--json']))
assert doc['totals']==dict(observed_rx_bytes=1150, observed_tx_bytes=700, observed_seconds=15,
    observed_intervals=3, excluded_intervals=3, identity_unknown_intervals=0)
assert doc['intervals'][1]['rx_possible_wrap_bytes']==66
assert 'adapter-a' not in json.dumps(doc)
assert 'adapter-b' not in json.dumps(doc)
assert subprocess.run([exe,'analyze',str(fixture),'--counter-bits','16'],capture_output=True).returncode==2
print('CLI fixture parity passed')
