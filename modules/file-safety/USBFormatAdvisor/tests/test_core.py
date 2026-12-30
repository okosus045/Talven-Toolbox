import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from usbformatadvisor.core import Inventory,Entry,assess,scan,advise,capacity_bytes,cluster_bytes,path_issues,save_report,Cancelled,FAT32_MAX_FILE

class EstimateTests(unittest.TestCase):
    def inv(self,*entries,complete=True):return Inventory(list(entries),complete,"folder",[],0)
    def test_fat32_boundary(self):
        inv=self.inv(Entry("exact.bin","file",FAT32_MAX_FILE),Entry("too-big.bin","file",FAT32_MAX_FILE+1))
        r=assess(inv,"FAT32",20*1024**3)
        self.assertEqual(r.summary["fat32_oversize_files"],1)
        self.assertEqual(r.summary["assessment"],"fat32-file-limit-exceeded")
        self.assertEqual(r.issues[0]["path"],"too-big.bin")
    def test_exfat_no_claim_limit(self):
        r=assess(self.inv(Entry("big.bin","file",2**32)),"exFAT",10*1024**3)
        self.assertIsNone(r.summary["fat32_max_file_bytes"]);self.assertEqual(r.summary["fat32_oversize_files"],0)
    def test_cluster_rounding(self):
        r=assess(self.inv(Entry("a","file",1),Entry("b","file",1025),Entry("empty","file",0)),"NTFS",10000,1)
        self.assertEqual(r.summary["logical_bytes"],1026)
        self.assertEqual(r.summary["estimated_file_allocation_bytes"],3072)
        self.assertEqual(r.summary["estimated_cluster_overhead_bytes"],2046)
    def test_logical_capacity(self):
        r=assess(self.inv(Entry("a","file",100)),"NTFS",99)
        self.assertEqual(r.summary["capacity_status"],"observed-logical-exceeds-free")
        self.assertGreater(r.summary["risk_count"],0)
    def test_estimated_capacity(self):
        r=assess(self.inv(Entry("a","file",1)),"NTFS",100,1)
        self.assertEqual(r.summary["capacity_status"],"estimated-allocation-exceeds-free")
    def test_partial_not_fit(self):
        r=assess(self.inv(Entry("a","file",1),complete=False),"NTFS",100000)
        self.assertEqual(r.summary["capacity_status"],"unknown-partial-inventory")
    def test_path_rules(self):
        for path in ("CON.txt","foo:bar","test. ","../file","x"*256):
            self.assertTrue(path_issues(path))
        self.assertFalse(path_issues("folder/normal.txt"))
    def test_case_collision(self):
        r=assess(self.inv(Entry("FILE.txt","file",1),Entry("file.txt","file",2)),"FAT32",100000)
        self.assertEqual(r.summary["portable_collision_groups"],1)
    def test_redacted_default(self):
        r=assess(self.inv(Entry("private-filename.bin","file",2**32)),"FAT32",10*1024**3)
        self.assertNotIn("private-filename",json.dumps(r.report()))
        self.assertIn("private-filename",json.dumps(r.report(True)))
    def test_capacity_bytes(self):
        self.assertEqual(capacity_bytes(".5","GiB"),536870912)
        for val in ("nan","-1","1.5"):
            with self.assertRaises(ValueError):capacity_bytes(val,"bytes")
    def test_cluster_validation(self):
        self.assertEqual(cluster_bytes(32),32768)
        with self.assertRaises(ValueError):cluster_bytes(3)
    def test_risk_count_beyond_details(self):
        with patch("usbformatadvisor.core.MAX_DETAILS",1):
            r=assess(self.inv(Entry("CON.txt","file",1),Entry("huge.bin","file",2**32)),"FAT32",10*1024**3)
        self.assertTrue(r.summary["issue_details_truncated"]);self.assertEqual(r.summary["risk_count"],1)

class ScanTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def test_selected_file(self):
        p=self.root/"file.txt";p.write_bytes(b"synthetic")
        r=advise(p,"FAT32",100000)
        self.assertEqual(r.summary["source_kind"],"file");self.assertEqual(r.summary["logical_bytes"],9)
    def test_nested_metadata(self):
        (self.root/"nested").mkdir();(self.root/"nested"/"a").write_bytes(b"abc");(self.root/"b").write_bytes(b"1234")
        r=advise(self.root,"NTFS",100000)
        self.assertEqual(r.summary["logical_bytes"],7);self.assertEqual(r.summary["directories"],1)
    @unittest.skipIf(os.name=="nt","sparse fixture not guaranteed allocated sparsely on Windows")
    def test_sparse_4gb_metadata_only(self):
        p=self.root/"sparse.bin"
        with p.open("wb") as file:file.truncate(2**32)
        r=advise(p,"FAT32",10*1024**3)
        self.assertEqual(r.summary["largest_file_bytes"],2**32);self.assertEqual(r.summary["fat32_oversize_files"],1)
    def test_no_content_reads(self):
        p=self.root/"x.txt";p.write_bytes(b"synthetic")
        with patch("builtins.open",side_effect=AssertionError("content read")):
            r=advise(self.root,"NTFS",100000)
        self.assertEqual(r.summary["logical_bytes"],9)
        self.assertEqual(p.read_bytes(),b"synthetic")
    def test_link_skip(self):
        try:(self.root/"link").symlink_to(self.root.parent,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest("symlinks unsupported")
        r=advise(self.root,"FAT32",100000)
        self.assertFalse(r.summary["inventory_complete"])
        self.assertIn("link-skipped",[x["code"] for x in r.issues])
    def test_entry_limit(self):
        for i in range(3):(self.root/str(i)).write_text("x")
        r=advise(self.root,"NTFS",100000,max_entries=2)
        self.assertFalse(r.summary["inventory_complete"]);self.assertEqual(r.summary["observed_entries"],2)
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):advise(self.root,"NTFS",100,event=e)
    def test_no_overwrite(self):
        p=self.root/"report.json";p.write_text("unchanged")
        r=advise(self.root,"NTFS",100000)
        with self.assertRaises(FileExistsError):save_report(r,p)
        self.assertEqual(p.read_text(),"unchanged")
    def test_cli(self):
        p=self.root/"synthetic.txt";p.write_text("test")
        r=subprocess.run([sys.executable,"-m","usbformatadvisor",str(p),"--filesystem","FAT32","--free-gib","1","--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["logical_bytes"],4)
        self.assertNotIn("synthetic.txt",r.stdout)
if __name__=="__main__":unittest.main()
