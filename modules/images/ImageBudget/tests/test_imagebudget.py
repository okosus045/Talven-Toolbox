import importlib.util
import io
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import imagebudget as ib
try:from PIL import Image,PngImagePlugin
except ImportError:Image=PngImagePlugin=None


class CoreTests(unittest.TestCase):
    def test_fit_aspect(self):self.assertEqual(ib.fit(400,200,100,100),(100,50));self.assertEqual(ib.fit(1,1000,1,10),(1,10));self.assertEqual(ib.fit(100,50,1000,1000),(100,50))
    def test_validate_options(self):
        for options in (ib.Options(target_bytes=0),ib.Options(max_width=0),ib.Options(quality_min=99),ib.Options(matte='white')):
            with self.assertRaises(ib.BudgetError):ib.validate(options)
    def test_missing_pillow_error(self):
        with mock.patch.dict(sys.modules,{'PIL':None}):
            with self.assertRaises(ib.BudgetError):ib.pillow()
    def test_binary_search_verified_size(self):
        options=ib.Options(target_bytes=600,quality_min=1,quality_max=95)
        with mock.patch('imagebudget.encode',side_effect=lambda px,f,q,m:b'x'*(q*10+100)):
            data,quality,smallest,count=ib.jpeg_search(None,options,{})
        self.assertEqual(quality,50);self.assertLessEqual(len(data),600);self.assertGreater(count,2)


