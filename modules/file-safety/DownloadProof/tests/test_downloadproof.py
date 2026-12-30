import hashlib,json,tempfile,threading,subprocess,sys,unittest
from pathlib import Path
import downloadproof as d
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.file=self.root/'private.zip';self.file.write_bytes(b'synthetic payload');self.digest=hashlib.sha256(self.file.read_bytes()).hexdigest();self.manifest=self.root/'sums'
 def tearDown(self):self.tmp.cleanup()
 def parse(self,text):
  self.manifest.write_text(text);return d.parse_manifest(self.manifest)
 def test_sha256(self):self.assertEqual(d.verify(self.file,d.expected(self.digest))['status'],'match')
 def test_sha512(self):
  ref=d.expected(hashlib.sha512(self.file.read_bytes()).hexdigest());self.assertEqual(ref.algorithm,'sha512');self.assertEqual(d.verify(self.file,ref)['status'],'match')
 def test_mismatch(self):self.assertEqual(d.verify(self.file,d.expected('0'*64))['status'],'checksum-mismatch')
 def test_truncated(self):self.assertEqual(d.verify(self.file,d.expected(self.digest,size=100))['status'],'truncated-relative-to-expected-size')
 def test_size_mismatch(self):self.assertEqual(d.verify(self.file,d.expected(self.digest,size=1))['status'],'size-mismatch')
 def test_manifest(self):
  records=self.parse(self.digest+'  private.zip\n');self.assertEqual(d.resolve(records,self.file.name)[0],'resolved')
  self.assertEqual(d.report_files([self.file],records=records)['files'][0]['status'],'match')
 def test_bsd(self):
  records=self.parse('SHA256 (private.zip) = '+self.digest);self.assertEqual(d.resolve(records,self.file.name)[0],'resolved')
 def test_ambiguity(self):
  records=self.parse(self.digest+'  a/private.zip\n'+self.digest+'  b/private.zip\n')
  self.assertEqual(d.resolve(records,self.file.name)[0],'ambiguous')
 def test_case(self):
  records=self.parse(self.digest+'  PRIVATE.zip\n');self.assertEqual(d.resolve(records,self.file.name)[0],'ambiguous')
 def test_missing(self):
  records=self.parse(self.digest+'  another.zip\n');self.assertEqual(d.report_files([self.file],records=records)['files'][0]['status'],'missing-manifest-name')
 def test_algorithm_filter(self):
  h=hashlib.sha512(self.file.read_bytes()).hexdigest();records=self.parse(self.digest+'  private.zip\n'+h+' *private.zip\n')
  self.assertEqual(d.resolve(records,self.file.name)[0],'ambiguous');self.assertEqual(d.resolve(records,self.file.name,'sha512')[1].algorithm,'sha512')
 def test_traversal_names_never_open(self):
  records=self.parse(self.digest+'  ../../private.zip\n');self.assertEqual(d.report_files([self.file],records=records)['files'][0]['status'],'match')
 def test_private_report(self):
  report=d.report_files([self.file],reference=d.expected(self.digest));self.assertNotIn('private.zip',json.dumps(report));self.assertEqual(d.report_files([self.file],reference=d.expected(self.digest),include_names=True)['files'][0]['basename'],'private.zip')
  dest=self.root/'report.json';d.save_report(report,dest)
  with self.assertRaises(FileExistsError):d.save_report(report,dest)
 def test_bad_manifest(self):
  with self.assertRaises(d.ProofError):self.parse('1234  file\n')
 def test_bad_digest(self):
  for v in ['xyz','0'*63,'0'*32]:
   with self.assertRaises(d.ProofError):d.expected(v)
 def test_cancel(self):
  c=threading.Event();c.set()
  with self.assertRaisesRegex(d.ProofError,'cancelled'):d.verify(self.file,d.expected(self.digest),cancel=c)
 def test_cli(self):
  p=subprocess.run([sys.executable,'downloadproof.py',str(self.file),'--checksum',self.digest],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr);self.assertNotIn('private.zip',p.stdout)
 def test_gui(self):
  import tkinter as tk,gui
  try:r=tk.Tk()
  except tk.TclError:self.skipTest('No native display')
  try:
   app=gui.App(r);app.paths=[self.file];app.digest.set(self.digest);app.run();app.thread.join();app.poll();self.assertEqual(app.report['files'][0]['status'],'match')
  finally:r.destroy()
