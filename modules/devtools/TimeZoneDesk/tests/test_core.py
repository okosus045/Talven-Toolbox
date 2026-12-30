import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime,timezone
from timezonedesk.core import (convert,overlap,parse_rule,get_zone,resolve_local,parse_date,parse_clock,
                               conversion_text,overlap_text,write_text,merged,intersect)


class ConversionTests(unittest.TestCase):
    def require(self,*names):
        for name in names:
            try:get_zone(name)
            except ValueError:self.skipTest("local timezone DB unavailable")
    def test_utc(self):
        r=convert("UTC","2026-01-05","09:15",["UTC"])
        self.assertEqual(r["status"],"resolved")
        self.assertEqual(r["selected"]["utc"],"2026-01-05T09:15:00+00:00")
    def test_fractional_offset(self):
        self.require("Asia/Kathmandu")
        r=convert("UTC","2026-01-05","12:00",["Asia/Kathmandu"])
        self.assertEqual(r["selected"]["zones"][1]["local"],"2026-01-05T17:45:00+05:45")
    def test_day_rollover(self):
        self.require("Asia/Tokyo")
        r=convert("UTC","2026-01-05","20:00",["Asia/Tokyo"])
        self.assertIn("2026-01-06",r["selected"]["zones"][1]["local"])
    def test_gap(self):
        self.require("America/New_York")
        r=convert("America/New_York","2026-03-08","02:30",["UTC"])
        self.assertEqual(r["status"],"nonexistent");self.assertIsNone(r["selected"])
    def test_fold(self):
        self.require("America/New_York")
        r=convert("America/New_York","2026-11-01","01:30",["UTC"])
        self.assertEqual(r["status"],"ambiguous");self.assertEqual(len(r["choices"]),2)
        self.assertEqual(r["choices"][0]["utc"],"2026-11-01T05:30:00+00:00")
        self.assertEqual(r["choices"][1]["utc"],"2026-11-01T06:30:00+00:00")
        self.assertIsNone(r["selected"])
    def test_fold_explicit_choice(self):
        self.require("America/New_York")
        r=convert("America/New_York","2026-11-01","01:30",["UTC"],"later")
        self.assertEqual(r["status"],"resolved");self.assertEqual(r["selected"]["utc"],"2026-11-01T06:30:00+00:00")
    def test_invalid_inputs(self):
        for d in ("2026-02-30","20260101","1899-01-01"):
            with self.assertRaises(ValueError):parse_date(d)
        for t in ("24:00","10:60","9:00"):
            with self.assertRaises(ValueError):parse_clock(t)
        with self.assertRaises(ValueError):convert("UTC","2026-01-01","12:00",["Unknown/Zone"])
        with self.assertRaises(ValueError):convert("UTC","2026-01-01","12:00",[])
    def test_aware_rejected(self):
        with self.assertRaises(ValueError):resolve_local(datetime.now(timezone.utc),timezone.utc)

class OverlapTests(unittest.TestCase):
    def require(self,*names):
        for name in names:
            try:get_zone(name)
            except ValueError:self.skipTest("local timezone DB unavailable")
    def test_standard_overlap(self):
        self.require("Europe/London","America/New_York")
        rules=[parse_rule("Europe/London=09:00-17:00"),parse_rule("America/New_York=09:00-17:00")]
        r=overlap("UTC","2026-01-05",rules)
        self.assertTrue(r["coverage_complete"])
        self.assertEqual(len(r["windows"]),1);self.assertEqual(r["windows"][0]["minutes"],180)
        self.assertEqual(r["windows"][0]["utc_start"],"2026-01-05T14:00:00+00:00")
    def test_season_differences(self):
        self.require("Europe/London","America/New_York")
        rules=[parse_rule("Europe/London=09:00-17:00"),parse_rule("America/New_York=09:00-17:00")]
        r=overlap("UTC","2026-03-15",rules)
        self.assertEqual(r["windows"][0]["minutes"],240)
    def test_overnight(self):
        r=overlap("UTC","2026-01-05",[parse_rule("UTC=22:00-02:00")])
        self.assertEqual([x["minutes"] for x in r["windows"]],[120,120])
        self.assertEqual(r["windows"][0]["utc_start"],"2026-01-05T00:00:00+00:00")
    def test_weekday_only(self):
        weekday=overlap("UTC","2026-01-05",[parse_rule("UTC=09:00-17:00",True)])
        saturday=overlap("UTC","2026-01-03",[parse_rule("UTC=09:00-17:00",True)])
        self.assertEqual(len(weekday["windows"]),1);self.assertEqual(saturday["windows"],[])
    def test_friday_overnight_saturday(self):
        r=overlap("UTC","2026-01-03",[parse_rule("UTC=22:00-02:00",True)])
        self.assertEqual(len(r["windows"]),1);self.assertEqual(r["windows"][0]["minutes"],120)
    def test_minimum_length(self):
        r=overlap("UTC","2026-01-05",[parse_rule("UTC=09:00-09:20")],30)
        self.assertEqual(r["windows"],[])
    def test_duplicate_rules_rejected(self):
        with self.assertRaises(ValueError):overlap("UTC","2026-01-05",[parse_rule("UTC=09:00-17:00"),parse_rule("UTC=10:00-15:00")])
    def test_bad_rule(self):
        for item in ("UTC=09:00-09:00","UTC=25:00-17:00","bad"):
            with self.assertRaises(ValueError):parse_rule(item)
    def test_gap_boundary_incomplete(self):
        self.require("America/New_York")
        r=overlap("America/New_York","2026-03-08",[parse_rule("America/New_York=02:30-04:00")])
        self.assertFalse(r["coverage_complete"]);self.assertEqual(r["windows"],[])
    def test_fold_boundary_incomplete(self):
        self.require("America/New_York")
        r=overlap("America/New_York","2026-11-01",[parse_rule("America/New_York=01:30-04:00")])
        self.assertFalse(r["coverage_complete"]);self.assertEqual(r["windows"],[])
    def test_missing_source_day(self):
        self.require("Pacific/Apia")
        r=overlap("Pacific/Apia","2011-12-30",[parse_rule("UTC=09:00-17:00")])
        self.assertFalse(r["coverage_complete"]);self.assertIsNone(r["utc_window"])
    def test_dst_day_window_length(self):
        self.require("America/New_York")
        r=overlap("America/New_York","2026-03-08",[parse_rule("America/New_York=00:00-23:59")])
        self.assertEqual(r["windows"][0]["minutes"],1379)
    def test_end_exclusive(self):
        self.assertEqual(intersect([(1,2)],[(2,3)]),[])
        self.assertEqual(merged([(1,2),(2,3)]),[(1,3)])

class CliTests(unittest.TestCase):
    def test_local_export(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"plan.txt"
            cmd=[sys.executable,"-m","timezonedesk","convert","--source","UTC","--date","2026-01-05","--time","12:00","--zone","UTC","--output",str(out)]
            x=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            previous=out.read_text()
            self.assertIn("2026-01-05T12:00:00+00:00",previous)
            self.assertEqual(subprocess.run(cmd,capture_output=True,timeout=10).returncode,2)
            self.assertEqual(previous,out.read_text())
    def test_overlap_cli(self):
        x=subprocess.run([sys.executable,"-m","timezonedesk","overlap","--source","UTC","--date","2026-01-05","--work","UTC=09:00-10:00"],capture_output=True,text=True,timeout=10)
        self.assertEqual(x.returncode,0,x.stderr);self.assertIn("60 minutes",x.stdout)

if __name__=="__main__":unittest.main()
