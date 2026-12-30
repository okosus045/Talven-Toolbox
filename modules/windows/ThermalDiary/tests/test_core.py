import unittest,tempfile,threading,json,subprocess,sys
from pathlib import Path
from thermaldiary.core import *
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name)/"fixture.csv"
    def tearDown(self):self.tmp.cleanup()
    def load(self,s,order="auto",enc="utf-8"):
        self.p.write_bytes(s.encode(enc));return load(self.p,order)
    def test_iso(self):
        l=self.load("Timestamp,Secret sensor [°C]\n2024-01-01 10:00:00,80\n2024-01-01 10:00:01,90\n2024-01-01 10:00:03,70\n")
        a=analyze(l,[1])["columns"][0];self.assertEqual((a["peak_c"],a["p95_c"],a["above_seconds"],a["known_seconds"]),(90,90,2,3))
    def test_semicolon_decimal(self):
        l=self.load("Date;Time;CPU\n01.02.2025;10:00:00,000;42,5\n01.02.2025;10:00:02,000;43,5")
        self.assertEqual(analyze(l,[1])["columns"][0]["peak_c"],43.5)
    def test_mdy(self):
        l=self.load("Date,Time,CPU\n12/31/2024,23:59:59,50\n01/01/2025,00:00:00,50","mdy")
        self.assertEqual(analyze(l,[1])["span_seconds"],1)
    def test_dmy(self):
        l=self.load("Date,Time,CPU\n31/12/2024,23:59:59,50\n01/01/2025,00:00:00,50","dmy")
        self.assertEqual(analyze(l,[1])["span_seconds"],1)
    def test_lhm(self):
        l=self.load(",/intelcpu/0/temperature/0,/intelcpu/0/temperature/1\nTime,Package,Core\n2024-01-01 01:00:00,30,31\n2024-01-01 01:00:01,31,32")
        self.assertEqual(l.columns,["Package","Core"])
    def test_missing_gap(self):
        l=self.load("Time,CPU\n2024-01-01 00:00:00,90\n2024-01-01 00:00:01,\n2024-01-01 00:00:03,100\n2024-01-01 00:00:59,90")
        c=analyze(l,[1])["columns"][0];self.assertEqual((c["above_seconds"],c["unknown_seconds"],c["missing"]),(0,59,1))
    def test_fahrenheit(self):
        l=self.load("Time,CPU\n2024-01-01 00:00:00,212\n2024-01-01 00:00:01,32")
        self.assertEqual(analyze(l,[1],unit="F")["columns"][0]["peak_c"],100)
    def test_utf16(self):
        l=self.load("Time\tTemp °C\n2024-01-01 00:00:00\t42",enc="utf-16")
        self.assertEqual(l.columns,["Temp °C"])
    def test_quoted(self):
        l=self.load('Time,"CPU, Temp"\n2024-01-01 00:00:00,"42,5"')
        self.assertEqual(analyze(l,[1])["columns"][0]["peak_c"],42.5)
    def test_nonincreasing(self):
        with self.assertRaises(ValueError):self.load("Time,CPU\n2024-01-01 00:00:00,50\n2024-01-01 00:00:00,50")
    def test_wrong_width(self):
        with self.assertRaises(ValueError):self.load("Time,A,B\n2024-01-01 00:00:00,42")
    def test_invalid_time(self):
        with self.assertRaises(ValueError):self.load("Time,CPU\nno,50")
    def test_invalid_value(self):
        l=self.load("Time,CPU\n2024-01-01 00:00:00,NaN\n2024-01-01 00:00:01,-300")
        self.assertIsNone(analyze(l,[1])["columns"][0]["peak_c"])
    def test_privacy(self):
        l=self.load("Time,private-sensor\n2024-01-01 00:00:00,42")
        d=json.dumps(analyze(l,[1]));self.assertNotIn("private-sensor",d);self.assertNotIn("2024",d)
    def test_export_exclusive(self):
        out=Path(self.tmp.name)/"report.json";write_report(out,{"safe":True})
        with self.assertRaises(FileExistsError):write_report(out,{})
    def test_cancel(self):
        e=threading.Event();e.set();self.p.write_text("Time,CPU\n2024-01-01 00:00:00,42")
        with self.assertRaises(Cancelled):load(self.p,cancel=e)
    def test_p95(self):
        l=self.load("Time,CPU\n"+"\n".join(f"2024-01-01 00:00:{i:02d},{i+1}" for i in range(20)))
        self.assertEqual(analyze(l,[1])["columns"][0]["p95_c"],19)
    def test_option_errors(self):
        l=self.load("Time,CPU\n2024-01-01 00:00:00,42")
        for cols,t,g in (([],80,10),([2],80,10),([1],float("nan"),10),([1],80,0)):
            with self.assertRaises(ValueError):analyze(l,cols,t,g)
    def test_timezone(self):
        l=self.load("Time,CPU\n2024-01-01T10:00:00+02:00,43\n2024-01-01T09:00:01+01:00,44")
        self.assertEqual(analyze(l,[1])["span_seconds"],1)
    def test_cli(self):
        self.load("Time,CPU\n2024-01-01 00:00:00,42")
        proc=subprocess.run([sys.executable,"-m","thermaldiary","analyze",str(self.p),"--columns","1"],capture_output=True,check=True)
        self.assertEqual(json.loads(proc.stdout)["columns"][0]["peak_c"],42)
