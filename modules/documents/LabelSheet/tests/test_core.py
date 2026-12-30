import io
import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from labelsheet.core import Layout,assess,svg,png,save_new,validate_labels
try:
    from PIL import Image
    HAS_PIL=True
except ImportError: HAS_PIL=False
class Geometry(unittest.TestCase):
    def test_a4(self): self.assertEqual(Layout().geometry()[:2],(210,297))
    def test_letter(self): self.assertEqual(Layout("Letter").geometry()[:2],(215.9,279.4))
    def test_cell(self):
        w,h,cw,ch=Layout(rows=2,columns=2,margin_mm=10,gap_mm=2).geometry()
        self.assertAlmostEqual(cw,94);self.assertAlmostEqual(ch,137.5)
    def test_bounds(self):
        l=Layout();x,y,cw,ch=l.cell(23)
        self.assertAlmostEqual(x+cw,200);self.assertAlmostEqual(y+ch,287)
    def test_bad_rows(self):
        with self.assertRaises(ValueError): Layout(rows=0).geometry()
    def test_too_many(self):
        with self.assertRaises(ValueError): Layout(rows=100,columns=100).geometry()
    def test_invalid_floats(self):
        with self.assertRaises(ValueError): Layout(gap_mm=float("nan")).geometry()
    def test_no_space(self):
        with self.assertRaises(ValueError): Layout(margin_mm=110).geometry()
    def test_bad_dpi(self):
        with self.assertRaises(ValueError): Layout(dpi=301).geometry()
    def test_extra_labels(self): self.assertEqual(assess(Layout(rows=1,columns=1),["A","B"])["extra_labels"],1)
    def test_extra_blocks(self):
        with self.assertRaises(ValueError): svg(Layout(rows=1,columns=1),["A","B"],True)
    def test_overflow(self):
        l=Layout(rows=8,columns=10,font_pt=72)
        self.assertEqual(assess(l,["EXCESSIVE LABEL"])["overflow_labels"],[1])
        with self.assertRaises(ValueError): svg(l,["EXCESSIVE LABEL"])
        self.assertIn(b"clipPath",svg(l,["EXCESSIVE LABEL"],True))
    def test_svg_mm(self): self.assertIn(b'width="210mm" height="297mm"',svg(Layout(),["test"]))
    def test_xml_escape(self):
        s=svg(Layout(),["<script>&test"])
        self.assertNotIn(b"<script>",s)
        rt=ET.fromstring(s)
        self.assertEqual(rt.find("{http://www.w3.org/2000/svg}text").text,"<script>&test")
    def test_cyrillic(self): self.assertIn("Привет".encode(),svg(Layout(),["Привет"]))
    def test_control(self):
        with self.assertRaises(ValueError): validate_labels(["\x00"])
    def test_label_size(self):
        with self.assertRaises(ValueError): validate_labels(["x"*1001])
    def test_estimate_fallback(self):
        with patch("labelsheet.core._font",return_value=None): self.assertIn("estimate",assess(Layout(),["A"])["measurement"])
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"sheet.svg";save_new(p,b"first")
            with self.assertRaises(ValueError):save_new(p,b"second")
            self.assertEqual(p.read_bytes(),b"first")
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"sheet.svg"
            r=subprocess.run([sys.executable,"-m","labelsheet","--label","synthetic","--output",str(p)],capture_output=True)
            self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout)["label_count"],1);self.assertTrue(p.exists())
    @unittest.skipUnless(HAS_PIL,"optional Pillow")
    def test_png(self):
        image=Image.open(io.BytesIO(png(Layout(dpi=100),["fixture"])))
        self.assertEqual(image.size,(round(210/25.4*100),round(297/25.4*100)))
        self.assertAlmostEqual(image.info["dpi"][0],100,places=1)
    @unittest.skipUnless(HAS_PIL,"optional Pillow")
    def test_png_letter_dpi(self):
        im=Image.open(io.BytesIO(png(Layout(paper="Letter",dpi=72),["Привет"])))
        self.assertEqual(im.size,(612,792))
if __name__=="__main__": unittest.main()
