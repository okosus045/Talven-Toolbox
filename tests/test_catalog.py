from pathlib import Path
import subprocess as sp,json
root=Path(__file__).resolve().parents[1]
bin=root/('toolbox.exe' if __import__('os').name=='nt' else 'toolbox')
catalog=json.loads((root/'catalog.json').read_text())
def run(*a,code=0):
    p=sp.run([str(bin),'--root',str(root),*a],text=True,capture_output=True)
    assert p.returncode==code,(a,p.returncode,p.stderr)
    return p.stdout
assert len(run('list').splitlines())==182
assert len(run('groups').splitlines())==13
assert sum(int(x.split('\t')[1]) for x in run('groups').splitlines())==182
assert len(run('list','data').splitlines())==30
assert 'CsvRowNumberer' in run('search','csvrownumberer')
assert 'Original commit:' in run('info','CsvRowNumberer')
assert run('path','CsvRowNumberer').strip()=='modules/data/CsvRowNumberer'
assert run('kind','CsvRowNumberer').strip()=='cargo'
assert '182 modules' in run('check')
run('info','no-such-module',code=2)
run('list','no-such-group',code=2)
run('path','../foo',code=2)
run('search','',code=2)
run('bogus',code=2)
assert len({r['name'] for r in catalog})==182
for r in catalog:
    assert run('path',r['name']).strip()==r['path']
    assert run('kind',r['name']).strip()==r['kind']
print('379 command/catalog checks passed')
