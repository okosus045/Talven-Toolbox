from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from PIL import Image,ImageDraw,PngImagePlugin
from screendiff import compare,grouped_regions,load_image,export_report,export_heatmap,Cancelled
from examples.generate_demo import generate

ROOT=Path(__file__).resolve().parents[1]

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

class DiffTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.folder=Path(self.tmp.name)
        generate(self.folder)
    def tearDown(self):self.tmp.cleanup()
    def test_identical(self):
        a=Image.new('RGB',(12,5),'white');r=compare(a,a)
        self.assertEqual(r.changed,0);self.assertEqual(r.regions,[]);self.assertEqual(r.max_delta,0);self.assertEqual(r.mean_delta,0)
        self.assertEqual(r.heatmap.getpixel((1,1)),(107,107,107))
    def test_threshold_max_channel_strict(self):
        a=Image.new('RGB',(4,1),(10,10,10));b=a.copy()
        b.putpixel((0,0),(11,10,10));b.putpixel((1,0),(10,20,10));b.putpixel((2,0),(10,10,30));b.putpixel((3,0),(0,10,10))
        r=compare(a,b,threshold=10)
        self.assertEqual(r.changed,1);self.assertEqual(r.mask.getbbox(),(2,0,3,1));self.assertEqual(r.max_delta,20);self.assertEqual(r.mean_delta,10.25)
        self.assertEqual(r.regions[0].pixels,1);self.assertEqual(r.regions[0].bounds,(2,0,3,1));self.assertNotEqual(r.heatmap.getpixel((2,0)),r.heatmap.getpixel((1,0)))
    def test_threshold_255_disables_all(self):
        a=Image.new('RGB',(10,10),'red');b=Image.new('RGB',(10,10),'black')
        r=compare(a,b,255);self.assertEqual(r.changed,0);self.assertEqual(r.max_delta,255)
    def test_regions_separate_and_diagonal(self):
        mask=Image.new('L',(80,80));d=ImageDraw.Draw(mask)
        d.point((7,7),fill=255);d.point((8,8),fill=255);d.rectangle((72,72,74,73),fill=255)
        regions=grouped_regions(mask,8)
        self.assertEqual(len(regions),2);self.assertEqual(regions[0].bounds,(72,72,75,74));self.assertEqual(regions[0].pixels,6)
        self.assertEqual(regions[1].bounds,(7,7,9,9));self.assertEqual(regions[1].tiles,2)
        self.assertEqual(sum(r.pixels for r in regions),8)
    def test_regions_matches_histogram_random(self):
        import random
        rng=random.Random(44);a=Image.new('RGB',(123,87));b=a.copy()
        for _ in range(150):b.putpixel((rng.randrange(123),rng.randrange(87)),(250,20,120))
        for tile in (8,16,32,128):
            r=compare(a,b,tile=tile);self.assertEqual(sum(region.pixels for region in r.regions),r.changed)
            self.assertEqual(r.changed,r.mask.histogram()[255])
    def test_mismatch_requires_explicit(self):
        a=Image.new('RGB',(80,65),'blue');b=Image.new('RGB',(40,40),'blue')
        with self.assertRaises(ValueError):compare(a,b)
        r=compare(a,b,alignment='resize-second');self.assertEqual(r.changed,0);self.assertTrue(r.report()['approximate'])
        self.assertEqual(r.report()['original_second_size'],[40,40]);self.assertEqual(r.report()['comparison_size'],[80,65])
    def test_transparency_visible_pixels_only(self):
        a=Image.new('RGBA',(8,8),(255,0,0,0));b=Image.new('RGBA',(8,8),(0,255,255,0))
        r=compare(a,b);self.assertEqual(r.changed,0);self.assertEqual(r.first.getpixel((0,0)),(255,255,255))
    def test_metadata_not_copied(self):
        a=self.folder/'metadata.png'
        meta=PngImagePlugin.PngInfo();meta.add_text('Comment','synthetic-only metadata')
        Image.new('RGB',(10,10),'green').save(a,pnginfo=meta)
        loaded=load_image(a);r=compare(loaded,loaded);out=self.folder/'heat.png';export_heatmap(r,out)
        with Image.open(out) as im:self.assertEqual(im.info,{});self.assertEqual(im.mode,'RGB')
        self.assertNotIn(b'synthetic-only metadata',out.read_bytes())
    def test_export_no_overwrite_or_source_change(self):
        before=self.folder/'before.png';after=self.folder/'after.png';hash_a=sha(before);hash_b=sha(after)
        r=compare(load_image(before),load_image(after));report=self.folder/'result.json';heat=self.folder/'result.png';export_report(r,report);export_heatmap(r,heat)
        self.assertEqual(json.loads(report.read_text()),r.report());self.assertNotIn(str(self.folder),report.read_text())
        with self.assertRaises(FileExistsError):export_heatmap(r,before)
        with self.assertRaises(FileExistsError):export_report(r,report)
        self.assertEqual(sha(before),hash_a);self.assertEqual(sha(after),hash_b)
    def test_synthetic_two_regions(self):
        r=compare(load_image(self.folder/'before.png'),load_image(self.folder/'after.png'))
        self.assertEqual(len(r.regions),2);self.assertGreater(r.changed,1000);self.assertLess(r.changed,960*570*.02)
    def test_invalid_args_and_cancel(self):
        a=Image.new('RGB',(10,20));b=a.copy()
        for thresh in (-1,256):
            with self.assertRaises(ValueError):compare(a,b,threshold=thresh)
        with self.assertRaises(ValueError):compare(a,b,tile=1)
        with self.assertRaises(Cancelled):compare(a,b,cancel=lambda:True)
    def test_cli_entrypoint(self):
        report=self.folder/'cli.json';png=self.folder/'cli.png'
        proc=subprocess.run([sys.executable,str(ROOT/'screendiff.py'),str(self.folder/'before.png'),str(self.folder/'after.png'),'--report',str(report),'--heatmap',str(png)],capture_output=True,text=True,check=True)
        self.assertIn('Regions: 2',proc.stdout);self.assertTrue(report.exists());self.assertTrue(png.exists())

if __name__=='__main__':unittest.main()
