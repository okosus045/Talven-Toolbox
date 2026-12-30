import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from foldertreemap.core import scan,Node,squarify,subtree_categories,save_new,Cancelled
class FolderTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def put(self,name,size):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(b"x"*size)
    def test_sizes(self):
        self.put("photos/a.jpg",100);self.put("photos/b.png",200);self.put("a.txt",50)
        r=scan(self.root)
        self.assertEqual(r.root.logical,350);self.assertEqual(r.root.files,3)
        self.assertEqual(r.category_totals,{"Images":300,"Documents":50})
        self.assertTrue(r.complete)
    def test_nested_totals(self):
        self.put("a/b/c.bin",25);self.put("a/d.txt",75)
        r=scan(self.root)
        a=r.root.children[0]
        self.assertEqual(a.logical,100);self.assertEqual(a.files,2);self.assertEqual(subtree_categories(a),{"Documents":75,"Other":25})
    def test_empty(self):
        r=scan(self.root);self.assertEqual(r.root.logical,0);self.assertTrue(r.complete)
    def test_relative_report(self):
        self.put("folder/document.txt",7)
        r=scan(self.root).report()
        self.assertNotIn(str(self.root),json.dumps(r))
        self.assertIn("folder/document.txt",[x["path"] for x in r["items"]])
    def test_link_skip(self):
        self.put("inside.txt",10)
        try:(self.root/"link").symlink_to(self.root.parent,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest("symlinks unsupported")
        r=scan(self.root);self.assertEqual(r.root.logical,10);self.assertFalse(r.complete)
        self.assertIn("link",[x["code"] for x in r.issues])
    def test_depth_bound(self):
        self.put("a/b/c",10)
        r=scan(self.root,max_depth=1)
        self.assertFalse(r.complete);self.assertLess(r.root.logical,10)
    def test_entry_bound(self):
        self.put("a",1);self.put("b",2);self.put("c",3)
        r=scan(self.root,max_entries=2)
        self.assertFalse(r.complete);self.assertEqual(r.entries,2)
    def test_cancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):scan(self.root,e)
    def test_no_content_reads(self):
        self.put("secret.txt",4)
        with patch("builtins.open",side_effect=AssertionError("content read")):
            r=scan(self.root)
        self.assertEqual(r.root.logical,4)
    def test_hardlinks_count_entries(self):
        self.put("a.txt",10)
        try:os.link(self.root/"a.txt",self.root/"b.txt")
        except OSError:self.skipTest("hardlinks unsupported")
        r=scan(self.root)
        self.assertEqual(r.root.logical,20);self.assertEqual(r.hardlink_entries,2)
    def test_allocated_distinct(self):
        self.put("a.txt",10)
        r=scan(self.root);st=(self.root/"a.txt").stat()
        expected=st.st_blocks*512 if hasattr(st,"st_blocks") else None
        self.assertEqual(r.root.allocated,expected)
    def test_no_overwrite(self):
        p=self.root/"output.json";p.write_text("unchanged")
        with self.assertRaises(FileExistsError):save_new(scan(self.root).report(),p)
        self.assertEqual(p.read_text(),"unchanged")
    def test_cli(self):
        self.put("a.txt",5)
        r=subprocess.run([sys.executable,"-m","foldertreemap",str(self.root),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["logical_bytes"],5)

class LayoutTests(unittest.TestCase):
    def nodes(self,weights):return [Node(str(i),str(i),"file",w) for i,w in enumerate(weights)]
    def test_area_weights(self):
        tiles=squarify(self.nodes([50,30,20]),400,300)
        self.assertEqual(len(tiles),3)
        self.assertAlmostEqual(sum(t.rect.w*t.rect.h for t in tiles),120000,places=5)
        for tile in tiles:self.assertAlmostEqual(tile.rect.w*tile.rect.h/120000,tile.node.logical/100,places=7)
    def test_overlap(self):
        tiles=squarify(self.nodes([25,20,19,14,9,6,4,3]),600,350)
        for i,a in enumerate(tiles):
            r=a.rect
            self.assertGreaterEqual(r.x,-1e-6);self.assertGreaterEqual(r.y,-1e-6)
            self.assertLessEqual(r.x+r.w,600+1e-6);self.assertLessEqual(r.y+r.h,350+1e-6)
            for b in tiles[i+1:]:
                s=b.rect;overlap=max(0,min(r.x+r.w,s.x+s.w)-max(r.x,s.x))*max(0,min(r.y+r.h,s.y+s.h)-max(r.y,s.y))
                self.assertLess(overlap,1e-5)
    def test_zero_ignored(self):
        self.assertEqual(squarify(self.nodes([0,0]),100,100),[])
    def test_other_group(self):
        tiles=squarify(self.nodes([1]*20),100,100,max_tiles=5)
        self.assertEqual(len(tiles),5)
        group=[t.node for t in tiles if t.node.kind=="group"][0]
        self.assertEqual(group.logical,16);self.assertEqual(len(group.children),16)
    def test_extreme_ratios(self):
        tiles=squarify(self.nodes([10**20,1,1]),200,100)
        self.assertTrue(tiles)
        for t in tiles:
            self.assertLessEqual(t.rect.x+t.rect.w,200+1e-5);self.assertLessEqual(t.rect.y+t.rect.h,100+1e-5)
if __name__=="__main__":unittest.main()
