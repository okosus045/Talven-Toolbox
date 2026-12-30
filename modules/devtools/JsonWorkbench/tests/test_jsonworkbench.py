import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import jsonworkbench as jw


class ParseTests(unittest.TestCase):
    def test_valid_nested_exact_number_format(self):
        text='{"x":[1.2300, -0, 1e+999, true, null, "тест"], "y":{}}';d=jw.parse_text(text);self.assertTrue(d.report['valid']);compact=jw.format_document(d,'compact');self.assertIn('1.2300',compact);self.assertIn('-0',compact);self.assertIn('1e+999',compact);self.assertTrue(jw.parse_text(compact).report['valid'])
    def test_duplicate_keys_same_object_only(self):
        d=jw.parse_text('{"a":1,"a":2,"b":{"a":3}}');self.assertTrue(d.report['syntax_valid']);self.assertFalse(d.report['valid']);self.assertEqual(d.report['duplicate_keys'],1);issue=d.report['issues'][0];self.assertEqual(issue['code'],'duplicate-key');self.assertEqual(issue['first_occurrence']['column'],2);self.assertEqual(issue['column'],8)
    def test_escaped_duplicate_keys(self):self.assertEqual(jw.parse_text('{"a":1,"\\u0061":2}').report['duplicate_keys'],1)
    def test_separate_objects_not_duplicates(self):self.assertTrue(jw.parse_text('[{"x":1},{"x":2}]').report['valid'])
    def test_syntax_location_crlf(self):
        d=jw.parse_text('{\r\n  "x" 1\r\n}');self.assertFalse(d.report['syntax_valid']);r=d.report['issues'][0];self.assertEqual((r['line'],r['column']),(2,7));self.assertEqual(r['code'],'expected-colon')
    def test_invalid_syntax_cases(self):
        for text in ('{"a":1,}','[1,]','NaN','Infinity','01','true false','"bad\\q"','"literal\nline"','//comment\n1','[', ''):
            self.assertFalse(jw.parse_text(text).report['valid'],repr(text))
    def test_string_surrogate_escaped(self):
        d=jw.parse_text('"\\ud800"');self.assertTrue(d.report['valid']);self.assertEqual(jw.format_document(d,'compact'),'"\\ud800"')
    def test_depth_limit_indeterminate(self):
        d=jw.parse_text('['*130+'0'+']'*130);self.assertFalse(d.report['complete']);self.assertIsNone(d.report['syntax_valid']);self.assertEqual(d.report['issues'][-1]['code'],'depth-limit')
    def test_node_limit(self):
        with mock.patch('jsonworkbench.MAX_NODES',2):d=jw.parse_text('[1,2]')
        self.assertFalse(d.report['complete']);self.assertEqual(d.report['issues'][0]['code'],'node-limit')
    def test_number_limit(self):
        d=jw.parse_text('1'*257);self.assertFalse(d.report['complete']);self.assertEqual(d.report['issues'][0]['code'],'number-limit')
    def test_format_output_limit(self):
        d=jw.parse_text('{"a":"b"}')
        with mock.patch('jsonworkbench.MAX_FORMAT',4):
            with self.assertRaises(jw.WorkbenchError):jw.format_document(d)
    def test_duplicate_format_refused(self):
        with self.assertRaises(jw.WorkbenchError):jw.format_document(jw.parse_text('{"x":1,"x":2}'))
    def test_default_report_no_private_values_or_keys(self):
        d=jw.parse_text('{"private-key-demo":"private-value-demo","private-key-demo":"other-secret"}');r=json.dumps(d.report)
        for value in ('private-key-demo','private-value-demo','other-secret'):self.assertNotIn(value,r)
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(jw.Cancelled):jw.parse_text('[1,2]',e)
        with self.assertRaises(jw.Cancelled):jw.format_document(jw.parse_text('[1]'),cancel=e)


class FileTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.src=self.root/'source.json';self.schema=self.root/'schema.json';self.script=Path(jw.__file__).resolve()
    def tearDown(self):self.tmp.cleanup()
    def text(self,text,encoding='utf-8'):self.src.write_bytes(text.encode(encoding));return self.src
    def cli(self,mode,*args):return subprocess.run([sys.executable,str(self.script),mode,'--file',str(self.src),*map(str,args)],capture_output=True,text=True,timeout=20)
    def test_bom_encodings(self):
        for enc in ('utf-8-sig','utf-16','utf-32'):
            self.text('{"имя":"пример"}',enc);d=jw.parse_file(self.src);self.assertTrue(d.report['valid']);self.assertEqual(d.report['input_encoding'],enc)
    def test_invalid_encoding(self):
        self.src.write_bytes(b'\xffx')
        with self.assertRaises(jw.WorkbenchError):jw.parse_file(self.src)
    def test_input_size_bound(self):
        self.text('null')
        with mock.patch('jsonworkbench.MAX_BYTES',1):
            with self.assertRaises(jw.WorkbenchError):jw.parse_file(self.src)
    def test_cli_check_redacted_location(self):
        self.text('{"private-key":"private-value","private-key":2}');r=self.cli('check','--json');self.assertEqual(r.returncode,1);self.assertEqual(json.loads(r.stdout)['duplicate_keys'],1);self.assertNotIn('private-key',r.stdout);self.assertNotIn('private-value',r.stdout)
    def test_cli_format_export_new_only(self):
        self.text('{"x":1e+500,"y":"demo"}');before=self.src.read_bytes();dest=self.root/'new.json';r=self.cli('format','--style','compact','--output',dest);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(dest.read_text(),'{"x":1e+500,"y":"demo"}');self.assertEqual(self.src.read_bytes(),before);self.assertEqual(self.cli('format','--output',dest).returncode,2);self.assertEqual(self.cli('format','--output',self.src).returncode,2);self.assertEqual(self.src.read_bytes(),before)
    def test_cli_duplicate_format_never_writes(self):
        self.text('{"x":1,"x":2}');dest=self.root/'new.json';self.assertEqual(self.cli('format','--output',dest).returncode,2);self.assertFalse(dest.exists())
    def test_schema_worker_timeout(self):
        self.text('1');self.schema.write_text('{}')
        with mock.patch('jsonworkbench.subprocess.Popen') as popen:
            proc=popen.return_value;proc.poll.return_value=None
            with self.assertRaisesRegex(jw.WorkbenchError,'timed out'):jw.run_schema(self.src,self.schema,timeout=0)
            proc.kill.assert_called_once()
    def test_schema_worker_cancel_before_launch(self):
        self.text('1');self.schema.write_text('{}');e=threading.Event();e.set()
        with self.assertRaises(jw.Cancelled):jw.run_schema(self.src,self.schema,e)


