import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import dataslice as ds


class SliceTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.src=self.root/'source.csv';self.dest=self.root/'parts';self.script=Path(ds.__file__).resolve()
    def tearDown(self):self.tmp.cleanup()
    def rows(self,rows,encoding='utf-8',delimiter=','):
        with self.src.open('w',encoding=encoding,newline='') as f:csv.writer(f,delimiter=delimiter).writerows(rows)
        return self.src
    def read(self,path,delimiter=','):
        with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.reader(f,delimiter=delimiter))
    def split(self,options,**kw):return ds.split(self.src,self.dest,options,**kw)
    def assert_sizes(self,report):
        parts=report['parts'];self.assertEqual(sum((self.dest/p['filename']).stat().st_size for p in parts),report['total_bytes'])
        for p in parts:self.assertEqual((self.dest/p['filename']).stat().st_size,p['bytes'])
        self.assertEqual(json.loads((self.dest/'COMPLETE.json').read_text()),report)
    def test_logical_multiline_and_header_repetition(self):
        header=['id','text'];rows=[['1','line one\nline two'],['2','"quoted", value'],['3','last']];self.rows([header,*rows]);before=self.src.read_bytes();opts=ds.Options(rows_per_part=2,delimiter='comma');plan=ds.preview(self.src,opts);self.assertEqual(plan.report['part_count'],2);self.assertFalse(self.dest.exists());self.assertEqual(list(self.root.iterdir()),[self.src]);r=self.split(opts,expected=plan);files=[self.read(self.dest/p['filename']) for p in r['parts']];self.assertEqual(files,[[header,*rows[:2]],[header,rows[2]]]);self.assertEqual(self.src.read_bytes(),before);self.assert_sizes(r)
    def test_exact_byte_budget_includes_bom_and_repeated_header(self):
        header=['id','text'];rows=[['1','a'],['2','line\nnext'],['3','пример'],['4','last']];self.rows([header,*rows]);opts=ds.Options(rows_per_part=None,byte_budget=45,delimiter='comma');plan=ds.preview(self.src,opts);self.assertGreater(plan.report['part_count'],1);r=self.split(opts,expected=plan);self.assertTrue(all(p['bytes']<=45 for p in r['parts']));self.assert_sizes(r);collected=[]
        for p in r['parts']:
            path=self.dest/p['filename'];self.assertTrue(path.read_bytes().startswith(b'\xef\xbb\xbf'));v=self.read(path);self.assertEqual(v[0],header);collected.extend(v[1:])
        self.assertEqual(collected,rows)
    def test_ambiguous_multiline_delimiter_requires_explicit_choice(self):
        self.src.write_text('name;label,secret\nalice,"PRIVATE_ONE;part1\nPRIVATE_TWO;part2"\nbob,"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4"\n',encoding='utf-8')
        with self.assertRaisesRegex(ds.SliceError,'Multiple plausible'):ds.preview(self.src,ds.Options(rows_per_part=1))
        with self.assertRaises(ds.SliceError):self.split(ds.Options(rows_per_part=1))
        self.assertFalse(self.dest.exists())
        report=self.split(ds.Options(rows_per_part=1,delimiter='comma'))
        self.assertEqual(report['data_rows'],2)
        self.assertEqual(self.read(self.dest/'part-000001.csv')[1],['alice','PRIVATE_ONE;part1\nPRIVATE_TWO;part2'])
    def test_header_and_record_too_big_refused(self):
        self.rows([['header','title'],['1','very long value'*10]]);opts=ds.Options(rows_per_part=None,byte_budget=40,delimiter='comma')
        with self.assertRaises(ds.SliceError):self.split(opts)
        self.assertFalse(self.dest.exists());self.assertFalse(list(self.root.glob('.dataslice-*')))
    def test_bom_changes_size_exactly(self):
        self.rows([['a','b'],['x','y']]);a=ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma',bom=True));b=ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma',bom=False));self.assertEqual(a.report['total_bytes']-b.report['total_bytes'],3)
    def test_tsv_and_utf16_input(self):
        self.src=self.root/'source.tsv';self.rows([['имя','note'],['пример','a\tb\nc']],encoding='utf-16',delimiter='\t');opts=ds.Options(rows_per_part=1);r=self.split(opts);self.assertEqual(r['input_encoding'],'utf-16');self.assertEqual(r['output_delimiter'],'tab');self.assertEqual(self.read(self.dest/'part-000001.tsv','\t'),[['имя','note'],['пример','a\tb\nc']])
    def test_explicit_output_delimiter(self):
        self.rows([['a','b'],['x','y']]);r=self.split(ds.Options(rows_per_part=1,delimiter='comma',output_delimiter='tab'));self.assertEqual(r['parts'][0]['filename'],'part-000001.tsv');self.assertEqual(self.read(self.dest/'part-000001.tsv','\t'),[['a','b'],['x','y']])
    def test_legacy_requires_explicit_encoding(self):
        self.rows([['имя','число'],['пример','1']],encoding='cp1251');
        with self.assertRaises(ds.SliceError):ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma'))
        r=self.split(ds.Options(rows_per_part=1,encoding='cp1251',delimiter='comma'));self.assertEqual(r['input_encoding'],'cp1251')
    def test_formula_warning_preserves_values(self):
        rows=[['=header','b'],['=1+1','-2']];self.rows(rows);r=self.split(ds.Options(rows_per_part=1,delimiter='comma'));self.assertEqual(r['formula_like_source_cells'],3);self.assertEqual(r['formula_cells_escaped_in_output'],0);self.assertEqual(self.read(self.dest/'part-000001.csv'),rows)
    def test_formula_escape_explicit_and_repeated_header_count(self):
        self.rows([['=head','b'],['=1','x'],['-2','y']]);r=self.split(ds.Options(rows_per_part=1,delimiter='comma',escape_formulas=True));self.assertEqual(r['formula_like_source_cells'],3);self.assertEqual(r['formula_cells_escaped_in_output'],4);self.assertEqual(self.read(self.dest/'part-000002.csv'),[["'=head",'b'],["'-2",'y']])
    def test_ragged_rows_preserved(self):
        rows=[['a','b'],['short'],['long','x','y']];self.rows(rows);r=self.split(ds.Options(rows_per_part=3,delimiter='comma'));self.assertEqual(r['ragged_data_rows'],2);self.assertEqual(self.read(self.dest/'part-000001.csv'),rows)
    def test_header_only_one_part(self):
        self.rows([['a','b']]);r=self.split(ds.Options(rows_per_part=3,delimiter='comma'));self.assertEqual(r['part_count'],1);self.assertEqual(r['data_rows'],0);self.assertEqual(self.read(self.dest/'part-000001.csv'),[['a','b']])
    def test_no_header_preserves_first_record(self):
        rows=[['a','b'],['x','y'],['z','w']];self.rows(rows);r=self.split(ds.Options(rows_per_part=2,delimiter='comma',header=False));self.assertEqual(r['data_rows'],3);self.assertEqual(self.read(self.dest/'part-000002.csv'),[rows[2]])
    def test_empty_file_refused(self):
        self.src.write_bytes(b'')
        with self.assertRaises(ds.SliceError):self.split(ds.Options(rows_per_part=2,delimiter='comma'))
        self.assertFalse(self.dest.exists())
    def test_malformed_quoted_input_refused(self):
        self.src.write_text('a,b\n"unterminated,x\n')
        with self.assertRaises(ds.SliceError):self.split(ds.Options(rows_per_part=2,delimiter='comma'))
        self.assertFalse(self.dest.exists())
    def test_max_parts_and_rows(self):
        self.rows([['a','b'],['1','x'],['2','y'],['3','z']]);
        with self.assertRaises(ds.SliceError):ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma',max_parts=2))
        with self.assertRaises(ds.SliceError):ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma',max_rows=2))
    def test_max_total_output(self):
        self.rows([['a','b'],['1','x'],['2','y']]);
        with mock.patch('dataslice.MAX_TOTAL',20):
            with self.assertRaises(ds.SliceError):ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma'))
    def test_existing_directory_refused(self):
        self.rows([['a','b'],['x','y']]);self.dest.mkdir();p=self.dest/'keep.txt';p.write_text('keep')
        with self.assertRaises(ds.SliceError):self.split(ds.Options(rows_per_part=1,delimiter='comma'))
        self.assertEqual(p.read_text(),'keep');self.assertEqual(list(self.dest.iterdir()),[p])
    def test_preview_source_changed(self):
        self.rows([['a','b'],['x','y']]);opts=ds.Options(rows_per_part=1,delimiter='comma');p=ds.preview(self.src,opts);self.rows([['a','b'],['changed','y']]);
        with self.assertRaisesRegex(ds.SliceError,'changed'):self.split(opts,expected=p)
        self.assertFalse(self.dest.exists())
    def test_preview_digest_catches_same_size_change(self):
        self.rows([['a','b'],['x','y']]);opts=ds.Options(rows_per_part=1,delimiter='comma');p=ds.preview(self.src,opts);self.rows([['a','b'],['z','y']]);
        with mock.patch('dataslice.source_signature',return_value=p.signature):
            with self.assertRaisesRegex(ds.SliceError,'differ'):self.split(opts,expected=p)
        self.assertFalse(self.dest.exists())
    def test_cancel_before_split(self):
        self.rows([['a','b'],['x','y']]);event=threading.Event();event.set()
        with self.assertRaises(ds.Cancelled):self.split(ds.Options(rows_per_part=1,delimiter='comma'),cancel=event)
        self.assertFalse(self.dest.exists())
    def test_cancel_while_staging_cleanup(self):
        self.rows([['a','b'],['x','y'],['z','w']]);opts=ds.Options(rows_per_part=1,delimiter='comma');plan=ds.preview(self.src,opts);event=threading.Event()
        # Header is a record; callback threshold starts at 1 for no-header data.
        opts=ds.Options(rows_per_part=1,delimiter='comma',header=False);plan=ds.preview(self.src,opts)
        def progress(phase,n):
            if phase=='records':event.set()
        with self.assertRaises(ds.Cancelled):self.split(opts,expected=plan,cancel=event,progress=progress)
        self.assertFalse(self.dest.exists());self.assertFalse(list(self.root.glob('.dataslice-*')))
    def test_cancel_during_publication_removes_own_files(self):
        self.rows([['a','b'],['x','y'],['z','w']]);opts=ds.Options(rows_per_part=1,delimiter='comma');plan=ds.preview(self.src,opts);event=threading.Event()
        def progress(phase,n):
            if phase=='publish' and n==1:event.set()
        with self.assertRaises(ds.Cancelled):self.split(opts,expected=plan,cancel=event,progress=progress)
        self.assertFalse(self.dest.exists());self.assertFalse(list(self.root.glob('.dataslice-*')))
    def test_filesystem_without_hardlinks_fallback(self):
        self.rows([['a','b'],['x','y']]);
        with mock.patch('dataslice.os.link',side_effect=OSError('unsupported')):r=self.split(ds.Options(rows_per_part=1,delimiter='comma'))
        self.assert_sizes(r)
    def test_foreign_file_not_overwritten_or_removed(self):
        self.rows([['a','b'],['x','y']]);opts=ds.Options(rows_per_part=1,delimiter='comma')
        def foreign(src,dst):Path(dst).write_text('foreign');raise FileExistsError('race')
        with mock.patch('dataslice.os.link',side_effect=foreign):
            with self.assertRaises(ds.SliceError):self.split(opts)
        self.assertEqual((self.dest/'part-000001.csv').read_text(),'foreign');self.assertFalse((self.dest/'COMPLETE.json').exists())
    def test_no_private_values_in_report(self):
        self.rows([['private-header','b'],['private-value','test']]);r=ds.preview(self.src,ds.Options(rows_per_part=1,delimiter='comma')).report;s=json.dumps(r);self.assertNotIn('private-header',s);self.assertNotIn('private-value',s);self.assertNotIn(str(self.src),s)
    def test_real_cli_preview_and_split(self):
        self.rows([['a','b'],['x','y'],['z','w']]);common=['--file',str(self.src),'--rows','1','--delimiter','comma'];r=subprocess.run([sys.executable,str(self.script),'preview',*common],capture_output=True,text=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['part_count'],2);self.assertFalse(self.dest.exists());r=subprocess.run([sys.executable,str(self.script),'split',*common,'--output-dir',str(self.dest)],capture_output=True,text=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr);self.assert_sizes(json.loads(r.stdout))

try:import tkinter as tk;import gui
except ImportError:tk=gui=None

@unittest.skipIf(gui is None,'Tk not installed')
class GuiTest(unittest.TestCase):
    def test_real_native_preview_when_display_available(self):
        import time
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest('No native display: '+str(exc))
        try:
            with tempfile.TemporaryDirectory() as name:
                src=Path(name)/'input.csv';src.write_text('a,b\nx,y\nz,w\n');app=gui.App(root);app.source=src;app.amount.set('1');app.start_preview();deadline=time.monotonic()+15
                while time.monotonic()<deadline and app.plan is None:root.update();time.sleep(.02)
                self.assertEqual(app.plan.report['part_count'],2);app.worker.join(2)
        finally:root.destroy()

if __name__=='__main__':unittest.main()
