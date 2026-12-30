from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from updatelens.core import Command,Run,run,compare,summarize,change,time_limits,write_report,describe

def python_cmd(script):
    return Command(Path(sys.executable).absolute(),("-c",script))

class SafetyTests(unittest.TestCase):
    def test_explicit_trust(self):
        with patch("updatelens.core.subprocess.Popen") as popen:
            with self.assertRaises(PermissionError):run(python_cmd("pass"),"before",1)
            with self.assertRaises(PermissionError):compare(python_cmd("pass"),python_cmd("pass"))
            popen.assert_not_called()
    def test_cancel_before_launch(self):
        with patch("updatelens.core.subprocess.Popen") as p:
            r=run(python_cmd("pass"),"before",1,cancel=lambda:True,trusted=True)
            self.assertEqual(r.status,"cancelled");p.assert_not_called()
    def test_limits(self):
        for r,t,i in [(0,1,.1),(6,1,.1),(2,0,.1),(2,1,.001),(5,60,.1),(1,float("nan"),.1)]:
            with self.assertRaises(ValueError):time_limits(r,t,i)
    def test_relative_path_rejected(self):
        with self.assertRaises(ValueError):Command(Path("program")).validated()
    def test_bad_args(self):
        with self.assertRaises(ValueError):Command(Path(sys.executable).absolute(),("x\x00y",)).validated()
    def test_arg_is_literal(self):
        payload="hello ; echo NEVER | > file"
        cmd=Command(Path(sys.executable).absolute(),("-c","import sys; assert sys.argv[1] == "+repr(payload),payload))
        r=run(cmd,"before",1,timeout=2,trusted=True)
        self.assertEqual(r.status,"completed")
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"report.json"
            write_report({"a":1},f)
            with self.assertRaises(FileExistsError):write_report({"a":2},f)
            self.assertEqual(json.loads(f.read_text()),{"a":1})

class MeasurementTests(unittest.TestCase):
    def test_real_sleep_command(self):
        r=run(python_cmd("import time; time.sleep(.2)"),"before",1,timeout=3,interval=.05,trusted=True)
        self.assertEqual(r.status,"completed")
        self.assertGreaterEqual(r.elapsed_ms,150);self.assertGreater(r.samples,0)
        self.assertGreater(r.sampled_peak_rss_bytes,0)
        self.assertGreaterEqual(r.process_create_ms,0)
    def test_nonzero(self):
        r=run(python_cmd("raise SystemExit(7)"),"before",1,trusted=True)
        self.assertEqual(r.status,"nonzero_exit");self.assertEqual(r.exit_code,7)
    def test_timeout_direct_child(self):
        r=run(python_cmd("import time;time.sleep(5)"),"before",1,timeout=.2,interval=.05,trusted=True)
        self.assertEqual(r.status,"timeout")
        self.assertIsNotNone(r.exit_code)
        self.assertIsNotNone(r.termination_ms)
        self.assertLess(r.elapsed_ms,1000)
    def test_cancel_direct_child(self):
        stop=threading.Event()
        timer=threading.Timer(.2,stop.set);timer.start()
        try:
            r=run(python_cmd("import time;time.sleep(5)"),"before",1,timeout=4,interval=.05,cancel=stop.is_set,trusted=True)
            self.assertEqual(r.status,"cancelled");self.assertIsNotNone(r.exit_code)
        finally:timer.cancel()
    def test_balanced_real_comparison(self):
        a=python_cmd("import time;time.sleep(.12)")
        b=python_cmd("import time;time.sleep(.20)")
        r=compare(a,b,rounds=1,timeout=2,interval=.05,trusted=True)
        self.assertTrue(r["all_completed"]);self.assertEqual(len(r["runs"]),2)
        self.assertIsNotNone(r["observed_deltas"]["median_completed_elapsed_ms"])
        # Reports omit absolute exe paths and arguments.
        self.assertNotIn("time.sleep(.12)",json.dumps({"before_name":r["before_name"],"after_name":r["after_name"],"runs":r["runs"]}))
        self.assertIn("not GUI ready",describe(r))
    def test_timeout_runtime_delta_withheld(self):
        r=compare(python_cmd("pass"),python_cmd("import time;time.sleep(2)"),rounds=1,timeout=.15,interval=.05,trusted=True)
        self.assertFalse(r["all_completed"])
        self.assertIsNone(r["observed_deltas"]["median_completed_elapsed_ms"])
    def test_alternate_order(self):
        calls=[]
        def fixture(cmd,label,n,timeout,interval,cancel,trusted):
            calls.append((label,n))
            return Run(label,n,"completed",0,1.,2.,None,2,100,0.02,1.0)
        with patch("updatelens.core.run",fixture):
            r=compare(python_cmd("pass"),python_cmd("pass"),rounds=3,timeout=1,trusted=True)
        self.assertEqual(calls,[("before",1),("after",1),("after",2),("before",2),("before",3),("after",3)])
        self.assertTrue(r["all_completed"]);self.assertEqual(r["observed_deltas"]["median_completed_elapsed_ms"]["percent"],0)
    def test_missing_resources_not_zero(self):
        s=summarize([Run("before",1,"completed",0,0.5,1.2,None,0,None,None,None)])
        self.assertEqual(s["runs_with_samples"],0)
        self.assertIsNone(s["median_sampled_peak_rss_bytes"])
        self.assertIsNone(s["median_observed_cpu_seconds_lower_bound"])
    def test_change_zero_baseline(self):
        self.assertIsNone(change(None,1))
        self.assertIsNone(change(0,1)["percent"])
        self.assertEqual(change(2,1)["percent"],-50)

class CliTests(unittest.TestCase):
    def test_requires_trust(self):
        x=subprocess.run([sys.executable,"-m","updatelens","compare","--before",sys.executable,"--after",sys.executable],capture_output=True,text=True,timeout=10)
        self.assertEqual(x.returncode,2)
        self.assertIn("trusted-executables",x.stderr)
    def test_real_export(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"report.json"
            x=subprocess.run([sys.executable,"-m","updatelens","compare","--before",sys.executable,"--after",sys.executable,
                              "--before-arg=-c","--before-arg=pass","--after-arg=-c","--after-arg=pass","--rounds","1","--timeout","2",
                              "--trusted-executables","--output",str(f)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertTrue(json.loads(f.read_text())["all_completed"])

if __name__=="__main__":unittest.main()
