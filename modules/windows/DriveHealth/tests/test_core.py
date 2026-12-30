import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch
from drivehealth.core import (parse_windows,parse_lsblk,sysfs_inventory,sysfs_temperature,parse_smart,smart_command,
                              windows_command,WINDOWS_SCRIPT,inventory,write_report,describe,numeric,Cancelled)

def encoded(doc):return json.dumps(doc).encode()

class WindowsTests(unittest.TestCase):
    def test_sanitize_and_reported_values(self):
        raw=encoded({"disks":[{"size_bytes":1000000000,"media_type":"SSD","bus_type":"NVMe","health":"Healthy","operational":["OK"],
                              "reliability_status":"reported","temperature_c":31,"wear_percent_used":4,"power_on_hours":50,
                              "read_errors_uncorrected":0,"serial":"PRIVATE-SERIAL","FriendlyName":"PRIVATE-NAME","DeviceId":"PRIVATE-ID"}],
                     "truncated":False})
        rows,truncated=parse_windows(raw);d=rows[0]
        self.assertFalse(truncated);self.assertEqual(d["temperature_c"],31);self.assertEqual(d["health"],"Healthy")
        self.assertEqual(d["wear_percent_used"],4);self.assertEqual(d["read_errors_uncorrected"],0)
        self.assertNotIn("PRIVATE",json.dumps(rows))
    def test_unavailable_not_zero(self):
        rows,_=parse_windows(encoded({"disks":[{"reliability_status":"unavailable","temperature_c":0,"health":"Unknown"}]}))
        d=rows[0];self.assertIsNone(d["temperature_c"]);self.assertIsNone(d["wear_percent_used"])
        self.assertEqual(d["health"],"Unknown")
    def test_unknown_values_filtered(self):
        rows,_=parse_windows(encoded({"disks":[{"bus_type":"PRIVATE","health":"PRIVATE","operational":["PRIVATE"],"reliability_status":"reported","temperature_c":255,"wear_percent_used":255}]}))
        self.assertNotIn("PRIVATE",json.dumps(rows));self.assertIsNone(rows[0]["temperature_c"])
        self.assertIsNone(rows[0]["wear_percent_used"])
    def test_whitelist(self):
        cmd=windows_command()
        self.assertIn("-NoProfile",cmd);self.assertIn("-NonInteractive",cmd)
        self.assertEqual(cmd[-1],WINDOWS_SCRIPT)
        self.assertIn("Get-PhysicalDisk",WINDOWS_SCRIPT);self.assertIn("Get-StorageReliabilityCounter",WINDOWS_SCRIPT)
        for word in ("Set-PhysicalDisk","Reset-PhysicalDisk","Start-StorageJob","SerialNumber","FriendlyName","RunAs"):
            self.assertNotIn(word,WINDOWS_SCRIPT)
    def test_windows_fixture(self):
        r=inventory(system="Windows",runner=lambda args,cancel,timeout:(encoded({"disks":[{"health":"Warning"}]}),0,None))
        self.assertEqual(r["disks"][0]["health"],"Warning")
        self.assertIsNone(r["disks"][0]["temperature_c"])
    def test_windows_query_failure(self):
        r=inventory(system="Windows",runner=lambda args,cancel,timeout:(None,1,"query unavailable"))
        self.assertEqual(r["disks"],[]);self.assertIn("query unavailable",r["errors"])

class LinuxTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def write(self,relative,contents):
        p=self.root/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(str(contents))
    def test_lsblk_and_disk_sensor(self):
        self.write("sda/device/hwmon/hwmon1/name","drivetemp")
        self.write("sda/device/hwmon/hwmon1/temp1_input","32500")
        self.write("sda/device/state","running")
        data={"blockdevices":[{"name":"sda","type":"disk","size":500000000,"rota":True,"tran":"sata","serial":"PRIVATE"},
                              {"name":"sda1","type":"part","size":1000}]}
        rows,names,truncated=parse_lsblk(encoded(data),self.root)
        self.assertEqual(names,["sda"]);self.assertEqual(rows[0]["temperature_c"],32.5)
        self.assertEqual(rows[0]["health"],"Unknown");self.assertFalse(truncated)
        self.assertNotIn("sda",json.dumps(rows));self.assertNotIn("PRIVATE",json.dumps(rows))
    def test_ignore_unrelated_sensor(self):
        self.write("nvme0n1/device/hwmon/hwmon0/name","coretemp")
        self.write("nvme0n1/device/hwmon/hwmon0/temp1_input","45000")
        self.assertIsNone(sysfs_temperature(self.root,"nvme0n1"))
    def test_sysfs_fallback(self):
        self.write("sda/size","1000");self.write("sda/queue/rotational","1")
        self.write("sda1/partition","1");self.write("loop0/size","10")
        rows,names,_=sysfs_inventory(self.root)
        self.assertEqual(names,["sda"]);self.assertEqual(rows[0]["size_bytes"],512000)
    def test_invalid_kernel_name(self):
        rows,names,_=parse_lsblk(encoded({"blockdevices":[{"name":"../../secret","type":"disk","size":100}]}),self.root)
        self.assertEqual(rows,[]);self.assertEqual(names,[])
        with self.assertRaises(ValueError):smart_command("/usr/sbin/smartctl","../../secret")
    def test_linux_fixture_no_smart_default(self):
        calls=[]
        def runner(args,cancel,timeout):
            calls.append(args)
            return encoded({"blockdevices":[{"name":"sda","type":"disk","size":12345,"rota":False,"tran":"usb"}]}),0,None
        with patch("drivehealth.core.fixed_exe",return_value="/usr/bin/lsblk"):
            r=inventory(system="Linux",runner=runner,sysfs=self.root)
        self.assertEqual(len(calls),1);self.assertIn("NAME,TYPE,SIZE,ROTA,TRAN",calls[0])
        self.assertEqual(r["disks"][0]["bus_type"],"USB")
        self.assertNotIn("sda",json.dumps(r))
    def test_linux_fallback_failed_query(self):
        self.write("nvme0n1/size","2048")
        with patch("drivehealth.core.fixed_exe",return_value="/usr/bin/lsblk"):
            r=inventory(system="Linux",runner=lambda *a,**k:(None,1,"unavailable"),sysfs=self.root)
        self.assertEqual(r["disks"][0]["size_bytes"],1048576)
        self.assertIn("fallback",str(r["errors"]))

class SmartTests(unittest.TestCase):
    def test_fixed_readonly(self):
        self.assertEqual(smart_command("/usr/sbin/smartctl","sda"),["/usr/sbin/smartctl","-n","standby","-H","-A","-j","/dev/sda"])
    def test_smart_failed_valid_evidence(self):
        data={"smart_status":{"passed":False},"temperature":{"current":40},"serial_number":"PRIVATE"}
        d,state=parse_smart(encoded(data),8)
        self.assertEqual(d["health"],"SMART failed (reported)");self.assertEqual(state,"reported")
        self.assertNotIn("PRIVATE",json.dumps(d))
    def test_smart_partial_bitmask(self):
        d,state=parse_smart(encoded({"smart_status":{"passed":True}}),4)
        self.assertEqual(state,"reported partial")
    def test_standby_unavailable(self):
        d,state=parse_smart(encoded({"messages":[{"string":"PRIVATE"}]}),2)
        self.assertEqual(state,"unavailable");self.assertEqual(d["health"],"Unknown")
    def test_nvme_fields(self):
        data={"nvme_smart_health_information_log":{"temperature":37,"percentage_used":105,"media_errors":2,"critical_warning":1,"power_on_hours":100}}
        d,state=parse_smart(encoded(data),0)
        self.assertEqual(d["wear_percent_used"],105)
        self.assertEqual(d["nvme_media_errors"],2);self.assertEqual(d["temperature_c"],37)
    def test_numeric(self):
        self.assertIsNone(numeric(True));self.assertIsNone(numeric(float("nan")));self.assertIsNone(numeric(10**1000))
        self.assertEqual(numeric("12345"),12345)

class CliTests(unittest.TestCase):
    def test_actual_inventory_no_smart(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            x=subprocess.run([sys.executable,"-m","drivehealth","inspect","--output",str(p)],capture_output=True,text=True,timeout=45)
            self.assertEqual(x.returncode,0,x.stderr)
            r=json.loads(p.read_text());self.assertFalse(r["smart_requested"])
            self.assertEqual(r["kind"],"drive_health_evidence")
    def test_export_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";write_report({"a":1},p)
            with self.assertRaises(FileExistsError):write_report({"a":2},p)
            self.assertEqual(json.loads(p.read_text()),{"a":1})
    def test_cancel(self):
        with self.assertRaises(Cancelled):
            inventory(system="Windows",cancel=lambda:True,runner=lambda *a,**k:(None,None,"cancelled"))

if __name__=="__main__":unittest.main()
