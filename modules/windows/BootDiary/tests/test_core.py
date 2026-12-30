import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from bootdiary.core import (CHANNEL,PROVIDER,parse_windows_events,windows_command,parse_systemd,duration_ms,
                           linux_uptime,snapshot,summary,compare,read_snapshot,write_report,describe,utc_text)

def event(eid=100,when="2026-01-01T10:00:00.123456700Z",duration="15000",provider=PROVIDER,channel=CHANNEL):
    field="BootTime" if eid==100 else "ShutdownTime"
    extra='<Data Name="MainPathBootTime">8000</Data><Data Name="BootPostBootTime">7000</Data>' if eid==100 else ""
    return f'''<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
<System><Provider Name="{provider}"/><EventID>{eid}</EventID><TimeCreated SystemTime="{when}"/><Channel>{channel}</Channel><Computer>PRIVATE-PC</Computer><Security UserID="PRIVATE-SID"/></System>
<EventData><Data Name="{field}">{duration}</Data>{extra}<Data Name="AppName">PRIVATE-APP</Data></EventData>
</Event>'''

def xml(*events):return ("<Events>"+"".join(events)+"</Events>").encode()

def windows_snap(when,recorded,duration=15000):
    rows,_=parse_windows_events(xml(event(100,recorded,str(duration))))
    return {"schema":1,"kind":"boot_diary_snapshot","captured_utc":when,"platform":"Windows","events":rows}

class WindowsTests(unittest.TestCase):
    def test_extract_and_privacy(self):
        rows,filtered=parse_windows_events(xml(event(),event(200,duration="5000")))
        self.assertEqual(filtered,0);self.assertEqual(rows[0]["duration_ms"],15000)
        self.assertEqual(rows[0]["components"]["main_path_ms"],8000)
        self.assertEqual(rows[1]["kind"],"shutdown");self.assertEqual(rows[1]["duration_ms"],5000)
        self.assertNotIn("PRIVATE",json.dumps(rows))
    def test_wrong_provider_and_ids_filtered(self):
        rows,filtered=parse_windows_events(xml(event(101),event(100,provider="Other"),event(100,channel="Other"),event()))
        self.assertEqual(len(rows),1);self.assertEqual(filtered,3)
    def test_missing_duration_unknown(self):
        rows,_=parse_windows_events(xml(event(duration="PRIVATE")))
        self.assertIsNone(rows[0]["duration_ms"]);self.assertNotIn("PRIVATE",json.dumps(rows))
    def test_zero_duration_unknown(self):
        self.assertIsNone(parse_windows_events(xml(event(duration="0")))[0][0]["duration_ms"])
    def test_invalid_time_redacted(self):
        rows,_=parse_windows_events(xml(event(when="PRIVATE")))
        self.assertIsNone(rows[0]["recorded_utc"])
    def test_utf16(self):
        raw=xml(event()).decode().encode("utf-16")
        self.assertEqual(len(parse_windows_events(raw)[0]),1)
    def test_dtd_rejected(self):
        with self.assertRaises(ValueError):parse_windows_events(b'<!DOCTYPE Events [<!ENTITY x SYSTEM "file:///etc/passwd">]><Events>&x;</Events>')
    def test_limit(self):
        rows,_=parse_windows_events(xml(event(),event()),1)
        self.assertEqual(len(rows),1)
    def test_fixed_query(self):
        cmd=windows_command(10)
        self.assertEqual(cmd[1:3],["qe",CHANNEL])
        self.assertIn("/q:*[System[(EventID=100 or EventID=200)]]",cmd)
        self.assertIn("/c:10",cmd)
        self.assertIn("/e:Events",cmd)
        with self.assertRaises(ValueError):windows_command(100)
    def test_fixture_snapshot(self):
        report=snapshot(system="Windows",query=lambda args,cancel:(xml(event()),None))
        self.assertEqual(report["events"][0]["kind"],"boot")
        self.assertNotIn("PRIVATE",json.dumps(report))
    def test_query_unavailable(self):
        r=snapshot(system="Windows",query=lambda args,cancel:(None,"query unavailable"))
        self.assertEqual(r["events"],[]);self.assertEqual(r["errors"],["query unavailable"])

