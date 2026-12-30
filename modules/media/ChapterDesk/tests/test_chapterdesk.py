import hashlib,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from chapterdesk import parse_time,format_time,review,read_text,export,MAX_CHARS
ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/synthetic.txt"
class Tests(unittest.TestCase):
    def test_time_formats(self):
        for raw,num in (("00:00",0),("1:05",65),("90:00",5400),("01:04:30",3870),("999:59:59",3599999)):
            self.assertEqual(parse_time(raw),num);self.assertEqual(parse_time(format_time(num)),num)
    def test_bad_times(self):
        for raw in ("-1:00","00:60","1:2","01:60:00","01:2:00","1000:00:00","123456:00","1.5:00","01:00:60"):
            with self.assertRaises(ValueError,msg=raw):parse_time(raw)
    def test_valid(self):
        r=review("00:00 Intro\n00:03 Next\n1:10:00 Last",duration=4300,require_zero=True)
        self.assertTrue(r.valid);self.assertEqual([x["end_seconds"] for x in r.records()],[3,4200,4300])
    def test_no_duration(self):self.assertIsNone(review("01:00 Start").records()[-1]["end_seconds"])
    def test_duration_constraint(self):
        self.assertEqual(review("00:00 Start\n1:00 End",duration=60).problems[-1].code,"duration")
        self.assertTrue(review("00:00 Start\n00:59 End",duration=60).valid)
    def test_duplicate_equivalent(self):self.assertIn("duplicate",[x.code for x in review("01:00 A\n00:01:00 B").problems])
    def test_nonmonotonic(self):self.assertIn("order",[x.code for x in review("02:00 A\n01:00 B").problems])
    def test_zero_opt_in(self):
        self.assertTrue(review("00:03 Intro").valid);self.assertIn("zero",[x.code for x in review("00:03 Intro",require_zero=True).problems])
    def test_invalid_line(self):
        r=review("00:00 Good\nno time\n05:00\n01:70 Nope");self.assertFalse(r.valid);self.assertEqual([p.line for p in r.problems],[2,3,4])
    def test_unicode_and_crlf(self):
        r=review("00:00 Начало\r\n\r\n01:00 Конец");self.assertTrue(r.valid);self.assertEqual(r.chapters[1].line,3);self.assertEqual(r.chapters[1].title,"Конец")
    def test_control_and_title(self):
        self.assertFalse(review("00:00 A\x01").valid);self.assertFalse(review("00:00 "+"a"*301).valid);self.assertFalse(review("00:00 A\u2028B").valid)
    def test_limits(self):
        for text in ("x"*(MAX_CHARS+1),"\n"*2500,"\n".join(f"{i}:00 A" for i in range(501))):
            with self.assertRaises(ValueError):review(text)
    def test_exports(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.txt";q=Path(d)/"out.json";r=review("00:00 Start\n01:00 End",duration=90)
            export(r,p,"text");export(r,q,"json");self.assertEqual(p.read_text(),"00:00 Start\n01:00 End\n");self.assertEqual(json.loads(q.read_text())["chapters"][-1]["end_seconds"],90)
            with self.assertRaises(FileExistsError):export(r,p,"text")
            with self.assertRaises(ValueError):export(review("bad"),Path(d)/"bad.txt","text")
    def test_source_unchanged(self):
        digest=hashlib.sha256(DEMO.read_bytes()).digest();r=review(read_text(DEMO));self.assertTrue(r.valid);self.assertEqual(hashlib.sha256(DEMO.read_bytes()).digest(),digest)
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.json";r=subprocess.run([sys.executable,"-m","chapterdesk","check","--file",str(DEMO),"--duration","01:10:00","--require-zero","--export-json",str(p)],cwd=ROOT,capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(r.stdout)["chapter_count"],4);self.assertNotIn("fictional",r.stdout);self.assertTrue(p.exists())
    def test_invalid_cli_no_export(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.txt";r=subprocess.run([sys.executable,"-m","chapterdesk","check","--stdin","--export-text",str(p)],input="not a chapter",cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode,1);self.assertFalse(p.exists())
if __name__=="__main__":unittest.main()
