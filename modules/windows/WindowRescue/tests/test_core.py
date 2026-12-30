import unittest,tempfile,subprocess,sys,json
from pathlib import Path
from unittest.mock import patch
from windowrescue.core import *
class Tests(unittest.TestCase):
    def setUp(self):self.m=Monitor(Rect(0,0,800,550),Rect(0,0,800,600))
    def w(self,r):return analyze(Window(1,Rect(*r)),[self.m])
    def test_inside(self):
        r=self.w((10,20,20,30));self.assertEqual(r["status"],"visible_in_workarea");self.assertIsNone(r["proposed_rect"])
    def test_outside(self):
        r=self.w((-200,20,-100,130));self.assertEqual(r["status"],"off_screen");self.assertEqual(r["proposed_rect"],dict(left=0,top=20,right=100,bottom=130))
    def test_partial(self):
        r=self.w((-10,0,10,10));self.assertEqual(r["display_fraction"],.5)
    def test_taskbar(self):
        r=self.w((0,530,50,580));self.assertEqual(r["status"],"outside_workarea");self.assertEqual(r["work_fraction"],.4)
    def test_large(self):
        r=self.w((-100,-100,1000,800));self.assertEqual(r["proposed_rect"],asdict(self.m.work))
    def test_negative_monitor(self):
        m=Monitor(Rect(-800,0,0,550),Rect(-800,0,0,600))
        r=analyze(Window(1,Rect(-850,0,-650,100)),[m,self.m]);self.assertEqual(r["proposed_rect"]["left"],-800)
    def test_spanning(self):
        m=Monitor(Rect(-800,0,0,550),Rect(-800,0,0,600))
        r=analyze(Window(1,Rect(-100,0,100,100)),[m,self.m]);self.assertIsNone(r["proposed_rect"])
    def test_union(self):
        self.assertEqual(covered_area(Rect(0,0,100,100),[Rect(0,0,60,100),Rect(40,0,100,100)]),10000)
    def test_gap(self):
        m=Monitor(Rect(900,0,1700,550),Rect(900,0,1700,600))
        r=analyze(Window(2,Rect(750,0,950,100)),[self.m,m]);self.assertEqual(r["display_fraction"],.5)
    def test_nearest(self):
        m=Monitor(Rect(1200,0,2000,550),Rect(1200,0,2000,600))
        r=analyze(Window(2,Rect(2080,0,2200,100)),[self.m,m]);self.assertEqual(r["suggested_monitor"],2)
    def test_rectangle_invalid(self):
        for v in ((0,0,0,1),(3,4,0,1),(1.2,0,4,4)):
            with self.assertRaises(ValueError):Rect(*v)
    def test_workarea_invalid(self):
        with self.assertRaises(ValueError):Monitor(Rect(-10,0,100,100),Rect(0,0,100,100))
    def test_no_monitors(self):
        with self.assertRaises(ValueError):analyze(Window(1,Rect(0,0,1,1)),[])
    def test_limit(self):
        with self.assertRaises(ValueError):review([Window(1,Rect(0,0,1,1))]*1025,[self.m])
    def test_demo(self):
        r=demo();self.assertEqual(r["source"],"synthetic_demo");self.assertEqual(len(r["windows"]),3)
        self.assertNotIn("title",json.dumps(r))
    def test_non_windows(self):
        with patch("windowrescue.core.os.name","posix"):
            with self.assertRaises(OSError):collect_windows()
    def test_cli(self):
        out=subprocess.run([sys.executable,"-m","windowrescue","manual","--display","0","0","100","100","--workarea","0","0","100","90","--window","-30","20","10","40"],check=True,capture_output=True)
        self.assertEqual(json.loads(out.stdout)["windows"][0]["status"],"partly_off_screen")
    def test_export_exclusive(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"r.json";write_report(p,demo())
            with self.assertRaises(FileExistsError):write_report(p,demo())
