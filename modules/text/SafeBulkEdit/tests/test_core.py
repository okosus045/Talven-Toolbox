import unittest,tempfile,threading,subprocess,sys,json,os
from pathlib import Path
from unittest.mock import patch
from safebulkedit.core import *
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.p=self.root/"a.txt";self.p.write_bytes(b"old\r\nold\n");self.dest=self.root/"out";self.dest.mkdir()
    def tearDown(self):self.tmp.cleanup()
    def test_read_rechecks_final_path_metadata(self):
        self.p.write_bytes(b'old');real=os.fstat;count=[0]
        def mutate(fd):
            st=real(fd);count[0]+=1
            if count[0]==2:self.p.write_bytes(b'NEW CONTENT')
            return st
        with patch('safebulkedit.core.os.fstat',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'changed'):preview([self.p],'old','edited')
    def test_preview(self):
        e=preview([self.p],"old","new")[0];self.assertEqual(e.count,2);self.assertEqual(e.new,b"new\r\nnew\n");self.assertEqual(self.p.read_bytes(),e.old)
    def test_bom(self):
        self.p.write_bytes(b"\xef\xbb\xbfold")
        self.assertEqual(preview([self.p],"old","new")[0].new,b"\xef\xbb\xbfnew")
    def test_literal(self):
        self.p.write_text("a.b aXb")
        self.assertEqual(preview([self.p],"a.b","x")[0].new,b"x aXb")
    def test_empty_replace(self):
        self.assertEqual(preview([self.p],"old","")[0].new,b"\r\n\n")
    def test_invalid_find(self):
        with self.assertRaises(ValueError):preview([self.p],"","x")
    def test_invalid_encoding(self):
        self.p.write_bytes(b"\xff\xfe")
        with self.assertRaises(ValueError):preview([self.p],"a","b")
    def test_binary(self):
        self.p.write_bytes(b"\x00")
        with self.assertRaises(ValueError):preview([self.p],"a","b")
    def test_duplicate(self):
        with self.assertRaises(ValueError):preview([self.p,self.p],"old","new")
    def test_collision(self):
        q=self.root/"d";q.mkdir();(q/"A.TXT").write_text("old")
        with self.assertRaises(ValueError):preview([self.p,q/"A.TXT"],"old","new")
    def test_link(self):
        if not hasattr(os,"symlink"):self.skipTest("symlink unsupported")
        q=self.root/"alias.txt"
        try:q.symlink_to(self.p)
        except OSError:self.skipTest("symlink unavailable")
        with self.assertRaises(ValueError):preview([q],"old","new")
    def test_export(self):
        e=preview([self.p],"old","new");export(e,self.dest);self.assertEqual((self.dest/"a.txt").read_bytes(),e[0].new);self.assertEqual(self.p.read_bytes(),e[0].old)
    def test_nonempty(self):
        (self.dest/"a.txt").write_text("keep")
        with self.assertRaises(ValueError):export(preview([self.p],"old","new"),self.dest)
        self.assertEqual((self.dest/"a.txt").read_text(),"keep")
    def test_stale(self):
        e=preview([self.p],"old","new");self.p.write_text("changed")
        with self.assertRaises(ValueError):export(e,self.dest)
        self.assertFalse(list(self.dest.iterdir()))
    def test_no_cleanup(self):
        e=preview([self.p],"old","new")
        with patch("safebulkedit.core.os.fsync",side_effect=OSError("simulated")):
            with self.assertRaises(ExportError):export(e,self.dest)
        self.assertTrue((self.dest/"a.txt").exists());self.assertEqual(self.p.read_bytes(),e[0].old)
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):preview([self.p],"old","new",e)
    def test_report_privacy(self):
        d=json.dumps(counts(preview([self.p],"old","new")));self.assertNotIn("old",d);self.assertNotIn("a.txt",d)
    def test_diff(self):
        d=local_diff(preview([self.p],"old","new")[0]);self.assertIn("-old",d);self.assertIn("+new",d);self.assertIn("␍␊",d)
    def test_oversized(self):
        with patch("safebulkedit.core.MAX_FILE",16):
            with self.assertRaises(ValueError):preview([self.p],"old","123456789012345")
    def test_cli(self):
        p=subprocess.run([sys.executable,"-m","safebulkedit","preview",str(self.p),"--find","old","--replace","new"],capture_output=True,check=True)
        self.assertEqual(json.loads(p.stdout)["total_matches"],2)
