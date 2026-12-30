from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from linkaudit.core import (audit,parse_markdown,parse_html,relative_target,redacted,write_report,Cancelled,describe)

class ParserTests(unittest.TestCase):
    def test_headings_and_duplicates(self):
        d=parse_markdown("# Hello World\n# Hello World\n## Привет мир\n")
        self.assertIn("hello-world",d.anchors);self.assertIn("hello-world-1",d.anchors);self.assertIn("привет-мир",d.anchors)
    def test_setext(self):
        self.assertIn("hello",parse_markdown("Hello\n=====\n").anchors)
    def test_inline_code_and_fence(self):
        d=parse_markdown("`[hidden](bad.md)`\n\n```\n[hidden](foo.md)\n```\n[ok](good.md)")
        self.assertEqual([x.target for x in d.links],["good.md"])
    def test_nested_destination(self):
        d=parse_markdown("[a](file_(1).md \"title\") [b](<file with spaces.md>)")
        self.assertEqual([x.target for x in d.links],["file_(1).md","file with spaces.md"])
    def test_reference(self):
        d=parse_markdown("[x][id]\n[id]: doc.md#section\n[y][missing]")
        self.assertIn("doc.md#section",[x.target for x in d.links]);self.assertIn("\x00missing-reference",[x.target for x in d.links])
    def test_html(self):
        d=parse_html('<div id="one"><a name="two"></a><a href="x.md">x</a><img src="p.png"></div>')
        self.assertEqual(d.anchors,{"one","two"});self.assertEqual([x.target for x in d.links],["x.md","p.png"])
    def test_embedded_html(self):
        d=parse_markdown('<a id="anchor"></a>\n[local](#anchor)')
        self.assertIn("anchor",d.anchors)
    def test_external_autolink(self):
        d=parse_markdown("<https://example.test/a>")
        self.assertIn("https://example.test/a",[x.target for x in d.links])

class ResolutionTests(unittest.TestCase):
    def test_relative_parent_inside(self):
        self.assertEqual(relative_target("docs/a.md","../README.md#x"),("local",("README.md",),"x"))
    def test_escape(self):
        for target in ("../../outside.md","%2e%2e/%2e%2e/out","C:/Users/file","\\\\server\\file"):
            self.assertEqual(relative_target("docs/a.md",target)[0],"escaping_path")
    def test_absolute_default_and_site_root(self):
        self.assertEqual(relative_target("docs/a.md","/img/t.png")[0],"absolute_unchecked")
        self.assertEqual(relative_target("docs/a.md","/img/t.png",True),("local",("img","t.png"),""))
    def test_external_no_raw(self):
        self.assertEqual(relative_target("a.md","https://secret.test/token"),("external_unchecked",None,None))
        self.assertEqual(relative_target("a.md","//secret.test"),("external_unchecked",None,None))
    def test_encoded_space_query(self):
        self.assertEqual(relative_target("docs/a.md","a%20b.md?token=SECRET#my%20id"),("local",("docs","a b.md"),"my id"))
    def test_bad_control(self):
        self.assertEqual(relative_target("a.md","other%00.md")[0],"invalid_target")

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/"docs";self.root.mkdir()
    def tearDown(self):self.temp.cleanup()
    def write(self,name,data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data,encoding="utf-8")
    def test_real_paths_anchors(self):
        self.write("README.md","# Hello\n[ok](#hello) [doc](nested/a.md#test) [bad](missing.md) [broken](index.html#nope) [warn](nested/a.md#oops)")
        self.write("nested/a.md","# Test")
        self.write("index.html",'<div id="yes"></div>')
        r=audit(self.root)
        self.assertEqual(r["counts"]["ok"],2)
        self.assertEqual(r["counts"]["missing_target"],1)
        self.assertEqual(r["counts"]["missing_anchor"],1)
        self.assertEqual(r["counts"]["anchor_unresolved"],1)
    def test_symlink_skipped_no_outside(self):
        other=Path(self.temp.name)/"outside";other.mkdir();(other/"secret.md").write_text("# Hidden")
        try:(self.root/"link").symlink_to(other,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest("symlink not available")
        self.write("README.md","[link](link/secret.md#hidden)")
        r=audit(self.root)
        self.assertEqual(r["documents"],1);self.assertEqual(r["counts"]["link_unchecked"],1)
        self.assertGreaterEqual(r["skipped_entries"],1)
    def test_absolute_site_root(self):
        self.write("page.md","[asset](/assets/p.png)")
        (self.root/"assets").mkdir();(self.root/"assets"/"p.png").write_bytes(b"fixture")
        self.assertEqual(audit(self.root)["counts"]["absolute_unchecked"],1)
        self.assertEqual(audit(self.root,site_root=True)["counts"]["ok"],1)
    def test_anchor_non_document_unchecked(self):
        self.write("README.md","[asset](p.png#whatever)")
        (self.root/"p.png").write_bytes(b"fixture")
        self.assertEqual(audit(self.root)["counts"]["anchor_format_unchecked"],1)
    def test_base_unchecked(self):
        self.write("index.html",'<base href="https://example.test/"><a href="doc.md">x</a>')
        self.assertEqual(audit(self.root)["counts"]["base_unchecked"],1)
    def test_limit(self):
        self.write("a.md","[a](b.md)");self.write("b.md","[a](a.md)")
        self.assertTrue(audit(self.root,max_docs=1)["bounded"])
        self.assertTrue(audit(self.root,max_total_bytes=1)["bounded"])
    def test_cancel(self):
        with self.assertRaises(Cancelled):audit(self.root,cancel=lambda:True)
    def test_redaction_query_and_external(self):
        self.write("PRIVATE.md","[x](missing.md?token=VERYSECRET) [web](https://SECRET.test)")
        r=audit(self.root)
        encoded=json.dumps(r)
        self.assertNotIn("VERYSECRET",encoded);self.assertNotIn("SECRET.test",encoded)
        encoded=json.dumps(redacted(r))
        self.assertNotIn("PRIVATE.md",encoded);self.assertNotIn("missing.md",encoded)
    def test_no_overwrite(self):
        f=self.root/"report.json";write_report({"a":1},f)
        with self.assertRaises(FileExistsError):write_report({"a":2},f)
        self.assertEqual(json.loads(f.read_text()),{"a":1})

class CliTests(unittest.TestCase):
    def test_real_local_redacted(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);docs=p/"docs";docs.mkdir()
            (docs/"README.md").write_text("[broken](missing.md) [external](https://example.test)")
            output=p/"report.json"
            x=subprocess.run([sys.executable,"-m","linkaudit","check",str(docs),"--redacted","--output",str(output)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,1,x.stderr)
            r=json.loads(output.read_text())
            self.assertEqual(r["counts"]["missing_target"],1);self.assertEqual(r["counts"]["external_unchecked"],1)
            self.assertNotIn("missing.md",output.read_text()+x.stdout)

if __name__=="__main__":unittest.main()
