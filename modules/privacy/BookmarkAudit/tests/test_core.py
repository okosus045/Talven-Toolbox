import json,tempfile,threading,unittest,os
from pathlib import Path
from unittest.mock import patch
from bookmarkaudit.core import *
def html(body):
    return ('<!DOCTYPE NETSCAPE-Bookmark-file-1>\n<DL><p>'+body+'</DL><p>').encode()
class URLTests(unittest.TestCase):
    def key(self,u):return analyze_url(u)[1]
    def test_scheme_host_default_port(self):self.assertEqual(self.key('HTTPS://EXAMPLE.COM:443'),self.key('https://example.com/'))
    def test_http_default_port(self):self.assertEqual(self.key('http://example.com:80/'),self.key('http://example.com/'))
    def test_scheme_different(self):self.assertNotEqual(self.key('https://example.com/'),self.key('http://example.com/'))
    def test_path_preserved(self):self.assertNotEqual(self.key('https://example.com/a'),self.key('https://example.com/a/'))
    def test_query_order(self):self.assertNotEqual(self.key('https://example.com/?a=1&b=2'),self.key('https://example.com/?b=2&a=1'))
    def test_fragment_preserved(self):self.assertNotEqual(self.key('https://example.com/#one'),self.key('https://example.com/#two'))
    def test_empty_query_distinct(self):self.assertNotEqual(self.key('https://example.com/?'),self.key('https://example.com/'))
    def test_percent_not_normalized(self):self.assertNotEqual(self.key('https://example.com/%61'),self.key('https://example.com/a'))
    def test_trailing_dot_preserved(self):self.assertNotEqual(self.key('https://example.com./'),self.key('https://example.com/'))
    def test_userinfo_hint(self):self.assertIn('userinfo_present',analyze_url('https://name@example.com/')[0])
    def test_punycode_hint(self):self.assertIn('punycode_hostname',analyze_url('https://xn--example.test/')[0])
    def test_unicode_not_idna_collapsed(self):self.assertIn('non_ascii_hostname',analyze_url('https://é.test/')[0]);self.assertNotEqual(self.key('https://é.test/'),self.key('https://xn--9ca.test/'))
    def test_plain_http_hint(self):self.assertIn('http_plaintext_scheme',analyze_url('http://example.com')[0])
    def test_nonhttp(self):self.assertEqual(analyze_url('javascript:alert(1)'),(('non_http_scheme',),None))
    def test_relative(self):self.assertEqual(analyze_url('/file'),(('relative_or_missing_scheme',),None))
    def test_whitespace(self):self.assertIn('whitespace_or_control',analyze_url('https://example.com/a\tb')[0]);self.assertIsNone(self.key('https://example.com/a\tb'))
    def test_bad_port(self):self.assertIn('malformed_url',analyze_url('https://example.com:xxxx')[0])
    def test_ipv6(self):self.assertEqual(self.key('https://[2001:db8::1]:443/'),self.key('https://[2001:db8::1]/'))
    def test_malformed_bracket_suffix(self):self.assertIsNone(self.key('https://[2001:db8::1]junk/'))
    def test_backslash(self):self.assertIsNone(self.key('https://example.com\\abc/'))