class LinuxTests(unittest.TestCase):
    def test_systemd_time(self):
        total,parts=parse_systemd("Startup finished in 3.2s (firmware) + 2min 1.5s (kernel) + 123ms (userspace) = 2min 4.823s\ngraphical.target reached after 4s in userspace.")
        self.assertEqual(total,124823)
        self.assertEqual(parts["kernel_ms"],121500);self.assertEqual(parts["userspace_ms"],123)
    def test_unknown_systemd_output(self):
        self.assertEqual(parse_systemd("System has not been booted with systemd."),(None,{}))
    def test_duration_edges(self):
        self.assertEqual(duration_ms("1h 2min 3.5s"),3723500)
        self.assertEqual(duration_ms("250us"),.25)
        self.assertIsNone(duration_ms("PRIVATE 1s"))
        self.assertIsNone(duration_ms("n/a"))
    def test_uptime_fixture(self):
        from datetime import datetime,timezone
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"uptime";p.write_text("60.00 123.00\n")
            uptime,started=linux_uptime(p,clock=lambda:datetime(2026,1,1,0,1,tzinfo=timezone.utc))
            self.assertEqual(uptime,60);self.assertEqual(started,"2026-01-01T00:00:00+00:00")

class CompareTests(unittest.TestCase):
    def test_later_boot(self):
        a=windows_snap("2026-01-01T11:00:00Z","2026-01-01T10:00:00Z",15000)
        b=windows_snap("2026-01-02T11:00:00Z","2026-01-02T10:00:00Z",12000)
        r=compare(a,b)
        self.assertEqual(r["changes"]["boot"]["delta_ms"],-3000)
        self.assertEqual(r["changes"]["shutdown"]["status"],"unavailable")
    def test_same_event(self):
        a=windows_snap("2026-01-01T11:00:00Z","2026-01-01T10:00:00Z")
        b=windows_snap("2026-01-02T11:00:00Z","2026-01-01T10:00:00Z")
        self.assertEqual(compare(a,b)["changes"]["boot"]["status"],"same_event_possible")
        self.assertIsNone(compare(a,b)["changes"]["boot"]["delta_ms"])
    def test_missing_timestamp(self):
        a=windows_snap("2026-01-01T11:00:00Z","bad");b=windows_snap("2026-01-02T11:00:00Z","2026-01-02T10:00:00Z")
        self.assertIsNone(compare(a,b)["changes"]["boot"]["delta_ms"])
    def test_snapshot_order(self):
        a=windows_snap("2026-01-01T11:00:00Z","2026-01-01T10:00:00Z")
        with self.assertRaises(ValueError):compare(a,a)
    def test_linux_boot_estimate(self):
        def fake(captured,start):
            return {"platform":"Linux","captured_utc":captured,"events":[{"kind":"boot","source":"linux_systemd_analyze","recorded_utc":None,"phase_start_utc":start,"duration_ms":10000}]}
        a=fake("2026-01-01T11:00:00Z","2026-01-01T10:00:00Z")
        b=fake("2026-01-01T12:00:00Z","2026-01-01T10:00:05Z")
        self.assertEqual(compare(a,b)["changes"]["boot"]["status"],"same_event_possible")
    def test_snapshot_sanitized_read(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"snapshot.json"
            raw=windows_snap("2026-01-01T11:00:00Z","2026-01-01T10:00:00Z")
            raw["events"][0]["secret"]="PRIVATE"
            raw["errors"]=["PRIVATE"]
            write_report(raw,p)
            self.assertNotIn("PRIVATE",json.dumps(read_snapshot(p)))
            with self.assertRaises(FileExistsError):write_report(raw,p)
    def test_latest_unknown_not_replaced(self):
        rows,_=parse_windows_events(xml(event(100,"2026-01-02T01:00:00Z","bad"),event(100,"2026-01-01T01:00:00Z","1234")))
        s=summary({"events":rows},"boot")
        self.assertIsNone(s["latest_ms"]);self.assertEqual(s["known_durations"],1)

class CliTests(unittest.TestCase):
    def test_actual_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"snapshot.json"
            x=subprocess.run([sys.executable,"-m","bootdiary","snapshot","--output",str(f)],capture_output=True,text=True,timeout=15)
            self.assertEqual(x.returncode,0,x.stderr)
            doc=json.loads(f.read_text());self.assertEqual(doc["kind"],"boot_diary_snapshot")
    def test_cli_compare(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);a=p/"before.json";b=p/"after.json";r=p/"report.json"
            write_report(windows_snap("2026-01-01T11:00:00Z","2026-01-01T10:00:00Z"),a)
            write_report(windows_snap("2026-01-02T11:00:00Z","2026-01-02T10:00:00Z",10000),b)
            x=subprocess.run([sys.executable,"-m","bootdiary","compare",str(a),str(b),"--output",str(r)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertEqual(json.loads(r.read_text())["changes"]["boot"]["delta_ms"],-5000)

if __name__=="__main__":unittest.main()
