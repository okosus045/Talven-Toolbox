import unittest,subprocess,sys,json,random
from timecodedesk.core import *
class Tests(unittest.TestCase):
    def test_exact_rates(self):
        self.assertEqual(RATES["23.976"].exact,Fraction(24000,1001))
        self.assertEqual(RATES["29.97"].exact,Fraction(30000,1001))
        self.assertEqual(RATES["59.94"].exact,Fraction(60000,1001))
    def test_ndf(self):
        self.assertEqual(parse("00:01:00:00","29.97"),1800)
        self.assertEqual(result(1800,"29.97")["seconds_exact"],"3003/50")
    def test_df_minute(self):
        self.assertEqual(format_tc(1799,"29.97",True),"00:00:59;29")
        self.assertEqual(format_tc(1800,"29.97",True),"00:01:00;02")
        self.assertEqual(parse("00:01:00;02","29.97",True),1800)
    def test_df_ten(self):
        self.assertEqual(format_tc(17981,"29.97",True),"00:09:59;29")
        self.assertEqual(format_tc(17982,"29.97",True),"00:10:00;00")
    def test_df_hour(self):
        self.assertEqual(format_tc(107892,"29.97",True),"01:00:00;00")
        self.assertEqual(parse("01:00:00;00","29.97",True),107892)
    def test_df60(self):
        for frame,label in ((3599,"00:00:59;59"),(3600,"00:01:00;04"),(35964,"00:10:00;00"),(215784,"01:00:00;00")):
            self.assertEqual(format_tc(frame,"59.94",True),label);self.assertEqual(parse(label,"59.94",True),frame)
    def test_skip(self):
        for label in ("00:01:00;00","00:01:00;01","01:59:00;00"):
            with self.assertRaises(ValueError):parse(label,"29.97",True)
        with self.assertRaises(ValueError):parse("00:01:00;03","59.94",True)
    def test_separator(self):
        with self.assertRaises(ValueError):parse("00:00:00:00","29.97",True)
        with self.assertRaises(ValueError):parse("00:00:00;00","29.97")
    def test_bad_rate(self):
        with self.assertRaises(ValueError):format_tc(1,"25",True)
    def test_invalid_labels(self):
        for label in ("00:60:00:00","00:00:60:00","00:00:00:25","x","0:00:00:00"):
            with self.assertRaises(ValueError):parse(label,"25")
    def test_roundtrip(self):
        rng=random.Random(44)
        for rate in RATES:
            for n in [0,1,MAX_FRAME]+[rng.randint(0,MAX_FRAME) for _ in range(250)]:
                for df in ([False,True] if RATES[rate].drop else [False]):
                    self.assertEqual(parse(format_tc(n,rate,df),rate,df),n)
    def test_df_sequential(self):
        for rate,n in (("29.97",17982),("59.94",35964)):
            for f in range(n-20,n+20):
                self.assertEqual(parse(format_tc(f,rate,True),rate,True),f)
    def test_over_day(self):
        self.assertEqual(format_tc(24*3600*25,"25"),"24:00:00:00")
        self.assertEqual(format_tc(24*107892,"29.97",True),"24:00:00;00")
    def test_seconds(self):
        self.assertEqual(from_seconds("1001/30000","29.97"),1)
        self.assertEqual(from_seconds("1.25","24"),30)
    def test_rounding(self):
        with self.assertRaises(ValueError):from_seconds("0.02","25")
        self.assertEqual(from_seconds("0.02","25","nearest"),1)
        self.assertEqual(from_seconds("0.02","25","floor"),0)
        self.assertEqual(from_seconds("0.02","25","ceil"),1)
    def test_seconds_bad(self):
        for s in ("-1","1/0","NaN","1e10","123/"):
            with self.assertRaises(ValueError):from_seconds(s,"24")
    def test_offsets(self):
        self.assertEqual(offset("00:00:59;29",1,"29.97",True)["timecode"],"00:01:00;02")
        self.assertEqual(offset("00:01:00;02",-1,"29.97",True)["timecode"],"00:00:59;29")
        with self.assertRaises(ValueError):offset("00:00:00:00",-1,"24")
    def test_duration(self):
        self.assertEqual(duration("00:00:59;29","00:01:00;02","29.97",True)["frame"],1)
        self.assertEqual(duration("00:00:59;29","00:01:00;02","29.97",True,True)["frame"],2)
        with self.assertRaises(ValueError):duration("00:00:01:00","00:00:00:00","24")
    def test_bounds(self):
        for n in (-1,MAX_FRAME+1):
            with self.assertRaises(ValueError):format_tc(n,"24")
    def test_cli(self):
        p=subprocess.run([sys.executable,"-m","timecodedesk","format","17982","--rate","29.97","--drop"],check=True,capture_output=True)
        self.assertEqual(json.loads(p.stdout)["timecode"],"00:10:00;00")
