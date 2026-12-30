import csv,json,tempfile,subprocess,sys,unittest
from pathlib import Path
import tablejoin as t
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.a=self.root/'a.csv';self.b=self.root/'b.csv'
 def tearDown(self):self.tmp.cleanup()
 def pair(self,a,b):
  self.a.write_text(a,encoding='utf-8');self.b.write_text(b,encoding='utf-8');return t.load(self.a,'comma'),t.load(self.b,'comma')
 def test_inner(self):
  l,r=self.pair('id,name\n1,A\n2,B\n','id,value\n2,22\n3,33\n');p=t.plan(l,r,['id'])
  self.assertEqual((p.report['matched_rows'],p.report['left_unmatched'],p.report['right_unmatched'],p.report['output_rows']),(1,1,1,1));self.assertEqual(list(t.rows(p)),[('2','B','22')])
 def test_left(self):
  l,r=self.pair('id,name\n1,A\n2,B\n','id,value\n2,22\n3,33\n');p=t.plan(l,r,['id'],mode='left');self.assertEqual(list(t.rows(p)),[('1','A',''),('2','B','22')])
 def test_composite_different_names(self):
  l,r=self.pair('id,grp,v\n1,a,A\n1,b,B\n','group,key,w\na,1,X\nb,1,Y\n')
  p=t.plan(l,r,['id','grp'],['key','group']);self.assertEqual(list(t.rows(p)),[('1','a','A','X'),('1','b','B','Y')])
 def test_duplicate_left(self):
  l,r=self.pair('id,v\nSECRET,a\nSECRET,b\n','id,w\nSECRET,x\n')
  with self.assertRaisesRegex(t.JoinError,'duplicate key at logical record 3'):t.plan(l,r,['id'])
 def test_duplicate_right(self):
  l,r=self.pair('id,v\n1,a\n','id,w\n1,x\n1,y\n')
  with self.assertRaisesRegex(t.JoinError,'Right: duplicate'):t.plan(l,r,['id'])
 def test_blank(self):
  l,r=self.pair('id,v\n ,a\n','id,w\n1,x\n')
  with self.assertRaisesRegex(t.JoinError,'blank key'):t.plan(l,r,['id'])
 def test_header_collision(self):
  l,r=self.pair('id,v,right.v\n1,a,b\n','id,v,right.v\n1,x,y\n');p=t.plan(l,r,['id']);self.assertEqual(p.report['header_collisions_renamed'],2);self.assertEqual(len(set(p.headers)),5)
 def test_escaped_header_collision(self):
  l,r=self.pair("id,=x,'=x\n1,a,b\n",'id,w\n1,x\n');p=t.plan(l,r,['id']);self.assertEqual(len(set(p.headers)),4);self.assertEqual(p.report['header_collisions_renamed'],1)
 def test_formula(self):
  l,r=self.pair('id,v\n1,=SUM(A1)\n','id,w\n1,"  @x"\n');p=t.plan(l,r,['id']);self.assertEqual(list(t.rows(p)),[('1',"'=SUM(A1)","'  @x")])
 def test_multiline(self):
  l,r=self.pair('id,v\n1,"a\nb"\n','id,w\n1,x\n');p=t.plan(l,r,['id']);out=self.root/'out.csv';t.export(p,out)
  with out.open(encoding='utf-8-sig',newline='') as f:self.assertEqual(list(csv.reader(f))[1],['1','a\nb','x'])
  with self.assertRaises(FileExistsError):t.export(p,out)
 def test_ambiguous(self):
  self.a.write_text('name;label,secret\nalice,"PRIVATE_ONE;part1\nPRIVATE_TWO;part2"\nbob,"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4"\n')
  with self.assertRaisesRegex(t.TableError,'Ambiguous'):t.load(self.a)
 def test_bad_header(self):
  self.a.write_text('id,id\n1,2\n')
  with self.assertRaises(t.TableError):t.load(self.a,'comma')
 def test_privacy(self):
  l,r=self.pair('SECRET_HEADER,v\nPRIVATE_KEY,secret\n','SECRET_HEADER,w\nPRIVATE_KEY,other\n');p=t.plan(l,r,['SECRET_HEADER']);report=json.dumps(p.report);self.assertNotIn('SECRET',report);self.assertNotIn('PRIVATE',report);self.assertNotIn('secret',report)
 def test_cli(self):
  self.pair('id,v\nPRIVATE,123\n','id,w\nPRIVATE,456\n');output=subprocess.run([sys.executable,'tablejoin.py',str(self.a),str(self.b),'--key','id'],capture_output=True,text=True);self.assertEqual(output.returncode,0,output.stderr);self.assertNotIn('PRIVATE',output.stdout);self.assertEqual(json.loads(output.stdout)['matched_rows'],1)
 def test_invalid_header_still_counts_as_ambiguous(self):
  self.a.write_text('id;label,id;label\na;c,b;d\n')
  with self.assertRaisesRegex(t.TableError,'Ambiguous'):t.load(self.a)
  with self.assertRaisesRegex(t.TableError,'duplicate header'):t.load(self.a,'comma')
 def test_gui(self):
  import tkinter as tk,gui
  try:r=tk.Tk()
  except tk.TclError:self.skipTest('No native display')
  try:
   self.pair('id,v\n1,a\n','id,w\n1,b\n');app=gui.App(r);app.paths=[self.a,self.b];app.load();app.keys[0].selection_set(0);app.keys[1].selection_set(0);app.preview();self.assertEqual(app.plan.report['matched_rows'],1)
  finally:r.destroy()
