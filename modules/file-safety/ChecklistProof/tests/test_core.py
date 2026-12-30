import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from checklistproof.core import validate,safe_relative,audit,load,save_new

def req(*items,manual=None):
    return {"version":1,"files":list(items),"manual":manual or []}
class Validation(unittest.TestCase):
    def test_hash_rechecks_final_path_metadata(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'f';p.write_bytes(b'old');real=os.fstat;count=[0]
            def mutate(fd):
                st=real(fd);count[0]+=1
                if count[0]==2:p.write_bytes(b'NEW CONTENT')
                return st
            with patch('checklistproof.core.os.fstat',side_effect=mutate):
                report=audit(Path(d),req({'path':'f','sha256':hashlib.sha256(b'old').hexdigest()}))
            self.assertEqual(report['files'][0]['status'],'unknown')
    def test_normal(self):self.assertEqual(safe_relative("folder/readme.txt"),"folder/readme.txt")
    def test_unsafe(self):
        for path in ["../secret","/absolute","C:/file","folder\\file","a//b","a/./b","a/../b","x:stream","CON.txt","a/nul","name.","name ","a\x00b"]:
            with self.subTest(path=path),self.assertRaises(ValueError):safe_relative(path)
    def test_duplicate(self):
        with self.assertRaises(ValueError):validate(req({"path":"Foo"},{"path":"foo"}))
    def test_nfc(self):
        with self.assertRaises(ValueError):validate(req({"path":"é"},{"path":"e\u0301"}))
    def test_ancestor(self):
        with self.assertRaises(ValueError):validate(req({"path":"a"},{"path":"a/b"}))
    def test_hash_invalid(self):
        with self.assertRaises(ValueError):validate(req({"path":"a","sha256":"abc"}))
    def test_manual(self):self.assertEqual(validate(req(manual=[{"text":"Review"}]))["manual"][0]["checked"],False)
    def test_manual_invalid(self):
        with self.assertRaises(ValueError):validate(req(manual=[{"text":"Review","checked":"yes"}]))
    def test_json_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"list.json";p.write_text('{"version":1,"version":1}')
            with self.assertRaises(ValueError):load(p)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"list.json";save_new(p,{"a":1})
            with self.assertRaises(ValueError):save_new(p,{"a":2})
            self.assertEqual(json.loads(p.read_text()),{"a":1})
class Audit(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        (self.root/"sub").mkdir();(self.root/"sub"/"file.txt").write_bytes(b"fixture")
        (self.root/"extra.txt").write_text("extra")
    def tearDown(self):self.temp.cleanup()
    def rows(self,checklist):return {r["path"]:r for r in audit(self.root,checklist)["files"]}
    def test_presence_extra_missing(self):
        r=self.rows(req({"path":"sub/file.txt"},{"path":"missing.txt"}))
        self.assertEqual(r["sub/file.txt"]["status"],"present-unverified");self.assertEqual(r["missing.txt"]["status"],"missing");self.assertEqual(r["extra.txt"]["status"],"extra")
    def test_hash_match(self):
        r=self.rows(req({"path":"sub/file.txt","sha256":hashlib.sha256(b"fixture").hexdigest()}))
        self.assertEqual(r["sub/file.txt"]["status"],"hash-match")
    def test_hash_mismatch(self):
        self.assertEqual(self.rows(req({"path":"sub/file.txt","sha256":"0"*64}))["sub/file.txt"]["status"],"hash-mismatch")
    def test_no_hash_without_requirement(self):
        with patch("checklistproof.core._hash",side_effect=AssertionError):
            self.assertEqual(self.rows(req({"path":"sub/file.txt"}))["sub/file.txt"]["status"],"present-unverified")
    def test_hash_budget(self):
        with patch("checklistproof.core.MAX_HASH_BYTES",1):
            self.assertEqual(self.rows(req({"path":"sub/file.txt","sha256":"0"*64}))["sub/file.txt"]["status"],"unknown")
    def test_directory_wrong_type(self):
        self.assertEqual(self.rows(req({"path":"sub"}))["sub"]["status"],"unknown")
    def test_symlink(self):
        try:(self.root/"link").symlink_to(self.root/"sub",target_is_directory=True)
        except OSError:self.skipTest("symlink unavailable")
        r=self.rows(req({"path":"link/file.txt"}))
        self.assertEqual(r["link/file.txt"]["status"],"unknown");self.assertEqual(r["link"]["status"],"unknown")
    def test_incomplete(self):
        with patch("checklistproof.core.MAX_ENTRIES",1):
            r=self.rows(req({"path":"missing.txt"}))
            self.assertEqual(r["missing.txt"]["status"],"unknown")
    def test_no_root_path(self):
        report=json.dumps(audit(self.root,req({"path":"sub/file.txt"})))
        self.assertNotIn(str(self.root),report)
    def test_cli_manual(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"list.json";save_new(p,req({"path":"sub/file.txt"},manual=[{"text":"Review","checked":False}]))
            q=Path(d)/"new.json"
            result=subprocess.run([sys.executable,"-m","checklistproof","--checklist",str(p),"--folder",str(self.root),"--check-manual","1","--save-checklist",str(q)],capture_output=True)
            self.assertEqual(result.returncode,0);self.assertTrue(json.loads(q.read_text())["manual"][0]["checked"]);self.assertFalse(json.loads(p.read_text())["manual"][0]["checked"])
if __name__=="__main__":unittest.main()
