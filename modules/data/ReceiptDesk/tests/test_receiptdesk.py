import csv, hashlib, json, shutil, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from PIL import Image
from receiptdesk import candidates, image_from, ocr, reviewed, Row, export, MAX_TEXT
ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/synthetic-receipt.png"
class Tests(unittest.TestCase):
    def test_candidate_date(self): self.assertEqual([x.value for x in candidates("Date 2026-01-15")],["2026-01-15"])
    def test_ambiguous_date(self): self.assertEqual({x.value for x in candidates("05/06/2026")},{"2026-06-05","2026-05-06"})
    def test_impossible_date(self): self.assertEqual(candidates("2026-02-31"),[])
    def test_no_century_guess(self): self.assertEqual(candidates("05/06/26"),[])
    def test_totals(self):
        actual=[x.value for x in candidates("Subtotal 20.00\nTax 1.00\nGrand total 21.00 USD\nDiscount total 2.00") if x.kind=="total"]
        self.assertEqual(actual,["21.00"])
    def test_multiple_amounts_not_guessed(self): self.assertFalse(any(x.kind=="total" for x in candidates("TOTAL 1 234.50")))
    def test_ambiguous_symbol(self):self.assertIn("$ (ambiguous)",[x.value for x in candidates("Total $12.30")])
    def test_ru(self):self.assertIn("21.50",[x.value for x in candidates("Итого 21,50 ₽")]); self.assertIn("RUB",[x.value for x in candidates("Итого 21,50 ₽")])
    def test_validation(self):
        for inputs in [("2026-02-31","1.00","USD"),("2026-01-01","=1+1","USD"),("2026-01-01","NaN","USD"),("2026-01-01","1.00","$"),("2026-01-01","-1.00","USD")]:
            with self.assertRaises(ValueError):reviewed(*inputs)
        self.assertEqual(reviewed("2026-01-01","1","USD").total,"1.00")
    def test_export_is_sanitized_and_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.csv"; export([reviewed("2026-01-01","25.30","EUR")],p)
            with p.open() as f:self.assertEqual(list(csv.reader(f)),[["date","total","currency"],["2026-01-01","25.30","EUR"]])
            with self.assertRaises(FileExistsError):export([reviewed("2026-02-01","1","USD")],p)
            with self.assertRaises(ValueError):export([Row("2026-01-01","=1","USD")],Path(d)/"bad.csv")
    def test_bounds(self):
        with self.assertRaises(ValueError):candidates("x"*(MAX_TEXT+1))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"too.png";Image.new("1",(4001,4001)).save(p)
            with self.assertRaises(ValueError):image_from(p)
    def test_cancel(self):
        e=threading.Event();e.set()
        if shutil.which("tesseract"):
            with self.assertRaises(InterruptedError):ocr(DEMO,e)
    @unittest.skipUnless(shutil.which("tesseract"),"optional OCR missing")
    def test_actual_ocr(self):
        before=hashlib.sha256(DEMO.read_bytes()).digest();result=candidates(ocr(DEMO))
        self.assertIn(("total","24.50"),[(c.kind,c.value) for c in result]);self.assertIn(("date","2026-01-15"),[(c.kind,c.value) for c in result]);self.assertEqual(hashlib.sha256(DEMO.read_bytes()).digest(),before)
    @unittest.skipUnless(shutil.which("tesseract"),"optional OCR missing")
    def test_cli_inspect_context_optin(self):
        result=subprocess.run([sys.executable,"-m","receiptdesk","inspect",str(DEMO)],cwd=ROOT,capture_output=True,text=True,check=True)
        self.assertTrue(all("context" not in c for c in json.loads(result.stdout)));self.assertIn("Unverified",result.stderr)
    def test_cli_export(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.csv";subprocess.run([sys.executable,"-m","receiptdesk","export",str(p),"--row","2026-01-01","5.5","USD"],cwd=ROOT,check=True)
            self.assertIn("2026-01-01,5.50,USD",p.read_text())
if __name__=="__main__":unittest.main()
