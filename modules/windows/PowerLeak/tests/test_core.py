from pathlib import Path
from collections import namedtuple
import json
import subprocess
import sys
import tempfile
import unittest
from powerleak.core import snapshot,linux_batteries,compare,read_snapshot,write_json,evidence,parse_battery_report,WINDOWS_ARGS,safe_run,decode_output

Battery=namedtuple("Battery","percent secsleft power_plugged")

def virtual_snapshot(percent=80,utc="2026-01-01T00:00:00+00:00",system="Windows",plugged=False):
    s=snapshot(system=system,psutil_reader=lambda:Battery(percent,-2,plugged))
    s["utc"]=utc
    return s


class SysfsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def supply(self,name,values):
        p=self.root/name;p.mkdir()
        for k,v in values.items():(p/k).write_text(str(v),encoding="utf-8")
    def test_energy_units_and_health(self):
        self.supply("BAT0",dict(type="Battery",status="Discharging",capacity=75,energy_now=30000000,energy_full=40000000,energy_full_design=50000000,power_now=6000000))
        self.supply("AC",dict(type="Mains",online=0))
        s=snapshot(system="Linux",sysfs=self.root)
        self.assertEqual(s["percent"],75);self.assertEqual(s["health_percent"],80)
        self.assertEqual(s["energy_now_mwh"],30000);self.assertEqual(s["power_mw"],6000)
        self.assertFalse(s["plugged"])
    def test_multiple_batteries_weighted(self):
        self.supply("BAT0",dict(type="Battery",energy_now=10000000,energy_full=20000000))
        self.supply("BAT1",dict(type="Battery",energy_now=30000000,energy_full=30000000))
        self.assertEqual(snapshot(system="Linux",sysfs=self.root)["percent"],80)
    def test_charge_only_no_energy_guess(self):
        self.supply("BAT0",dict(type="Battery",capacity=49,charge_full=100,charge_full_design=200))
        s=snapshot(system="Linux",sysfs=self.root)
        self.assertEqual(s["health_percent"],50);self.assertEqual(s["percent"],49)
        self.assertIsNone(s["energy_now_mwh"]);self.assertIsNone(s["plugged"])
    def test_no_battery(self):
        self.supply("AC",dict(type="Mains",online=1))
        s=snapshot(system="Linux",sysfs=self.root)
        self.assertFalse(s["battery_present"]);self.assertTrue(s["plugged"])
        self.assertIsNone(s["percent"])
    def test_absent_battery(self):
        self.supply("BAT0",dict(type="Battery",present=0,capacity=90))
        self.assertFalse(snapshot(system="Linux",sysfs=self.root)["battery_present"])
    def test_invalid_missing_fields(self):
        self.supply("BAT0",dict(type="Battery",capacity=999,energy_now="foo"))
        s=snapshot(system="Linux",sysfs=self.root)
        self.assertIsNone(s["percent"]);self.assertIsNone(s["energy_now_mwh"])
    def test_missing_sysfs(self):
        s=snapshot(system="Linux",sysfs=self.root/"missing")
        self.assertIsNone(s["battery_present"]);self.assertTrue(s["errors"])


class IntervalTests(unittest.TestCase):
    def test_net_drop_not_sleep_claim(self):
        a=virtual_snapshot(80)
        b=virtual_snapshot(60,"2026-01-01T08:00:00+00:00")
        r=compare(a,b)
        self.assertEqual(r["net_drop_percentage_points"],20)
        self.assertEqual(r["net_drop_pp_per_hour"],2.5)
        self.assertFalse(r["continuous_sleep_verified"])
        self.assertEqual(r["cause"],"unknown")
    def test_net_charge(self):
        a=virtual_snapshot(30)
        b=virtual_snapshot(80,"2026-01-01T01:00:00+00:00",plugged=True)
        self.assertEqual(compare(a,b)["net_drop_percentage_points"],-50)
    def test_energy(self):
        a=virtual_snapshot(85);b=virtual_snapshot(75,"2026-01-01T02:00:00+00:00")
        a["energy_now_mwh"]=8500;b["energy_now_mwh"]=7500
        self.assertEqual(compare(a,b)["net_energy_drop_mwh_per_hour"],500)
    def test_missing(self):
        a=virtual_snapshot(80);b=virtual_snapshot(70,"2026-01-01T01:00:00+00:00")
        b["percent"]=None
        self.assertIsNone(compare(a,b)["net_drop_pp_per_hour"])
    def test_same_time_bad(self):
        a=virtual_snapshot()
        with self.assertRaises(ValueError):compare(a,a)
    def test_platform_mismatch(self):
        a=virtual_snapshot();b=virtual_snapshot(80,"2026-01-01T01:00:00+00:00");b["platform"]="Linux"
        with self.assertRaises(ValueError):compare(a,b)
    def test_battery_name_mismatch(self):
        a=virtual_snapshot();b=virtual_snapshot(70,"2026-01-01T01:00:00+00:00")
        a["batteries"]=[{"name":"BAT1"}];b["batteries"]=[{"name":"BAT2"}]
        self.assertFalse(compare(a,b)["battery_identity_compatible"])
        self.assertIsNone(compare(a,b)["net_drop_percentage_points"])
    def test_roundtrip_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"snap.json";a=virtual_snapshot()
            write_json(a,f);self.assertEqual(read_snapshot(f),a)
            with self.assertRaises(FileExistsError):write_json(a,f)
    def test_nonfinite_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"snap.json";a=virtual_snapshot();a["percent"]=float("nan")
            f.write_text(json.dumps(a))
            with self.assertRaises(ValueError):read_snapshot(f)


