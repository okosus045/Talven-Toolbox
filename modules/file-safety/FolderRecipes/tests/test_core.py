import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from folderrecipes.core import Rule,builtin,parse_rules,plan,save_report,safe_relative,Cancelled

class FolderRecipesTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def put(self,name,data=b"x"):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p
    def rows(self,report):return {r["source"]:r for r in report["proposals"]}
    def test_type_recipe(self):
        self.put("image.png");self.put("note.txt")
        r=plan(self.root,builtin("type"));rows=self.rows(r)
        self.assertEqual(rows["image.png"]["destination"],"Images/image.png")
        self.assertEqual(rows["note.txt"]["destination"],"Documents/note.txt")
        self.assertTrue(r["preview_only"])
    def test_priority_first_match(self):
        self.put("note.txt")
        rules=[Rule("glob","note*","First"),Rule("extension",".txt","Second")]
        row=self.rows(plan(self.root,rules))["note.txt"]
        self.assertEqual(row["rule"],1);self.assertEqual(row["destination"],"First/note.txt")
    def test_extension_recipe(self):
        self.put("file.TXT")
        r=plan(self.root,builtin("extension"))
        self.assertEqual(self.rows(r)["file.TXT"]["destination"],"By extension/txt/file.TXT")
    def test_date_recipe(self):
        p=self.put("x.txt");os.utime(p,(1735689600,1735689600)) # 2025-01-01 UTC
        row=self.rows(plan(self.root,builtin("date")))["x.txt"]
        self.assertEqual(row["destination"],"By date/2025/01/x.txt")
    def test_date_rule(self):
        p=self.put("x.txt");os.utime(p,(1735689600,1735689600))
        rules=[Rule("date","2025-01","Old/{year}"),Rule("glob","*","New")]
        self.assertEqual(self.rows(plan(self.root,rules))["x.txt"]["destination"],"Old/2025/x.txt")
    def test_unmatched(self):
        self.put("note.txt")
        self.assertEqual(self.rows(plan(self.root,[Rule("extension",".pdf","PDF")]))["note.txt"]["status"],"unmatched")
    def test_existing_destination_nonrecursive(self):
        self.put("a.txt");self.put("Documents/a.txt")
        r=self.rows(plan(self.root,builtin("type")))
        self.assertEqual(r["a.txt"]["status"],"conflict");self.assertIn("destination-occupied",r["a.txt"]["reasons"])
        self.assertNotIn("Documents/a.txt",r)
    def test_already_in_place(self):
        self.put("Documents/a.txt")
        row=self.rows(plan(self.root,builtin("type"),True))["Documents/a.txt"]
        self.assertEqual(row["status"],"already-in-place")
    def test_duplicate_basenames(self):
        self.put("one/a.txt");self.put("two/a.txt")
        rows=self.rows(plan(self.root,builtin("type"),True))
        self.assertIn("multiple-sources-same-destination",rows["one/a.txt"]["reasons"])
        self.assertEqual(rows["two/a.txt"]["status"],"conflict")
    def test_case_collision(self):
        self.put("a.txt");self.put("Documents/A.TXT")
        row=self.rows(plan(self.root,builtin("type")))["a.txt"]
        self.assertIn("portable-name-collision",row["reasons"])
    def test_parent_file_blockage(self):
        self.put("a.txt");self.put("Documents")
        row=self.rows(plan(self.root,builtin("type")))["a.txt"]
        self.assertIn("destination-parent-blocked",row["reasons"])
    def test_link_parent_blockage(self):
        self.put("a.txt")
        try:(self.root/"Documents").symlink_to(self.root.parent,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest("symlinks unsupported")
        r=plan(self.root,builtin("type"))
        self.assertIn("destination-parent-blocked",self.rows(r)["a.txt"]["reasons"])
        self.assertIn("link-skipped",[x["code"] for x in r["issues"]])
    def test_planned_parent_conflict(self):
        self.put("a.txt");self.put("b.txt")
        rules=[Rule("glob","a.txt","X"),Rule("glob","b.txt","X/a.txt")]
        rows=self.rows(plan(self.root,rules))
        self.assertIn("planned-file-is-parent",rows["a.txt"]["reasons"])
        self.assertIn("planned-parent-is-file",rows["b.txt"]["reasons"])
    def test_invalid_templates(self):
        for folder in ("../escape","/absolute","C:/absolute","dir/CON.txt","{unknown}"):
            with self.assertRaises(ValueError):Rule("glob","*",folder).validate()
    def test_invalid_glob(self):
        for pattern in ("C:/private/*","../secret","/absolute"):
            with self.assertRaises(ValueError):Rule("glob",pattern,"Dest").validate()
    def test_parse_rules(self):
        r=parse_rules("# comment\nextension|.pdf,.txt|Docs\nglob|*|{category}")
        self.assertEqual(len(r),2)
    def test_incomplete_unknown(self):
        self.put("a.txt");self.put("b.txt")
        r=plan(self.root,builtin("type"),max_entries=1)
        self.assertFalse(r["inventory_complete"])
        self.assertEqual(r["proposals"][0]["status"],"unknown")
    def test_no_content_read_no_modifications(self):
        p=self.put("a.txt",b"private synthetic")
        before=set(self.root.iterdir())
        with patch("builtins.open",side_effect=AssertionError("content read")):
            r=plan(self.root,builtin("type"))
        self.assertEqual(set(self.root.iterdir()),before);self.assertEqual(p.read_bytes(),b"private synthetic")
        self.assertNotIn(str(self.root),json.dumps(r));self.assertNotIn("private synthetic",json.dumps(r))
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):plan(self.root,builtin("type"),event=e)
    def test_no_overwrite(self):
        r=plan(self.root,builtin("type"));p=self.root/"existing.json";p.write_text("unchanged")
        with self.assertRaises(FileExistsError):save_report(r,p)
        self.assertEqual(p.read_text(),"unchanged")
    def test_cli(self):
        self.put("a.txt");r=subprocess.run([sys.executable,"-m","folderrecipes",str(self.root),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["proposals"][0]["destination"],"Documents/a.txt")
if __name__=="__main__":unittest.main()