class ParserTests(unittest.TestCase):
    def test_netscape_required(self):
        with self.assertRaises(ValueError):audit_bytes(b'<html><a href="https://example.com">x</a></html>')
    def test_nested_folders(self):
        r=audit_bytes(html('<DT><H3>Top</H3><DL><p><DT><H3>Nested</H3><DL><p><DT><A HREF="https://example.com">T</A></DL></DL>'))
        self.assertEqual(r.folder_count,2);self.assertEqual(r.deepest_folder,2);self.assertEqual(r.bookmarks[0].folders,('Top','Nested'))
    def test_entities(self):
        r=audit_bytes(html('<DT><A HREF="https://example.com/?a=1&amp;b=2">A &amp; B</A>'))
        self.assertEqual(r.bookmarks[0].title,'A & B');self.assertIn('&b=2',r.bookmarks[0].url)
    def test_case_tags(self):self.assertEqual(len(audit_bytes(html('<a href="https://example.com">x</a>')).bookmarks),1)
    def test_ignore_script(self):
        r=audit_bytes(html('<script><a href="https://example.com">x</a></script><a href="https://example.org">y</a>'))
        self.assertEqual(len(r.bookmarks),1);self.assertEqual(r.bookmarks[0].title,'y')
    def test_ignore_template(self):
        r=audit_bytes(html('<template><a href="https://example.com">x</a></template>'));self.assertEqual(len(r.bookmarks),0)
    def test_missing_href(self):
        r=audit_bytes(html('<A>title</A>'));self.assertEqual(r.skipped['missing_or_oversized_href'],1);self.assertEqual(r.status,'partial')
    def test_duplicate_href_attributes(self):
        r=audit_bytes(html('<A HREF="https://one.test" HREF="https://two.test">title</A>'));self.assertEqual(len(r.bookmarks),0)
    def test_oversized_title(self):
        r=audit_bytes(html('<A HREF="https://example.com">'+('x'*(MAX_TITLE+1))+'</A>'));self.assertEqual(len(r.bookmarks[0].title),MAX_TITLE);self.assertEqual(r.status,'partial')
    def test_oversized_url(self):
        r=audit_bytes(html('<A HREF="https://example.com/'+('x'*MAX_URL)+'">x</A>'));self.assertEqual(len(r.bookmarks),0)
    def test_duplicate_counts(self):
        r=audit_bytes(html('<A HREF="https://EXAMPLE.com:443">Same</A><A HREF="https://example.com/">Same</A><A HREF="https://example.org/">Other</A>'))
        d=r.report();self.assertEqual(d['duplicate_group_sizes'],[2]);self.assertEqual(d['duplicate_url_extra_rows'],1);self.assertEqual(d['duplicate_title_groups'],1)
    def test_redacted_no_urls_paths_titles(self):
        r=audit_bytes(html('<H3>PrivateFolder</H3><DL><A HREF="https://example.test/secret?token=abc">PrivateTitle</A></DL>'))
        s=json.dumps(r.report())
        for secret in ('PrivateFolder','example.test','token=abc','PrivateTitle'):self.assertNotIn(secret,s)
    def test_row_limit(self):
        with patch('bookmarkaudit.core.MAX_ROWS',1):
            r=audit_bytes(html('<A HREF="https://example.test">a</A><A HREF="https://example.org">b</A>'))
        self.assertEqual(r.status,'row_limit');self.assertEqual(len(r.bookmarks),1)
    def test_depth_limit(self):
        with patch('bookmarkaudit.core.MAX_DEPTH',2):r=audit_bytes(html('<DL><DL></DL></DL>'))
        self.assertEqual(r.status,'depth_limit')
    def test_cancel(self):
        e=threading.Event();e.set();r=audit_bytes(html('<A HREF="https://example.test">a</A>'),e);self.assertEqual(r.status,'cancelled')
    def test_bad_encoding(self):
        with self.assertRaises(ValueError):audit_bytes(b'\xff')
    def test_control_escaping(self):self.assertNotIn('\x1b',terminal_text('a\x1b[31m'))
    def test_file_cap(self):
        with patch('bookmarkaudit.core.MAX_FILE',4):
            with self.assertRaises(ValueError):audit_bytes(b'12345')
    def test_new_only_export(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'report.json';r=audit_bytes(html('<A HREF="https://example.test">a</A>'));export_new(r,p)
            self.assertEqual(json.loads(p.read_text())['bookmark_count'],1)
            with self.assertRaises(FileExistsError):export_new(r,p)
    def test_file_read(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'demo.html';p.write_bytes(html('<A HREF="https://example.test">a</A>'))
            self.assertEqual(len(audit_file(p).bookmarks),1)
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'demo.html';p.write_bytes(html(''));link=Path(td)/'link.html'
            try:os.symlink(p,link)
            except OSError:self.skipTest('links unavailable')
            with self.assertRaises(ValueError):audit_file(link)
if __name__=='__main__':unittest.main()