class EvidenceTests(unittest.TestCase):
    def test_whitelisted_windows(self):
        commands=[]
        def runner(args,cancel):
            commands.append(tuple(args[1:]))
            return {"ok":True,"output":"fixture"}
        r=evidence(system="Windows",runner=runner)
        self.assertEqual(commands,list(WINDOWS_ARGS.values()))
        self.assertEqual(r["cause"],"unknown")
    def test_cancellation(self):
        r=evidence(system="Windows",cancel=lambda:True,runner=lambda *_:self.fail("must not run"))
        self.assertEqual(r["checks"],{})
    def test_timeout(self):
        r=safe_run([sys.executable,"-c","import time;time.sleep(2)"],timeout=.1)
        self.assertFalse(r["ok"])
    def test_readonly_process(self):
        r=safe_run([sys.executable,"-c","print('observed')"],timeout=2)
        self.assertTrue(r["ok"]);self.assertIn("observed",r["output"])
    def test_unicode(self):
        self.assertEqual(decode_output("тест".encode("utf-16")),"тест")


class XmlTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/"battery.xml"
    def tearDown(self):self.temp.cleanup()
    def test_namespace_and_health(self):
        self.path.write_text('<BatteryReport xmlns="urn:example"><Batteries><Battery><SerialNumber>PRIVATE</SerialNumber><DesignCapacity>50000</DesignCapacity><FullChargeCapacity>40000</FullChargeCapacity><CycleCount>100</CycleCount></Battery></Batteries></BatteryReport>')
        d=parse_battery_report(self.path)
        self.assertEqual(d["batteries"][0]["health_percent"],80)
        self.assertEqual(d["batteries"][0]["cycle_count"],100)
        self.assertNotIn("PRIVATE",json.dumps(d))
    def test_utf16_attribute_fields(self):
        self.path.write_bytes('<?xml version="1.0" encoding="UTF-16"?><BatteryReport><Battery DesignCapacity="100" FullChargeCapacity="75"/></BatteryReport>'.encode("utf-16"))
        self.assertEqual(parse_battery_report(self.path)["batteries"][0]["health_percent"],75)
    def test_dtd_rejected(self):
        self.path.write_text('<!DOCTYPE BatteryReport [<!ENTITY x SYSTEM "file:///etc/passwd">]><BatteryReport>&x;</BatteryReport>')
        with self.assertRaises(ValueError):parse_battery_report(self.path)
    def test_unknown_root(self):
        self.path.write_text("<Unrelated/>")
        with self.assertRaises(ValueError):parse_battery_report(self.path)
    def test_unknown_data(self):
        self.path.write_text("<BatteryReport><Battery><DesignCapacity>foo</DesignCapacity></Battery></BatteryReport>")
        self.assertEqual(parse_battery_report(self.path)["batteries"],[])


class CliTests(unittest.TestCase):
    def test_real_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"snapshot.json"
            x=subprocess.run([sys.executable,"-m","powerleak","snapshot","--output",str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertEqual(read_snapshot(path)["kind"],"battery_snapshot")
    def test_compare_cli(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"before.json";b=Path(d)/"after.json";r=Path(d)/"report.json"
            write_json(virtual_snapshot(80),a);write_json(virtual_snapshot(60,"2026-01-01T08:00:00+00:00"),b)
            x=subprocess.run([sys.executable,"-m","powerleak","compare",str(a),str(b),"--output",str(r)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertEqual(json.loads(r.read_text())["net_drop_pp_per_hour"],2.5)

if __name__=="__main__":unittest.main()
