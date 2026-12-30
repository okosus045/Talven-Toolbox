import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xmlworkbench.core import inspect,pretty,save_new,read_document,MAX_BYTES,MAX_NODES
class Core(unittest.TestCase):
    def test_structure(self):
        r=inspect(b'<root a="1"><child/><child><leaf/></child></root>')
        self.assertEqual(r.report["element_count"],4);self.assertEqual(r.report["max_depth"],3);self.assertEqual(r.nodes[3].parent,2)
    def test_attrs(self): self.assertEqual(inspect(b'<r a="1" b="2"/>').report["attribute_count"],2)
    def test_duplicates(self):
        r=inspect(b'<r><a id="fixture"/><b id="fixture"/></r>')
        self.assertEqual(r.report["duplicate_id_groups"],1);self.assertEqual(r.report["duplicate_id_evidence"][0]["occurrences"],2)
    def test_xmlid(self): self.assertEqual(inspect(b'<r><a xml:id="same"/><b xml:id="same"/></r>').report["duplicate_id_groups"],1)
    def test_default_no_text(self):
        raw=b'<private-tag secret="FIXTURE_SECRET" id="FIXTURE_ID"><child id="FIXTURE_ID">private body</child></private-tag>'
        s=json.dumps(inspect(raw).report)
        for marker in ["FIXTURE_SECRET","FIXTURE_ID","private-tag","private body"]:self.assertNotIn(marker,s)
    def test_malformed(self):
        with self.assertRaisesRegex(ValueError,"Malformed XML at line"):inspect(b"<root><child></root>")
    def test_dtd(self):
        with self.assertRaisesRegex(ValueError,"DOCTYPE"):inspect(b'<!DOCTYPE r><r/>')
    def test_entities(self):
        with self.assertRaises(ValueError):inspect(b'<!DOCTYPE r [<!ENTITY x "fixture">]><r>&x;</r>')
    def test_external_entity(self):
        with self.assertRaises(ValueError):inspect(b'<!DOCTYPE r SYSTEM "https://example.invalid/a.dtd"><r/>')
    def test_predefined(self): self.assertEqual(inspect(b'<r>&lt;&amp;&#65;</r>').report["element_count"],1)
    def test_xinclude(self):
        with self.assertRaises(ValueError):inspect(b'<r xmlns:x="http://www.w3.org/2001/XInclude"><x:include href="example.xml"/></r>')
    def test_xsi(self):
        with self.assertRaises(ValueError):inspect(b'<r xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="x.xsd"/>')
    def test_xmlbase(self):
        with self.assertRaises(ValueError):inspect(b'<r xml:base="https://example.invalid/"/>')
    def test_href(self):
        with self.assertRaises(ValueError):inspect(b'<r href="other.xml"/>')
        self.assertEqual(inspect(b'<r href="#local"/>').report["element_count"],1)
    def test_processing_instruction(self):
        with self.assertRaises(ValueError):inspect(b'<?xml-stylesheet href="example.xsl"?><r/>')
    def test_namespace_allowed(self):
        r=inspect(b'<r xmlns="https://example.invalid/ns"><c/></r>')
        self.assertEqual(r.report["element_count"],2)
    def test_utf8(self):self.assertEqual(inspect('<?xml version="1.0" encoding="UTF-8"?><пример/>'.encode()).report["element_count"],1)
    def test_bad_encoding(self):
        with self.assertRaises(ValueError):inspect(b'<?xml version="1.0" encoding="ISO-8859-1"?><r/>')
    def test_bound(self):
        with self.assertRaises(ValueError):inspect(b"x"*(MAX_BYTES+1))
    def test_depth(self):
        with self.assertRaisesRegex(ValueError,"nesting"):inspect(b"<r>"*65+b"</r>"*65)
    def test_nodes(self):
        with self.assertRaisesRegex(ValueError,"elements"):inspect(b"<r>"+b"<c/>"*MAX_NODES+b"</r>")
    def test_attrs_limit(self):
        raw=b"<r "+b" ".join(f'a{i}="x"'.encode() for i in range(129))+b"/>"
        with self.assertRaisesRegex(ValueError,"attributes"):inspect(raw)
    def test_pretty(self):
        s=pretty(b'<r xmlns:x="urn:fixture"><x:c/><x:c/></r>')
        self.assertIn(b"\n  <x:c/>",s);self.assertEqual(inspect(s).report["element_count"],3)
    def test_pretty_rejects_dtd(self):
        with self.assertRaises(ValueError):pretty(b"<!DOCTYPE r><r/>")
    def test_new_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"new.xml";save_new(p,b"<r/>")
            with self.assertRaises(ValueError):save_new(p,b"<other/>")
            self.assertEqual(p.read_bytes(),b"<r/>")
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"original.xml";p.write_bytes(b"<r>FIXTURE_ONLY</r>")
            r=subprocess.run([sys.executable,"-m","xmlworkbench","--file",str(p)],capture_output=True)
            self.assertEqual(r.returncode,0);self.assertNotIn(b"FIXTURE_ONLY",r.stdout)
    def test_cli_pretty_requires_ack(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"original.xml";p.write_bytes(b"<r/>");q=Path(d)/"out.xml"
            r=subprocess.run([sys.executable,"-m","xmlworkbench","--file",str(p),"--pretty-copy",str(q)],capture_output=True)
            self.assertEqual(r.returncode,2);self.assertFalse(q.exists())
if __name__=="__main__":unittest.main()