@unittest.skipIf(Image is None,'Optional Pillow missing')
class ImageTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.src=self.root/'source.png';self.script=Path(ib.__file__).resolve()
    def tearDown(self):self.tmp.cleanup()
    def noise(self,size=(320,200)):
        rng=random.Random(101);pixels=bytes(rng.randrange(256) for _ in range(size[0]*size[1]*3));Image.frombytes('RGB',size,pixels).save(self.src);return self.src
    def alpha(self):
        im=Image.new('RGBA',(80,60),(255,0,0,0));im.paste((20,40,60,128),(20,10,60,40));im.save(self.src);return self.src
    def decode(self,result):return Image.open(io.BytesIO(result.data))
    def test_jpeg_actual_budget_and_unchanged_source(self):
        self.noise();before=self.src.read_bytes();r=ib.make_preview(self.src,ib.Options('jpeg',12000));self.assertLessEqual(len(r.data),12000);self.assertEqual(r.report['output_bytes'],len(r.data));self.assertEqual(self.decode(r).size,tuple(r.report['output_dimensions']));self.assertEqual(self.src.read_bytes(),before)
    def test_jpeg_resize_required_at_fixed_quality(self):
        self.noise((360,240));r=ib.make_preview(self.src,ib.Options('jpeg',2300,quality_min=90,quality_max=90));w,h=r.report['output_dimensions'];self.assertTrue(r.report['resized']);self.assertLess(w,360);self.assertLessEqual(len(r.data),2300);self.assertLess(abs(w/h-1.5),0.15)
    def test_png_lossless_rgba_pixels(self):
        self.alpha();r=ib.make_preview(self.src,ib.Options('png',10000,keep_dimensions=True));out=self.decode(r);self.assertEqual(out.mode,'RGBA');self.assertEqual(out.tobytes(),Image.open(self.src).tobytes());self.assertIsNone(r.report['jpeg_quality']);self.assertTrue(r.report['source_transparency'])
    def test_png_budget_downscale(self):
        self.noise((240,160));r=ib.make_preview(self.src,ib.Options('png',8000));self.assertTrue(r.report['resized']);self.assertLessEqual(len(r.data),8000);w,h=r.report['output_dimensions'];self.assertLess(abs(w/h-1.5),0.15)
    def test_transparent_jpeg_requires_explicit_matte(self):
        self.alpha()
        with self.assertRaisesRegex(ib.BudgetError,'matte'):ib.make_preview(self.src,ib.Options('jpeg',10000))
        r=ib.make_preview(self.src,ib.Options('jpeg',10000,matte='#ffffff'));out=self.decode(r);self.assertEqual(out.mode,'RGB');self.assertEqual(r.report['matte'],'#ffffff');self.assertTrue(all(x>235 for x in out.getpixel((0,0))))
    def test_palette_transparency_preserved(self):
        im=Image.new('P',(10,10));im.putpalette([255,0,0,0,0,255]+[0]*762);im.putpixel((1,1),1);im.save(self.src,transparency=0);r=ib.make_preview(self.src,ib.Options('png',10000));out=self.decode(r);self.assertEqual(out.mode,'RGBA');self.assertEqual(out.getpixel((0,0))[3],0);self.assertEqual(out.getpixel((1,1)),(0,0,255,255))
    def test_rgb_transparency_preserved(self):
        im=Image.new('RGB',(10,10),(100,20,30));im.save(self.src,transparency=(100,20,30));r=ib.make_preview(self.src,ib.Options('png',10000));self.assertEqual(self.decode(r).getpixel((0,0))[3],0)
    def test_impossible_budget_refuses(self):
        self.alpha()
        with self.assertRaises(ib.BudgetError):ib.make_preview(self.src,ib.Options('png',1))
    def test_keep_dimensions_refuses_too_small_budget(self):
        self.noise()
        with self.assertRaises(ib.BudgetError):ib.make_preview(self.src,ib.Options('jpeg',300,keep_dimensions=True))
    def test_max_dimensions_aspect(self):
        self.noise((320,160));r=ib.make_preview(self.src,ib.Options('png',100000,max_width=100,max_height=100));self.assertEqual(r.report['output_dimensions'],[100,50])
    def test_orientation_applied_and_metadata_stripped(self):
        self.src=self.root/'oriented.jpg';im=Image.new('RGB',(40,20),(180,20,30));exif=Image.Exif();exif[274]=6;exif[315]='Synthetic Demo';im.save(self.src,exif=exif)
        r=ib.make_preview(self.src,ib.Options('jpeg',10000));out=self.decode(r);self.assertEqual(out.size,(20,40));self.assertIsNone(out.getexif().get(315));self.assertEqual(r.report['metadata_policy'],'strip-source')
    def test_metadata_keep_explicit(self):
        self.src=self.root/'metadata.jpg';im=Image.new('RGB',(40,20),(0,0,0));exif=Image.Exif();exif[315]='Synthetic Demo';im.save(self.src,exif=exif)
        r=ib.make_preview(self.src,ib.Options('jpeg',10000,keep_metadata=True));self.assertEqual(self.decode(r).getexif().get(315),'Synthetic Demo');self.assertIn('EXIF',r.report['supported_metadata_kept'])
    def test_png_text_removed(self):
        im=Image.new('RGB',(10,10));meta=PngImagePlugin.PngInfo();meta.add_text('Comment','SYNTHETIC-DEMO');im.save(self.src,pnginfo=meta);r=ib.make_preview(self.src,ib.Options('png',10000));self.assertNotIn('Comment',self.decode(r).info);self.assertNotIn(b'SYNTHETIC-DEMO',r.data)
    def test_16_bit_png_preserved_no_resize(self):
        im=Image.new('I;16',(2,1));im.putpixel((0,0),50000);im.putpixel((1,0),1000);im.save(self.src);r=ib.make_preview(self.src,ib.Options('png',10000));self.assertEqual(self.decode(r).getpixel((0,0)),50000)
        with self.assertRaises(ib.BudgetError):ib.make_preview(self.src,ib.Options('png',10000,max_width=1))
    def test_animation_rejected(self):
        self.src=self.root/'animated.gif';a=Image.new('RGB',(10,10),'red');b=Image.new('RGB',(10,10),'blue');a.save(self.src,save_all=True,append_images=[b],duration=100)
        with self.assertRaisesRegex(ib.BudgetError,'Animated'):ib.make_preview(self.src,ib.Options('png',10000))
    def test_input_pixel_limit(self):
        self.noise((20,20))
        with mock.patch('imagebudget.MAX_PIXELS',100):
            with self.assertRaises(ib.BudgetError):ib.make_preview(self.src,ib.Options('png',10000))
    def test_bad_image(self):
        self.src.write_bytes(b'Not an image')
        with self.assertRaises(ib.BudgetError):ib.make_preview(self.src,ib.Options('jpeg',10000))
    def test_save_exact_verified_and_no_overwrite(self):
        self.noise();r=ib.make_preview(self.src,ib.Options('jpeg',10000));dest=self.root/'new.jpg';ib.save_new(self.src,dest,r);self.assertEqual(dest.read_bytes(),r.data)
        with self.assertRaises(ib.BudgetError):ib.save_new(self.src,dest,r)
        with self.assertRaises(ib.BudgetError):ib.save_new(self.src,self.root/'wrong.png',r)
        self.assertEqual(dest.read_bytes(),r.data)
    def test_save_original_refused(self):
        self.noise();r=ib.make_preview(self.src,ib.Options('png',100000));before=self.src.read_bytes()
        with self.assertRaises(ib.BudgetError):ib.save_new(self.src,self.src,r)
        self.assertEqual(self.src.read_bytes(),before)
    def test_actual_worker(self):
        self.alpha();r=ib.run_worker(self.src,ib.Options('png',10000));self.assertEqual(len(r.data),r.report['output_bytes']);self.assertEqual(self.decode(r).size,(80,60))
    def test_worker_timeout(self):
        self.alpha();
        with mock.patch('imagebudget.subprocess.Popen') as popen:
            proc=popen.return_value;proc.poll.return_value=None
            with self.assertRaisesRegex(ib.BudgetError,'timed out'):ib.run_worker(self.src,ib.Options('png',10000),timeout=0)
            proc.kill.assert_called_once()
    def test_cancel_before_worker(self):
        self.alpha();e=threading.Event();e.set()
        with self.assertRaises(ib.Cancelled):ib.run_worker(self.src,ib.Options('png',10000),e)
    def test_cli_preview_no_output_and_convert_real(self):
        self.noise();before=self.src.read_bytes();common=['--input',str(self.src),'--format','jpeg','--target-bytes','8000'];r=subprocess.run([sys.executable,str(self.script),'preview',*common],capture_output=True,text=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr);self.assertLessEqual(json.loads(r.stdout)['output_bytes'],8000);self.assertEqual(list(self.root.iterdir()),[self.src]);dest=self.root/'output.jpg';r=subprocess.run([sys.executable,str(self.script),'convert',*common,'--output',str(dest)],capture_output=True,text=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(dest.stat().st_size,json.loads(r.stdout)['output_bytes']);self.assertEqual(self.src.read_bytes(),before)

try:import tkinter as tk;import gui
except ImportError:tk=gui=None

@unittest.skipIf(gui is None or Image is None,'Tk or Pillow missing')
class GuiTest(unittest.TestCase):
    def test_real_native_preview_when_display_available(self):
        import time
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest('No native display: '+str(e))
        try:
            with tempfile.TemporaryDirectory() as name:
                src=Path(name)/'input.png';Image.new('RGB',(80,50),'blue').save(src);app=gui.App(root);app.source=src;app.format.set('png');app.start();deadline=time.monotonic()+15
                while time.monotonic()<deadline and app.preview is None:root.update();time.sleep(.02)
                self.assertIsNotNone(app.preview);self.assertLessEqual(len(app.preview.data),500*1024);app.worker.join(2)
        finally:root.destroy()

if __name__=='__main__':unittest.main()
