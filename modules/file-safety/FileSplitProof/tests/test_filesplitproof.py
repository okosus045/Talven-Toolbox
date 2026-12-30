import os,json,tempfile,hashlib,threading,subprocess,sys,unittest
from pathlib import Path
import filesplitproof as f
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.source=self.root/'source';self.source.write_bytes(bytes(range(251))*100);self.parts=self.root/'parts';self.joined=self.root/'joined'
 def tearDown(self):self.tmp.cleanup()
 def make(self,size=10000):return f.split(self.source,self.parts,size)
 def join(self):return f.rejoin(self.parts/'manifest.json',self.parts,self.joined)
 def test_roundtrip(self):
  m=self.make();self.assertEqual([p['bytes'] for p in m['parts']],[10000,10000,5100]);r=self.join();self.assertEqual(self.source.read_bytes(),self.joined.read_bytes());self.assertEqual(r['sha256'],hashlib.sha256(self.source.read_bytes()).hexdigest())
 def test_empty(self):
  self.source.write_bytes(b'');self.make();self.join();self.assertEqual(self.joined.read_bytes(),b'')
 def test_exact(self):self.source.write_bytes(b'x'*20);self.assertEqual(len(self.make(10)['parts']),2)
 def test_existing_directory(self):
  self.parts.mkdir();p=self.parts/'keep';p.write_bytes(b'keep')
  with self.assertRaises(FileExistsError):self.make()
  self.assertEqual(p.read_bytes(),b'keep')
 def test_existing_file(self):
  self.make();self.joined.write_bytes(b'keep')
  with self.assertRaises(FileExistsError):self.join()
  self.assertEqual(self.joined.read_bytes(),b'keep')
 def test_missing_part(self):
  self.make();(self.parts/'part-000002.bin').unlink()
  with self.assertRaisesRegex(f.SplitError,'Missing'):self.join()
  self.assertFalse(self.joined.exists())
 def test_corrupt_part(self):
  m=self.make();p=self.parts/'part-000001.bin';p.write_bytes(b'X'*10000)
  with self.assertRaisesRegex(f.SplitError,'Checksum mismatch'):self.join()
  self.assertFalse(self.joined.exists())
 def test_wrong_whole(self):
  m=self.make();m['sha256']='0'*64;(self.parts/'manifest.json').write_text(json.dumps(m))
  with self.assertRaisesRegex(f.SplitError,'Whole-file'):self.join()
 def test_bad_path(self):
  m=self.make();m['parts'][0]['name']='../source'
  with self.assertRaisesRegex(f.SplitError,'unsafe'):f.validate_manifest(m)
 def test_duplicate(self):
  m=self.make();m['parts'][1]['name']=m['parts'][0]['name']
  with self.assertRaises(f.SplitError):f.validate_manifest(m)
 def test_duplicate_field(self):
  self.parts.mkdir();p=self.parts/'manifest.json';p.write_text('{"schema":1,"schema":1}')
  with self.assertRaisesRegex(f.SplitError,'Duplicate'):f.load_manifest(p)
 def test_limits(self):
  with self.assertRaisesRegex(f.SplitError,'512'):self.make(1)
  self.assertFalse(self.parts.exists())
 def test_cancel_split(self):
  c=threading.Event()
  with self.assertRaises(f.Cancelled):f.split(self.source,self.parts,10000,c,lambda *_:c.set())
  self.assertEqual(list(self.parts.iterdir()),[])
 def test_cancel_join(self):
  self.make();c=threading.Event()
  with self.assertRaises(f.Cancelled):f.rejoin(self.parts/'manifest.json',self.parts,self.joined,c,lambda *_:c.set())
  self.assertFalse(self.joined.exists())
 def test_foreign_replacement(self):
  self.make();replaced=[]
  def progress(*_):
   try:self.joined.unlink()
   except OSError:return
   self.joined.write_bytes(b'FOREIGN');replaced.append(True);raise f.Cancelled('fixture')
  if os.name=='nt':self.skipTest('Windows may prohibit replacing open file')
  with self.assertRaisesRegex(f.SplitError,'uncertain output'):f.rejoin(self.parts/'manifest.json',self.parts,self.joined,progress=progress)
  self.assertTrue(replaced);self.assertEqual(self.joined.read_bytes(),b'FOREIGN')
 def test_symlink_part(self):
  self.make();p=self.parts/'part-000001.bin';p.unlink()
  try:p.symlink_to(self.source)
  except OSError:self.skipTest('symlink not available')
  with self.assertRaises(f.SplitError):self.join()
 def test_cli(self):
  p=subprocess.run([sys.executable,'filesplitproof.py','split',str(self.source),str(self.parts),'--part-bytes','10000'],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
  p=subprocess.run([sys.executable,'filesplitproof.py','rejoin',str(self.parts/'manifest.json'),str(self.parts),str(self.joined)],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(self.source.read_bytes(),self.joined.read_bytes())
 def test_gui(self):
  import tkinter as tk,gui
  try:r=tk.Tk()
  except tk.TclError:self.skipTest('No native display')
  try:
   app=gui.App(r);app.first.set(str(self.source));app.second.set(str(self.parts));app.size.set('10000');app.run();app.thread.join();app.poll();self.assertTrue((self.parts/'manifest.json').exists())
  finally:r.destroy()
