from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from appcompatdoctor.core import inspect_pe,diagnose,write_report,describe,PEError,Cancelled

def fixture(machine=0x8664,bits=64,names=("KERNEL32.dll","local.dll"),delay_names=(),dll=False,terminate=True,delay_va=False):
    """Synthetic header/table data only; no entry point or executable code."""
    data=bytearray(0x1000);data[:2]=b"MZ";struct.pack_into("<I",data,0x3c,0x80)
    data[0x80:0x84]=b"PE\0\0"
    opt_size=240 if bits==64 else 224
    chars=2|(0x2000 if dll else 0)
    struct.pack_into("<HHIIIHH",data,0x84,machine,1,0,0,0,opt_size,chars)
    opt=0x98
    struct.pack_into("<H",data,opt,0x20b if bits==64 else 0x10b)
    base=0x400000
    struct.pack_into("<Q" if bits==64 else "<I",data,opt+(24 if bits==64 else 28),base)
    struct.pack_into("<I",data,opt+60,0x200)
    struct.pack_into("<H",data,opt+68,3)
    countoff=108 if bits==64 else 92;diroff=112 if bits==64 else 96
    struct.pack_into("<I",data,opt+countoff,16)
    sec=opt+opt_size;data[sec:sec+6]=b".idata"
    struct.pack_into("<IIII",data,sec+8,0x800,0x1000,0x800,0x200)
    if names:
        struct.pack_into("<II",data,opt+diroff+8,0x1000,20*(len(names)+(1 if terminate else 0)))
        for i,name in enumerate(names):
            name_addr=0x1200+i*64
            struct.pack_into("<IIIII",data,0x200+20*i,0,0,0,name_addr,0)
            raw=name.encode("ascii")+b"\0";off=0x200+(name_addr-0x1000)
            data[off:off+len(raw)]=raw
    if delay_names:
        struct.pack_into("<II",data,opt+diroff+13*8,0x1100,32*(len(delay_names)+1))
        for i,name in enumerate(delay_names):
            name_addr=0x1400+i*64
            struct.pack_into("<IIIIIIII",data,0x300+32*i,0 if delay_va else 1,name_addr+base if delay_va else name_addr,0,0,0,0,0,0)
            raw=name.encode("ascii")+b"\0";off=0x200+name_addr-0x1000
            data[off:off+len(raw)]=raw
    return bytes(data)

class ParseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def file(self,data,name="fixture.exe"):
        p=self.root/name;p.write_bytes(data);return p
    def test_pe64_normal(self):
        r=inspect_pe(self.file(fixture()))
        self.assertEqual(r["architecture"],"x64");self.assertEqual(r["pe_type"],"PE32+")
        self.assertEqual(r["subsystem"],"Windows console");self.assertTrue(r["import_coverage_complete"])
        self.assertEqual([x["name"] for x in r["imports"]],["KERNEL32.dll","local.dll"])
    def test_pe32(self):
        r=inspect_pe(self.file(fixture(machine=0x14c,bits=32)))
        self.assertEqual(r["architecture"],"x86");self.assertEqual(r["pe_type"],"PE32")
    def test_delay_rva(self):
        r=inspect_pe(self.file(fixture(delay_names=("later.dll",))))
        self.assertIn({"name":"later.dll","kind":"delay"},r["imports"])
        self.assertTrue(r["import_coverage_complete"])
    def test_delay_legacy_va(self):
        r=inspect_pe(self.file(fixture(machine=0x14c,bits=32,delay_names=("later.dll",),delay_va=True)))
        self.assertIn({"name":"later.dll","kind":"delay"},r["imports"])
    def test_missing_terminator(self):
        r=inspect_pe(self.file(fixture(terminate=False)))
        self.assertFalse(r["import_coverage_complete"])
        self.assertTrue(any("terminator" in x for x in r["warnings"]))
    def test_unsafe_import_name(self):
        r=inspect_pe(self.file(fixture(names=("..\\secret.dll",))))
        self.assertEqual(r["imports"],[]);self.assertFalse(r["import_coverage_complete"])
        self.assertNotIn("secret",json.dumps(r))
    def test_bad_rva(self):
        data=bytearray(fixture());struct.pack_into("<I",data,0x200+12,0xffffffff)
        r=inspect_pe(self.file(data))
        self.assertFalse(r["import_coverage_complete"])
        self.assertIn("local.dll",[x["name"] for x in r["imports"]])
    def test_truncated(self):
        with self.assertRaises(PEError):inspect_pe(self.file(fixture()[:100]))
    def test_non_pe(self):
        with self.assertRaises(PEError):inspect_pe(self.file(b"x"*100))
    def test_empty_imports(self):
        r=inspect_pe(self.file(fixture(names=())))
        self.assertEqual(r["imports"],[]);self.assertTrue(r["import_coverage_complete"])
    def test_no_execution_or_file_change(self):
        p=self.file(fixture());before=p.read_bytes()
        inspect_pe(p)
        self.assertEqual(p.read_bytes(),before)
    def test_cancel(self):
        with self.assertRaises(Cancelled):inspect_pe(self.file(fixture()),cancel=lambda:True)

class DiagnoseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.target=self.root/"target";self.target.mkdir()
    def tearDown(self):self.temp.cleanup()
    def file(self,names):
        p=self.root/"test.exe";p.write_bytes(fixture(names=names));return p
    def test_candidates(self):
        p=self.file(("KERNEL32.dll","api-ms-win-core-test.dll","local.dll","bad.dll","missing.dll"))
        (self.target/"LOCAL.DLL").write_bytes(fixture(names=(),dll=True))
        (self.target/"bad.dll").write_bytes(fixture(machine=0x14c,bits=32,names=(),dll=True))
        r=diagnose(p,self.target)
        by={x["name"]:x for x in r["dependencies"]}
        self.assertEqual(by["KERNEL32.dll"]["status"],"system_candidate_unknown")
        self.assertEqual(by["api-ms-win-core-test.dll"]["status"],"api_set_unknown")
        self.assertEqual(by["local.dll"]["status"],"local_machine_match")
        self.assertEqual(by["bad.dll"]["status"],"local_machine_mismatch")
        self.assertEqual(by["missing.dll"]["status"],"not_in_selected_folder")
        self.assertIn("Runtime dependency resolution unknown",describe(r))
    def test_local_non_pe(self):
        p=self.file(("file.dll",));(self.target/"file.dll").write_text("not a PE")
        self.assertEqual(diagnose(p,self.target)["dependencies"][0]["status"],"local_unreadable_or_not_pe")
    def test_local_non_dll(self):
        p=self.file(("file.dll",));(self.target/"file.dll").write_bytes(fixture(names=(),dll=False))
        self.assertEqual(diagnose(p,self.target)["dependencies"][0]["status"],"local_pe_not_dll")
    def test_case_collision(self):
        p=self.file(("file.dll",));(self.target/"file.dll").write_bytes(fixture(names=(),dll=True))
        (self.target/"FILE.DLL").write_bytes(fixture(names=(),dll=True))
        if len(list(self.target.iterdir()))<2:self.skipTest("case-insensitive filesystem")
        self.assertEqual(diagnose(p,self.target)["dependencies"][0]["status"],"local_ambiguous")
    def test_symlink_skipped(self):
        p=self.file(("file.dll",));external=self.root/"external.dll";external.write_bytes(fixture(names=(),dll=True))
        try:(self.target/"file.dll").symlink_to(external)
        except (OSError,NotImplementedError):self.skipTest("symlink not available")
        r=diagnose(p,self.target)
        self.assertEqual(r["dependencies"][0]["local_candidates"],0);self.assertEqual(r["target_skipped_entries"],1)
    def test_no_target(self):
        r=diagnose(self.file(("file.dll",)))
        self.assertEqual(r["dependencies"][0]["status"],"folder_not_selected")
    def test_merge_normal_delay(self):
        p=self.root/"test.exe";p.write_bytes(fixture(names=("file.dll",),delay_names=("FILE.DLL",)))
        r=diagnose(p);self.assertEqual(len(r["dependencies"]),1)
        self.assertEqual(r["dependencies"][0]["kinds"],["normal","delay"])
    def test_export_no_overwrite_privacy(self):
        p=self.file(("file.dll",));r=diagnose(p,self.target)
        o=self.root/"report.json";write_report(r,o)
        self.assertNotIn(str(self.root),o.read_text())
        with self.assertRaises(FileExistsError):write_report(r,o)

class CliTests(unittest.TestCase):
    def test_actual_static_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"fixture.exe";p.write_bytes(fixture());r=root/"report.json"
            x=subprocess.run([sys.executable,"-m","appcompatdoctor","inspect",str(p),"--target",str(root),"--output",str(r)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertEqual(json.loads(r.read_text())["metadata"]["architecture"],"x64")

if __name__=="__main__":unittest.main()
