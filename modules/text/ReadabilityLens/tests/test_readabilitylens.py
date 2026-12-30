import json,subprocess,sys,tempfile,unittest,hashlib
from pathlib import Path
from readabilitylens import analyze,load_text,export_report,MAX_CHARS
ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/synthetic.txt"
class Tests(unittest.TestCase):
    def test_long_punctuation_run_is_bounded(self):
        # No whitespace after the punctuation; must not retry every suffix.
        code="from readabilitylens import analyze; assert analyze('!'*50000+'word').report['words']==1"
        subprocess.run([sys.executable,"-c",code],cwd=ROOT,check=True,timeout=3)
    def test_counts(self):
        r=analyze("One two. Three?\n\nFour five six!")
        self.assertEqual((r.report["words"],r.report["sentences"],r.report["paragraphs"]),(6,3,2));self.assertEqual(r.report["average_sentence_words"],2)
    def test_crlf_paragraphs(self):self.assertEqual(analyze("One.\r\n\r\nTwo.").report["paragraphs"],2)
    def test_single_crlf(self):self.assertEqual(analyze("One\r\nTwo").report["paragraphs"],1)
    def test_unicode(self):self.assertEqual(analyze("Привет мир! 42 кота.").report["words"],4)
    def test_empty(self):
        r=analyze("");self.assertEqual(r.report["words"],0);self.assertEqual(r.report["estimated_reading_seconds"],0)
    def test_wpm(self):self.assertEqual(analyze("word "*100,wpm=100).report["estimated_reading_seconds"],60)
    def test_highlight_long(self):
        text="A B C. D E.";r=analyze(text,long_at=3)
        self.assertEqual([(text[s.start:s.end],s.words) for s in r.long_sentences],[("A B C.",3)])
    def test_phrase_spans(self):
        text="Red Blue Green. Red BLUE green!";r=analyze(text)
        p=r.repeated[0];self.assertEqual(p.text,"red blue green");self.assertEqual(p.count,2);self.assertEqual([text[a:b] for a,b in p.spans],["Red Blue Green","Red BLUE green"])
    def test_no_cross_sentence_phrase(self):self.assertEqual(analyze("Red blue. Green Red. Blue Green.",phrase_size=3).report["repeated_phrase_types"],0)
    def test_english_opt_in(self):
        self.assertNotIn("flesch_reading_ease_approx",analyze("A cat sat.").report)
        r=analyze("A cat sat.",english_flesch=True);self.assertAlmostEqual(r.report["flesch_reading_ease_approx"],119.19,places=2)
    def test_mixed_flesch(self):self.assertIsNone(analyze("Привет мир.",english_flesch=True).report["flesch_reading_ease_approx"])
    def test_limits(self):
        for args in (("x"*(MAX_CHARS+1),),("a",0),("a",200,0),("a",200,25,9)):
            with self.assertRaises(ValueError):analyze(*args)
    def test_safe_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";r=analyze("Fictional private token. Fictional private token.")
            export_report(r,p);self.assertNotIn("fictional",p.read_text().lower());self.assertEqual(json.loads(p.read_text())["repeated_phrase_types"],1)
            with self.assertRaises(FileExistsError):export_report(r,p)
    def test_file_unchanged(self):
        before=hashlib.sha256(DEMO.read_bytes()).digest();r=analyze(load_text(DEMO));self.assertGreater(r.report["words"],10);self.assertEqual(hashlib.sha256(DEMO.read_bytes()).digest(),before)
    def test_cli(self):
        p=subprocess.run([sys.executable,"-m","readabilitylens","inspect","--stdin","--wpm","100"],input="Secret example only.",text=True,capture_output=True,check=True,cwd=ROOT)
        self.assertEqual(json.loads(p.stdout)["words"],3);self.assertNotIn("Secret",p.stdout)
if __name__=="__main__":unittest.main()
