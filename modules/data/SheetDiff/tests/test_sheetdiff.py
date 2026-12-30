import tempfile,unittest,subprocess,sys,json
from pathlib import Path
import sheetdiff as s
class Test(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.a=self.root/'a.csv';self.b=self.root/'b.csv'
 def tearDown(self):self.tmp.cleanup()
 def pair(self,a,b,separator='comma'):
  self.a.write_text(a,encoding='utf-8');self.b.write_text(b,encoding='utf-8');return s.load(self.a,separator),s.load(self.b,separator)
 def test_counts_reordered(self):
  a,b=self.pair('id,name,x\n1,A,0\n2,B,2\n3,C,3\n','name,id,x\nA,1,0\nChanged,2,9\nD,4,4\n')
  r,d=s.compare(a,b,['id']);self.assertEqual((r['missing_rows'],r['new_rows'],r['changed_rows'],r['unchanged_rows'],r['changed_shared_cells']),(1,1,1,1,2));self.assertEqual(d,[])
 def test_composite(self):
  a,b=self.pair('id,grp,v\n1,a,hello\n1,b,world\n','grp,id,v\nb,1,new\na,1,hello\n')
  self.assertEqual(s.compare(a,b,['id','grp'])[0]['changed_rows'],1)
 def test_duplicate(self):
  a,b=self.pair('id,v\nPRIVATE,a\nPRIVATE,b\n','id,v\nPRIVATE,a\n')
  with self.assertRaisesRegex(s.DiffError,'duplicate key at logical record 3'):s.compare(a,b,['id'])
 def test_blank(self):
  a,b=self.pair('id,v\n1,a\n','id,v\n ,a\n')
  with self.assertRaisesRegex(s.DiffError,'blank key'):s.compare(a,b,['id'])
 def test_duplicate_header(self):
  self.a.write_text('id,id\n1,2\n')
  with self.assertRaisesRegex(s.DiffError,'duplicate header'):s.load(self.a,'comma')
 def test_multiline(self):
  a,b=self.pair('id,v\n1,"first\nsecond"\n','id,v\n1,"first\nsecond"\n')
  self.assertEqual(s.compare(a,b,['id'])[0]['unchanged_rows'],1)
 def test_ambiguous(self):
  self.a.write_text('name;label,secret\nalice,"PRIVATE_ONE;part1\nPRIVATE_TWO;part2"\nbob,"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4"\n')
  with self.assertRaisesRegex(s.DiffError,'Ambiguous'):s.load(self.a)
  self.assertEqual(len(s.load(self.a,'comma').rows),2)
 def test_one_column(self):
  self.a.write_text('id\n1\n')
  with self.assertRaises(s.DiffError):s.load(self.a)
  self.assertEqual(len(s.load(self.a,'comma').rows),1)
 def test_tsv(self):
  self.a.write_text('id\tv\n1\t2\n')
  self.assertEqual(s.load(self.a).delimiter,'tab')
 def test_malformed(self):
  self.a.write_text('id,v\n1,"broken\n')
  with self.assertRaises(s.DiffError):s.load(self.a,'comma')
 def test_ragged(self):
  self.a.write_text('id,v\n1\n')
  with self.assertRaisesRegex(s.DiffError,'logical record 2'):s.load(self.a,'comma')
 def test_schema(self):
  a,b=self.pair('id,old\n1,X\n','id,new\n1,Y\n')
  r,_=s.compare(a,b,['id']);self.assertEqual((r['columns_only_left'],r['columns_only_right'],r['shared_nonkey_columns'],r['changed_rows']),(1,1,0,0))
 def test_private_report(self):
  a,b=self.pair('PRIVATE_HEADER,SECRET_COLUMN\nPRIVATE_KEY,secret\n','PRIVATE_HEADER,SECRET_COLUMN\nPRIVATE_KEY,other\n')
  r,d=s.compare(a,b,['PRIVATE_HEADER'],True);self.assertNotIn('PRIVATE',json.dumps(r));self.assertNotIn('secret',json.dumps(r));self.assertEqual(d[0]['key'],('PRIVATE_KEY',))
  report=self.root/'report.json';s.save_report(r,report)
  self.assertNotIn('PRIVATE',report.read_text())
  with self.assertRaises(FileExistsError):s.save_report(r,report)
 def test_cli(self):
  self.pair('id,v\nPRIVATE_KEY,secret\n','id,v\nPRIVATE_KEY,other\n')
  p=subprocess.run([sys.executable,'sheetdiff.py',str(self.a),str(self.b),'--key','id'],capture_output=True,text=True)
  self.assertEqual(p.returncode,0,p.stderr);self.assertNotIn('PRIVATE',p.stdout);self.assertEqual(json.loads(p.stdout)['changed_rows'],1)
 def test_utf16(self):
  self.a.write_text('id;v\n1;yes\n',encoding='utf-16')
  self.assertEqual(s.load(self.a).rows,[('1','yes')])
 def test_preview_limit(self):
  a,b=self.pair('id,v\n'+''.join(f'{i},a\n' for i in range(120)),'id,v\n')
  r,d=s.compare(a,b,['id'],True);self.assertEqual(r['missing_rows'],120);self.assertEqual(len(d),100)
 def test_invalid_header_still_counts_as_ambiguous(self):
  self.a.write_text('id;label,id;label\na;c,b;d\n')
  with self.assertRaisesRegex(s.DiffError,'Ambiguous'):s.load(self.a)
  with self.assertRaisesRegex(s.DiffError,'duplicate header'):s.load(self.a,'comma')
 def test_gui(self):
  import tkinter as tk,gui
  try:r=tk.Tk()
  except tk.TclError:self.skipTest('No native display')
  try:
   app=gui.App(r);self.pair('id,v\n1,a\n','id,v\n1,b\n');app.paths=[self.a,self.b];app.load();app.keys.selection_set(0);app.compare();self.assertEqual(app.report['changed_rows'],1)
  finally:r.destroy()