class PolicyTests(unittest.TestCase):
    def test_external_refs_blocked_before_engine(self):
        for ref in ('https://example.test/schema','file:///tmp/schema.json','../other.json','urn:example:schema'):
            with mock.patch('urllib.request.urlopen',side_effect=AssertionError('network prohibited')):
                r=jw.schema_check(jw.parse_text('1'),jw.parse_text(json.dumps({'$ref':ref})))
            self.assertEqual(r['status'],'policy-blocked');self.assertNotIn(ref,json.dumps(r))
    def test_dynamic_remote_blocked(self):
        r=jw.schema_check(jw.parse_text('1'),jw.parse_text('{"$dynamicRef":"https://example.test/other"}'));self.assertEqual(r['status'],'policy-blocked')
    def test_unknown_dialect_blocked(self):
        r=jw.schema_check(jw.parse_text('1'),jw.parse_text('{"$schema":"https://example.test/custom"}'));self.assertEqual(r['status'],'policy-blocked')
    def test_duplicate_schema_refused(self):
        r=jw.schema_check(jw.parse_text('1'),jw.parse_text('{"type":"number","type":"string"}'));self.assertEqual(r['status'],'schema-invalid')
    def test_missing_optional_dependency(self):
        with mock.patch.dict(sys.modules,{'jsonschema':None}):r=jw.schema_check(jw.parse_text('1'),jw.parse_text('{}'))
        self.assertEqual(r['status'],'unavailable')


@unittest.skipUnless(importlib.util.find_spec('jsonschema') and importlib.util.find_spec('referencing'),'Optional schema dependency unavailable')
class SchemaTests(unittest.TestCase):
    def validate(self,instance,schema):return jw.schema_check(jw.parse_text(instance),jw.parse_text(schema))
    def test_local_ref_valid(self):self.assertTrue(self.validate('1','{"$ref":"#/$defs/value","$defs":{"value":{"type":"integer"}}}')['valid'])
    def test_schema_violation_location_and_privacy(self):
        r=self.validate('{\n "private-key":"private-value"\n}','{"type":"object","properties":{"private-key":{"type":"integer"}}}');self.assertEqual(r['status'],'violations');self.assertEqual(r['issues'][0]['line'],2);self.assertEqual(r['issues'][0]['keyword'],'type');self.assertNotIn('private-value',json.dumps(r));self.assertNotIn('private-key',json.dumps(r))
    def test_exact_decimal_and_integral(self):
        self.assertTrue(self.validate('1.5','{"multipleOf":0.5}')['valid']);self.assertTrue(self.validate('2.0','{"type":"integer"}')['valid'])
    def test_invalid_schema_redacted(self):
        r=self.validate('1','{"type":"PRIVATE-UNSUPPORTED"}');self.assertEqual(r['status'],'schema-invalid');self.assertNotIn('PRIVATE-UNSUPPORTED',json.dumps(r))
    def test_unresolved_local_ref_unknown(self):self.assertEqual(self.validate('1','{"$ref":"#/absent"}')['status'],'validation-unavailable')
    def test_actual_schema_cli_worker(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);src=root/'sample.json';sch=root/'schema.json';src.write_text('1');sch.write_text('{"type":"integer"}');r=subprocess.run([sys.executable,str(Path(jw.__file__).resolve()),'check','--file',str(src),'--schema',str(sch),'--json'],capture_output=True,text=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout)['schema']['valid']);sch.write_text('{"$ref":"https://example.test/remote"}');r=subprocess.run([sys.executable,str(Path(jw.__file__).resolve()),'check','--file',str(src),'--schema',str(sch),'--json'],capture_output=True,text=True,timeout=20);self.assertEqual(r.returncode,1);self.assertEqual(json.loads(r.stdout)['schema']['status'],'policy-blocked')

try:import tkinter as tk;import gui
except ImportError:tk=gui=None

@unittest.skipIf(gui is None,'Tk not installed')
class GuiTest(unittest.TestCase):
    def test_real_native_tree_when_display_available(self):
        import time
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest('No native display: '+str(exc))
        try:
            with tempfile.TemporaryDirectory() as name:
                path=Path(name)/'input.json';path.write_text('{"x":"private-value"}');app=gui.App(root);app.source=path;app.start_parse();deadline=time.monotonic()+15
                while time.monotonic()<deadline and app.doc is None:root.update();time.sleep(.02)
                self.assertTrue(app.doc.report['valid']);self.assertNotIn('private-value',app.node_value.get('1.0','end'));app.worker.join(2)
        finally:root.destroy()

if __name__=='__main__':unittest.main()
