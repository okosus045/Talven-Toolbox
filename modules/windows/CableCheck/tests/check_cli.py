"""Run native binary against synthetic snapshots (Python optional test only)."""
import subprocess,sys,tempfile
from pathlib import Path
exe=sys.argv[1]
folder=Path(__file__).resolve().parents[1]/'examples'
subprocess.run([exe,'--self-test'],check=True)
out=subprocess.check_output([exe,'compare',str(folder/'before.synthetic.json'),str(folder/'after.synthetic.json')],text=True)
assert 'changed 1' in out and '480 Mbit/s' in out and '5000 Mbit/s' in out
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'bad.json';p.write_text('{}')
    assert subprocess.run([exe,'compare',str(p),str(p)],capture_output=True).returncode==2
print('Synthetic CLI snapshot comparison passed')
