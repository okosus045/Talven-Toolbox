import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from textlens.core import analyze,cleanup,Cleanup,load_text,from_bytes,save_report,save_cleaned
class TextLensTests(unittest.TestCase):
    def test_invisible_marks(self):
        text="a\u034fb\u3164"
        self.assertEqual(analyze(text)["character_categories"]["invisible-mark"],2)
        self.assertEqual(cleanup(text,Cleanup()),text)
    def test_controls(self):
        r=analyze("a\u200bb\u202ec\x00")
        self.assertEqual(r["character_categories"]["zero-width"],1)
        self.assertEqual(r["character_categories"]["bidi-control"],1)
        self.assertEqual(r["character_categories"]["control"],1)
        self.assertEqual(r["finding_codepoints"],3)
    def test_line_endings(self):
        r=analyze("a\r\nb\nc\rd\u0085e\u2028f\u2029g")
        self.assertEqual(r["line_endings"],{"CRLF":1,"LF":1,"CR":1,"NEL":1,"LS":1,"PS":1})
    def test_positions(self):
        r=analyze("abc\r\nde\u200b")
        self.assertEqual((r["findings"][0]["line"],r["findings"][0]["column"]),(2,3))
    def test_unicode_positions(self):
        r=analyze("a\u2028b\u200b")
        self.assertEqual((r["findings"][-1]["line"],r["findings"][-1]["column"]),(2,2))
    def test_mixed_token(self):
        r=analyze("hello мир pаypal")
        self.assertEqual(r["mixed_script_tokens"],1)
        self.assertEqual(r["mixed_token_positions"][0]["scripts"],["Cyrillic","Latin"])
    def test_multilingual_not_cross_token(self):
        self.assertEqual(analyze("hello мир")["mixed_script_tokens"],0)
    def test_han_japanese(self):
        r=analyze("日本かな")
        self.assertIn("Han",r["scripts"]);self.assertIn("Hiragana",r["scripts"])
    def test_nfc(self):
        r=analyze("Cafe\u0301")
        self.assertTrue(r["normalization"]["NFC"]["changes"])
        self.assertEqual(cleanup("Cafe\u0301",Cleanup(normalization="NFC")),"Café")
    def test_nfkc_explicit(self):
        text="① Ａ"
        r=analyze(text);self.assertFalse(r["normalization"]["NFC"]["changes"])
        self.assertTrue(r["normalization"]["NFKC"]["changes"])
        self.assertEqual(cleanup(text,Cleanup()),text)
        self.assertEqual(cleanup(text,Cleanup(normalization="NFKC")),"1 A")
    def test_meaningful_emoji_preserved(self):
        text="👩\u200d💻✈\ufe0f"
        self.assertEqual(cleanup(text,Cleanup()),text)
        self.assertEqual(analyze(text)["character_categories"]["variation-selector"],1)
        self.assertEqual(cleanup(text,Cleanup(remove_zero_width=True)),"👩💻✈\ufe0f")
    def test_cleanup_options(self):
        text="a\u200bb\u202e\x00\u00a0\r\n"
        self.assertEqual(cleanup(text,Cleanup(line_endings="lf",remove_bidi=True,remove_zero_width=True,remove_controls=True,normalize_nbsp=True)),"ab \n")
    def test_line_endings_cleanup(self):
        self.assertEqual(cleanup("a\rb\r\nc\nd",Cleanup(line_endings="crlf")),"a\r\nb\r\nc\r\nd")
    def test_tab_newline_preserved(self):
        self.assertEqual(cleanup("a\x01\t\nb\r",Cleanup(remove_controls=True)),"a\t\nb\r")
    def test_report_no_plaintext(self):
        r=analyze("PRIVATE TEST SENTENCE pаypal\u200b")
        payload=json.dumps(r)
        self.assertNotIn("PRIVATE TEST SENTENCE",payload)
        self.assertNotIn("pаypal",payload)
    def test_caps(self):
        r=analyze("\u200b"*350)
        self.assertEqual(r["finding_codepoints"],350)
        self.assertEqual(len(r["findings"]),300);self.assertTrue(r["findings_truncated"])
    def test_bom(self):
        text,meta=from_bytes(b"\xef\xbb\xbfHello")
        self.assertEqual(meta["input_bom"],"UTF-8")
        self.assertEqual(analyze(text,meta)["character_categories"]["bom-codepoint"],1)
    def test_utf16(self):
        text,meta=from_bytes("Привет".encode("utf-16"),"utf-16")
        self.assertEqual(text,"Привет");self.assertIn(meta["input_bom"],("UTF-16 LE","UTF-16 BE"))
    def test_bad_utf8(self):
        with self.assertRaises(UnicodeError):from_bytes(b"\xff")
    def test_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"original.txt";p.write_bytes(b"a\r\nb")
            text,meta=load_text(p)
            self.assertEqual(text,"a\r\nb")
            dst=Path(d)/"new.txt";save_cleaned(cleanup(text,Cleanup(line_endings="lf")),dst)
            self.assertEqual(dst.read_bytes(),b"a\nb")
            self.assertEqual(p.read_bytes(),b"a\r\nb")
            with self.assertRaises(FileExistsError):save_cleaned("new",dst)
    def test_cli_inspect(self):
        r=subprocess.run([sys.executable,"-m","textlens","inspect","--stdin","--json"],input="private\u200bmessage".encode(),cwd=Path(__file__).resolve().parents[1],capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr);data=json.loads(r.stdout)
        self.assertEqual(data["character_categories"]["zero-width"],1)
        self.assertNotIn(b"private",r.stdout)
    def test_cli_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"in.txt";p.write_text("x\u200by",encoding="utf-8");out=Path(d)/"out.txt"
            r=subprocess.run([sys.executable,"-m","textlens","clean",str(p),str(out),"--remove-zero-width"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(out.read_text(),"xy")
if __name__=="__main__":unittest.main()
