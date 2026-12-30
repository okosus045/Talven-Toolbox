import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from printproof.core import compute
from printproof.images import open_image,render_page,export_png
try:
    from PIL import Image
except ImportError:
    Image=None

class GeometryTests(unittest.TestCase):
    def test_fit(self):
        p=compute(1000,500,"A4")
        self.assertAlmostEqual(p.image.w,200)
        self.assertAlmostEqual(p.image.h,100)
        self.assertAlmostEqual(p.retained_percent,100)
        self.assertAlmostEqual(p.effective_dpi,127)
    def test_fill(self):
        p=compute(1000,500,"A4",mode="fill")
        self.assertAlmostEqual(p.image.h,287)
        self.assertAlmostEqual(p.image.w,574)
        self.assertAlmostEqual(p.visible.w,200)
        self.assertAlmostEqual(p.retained_percent,200/574*100)
        self.assertTrue(any("cropped" in x for x in p.warnings))
    def test_actual(self):
        p=compute(3000,3000,mode="actual",source_dpi=300)
        self.assertAlmostEqual(p.image.w,254)
        self.assertAlmostEqual(p.effective_dpi,300)
        self.assertAlmostEqual(p.scale_percent,100)
        self.assertLess(p.retained_percent,100)
    def test_orientation(self):
        p=compute(1200,800,"A4","landscape")
        self.assertEqual((p.paper.w,p.paper.h),(297,210))
    def test_asymmetric_margins(self):
        p=compute(1000,1000,margins=(10,20,30,40))
        self.assertEqual((p.printable.x,p.printable.y,p.printable.w,p.printable.h),(40,10,150,257))
    def test_invalid_margins(self):
        for margins in ((1000,0,0,0),(-1,0,0,0),(float("nan"),0,0,0)):
            with self.assertRaises(ValueError):compute(10,10,margins=margins)
    def test_invalid_dpi(self):
        with self.assertRaises(ValueError):compute(10,10,source_dpi=0)
    def test_invalid_dimensions(self):
        with self.assertRaises(ValueError):compute(0,10)
    def test_borderless_warning(self):
        p=compute(1200,800,margins=(0,0,0,0))
        self.assertTrue(any("borderless" in x for x in p.warnings))
    def test_exact_fit_source_box(self):
        p=compute(1200,800)
        x0,y0,x1,y1=p.source_box
        self.assertAlmostEqual(x0,0);self.assertAlmostEqual(y0,0);self.assertAlmostEqual(x1,1200);self.assertAlmostEqual(y1,800)
    def test_cli_geometry(self):
        r=subprocess.run([sys.executable,"-m","printproof","layout","1000","500","--mode","fill","--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["mode"],"fill")

@unittest.skipIf(Image is None,"Pillow optional")
class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.source=self.root/"source.png"
        Image.new("RGB",(800,400),"red").save(self.source)
    def tearDown(self):self.tmp.cleanup()
    def test_open(self):
        im=open_image(self.source);self.assertEqual(im.size,(800,400));self.assertEqual(im.mode,"RGBA")
    def test_preview_dimensions(self):
        im=open_image(self.source);p=compute(*im.size)
        view=render_page(im,p,96,False)
        self.assertEqual(view.size,(794,1123))
        self.assertEqual(view.getpixel((0,0)),(255,255,255))
        self.assertEqual(view.getpixel((397,561)),(255,0,0))
    def test_fill_crops_center(self):
        im=Image.new("RGBA",(300,100),"green")
        p=compute(*im.size,"4x6",mode="fill")
        view=render_page(im,p,96,False)
        self.assertGreater(view.getpixel((view.width//2,view.height//2))[1],0)
        self.assertLess(p.retained_percent,100)
    def test_alpha_composite(self):
        im=Image.new("RGBA",(100,100),(255,0,0,0))
        view=render_page(im,compute(100,100),96,False)
        self.assertEqual(view.getpixel((view.width//2,view.height//2)),(255,255,255))
    def test_export_source_unchanged(self):
        original=self.source.read_bytes();im=open_image(self.source)
        dst=self.root/"preview.png";export_png(im,compute(*im.size),dst)
        self.assertEqual(original,self.source.read_bytes())
        with Image.open(dst) as preview:self.assertEqual(preview.format,"PNG")
        with self.assertRaises(FileExistsError):export_png(im,compute(*im.size),dst)
    def test_encoder_failure_preserves_racing_foreign_file(self):
        image=open_image(self.source);target=self.root/"race.png"
        class FailingPage:
            def save(self,*args,**kwargs):
                # Simulate another writer creating/replacing the output path
                # while encoding fails. This must not delete that foreign file.
                target.unlink(missing_ok=True)
                target.write_bytes(b"foreign replacement")
                raise OSError("synthetic encode failure")
        with patch("printproof.images.render_page",return_value=FailingPage()):
            with self.assertRaises(OSError):export_png(image,compute(*image.size),target)
        self.assertEqual(target.read_bytes(),b"foreign replacement")
    def test_exif_orientation(self):
        path=self.root/"rotated.jpg";im=Image.new("RGB",(100,200),"blue")
        exif=im.getexif();exif[274]=6;im.save(path,exif=exif)
        corrected=open_image(path)
        self.assertEqual(corrected.size,(200,100));self.assertEqual(corrected.info,{})
    def test_multiframe_rejected(self):
        path=self.root/"animated.gif";first=Image.new("RGB",(10,10),"red");second=Image.new("RGB",(10,10),"blue")
        first.save(path,save_all=True,append_images=[second],duration=100)
        with self.assertRaises(ValueError):open_image(path)
    def test_bad_image(self):
        path=self.root/"bad.png";path.write_bytes(b"not an image")
        with self.assertRaises(OSError):open_image(path)
    def test_cli_preview(self):
        target=self.root/"preview.png"
        r=subprocess.run([sys.executable,"-m","printproof","preview",str(self.source),"--output",str(target),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(target.exists())
if __name__=="__main__":unittest.main()
