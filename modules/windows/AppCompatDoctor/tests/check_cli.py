"""Static metadata-only fixture. No binary execution."""
import subprocess,json,tempfile,sys
from pathlib import Path
exe=sys.argv[1]
fixture=Path(__file__).resolve().parents[1]/'examples/synthetic-pe.bin'
subprocess.run([exe,'--self-test'],check=True)
d=json.loads(subprocess.check_output([exe,'inspect',str(fixture),'--json']))
assert d['machine']=='x64' and d['format']=='PE32+' and d['import_coverage_complete']
assert d['imports']==['localdemo.dll'] and d['delay_imports']==['delaydemo.dll']
with tempfile.TemporaryDirectory() as td:
    dest=Path(td)/'report.json'
    subprocess.run([exe,'inspect',str(fixture),'--target',td,'--output',str(dest)],check=True)
    doc=json.loads(dest.read_bytes())
    assert all(r['status']=='not_found_in_selected_folder' for r in doc['target_candidates'])
    assert td not in json.dumps(doc)
    assert subprocess.run([exe,'inspect',str(fixture),'--output',str(dest)],capture_output=True).returncode==2
    invalid=Path(td)/'bad.bin';invalid.write_bytes(b'bad')
    assert subprocess.run([exe,'inspect',str(invalid)],capture_output=True).returncode==2
print('Static CLI fixture/target/redaction/new-only export checks passed')
