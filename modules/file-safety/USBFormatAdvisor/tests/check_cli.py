"""Metadata-only fixtures. Sparse logical size; no large payload writes."""
import subprocess,json,tempfile,sys,os
from pathlib import Path
exe=sys.argv[1]
subprocess.run([exe,'--self-test'],check=True)
with tempfile.TemporaryDirectory() as td:
    root=Path(td)/'source';root.mkdir()
    with (root/'big.private').open('wb') as f:f.truncate(4294967296)
    (root/'empty').touch()
    (root/'A.txt').write_bytes(b'x')
    (root/'a.txt').write_bytes(b'y')  # case-sensitive Linux fixture
    args=[exe,str(root),'--filesystem','FAT32','--free-bytes','10000000000','--cluster-kib','32','--json']
    r=subprocess.run(args,capture_output=True)
    assert r.returncode==2
    d=json.loads(r.stdout)
    assert d['logical_bytes']==4294967298 and d['fat32_oversize_files']==1 and d['largest_file_bytes']==4294967296
    assert d['portable_collision_groups']==1 and 'big.private' not in json.dumps(d)
    d2=json.loads(subprocess.run(args+['--include-relative-paths'],capture_output=True).stdout)
    assert 'big.private' in json.dumps(d2)
    try:os.symlink(root/'empty',root/'link')
    except OSError:pass
    if (root/'link').is_symlink():
        d3=json.loads(subprocess.run(args,capture_output=True).stdout);assert not d3['inventory_complete']
    p=Path(td)/'report.json'
    r=subprocess.run(args+['--output',str(p)],capture_output=True);assert p.exists()
    before=p.read_bytes()
    assert subprocess.run(args+['--output',str(p)],capture_output=True).returncode==1 and p.read_bytes()==before
print('Sparse FAT32/metadata/collision/redaction/new-only export checks passed')
