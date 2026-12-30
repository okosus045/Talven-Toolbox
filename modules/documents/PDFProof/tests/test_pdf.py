import os
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from pdfproof.core import inspect,bounded_run,save_new,Cancelled
from pdfproof.worker import markers
try:from pypdf import PdfWriter
except ImportError:PdfWriter=None

class BaseTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def test_bad_header(self):
        p=self.root/"invalid.pdf";p.write_bytes(b"not pdf")
        out={"findings":[],"markers":{}}
        markers(p,out)
        self.assertIn("header",[x["code"] for x in out["findings"]])
        self.assertIn("missing-eof",[x["code"] for x in out["findings"]])
    def test_missing_eof(self):
        p=self.root/"truncated.pdf";p.write_bytes(b"%PDF-1.7\ntruncated")
        report=inspect(p)
        self.assertIn("missing-eof",[x["code"] for x in report["findings"]])
        self.assertTrue(report["scan_partial"])
    def test_xref_offset(self):
        p=self.root/"offset.pdf";p.write_bytes(b"%PDF-1.7\nstartxref\n999999\n%%EOF\n")
        out={"findings":[],"markers":{}}
        markers(p,out)
        self.assertIn("xref-offset",[x["code"] for x in out["findings"]])
    def test_output_cap(self):
        with self.assertRaisesRegex(RuntimeError,"output"):
            bounded_run([sys.executable,"-c","print('x'*20000)"],4,stdout_limit=1024)
    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError,"timed out"):
            bounded_run([sys.executable,"-c","import time;time.sleep(5)"],1)
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):bounded_run([sys.executable,"-c","pass"],2,e)
    def test_no_overwrite(self):
        p=self.root/"report.json";save_new({"a":1},p)
        with self.assertRaises(FileExistsError):save_new({"b":2},p)
    def test_wrong_extension(self):
        p=self.root/"file.txt";p.write_text("test")
        with self.assertRaises(ValueError):inspect(p)
    def test_large_file_limit(self):
        p=self.root/"large.pdf"
        with p.open("wb") as file:file.truncate(65*1024*1024)
        with self.assertRaises(ValueError):inspect(p)

@unittest.skipIf(PdfWriter is None,"pypdf optional")
class PdfTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def make(self,name,configure=None):
        p=self.root/name;w=PdfWriter();page=w.add_blank_page(595,842)
        if configure:configure(w,page)
        with p.open("wb") as file:w.write(file)
        return p
    def test_geometry(self):
        p=self.make("blank.pdf");r=inspect(p)
        self.assertEqual(r["page_count"],1);self.assertEqual(r["pages"][0]["orientation"],"portrait")
        self.assertAlmostEqual(r["pages"][0]["media_mm"][0],209.903,places=2)
        self.assertFalse(r["scan_partial"])
    def test_rotated(self):
        p=self.make("rotated.pdf",lambda w,page:page.rotate(90))
        r=inspect(p)
        self.assertEqual(r["pages"][0]["orientation"],"landscape")
        self.assertEqual(r["pages"][0]["rotation"],90)
    def test_metadata_presence_only(self):
        p=self.make("private.pdf",lambda w,page:w.add_metadata({"/Title":"Private title","/Author":"Private author","/CustomPrivateKey":"private value"}))
        r=inspect(p);s=json.dumps(r)
        self.assertIn("/Title",r["metadata_keys"]);self.assertIn("/Author",r["metadata_keys"])
        self.assertEqual(r["other_metadata_key_count"],1)
        for value in ("Private title","Private author","private value","CustomPrivateKey"):
            self.assertNotIn(value,s)
    def test_encrypted_not_opened(self):
        p=self.make("locked.pdf",lambda w,page:w.encrypt("synthetic-test-password"))
        r=inspect(p);self.assertTrue(r["encrypted"])
        self.assertEqual(r["pages"],[]);self.assertEqual(r["metadata_keys"],[]);self.assertIsNone(r["page_count"])
    def test_attachment_indicator_no_data(self):
        p=self.make("attachment.pdf",lambda w,page:w.add_attachment("synthetic-private-name.txt",b"synthetic-private-content"))
        r=inspect(p);self.assertTrue(r["attachment_indicators"])
        self.assertNotIn("synthetic-private",json.dumps(r))
    def test_inert_script_indicator(self):
        p=self.make("script.pdf",lambda w,page:w.add_js("/* harmless synthetic marker */"))
        r=inspect(p);self.assertIn("JavaScript",r["action_indicators"])
        self.assertNotIn("harmless synthetic marker",json.dumps(r))
    def test_source_unchanged(self):
        p=self.make("blank.pdf");old=p.read_bytes()
        inspect(p);self.assertEqual(old,p.read_bytes())
    def test_cli(self):
        p=self.make("blank.pdf")
        r=subprocess.run([sys.executable,"-m","pdfproof",str(p),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["page_count"],1)
if __name__=="__main__":unittest.main()
