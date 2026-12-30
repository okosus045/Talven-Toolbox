"""Read-only integrity check for every imported tracked file."""
import json,hashlib,os,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/'SOURCE-MANIFEST.json').read_text(encoding='utf-8'))
catalog=json.loads((root/'catalog.json').read_text(encoding='utf-8'))
assert len(catalog)==manifest['modules']==182
expected=set()
for r in manifest['files']:
    p=root/r['path']; expected.add(r['path'])
    if not p.resolve().is_relative_to(root.resolve()) or p.is_symlink() or not p.is_file():sys.exit('missing or unsafe path: '+r['path'])
    data=p.read_bytes()
    if len(data)!=r['size'] or hashlib.sha256(data).hexdigest()!=r['sha256']:sys.exit('content mismatch: '+r['path'])
actual={f.relative_to(root).as_posix() for f in (root/'modules').rglob('*') if f.is_file()}
if actual!=expected:sys.exit(f'unexpected or missing source file count: {len(actual-expected)} extra, {len(expected-actual)} missing')
print(f"Verified {len(catalog)} modules, {len(expected)} imported tracked files (SHA-256)")
