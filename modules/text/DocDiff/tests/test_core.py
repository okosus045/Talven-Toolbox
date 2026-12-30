import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from docdiff.core import compare,Options,split_lines,read_text,render,review_patch,save_report,save_patch
class DocDiffTests(unittest.TestCase):
    def test_equal(self):
        r=compare("a\nb\n","a\nb\n")
        self.assertTrue(r.report["equal_under_options"]);self.assertEqual(r.report["equal_lines"],2)
    def test_empty(self):
        self.assertTrue(compare("","").report["exact_decoded_text_equal"])
        self.assertEqual(split_lines(""),[])
    def test_insert(self):
        r=compare("a\nc","a\nb\nc")
        self.assertEqual(r.report["insert_blocks"],1);self.assertEqual(r.report["equal_lines"],2)
    def test_delete(self):
        r=compare("a\nb\nc","a\nc")
        self.assertEqual(r.report["delete_blocks"],1)
    def test_character_spans(self):
        r=compare("cat","car")
        self.assertEqual(r.characters[0]["left_spans"],[(2,3)])
        self.assertEqual(r.characters[0]["right_spans"],[(2,3)])
    def test_line_endings(self):
        r=compare("abc\r\nxyz","abc\nxyz",Options(ignore_line_endings=True))
        self.assertTrue(r.report["equal_under_options"]);self.assertFalse(r.report["exact_decoded_text_equal"])
        self.assertEqual(r.report["left"]["line_endings"]["CRLF"],1)
        self.assertEqual(r.report["right"]["line_endings"]["LF"],1)
    def test_final_newline_not_ignored(self):
        r=compare("abc\n","abc",Options(ignore_line_endings=True))
        self.assertFalse(r.report["equal_under_options"])
    def test_whitespace(self):
        r=compare("  a\tb  \n","a b\n",Options(ignore_whitespace=True))
        self.assertTrue(r.report["equal_under_options"]);self.assertEqual(r.report["ignored_equivalent_lines"],1)
    def test_report_redacted(self):
        r=compare("private password text","new private value")
        payload=json.dumps(r.report)
        self.assertNotIn("private",payload);self.assertNotIn("password",render(r.report))
    def test_patch_approval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"review.diff"
            r=compare("before","after")
            with self.assertRaises(ValueError):save_patch(r,p)
            self.assertFalse(p.exists())
            save_patch(r,p,include_content=True)
            self.assertIn("-before",p.read_text())
    def test_patch_no_absolute_names(self):
        r=compare("a\n","b\n")
        p=review_patch(r)
        self.assertTrue(p.startswith("--- LEFT\n+++ RIGHT\n"))
    def test_review_patch_ignores_filters(self):
        r=compare("a  b\n","a b\n",Options(ignore_whitespace=True))
        self.assertTrue(r.report["equal_under_options"]);self.assertIn("-a  b",review_patch(r))
    def test_patch_line_endings_normalized(self):
        r=compare("a\r\n","a\n")
        self.assertFalse(r.report["equal_under_options"]);self.assertEqual(review_patch(r),"")
    def test_missing_final_marker(self):
        self.assertIn("No newline at end of file",review_patch(compare("abc","xyz")))
    def test_dense_alignment_bounded(self):
        with patch("docdiff.core.MAX_PAIR_MATCHES",1):
            r=compare("a\nx\nx\nb","c\nx\nx\nd")
            self.assertTrue(r.report["coarse_line_alignment"])
    def test_character_limit(self):
        with patch("docdiff.core.MAX_CHAR_LINE",2):
            r=compare("hello","world")
            self.assertTrue(r.report["coarse_character_spans"])
    def test_strict_input(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"txt";p.write_bytes(b"\xff")
            with self.assertRaises(UnicodeError):read_text(p)
    def test_encoding(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"utf16";p.write_bytes("Привет\r\n".encode("utf-16"))
            text,meta=read_text(p,"utf-16")
            self.assertEqual(text,"Привет\r\n");self.assertIn(meta["input_bom"],("UTF-16 LE","UTF-16 BE"))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"existing";p.write_text("unchanged")
            with self.assertRaises(FileExistsError):save_report(compare("a","b").report,p)
            self.assertEqual(p.read_text(),"unchanged")
    def test_cli_redacted(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a.txt";b=Path(d)/"b.txt";a.write_text("abc private value");b.write_text("different")
            proc=subprocess.run([sys.executable,"-m","docdiff",str(a),str(b),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
            self.assertEqual(proc.returncode,2,proc.stderr);self.assertNotIn("private",proc.stdout)
    def test_cli_patch_permission(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a";b=Path(d)/"b";out=Path(d)/"out.diff";a.write_text("before");b.write_text("after")
            base=[sys.executable,"-m","docdiff",str(a),str(b),"--patch-output",str(out)]
            cwd=Path(__file__).resolve().parents[1]
            proc=subprocess.run(base,cwd=cwd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,1);self.assertFalse(out.exists())
            proc=subprocess.run(base+["--include-content"],cwd=cwd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,2);self.assertIn("-before",out.read_text())
    def test_line_caps(self):
        with patch("docdiff.core.MAX_LINES",2):
            with self.assertRaises(ValueError):split_lines("a\nb\nc\n")
if __name__=="__main__":unittest.main()
