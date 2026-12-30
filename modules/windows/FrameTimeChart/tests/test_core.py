import unittest,tempfile,threading,json,subprocess,sys
from pathlib import Path
from frametimechart.core import *
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name)/"fixture.csv"
    def tearDown(self):self.tmp.cleanup()
    def load(self,s,enc="utf-8"):
        self.p.write_bytes(s.encode(enc));return load(self.p)
    def test_stats(self):
        l=self.load("time,frame\n0,10\n1,20\n2,30\n3,40\n")
        r=analyze(l,2,1);self.assertEqual((r["frames"],r["p50_ms"],r["p95_ms"],r["p99_ms"],r["average_fps"],r["one_percent_low_fps"]),(4,20,40,40,40,25))
    def test_tail(self):
        l=self.load("frame\n"+"\n".join(str(x) for x in range(1,102)))
        r=analyze(l,1);self.assertEqual(r["slow_frame_count"],2);self.assertAlmostEqual(r["one_percent_low_fps"],1000/100.5)
    def test_invalid(self):
        l=self.load("frame\n10\n0\n-1\nNaN\nInf\n1e100")
        r=analyze(l,1);self.assertEqual((r["frames"],r["invalid_frames"]),(1,5))
    def test_time_bad(self):
        l=self.load("time,frame\n0,10\nbad,20\n2,30")
        r=analyze(l,2,1);self.assertEqual((r["frames"],r["invalid_timestamps"],r["plotted_samples"]),(3,1,2))
    def test_time_reset(self):
        l=self.load("time,frame\n1,10\n0,20")
        with self.assertRaises(ValueError):analyze(l,2,1)
    def test_locale(self):
        l=self.load("time;frame\n1,5;12,5\n2,5;20,5")
        self.assertEqual(analyze(l,2,1)["mean_ms"],16.5)
    def test_utf16(self):
        l=self.load("time\tframe\n1\t15000",enc="utf-16")
        self.assertEqual(analyze(l,2,1,unit="us")["peak_ms"],15)
    def test_units(self):
        l=self.load("time,frame\n1000,.01\n2000,.02")
        r=analyze(l,2,1,unit="s",time_unit="ms");self.assertEqual((r["peak_ms"],r["axis_span"]),(20,1))
    def test_histogram_spikes(self):
        l=self.load("frame\n3\n4\n50\n1000")
        r=analyze(l,1);self.assertEqual(sum(r["histogram_counts"]),4);self.assertEqual(r["spikes"],2);self.assertEqual(r["histogram_counts"][:2],[1,1])
    def test_compare(self):
        a=analyze(self.load("f\n20"),1);b=analyze(self.load("f\n10"),1)
        self.assertEqual(compare(a,b)["b_minus_a"]["average_fps"],50)
    def test_compare_threshold(self):
        a=analyze(self.load("f\n20"),1);b=analyze(self.load("f\n10"),1,spike_ms=60)
        with self.assertRaises(ValueError):compare(a,b)
    def test_quote(self):
        l=self.load('"metric,1"\n"1,2"');self.assertEqual(analyze(l,1)["peak_ms"],1.2)
    def test_privacy(self):
        l=self.load("private_time,private_frame\n987654,10\n987655,15")
        d=json.dumps(analyze(l,2,1));self.assertNotIn("private",d);self.assertNotIn("987654",d)
    def test_cancel(self):
        e=threading.Event();e.set();l=self.load("f\n20")
        with self.assertRaises(Cancelled):analyze(l,1,cancel=e)
    def test_width(self):
        with self.assertRaises(ValueError):self.load("f,g\n10")
    def test_all_invalid(self):
        with self.assertRaises(ValueError):analyze(self.load("f\n0"),1)
    def test_options(self):
        l=self.load("f\n20")
        for f,t,s in ((0,None,50),(1,1,50),(1,None,float("inf"))):
            with self.assertRaises(ValueError):analyze(l,f,t,spike_ms=s)
    def test_exclusive(self):
        out=Path(self.tmp.name)/"report.json";write_report(out,{"safe":True})
        with self.assertRaises(FileExistsError):write_report(out,{})
    def test_cli(self):
        self.load("f\n20")
        proc=subprocess.run([sys.executable,"-m","frametimechart","analyze",str(self.p),"--frame","1"],capture_output=True,check=True)
        self.assertEqual(json.loads(proc.stdout)["average_fps"],50)
