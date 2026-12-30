import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import renameplan as rp


class NameTests(unittest.TestCase):
    def errors(self,name):return {x['code'] for x in rp.check_name(name) if x['severity']=='error'}
    def test_windows_reserved(self):
        for name in ('CON','con.txt','AUX.txt','NUL.bin','COM1.txt','LPT9','COM¹.txt','CONOUT$.dat'):
            self.assertIn('reserved-windows-name',self.errors(name),name)
        self.assertNotIn('reserved-windows-name',self.errors('COM10.txt'))
    def test_invalid_chars_and_trailing(self):
        for name in ('x:y','x?y','x/y','x\\y','x\x01y'):
            self.assertIn('invalid-windows-character',self.errors(name))
        for name in ('x.','x '):self.assertIn('trailing-space-dot',self.errors(name))
    def test_component_limits(self):
        self.assertIn('windows-component-length',self.errors('a'*256));self.assertIn('unix-component-length',self.errors('Я'*128))
    def test_canonical_unicode(self):self.assertEqual(rp.canonical_name('CAFÉ.txt'),rp.canonical_name('Cafe\u0301.TXT'))
    def test_safe_patterns(self):
        for value in ('{n:03d}{ext}','{stem}-{date}{ext}','{{sample}}-{n}'):
            rp.validate_pattern(value)
        for unsafe in ('{name.__class__}','{name!r}','{n:999999d}','{unknown}','{n:{name}}','{bad'):
            with self.assertRaises(ValueError):rp.validate_pattern(unsafe)
    def test_valid_date(self):
        self.assertEqual(rp.validate_date('2024-02-29'),'2024-02-29')
        for d in ('2026-02-29','2026-1-2','not-date'):
            with self.assertRaises(ValueError):rp.validate_date(d)
    def test_slug_unicode(self):self.assertEqual(rp.clean_stem('  Мой файл_2026! ','slug'),'мой-файл-2026')
    def test_normalize_stem(self):self.assertEqual(rp.clean_stem('  A\u0301 :  name. ','normalize'),'Á _ name')


class PlanTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.base=Path(self.temp.name);self.root=self.base/'files';self.root.mkdir();self.script=Path(rp.__file__).resolve()
    def tearDown(self):self.temp.cleanup()
    def add(self,name,content=b'data'):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content);return p
    def plan(self,**params):return rp.make_plan(self.root,**params)
    def cli(self,*args):return subprocess.run([sys.executable,str(self.script),'--folder',str(self.root),*map(str,args)],capture_output=True,text=True,timeout=15)
    def test_actual_slug_preview_no_mutation(self):
        p=self.add('My File.txt',b'original');before=p.stat().st_mtime_ns;r=self.plan(mode='slug');self.assertEqual(r['rows'][0]['proposed'],'my-file.txt');self.assertEqual(r['rows'][0]['status'],'ready');self.assertTrue(r['preview_only']);self.assertEqual(r['reverse_preview'],[{'original':'my-file.txt','proposed':'My File.txt'}]);self.assertEqual(p.read_bytes(),b'original');self.assertEqual(p.stat().st_mtime_ns,before);self.assertFalse((self.root/'my-file.txt').exists())
    def test_file_contents_never_opened(self):
        self.add('example.txt')
        with mock.patch('pathlib.Path.open',side_effect=AssertionError('unexpected content read')):self.assertEqual(len(self.plan()['rows']),1)
    def test_existing_directory_blocks(self):
        self.add('My File.txt');(self.root/'my-file.txt').mkdir();r=self.plan(mode='slug');self.assertEqual(r['rows'][0]['status'],'blocked');self.assertTrue(any(x['code']=='existing-destination' for x in r['rows'][0]['issues']));self.assertFalse(r['reverse_preview'])
    def test_multiple_planned_collision(self):
        self.add('My File.txt');self.add('My_File.txt');r=self.plan(mode='slug');self.assertEqual(r['counts'],{'blocked':2});self.assertTrue(all(any(x['code']=='planned-collision' for x in row['issues']) for row in r['rows']))
    def test_case_only_warning(self):
        self.add('Holiday.JPG');r=self.plan(mode='lowercase');row=r['rows'][0];self.assertEqual(row['proposed'],'holiday.JPG');self.assertEqual(row['status'],'warning');self.assertTrue(any(x['code']=='spelling-only' for x in row['issues']));self.assertTrue(r['collision_free_preview'])
    def test_nfc_collision(self):
        a=self.add('Café.txt');b=self.add('Cafe\u0301.txt')
        if len(list(self.root.iterdir()))!=2:self.skipTest('Filesystem folds Unicode names')
        r=self.plan();self.assertEqual(r['counts'],{'blocked':2});self.assertFalse(r['collision_free_preview'])
    def test_existing_unselected_collision(self):
        self.add('A file.txt');self.add('a-file.txt');r=self.plan(mode='slug',match='A*');self.assertEqual(len(r['rows']),1);self.assertEqual(r['rows'][0]['status'],'blocked')
    def test_parent_case_collision_if_filesystem_allows(self):
        self.add('A/x.txt');self.add('a/y.txt')
        if len(list(self.root.iterdir()))!=2:self.skipTest('Filesystem case-insensitive')
        r=self.plan(recursive=True);self.assertTrue(all(any(x['code']=='parent-collision' for x in row['issues']) for row in r['rows']))
    def test_date_number_and_stable_order(self):
        self.add('Z.jpg');self.add('A.jpg');r=self.plan(mode='date-number',forced_date='2024-02-29',start=8);self.assertEqual([x['proposed'] for x in r['rows']],['2024-02-29-008.jpg','2024-02-29-009.jpg'])
    def test_utc_mtime_date(self):
        p=self.add('file.txt');os.utime(p,(0,0));r=self.plan(mode='pattern',pattern='{date}-{stem}{ext}');self.assertEqual(r['rows'][0]['proposed'],'1970-01-01-file.txt')
    def test_invalid_destination_format(self):
        self.add('x.txt');r=self.plan(mode='pattern',pattern='../x{ext}');self.assertEqual(r['rows'][0]['status'],'blocked');self.assertFalse(r['reverse_preview']);self.assertFalse((self.base/'x.txt').exists())
    def test_reserved_template_detected(self):
        self.add('x.txt');r=self.plan(mode='pattern',pattern='CON{ext}');self.assertIn('reserved-windows-name',[x['code'] for x in r['rows'][0]['issues']])
    def test_hidden_and_recursive_scope(self):
        self.add('.hidden');self.add('visible.txt');self.add('sub/nested.txt');self.add('.git/config')
        self.assertEqual([r['original'] for r in self.plan()['rows']],['visible.txt'])
        self.assertEqual(set(r['original'] for r in self.plan(recursive=True)['rows']),{'visible.txt','sub/nested.txt'})
        self.assertEqual(len(self.plan(recursive=True,include_hidden=True)['rows']),4)
    def test_symlink_not_followed_but_destination_occupied(self):
        outside=self.base/'outside';outside.write_bytes(b'private');self.add('My File.txt')
        try:(self.root/'my-file.txt').symlink_to(outside)
        except OSError:self.skipTest('Host cannot create symlinks')
        r=self.plan(mode='slug');self.assertEqual(len(r['rows']),1);self.assertEqual(r['rows'][0]['status'],'blocked');self.assertEqual(outside.read_bytes(),b'private')
    def test_max_entries_fail_closed(self):
        self.add('a');self.add('b');r=self.plan(limit=1);self.assertFalse(r['collision_free_preview']);self.assertTrue(any(x['code']=='entry-limit' for x in r['global_issues']))
    def test_cancellation(self):
        event=threading.Event();event.set()
        with self.assertRaises(rp.Cancelled):self.plan(cancel=event)
    def test_empty_never_collision_free(self):self.assertFalse(self.plan()['collision_free_preview'])
    def test_cli_export_and_reverse(self):
        self.add('A File.txt');output=self.base/'preview.json';r=self.cli('--mode','slug','--report',output);self.assertEqual(r.returncode,0,r.stderr);data=json.loads(output.read_text());self.assertNotIn(str(self.root),output.read_text());self.assertEqual(data['rows'][0]['original'],'A File.txt');self.assertEqual(data['reverse_preview'][0]['original'],'a-file.txt')
    def test_report_not_inside_or_overwrite(self):
        self.add('file.txt');p=self.root/'report.json';self.assertEqual(self.cli('--report',p).returncode,2);self.assertFalse(p.exists());p=self.base/'exists.json';p.write_text('keep');self.assertEqual(self.cli('--report',p).returncode,2);self.assertEqual(p.read_text(),'keep')
    def test_cli_blocked_exit(self):
        self.add('a.txt');self.assertEqual(self.cli('--mode','pattern','--pattern','NUL{ext}').returncode,1)

try:import tkinter as tk;import gui
except ImportError:tk=gui=None

@unittest.skipIf(gui is None,'Tk not installed')
class GuiTest(unittest.TestCase):
    def test_real_gui_preview_when_display_available(self):
        import time
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest('No native display: '+str(e))
        try:
            with tempfile.TemporaryDirectory() as name:
                base=Path(name);(base/'My File.txt').write_bytes(b'data');app=gui.App(root);app.folder.set(name);app.mode.set('slug');app.start();deadline=time.monotonic()+10
                while time.monotonic()<deadline and app.report is None:root.update();time.sleep(.02)
                self.assertEqual(app.report['rows'][0]['proposed'],'my-file.txt');self.assertTrue((base/'My File.txt').exists());app.worker.join(2)
        finally:root.destroy()

if __name__=='__main__':unittest.main()
