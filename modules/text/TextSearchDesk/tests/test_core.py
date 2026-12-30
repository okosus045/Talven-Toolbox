import codecs,json,os,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from textsearchdesk.core import *
class SearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def f(self,name,content):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(content if isinstance(content,bytes) else content.encode());return p
    def run_search(self,q='needle',**kw):return search(self.root,q,**kw)
    def test_literal_not_regex(self):
        self.f('one.txt','abc\n.*\nabc')
        self.assertEqual([m.line for m in self.run_search('.*').results],[2])
    def test_nested_and_line_numbers(self):
        self.f('data/file.md','blank\r\nneedle\r\nneedle x')
        self.assertEqual([(m.path,m.line) for m in self.run_search().results],[('data/file.md',2),('data/file.md',3)])
    def test_case_sensitive(self):
        self.f('a.txt','NEEDLE');self.assertEqual(len(self.run_search().results),0)
    def test_case_fold(self):
        self.f('a.txt','Straße');r=self.run_search('STRASSE',ignore_case=True,snippets=True)
        self.assertEqual(r.results[0].snippet,'Straße')
    def test_multiple_per_line_once(self):
        self.f('x.py','needle needle');self.assertEqual(len(self.run_search().results),1)
    def test_default_no_snippets(self):
        self.f('x.py','needle sensitive');self.assertIsNone(self.run_search().results[0].snippet)
    def test_preview_match_near_end(self):
        self.f('x.py','a'*1000+'needle'+'b'*1000);s=self.run_search(snippets=True).results[0].snippet
        self.assertIn('needle',s);self.assertLess(len(s),204);self.assertTrue(s.startswith('…'));self.assertTrue(s.endswith('…'))
    def test_secret_filename_excluded(self):
        for name in ['.env','api-key.json','credentials.json','passwords.txt','id_rsa.txt','token.cfg','secrets.yml','session.json','private.txt']:
            self.f(name,'needle')
        self.assertEqual(len(self.run_search().results),0);self.assertEqual(self.run_search().skip['excluded_name'],9)
    def test_secret_dir_excluded(self):
        for name in ['.git/x.txt','secrets/x.txt','node_modules/x.txt','venv/x.txt']:
            self.f(name,'needle')
        self.assertEqual(len(self.run_search().results),0)
    def test_extension_allowlist(self):
        self.f('a.pdf','needle');self.f('README','needle');self.assertEqual(self.run_search().results[0].path,'README')
    def test_utf8_bom(self):
        self.f('a.txt',codecs.BOM_UTF8+b'needle');self.assertEqual(len(self.run_search().results),1)
    def test_utf16_bom(self):
        self.f('a.txt','needle'.encode('utf-16'));self.assertEqual(len(self.run_search().results),1)
    def test_bad_encoding(self):
        self.f('a.txt',b'needle\xff');self.assertEqual(self.run_search().skip['unsupported_encoding_or_binary'],1)
    def test_binary_null(self):
        self.f('a.txt',b'needle\x00');self.assertEqual(self.run_search().skip['unsupported_encoding_or_binary'],1)
    def test_utf32_skipped(self):
        self.f('a.txt','needle'.encode('utf-32'));self.assertEqual(len(self.run_search().results),0)
    def test_large_file_skipped(self):
        self.f('a.txt','needle'*5);r=self.run_search(limits=Limits(file_bytes=10))
        self.assertEqual(r.skip['large_file'],1);self.assertEqual(r.bytes_read,0)
    def test_total_budget(self):
        self.f('a.txt','needle');self.f('b.txt','needle');r=self.run_search(limits=Limits(total_bytes=10))
        self.assertEqual(r.bytes_read,6);self.assertEqual(r.skip['remaining_budget'],1)
    def test_exact_budget_stop(self):
        self.f('a.txt','needle');self.f('b.txt','needle');r=self.run_search(limits=Limits(total_bytes=6))
        self.assertEqual(r.stop,'byte_limit');self.assertEqual(r.bytes_read,6)
    def test_rows(self):
        self.f('a.txt','needle\n'*4);r=self.run_search(limits=Limits(rows=2));self.assertEqual(r.stop,'row_limit');self.assertEqual(len(r.results),2)
    def test_entries(self):
        for i in range(3):self.f(f'{i}.txt','needle')
        r=self.run_search(limits=Limits(entries=1));self.assertEqual(r.stop,'entry_limit');self.assertEqual(r.entries_seen,1)
    def test_depth(self):
        self.f('a/b/c.txt','needle');r=self.run_search(limits=Limits(depth=1));self.assertEqual(r.skip['depth_limit'],1)
    def test_cancel_before_search(self):
        self.f('a.txt','needle');event=threading.Event();event.set();r=self.run_search(cancel=event)
        self.assertEqual(r.stop,'cancelled');self.assertEqual(r.bytes_read,0)
    @unittest.skipUnless(hasattr(os,'symlink'),'symlink not available')
    def test_symlink_skips(self):
        original=self.f('real.txt','needle')
        try:os.symlink(original,self.root/'link.txt')
        except OSError:self.skipTest('symlink denied')
        r=self.run_search();self.assertEqual([m.path for m in r.results],['real.txt']);self.assertEqual(r.skip['link_or_special'],1)
    def test_hardlink_skips(self):
        original=self.f('real.txt','needle')
        try:os.link(original,self.root/'alias.txt')
        except OSError:self.skipTest('hardlink denied')
        r=self.run_search();self.assertEqual(len(r.results),0);self.assertEqual(r.skip['link_or_special'],2)
    def test_root_symlink_rejected(self):
        self.f('real/a.txt','needle')
        try:os.symlink(self.root/'real',self.root/'link',target_is_directory=True)
        except OSError:self.skipTest('symlink denied')
        with self.assertRaises(ValueError):search(self.root/'link','needle')
    def test_mock_windows_reparse(self):
        class Fake:st_mode=stat.S_IFDIR;st_file_attributes=0x400
        self.assertTrue(linked(Fake()))
    def test_bad_query(self):
        for q in ('','a\nb','x\x00','a'*257):
            with self.assertRaises(ValueError):self.run_search(q)
    def test_bad_limits(self):
        with self.assertRaises(ValueError):self.run_search(limits=Limits(rows=5001))
    def test_metadata_omits_secret_text(self):
        self.f('a.txt','needle secret abc');r=self.run_search(snippets=True);v=json.dumps(r.metadata())
        self.assertNotIn('needle',v);self.assertNotIn('secret abc',v);self.assertNotIn(str(self.root),v);self.assertIn('a.txt',v)
    def test_exclusive_export(self):
        self.f('a.txt','needle');r=self.run_search();dest=self.root/'report.json';export_new(r,dest)
        with self.assertRaises(FileExistsError):export_new(r,dest)
        self.assertEqual(json.loads(dest.read_text())['matches'],[{'path':'a.txt','line':1}])
    def test_control_display_escaped(self):
        self.f('x.txt','needle\x1b[31m');r=self.run_search(snippets=True)
        self.assertNotIn('\x1b',r.results[0].snippet);self.assertIn('\\u001b',r.results[0].snippet)
    def test_original_file_untouched(self):
        p=self.f('a.txt','needle');b=p.read_bytes();self.run_search();self.assertEqual(p.read_bytes(),b)
if __name__=='__main__':unittest.main()
