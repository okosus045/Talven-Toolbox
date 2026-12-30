import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from processmap.core import Sample,build,cpu_delta,safe_name,tree_text,save_aggregate,sample,snapshot,Cancelled

def s(pid,ppid=0,name="demo",birth=1.0,rss=100,cpu=0.0,observed=10):
    return Sample(pid,ppid,name,birth,rss,cpu,observed)

class ProcessTests(unittest.TestCase):
    def test_graph(self):
        m=build([], [s(1),s(2,1,birth=2),s(3,2,birth=3)])
        self.assertEqual(m.roots,[1]);self.assertEqual(m.children[1],[2]);self.assertEqual(m.children[2],[3])
    def test_orphan(self):
        m=build([],[s(5,99)])
        self.assertEqual(m.roots,[5]);self.assertEqual(m.processes[5].relation,"parent-not-observed")
    def test_parent_reused(self):
        m=build([],[s(1,birth=10),s(2,1,birth=1)])
        self.assertEqual(m.processes[2].relation,"parent-newer-than-child");self.assertIsNone(m.processes[2].parent)
    def test_self_cycle(self):
        m=build([],[s(1,1)])
        self.assertEqual(m.roots,[1]);self.assertEqual(m.processes[1].relation,"cycle")
    def test_cycle(self):
        m=build([],[s(1,2),s(2,3),s(3,1),s(4,2)])
        self.assertEqual(set(m.roots),{1,2,3})
        self.assertTrue(all(m.processes[i].relation=="cycle" for i in (1,2,3)))
        self.assertEqual(m.children[2],[4])
    def test_cpu_percent(self):
        cpu,state=cpu_delta(s(1,cpu=1,observed=1),s(1,cpu=2.5,observed=2))
        self.assertEqual(cpu,150);self.assertEqual(state,"sampled")
    def test_pid_reuse(self):
        cpu,state=cpu_delta(s(1,birth=1,cpu=10,observed=1),s(1,birth=2,cpu=20,observed=2))
        self.assertIsNone(cpu);self.assertEqual(state,"pid-reused")
    def test_new_and_unknown(self):
        self.assertEqual(cpu_delta(None,s(1)),(None,"new-process"))
        self.assertEqual(cpu_delta(s(1,birth=None),s(1)),(None,"identity-unknown"))
    def test_counter_reset(self):
        self.assertEqual(cpu_delta(s(1,cpu=10,observed=1),s(1,cpu=1,observed=2)),(None,"counter-invalid"))
    def test_basename_only(self):
        self.assertEqual(safe_name(r"C:\Users\Private\app.exe"),"app.exe")
        self.assertEqual(safe_name("/private/path/tool"),"tool")
    def test_unknown_rss_not_zero(self):
        m=build([],[s(4,rss=None),s(5,rss=0)])
        r=m.aggregate();self.assertEqual(r["rss_available"],1);self.assertEqual(r["individual_rss_bytes"]["max"],0)
    def test_redacted_no_sums(self):
        m=build([],[s(123,name="private-app",rss=100),s(456,name="private-other",rss=200)])
        report=m.aggregate();payload=json.dumps(report)
        self.assertNotIn("private-app",payload);self.assertNotIn("private-other",payload)
        self.assertNotIn("pid",report.keys());self.assertNotIn("total_rss",report.keys())
        self.assertEqual(report["individual_rss_bytes"]["median"],150)
    def test_search_ancestors(self):
        m=build([],[s(1,name="root"),s(2,1,name="wanted"),s(3,1,name="unrelated")])
        output=tree_text(m,"wanted")
        self.assertIn("root",output);self.assertIn("wanted",output);self.assertNotIn("unrelated",output)
    def test_uncertain_parent(self):
        m=build([],[s(1,birth=None),s(2,1,birth=2)])
        self.assertEqual(m.processes[2].relation,"linked-identity-uncertain")
    def test_cancel(self):
        e=threading.Event();e.set()
        try:
            import psutil
        except ImportError:self.skipTest("psutil optional")
        with self.assertRaises(Cancelled):sample(.1,e)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";m=build([],[s(1)])
            save_aggregate(m,p)
            with self.assertRaises(FileExistsError):save_aggregate(m,p)
    def test_snapshot_never_calls_name_cmdline_exe(self):
        class Fake:
            class AccessDenied(Exception):pass
            class NoSuchProcess(Exception):pass
            class ZombieProcess(Exception):pass
            def pids(self):return [17]
            def Process(self,pid):
                class P:
                    def create_time(self):return 1
                    def ppid(self):return 0
                    def memory_info(self):return type("M",(),{"rss":12})()
                    def cpu_times(self):return type("T",(),{"user":1,"system":2})()
                    def is_running(self):return True
                    def name(self):raise AssertionError("potentially reads commandline")
                    def cmdline(self):raise AssertionError("not allowed")
                    def exe(self):raise AssertionError("not allowed")
                return P()
        with patch("processmap.core.local_name",return_value="safe"),patch("processmap.core.windows_names",return_value={}):
            result,complete=snapshot(Fake())
        self.assertTrue(complete);self.assertEqual(result[0].name,"safe")
    def test_cli_aggregate(self):
        try:import psutil
        except ImportError:self.skipTest("psutil optional")
        r=subprocess.run([sys.executable,"-m","processmap","--interval",".1","--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertIn(r.returncode,(0,2),r.stderr)
        report=json.loads(r.stdout)
        self.assertIn("observed_processes",report)
        self.assertNotIn("processes",report)
if __name__=="__main__":unittest.main()
