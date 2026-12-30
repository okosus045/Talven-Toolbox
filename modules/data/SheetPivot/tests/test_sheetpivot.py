import csv,json,tempfile,subprocess,sys,unittest
from pathlib import Path
import sheetpivot as p
class Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.source=self.root/'data.csv'
 def tearDown(self):self.temp.cleanup()
 def table(self,text,separator='comma'):
  self.source.write_text(text,encoding='utf-8');return p.load(self.source,separator)
 def test_decimal(self):
  r,g=p.aggregate(self.table('group,value\na,0.1\na,0.2\na,0.3\n'),['group'],'value');a=p.group_record(('a',),g[('a',)],True)
  self.assertEqual((a['sum'],a['min'],a['max'],a['mean_decimal']),('0.6','0.1','0.3','0.2'));self.assertEqual(r['valid_numeric_rows'],3)
 def test_repeating_mean(self):
  _,g=p.aggregate(self.table('g,v\nx,0\nx,0\nx,1\n'),['g'],'v');r=p.group_record(('x',),g[('x',)],True)
  self.assertEqual(r['mean_exact_numerator'],'1');self.assertEqual(r['mean_exact_denominator'],3);self.assertEqual(r['mean_decimal'],'0.3333333333333333333333333333')
 def test_large_exact(self):
  _,g=p.aggregate(self.table('g,v\nx,1e100\nx,1e-100\n'),['g'],'v');r=p.group_record(('x',),g[('x',)],True);self.assertTrue(r['sum'].endswith('0'*99+'1'));self.assertTrue(r['sum'].startswith('1'+'0'*100+'.'))
 def test_invalid_missing(self):
  r,g=p.aggregate(self.table('g,v\nx,\nx,NaN\nx,not numeric\nx,2\nx,1e999\n'),['g'],'v');self.assertEqual((r['valid_numeric_rows'],r['missing_numeric_rows'],r['invalid_numeric_rows']),(1,1,3))
 def test_no_valid(self):
  _,g=p.aggregate(self.table('g,v\nx,none\n'),['g'],'v');r=p.group_record(('x',),g[('x',)],True);self.assertEqual(r['sum'],'');self.assertEqual(r['mean_decimal'],'')
 def test_count_only(self):
  r,g=p.aggregate(self.table('g,v\nx,a\nx,b\n,1\n'),['g']);self.assertEqual((r['groups'],r['rows_with_blank_group']),(2,1));self.assertEqual(p.group_record(('x',),g[('x',)],False)['count'],2)
 def test_composite(self):
  r,g=p.aggregate(self.table('g,k,v\nx,a,1\nx,b,2\nx,a,3\n'),['g','k'],'v');self.assertEqual(len(g),2);self.assertEqual(g[('x','a')].total,4)
 def test_duplicate_headers(self):
  with self.assertRaises(p.TableError):self.table('g,g\nx,y\n')
 def test_duplicate_selection(self):
  t=self.table('g,v\nx,1\n')
  with self.assertRaises(p.PivotError):p.aggregate(t,['g','g'])
  with self.assertRaises(p.PivotError):p.aggregate(t,['g'],'g')
 def test_ambiguous(self):
  text='name;label,secret\nalice,"PRIVATE_ONE;part1\nPRIVATE_TWO;part2"\nbob,"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4"\n'
  with self.assertRaisesRegex(p.TableError,'Ambiguous'):self.table(text,'auto')
  self.assertEqual(len(self.table(text).rows),2)
 def test_multiline(self):
  t=self.table('g,v\n"x\ny",1\n');r,g=p.aggregate(t,['g'],'v');self.assertIn(('x\ny',),g)
 def test_export_escape(self):
  _,g=p.aggregate(self.table('g,v\n=SUM(A1),-2\n"  @x",1\n'),['g'],'v');out=self.root/'new.csv';p.export(out,['g'],g,True)
  with out.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f))
  self.assertTrue(rows[1][0].startswith("'"));self.assertTrue(rows[2][0].startswith("'"));self.assertEqual(rows[1][5],'-2')
  with self.assertRaises(FileExistsError):p.export(out,['g'],g,True)
 def test_privacy(self):
  r,g=p.aggregate(self.table('SECRET_HEADER,v\nPRIVATE_VALUE,123\n'),['SECRET_HEADER'],'v')
  self.assertNotIn('SECRET',json.dumps(r));self.assertNotIn('PRIVATE',json.dumps(r));self.assertNotIn('123',json.dumps(r))
 def test_cli(self):
  self.table('g,v\nPRIVATE,123\n');out=subprocess.run([sys.executable,'sheetpivot.py',str(self.source),'--group','g','--numeric','v'],capture_output=True,text=True);self.assertEqual(out.returncode,0,out.stderr);self.assertNotIn('PRIVATE',out.stdout);self.assertEqual(json.loads(out.stdout)['groups'],1)
 def test_invalid_header_still_counts_as_ambiguous(self):
  self.source.write_text('id;label,id;label\na;c,b;d\n')
  with self.assertRaisesRegex(p.TableError,'Ambiguous'):p.load(self.source)
  with self.assertRaisesRegex(p.TableError,'duplicate header'):p.load(self.source,'comma')
 def test_gui(self):
  import tkinter as tk,gui
  try:r=tk.Tk()
  except tk.TclError:self.skipTest('No native display')
  try:
   self.table('g,v\nx,12\n');app=gui.App(r);app.path=self.source;app.load();app.groups.selection_set(0);app.numeric.current(2);app.aggregate();self.assertEqual(app.report['valid_numeric_rows'],1)
  finally:r.destroy()
