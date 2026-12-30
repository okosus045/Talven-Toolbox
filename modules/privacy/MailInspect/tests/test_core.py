import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from email.message import EmailMessage
from mailinspect.core import inspect,bounded_run,save_new,Cancelled
class MailInspectTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def make(self,name="synthetic.eml",configure=None):
        msg=EmailMessage();msg["From"]="synthetic-sender@example.invalid";msg["To"]="synthetic-recipient@example.invalid";msg["Subject"]="Synthetic secret subject"
        msg.set_content("Synthetic private body")
        if configure:configure(msg)
        path=self.root/name;path.write_bytes(msg.as_bytes());return path
    def test_simple_email(self):
        p=self.make();r=inspect(p)
        self.assertEqual(r["part_count"],1);self.assertEqual(r["leaf_count"],1)
        self.assertEqual(r["header_counts"]["from"],1);self.assertEqual(r["parts"][0]["mime_type"],"text/plain")
    def test_privacy(self):
        p=self.make(configure=lambda m:m.add_attachment(b"secret attachment data",maintype="application",subtype="pdf",filename="personal-filename.pdf"))
        r=inspect(p);s=json.dumps(r)
        for secret in ("synthetic-sender","synthetic-recipient","Synthetic secret subject","Synthetic private body","personal-filename","secret attachment data"):
            self.assertNotIn(secret,s)
        self.assertEqual(r["attachment_count"],1)
    def test_filename_optin(self):
        p=self.make(configure=lambda m:m.add_attachment(b"synthetic",maintype="text",subtype="plain",filename="personal-filename.txt"))
        r=inspect(p,include_filenames=True)
        self.assertEqual(r["parts"][-1]["filename"],"personal-filename.txt")
        self.assertTrue(r["filename_disclosure"])
    def test_unknown_extension_redacted(self):
        p=self.make(configure=lambda m:m.add_attachment(b"synthetic",maintype="application",subtype="octet-stream",filename="archive.privatesuffix"))
        r=inspect(p);self.assertEqual(r["parts"][-1]["extension_hint"],"other")
        self.assertNotIn("privatesuffix",json.dumps(r))
    def test_auth_claims(self):
        def config(m):
            m["Authentication-Results"]="mx.example.invalid; spf=pass smtp.mailfrom=example.invalid; dkim=fail; dmarc=none"
            m["Received-SPF"]="softfail (synthetic)"
        r=inspect(self.make(configure=config))
        self.assertEqual({(x["method"],x["claimed_result"]) for x in r["auth_claims"]},{("spf","pass"),("dkim","fail"),("dmarc","none"),("spf","softfail")})
        self.assertNotIn("example.invalid",json.dumps(r))
        self.assertIn("unverified-auth",{f["code"] for f in r["findings"]})
    def test_comment_auth_not_parsed(self):
        def config(m):m["Authentication-Results"]="mx.example.invalid; spf=fail (comment; dkim=pass)"
        r=inspect(self.make(configure=config))
        self.assertEqual([(x["method"],x["claimed_result"]) for x in r["auth_claims"]],[("spf","fail")])
    def test_html_not_rendered(self):
        p=self.make(configure=lambda m:m.add_alternative("<html><img src=\"https://example.invalid/private\"></html>",subtype="html"))
        r=inspect(p)
        self.assertIn("html",{f["code"] for f in r["findings"]})
        self.assertNotIn("example.invalid",json.dumps(r))
    def test_double_extension_discrepancy(self):
        p=self.make(configure=lambda m:m.add_attachment(b"not executable",maintype="application",subtype="pdf",filename="invoice.pdf.exe"))
        codes={x["code"] for x in inspect(p)["findings"]}
        self.assertTrue({"executable-name","double-extension","type-discrepancy"}<=codes)
    def test_attachment_size_estimate(self):
        p=self.make(configure=lambda m:m.add_attachment(b"abcdefg",maintype="application",subtype="octet-stream",filename="data.bin"))
        r=inspect(p)
        self.assertEqual(r["parts"][-1]["base64_decoded_bytes_estimate"],7)
    def test_invalid_base64(self):
        p=self.root/"invalid.eml";p.write_bytes(b"From: synthetic@example.invalid\r\nContent-Type: application/octet-stream\r\nContent-Transfer-Encoding: base64\r\n\r\n%%%bad")
        r=inspect(p)
        self.assertIn("invalid-base64-syntax",{f["code"] for f in r["findings"]})
        self.assertIsNone(r["parts"][0]["base64_decoded_bytes_estimate"])
    def test_duplicate_headers(self):
        p=self.root/"duplicate.eml";p.write_bytes(b"From: a@example.invalid\r\nFrom: b@example.invalid\r\n\r\nbody")
        self.assertIn("duplicate-header",{f["code"] for f in inspect(p)["findings"]})
    def test_broken_multipart(self):
        p=self.root/"broken.eml";p.write_bytes(b"Content-Type: multipart/mixed; boundary=missing\r\n\r\nbody")
        codes={f["code"] for f in inspect(p)["findings"]}
        self.assertTrue({"mime-defect","multipart-boundary"}<=codes)
    def test_nested_message(self):
        def config(m):
            forwarded=EmailMessage();forwarded["Subject"]="private forwarded";forwarded.set_content("nested private")
            m.add_attachment(forwarded)
        r=inspect(self.make(configure=config))
        self.assertIn("embedded-message",{f["code"] for f in r["findings"]})
        self.assertNotIn("nested private",json.dumps(r))
    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError,"timed out"):
            bounded_run([sys.executable,"-c","import time;time.sleep(5)"],1)
    def test_output_bound(self):
        with self.assertRaisesRegex(RuntimeError,"output"):
            bounded_run([sys.executable,"-c","print('x'*20000)"],4,stdout_limit=512)
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):bounded_run([sys.executable,"-c","pass"],2,e)
    def test_large_file(self):
        p=self.root/"large.eml"
        with p.open("wb") as file:file.truncate(17*1024*1024)
        with self.assertRaises(ValueError):inspect(p)
    def test_no_overwrite(self):
        p=self.root/"report.json";save_new({"a":1},p)
        with self.assertRaises(FileExistsError):save_new({"b":2},p)
    def test_source_unchanged(self):
        p=self.make();source=p.read_bytes()
        inspect(p);self.assertEqual(p.read_bytes(),source)
    def test_cli(self):
        p=self.make()
        proc=subprocess.run([sys.executable,"-m","mailinspect",str(p),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr);self.assertEqual(json.loads(proc.stdout)["part_count"],1)
if __name__=="__main__":unittest.main()
