import hashlib
import importlib.util
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from PIL import Image,PngImagePlugin
from colorvisionpreview import ENDPOINTS,matrix,srgb_decode,srgb_encode,transform_color,simulate,load_image,export_png,Cancelled
from examples.generate_demo import generate

ROOT=Path(__file__).resolve().parents[1]

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

class ColorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.folder=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_identity_amount_and_interpolation(self):
        identity=((1,0,0),(0,1,0),(0,0,1))
        for name,endpoint in ENDPOINTS.items():
            self.assertEqual(matrix(name,0),identity);self.assertEqual(matrix(name,100),endpoint)
            for i in range(3):
                for j in range(3):self.assertAlmostEqual(matrix(name,50)[i][j],(identity[i][j]+endpoint[i][j])/2)
    def test_srgb_known_values(self):
        self.assertAlmostEqual(srgb_decode(0.5),0.21404114,places=7)
        self.assertEqual(srgb_encode(0.2141),128)
        self.assertEqual(srgb_encode(-1),0);self.assertEqual(srgb_encode(2),255)
        self.assertEqual([srgb_encode(srgb_decode(i/255)) for i in range(256)],list(range(256)))
    def test_known_endpoint_red(self):
        # Independent endpoint RGB expectations after standard sRGB transfer.
        self.assertEqual(transform_color((255,0,0),'protan',100),(109,95,0))
        self.assertEqual(transform_color((255,0,0),'deutan',100),(163,144,0))
        self.assertEqual(transform_color((255,0,0),'tritan',100),(255,0,15))
    def test_neutral_preserved_within_one_code(self):
        for name in ENDPOINTS:
            for amount in (0,25,100):
                for i in (0,1,32,128,200,255):
                    for c in transform_color((i,i,i),name,amount):self.assertLessEqual(abs(c-i),1)
    def test_scalar_exact_against_single_color(self):
        rng=random.Random(44);pixels=[tuple(rng.randrange(256) for _ in range(3)) for _ in range(20*30)]
        image=Image.new('RGB',(20,30));image.putdata(pixels)
        before=image.tobytes()
        for mode in ENDPOINTS:
            for amount in (0,37,100):
                actual=simulate(image,mode,amount,'scalar')
                expected=bytes(c for rgb in pixels for c in transform_color(rgb,mode,amount))
                self.assertEqual(actual.tobytes(),expected)
        self.assertEqual(image.tobytes(),before)
    @unittest.skipUnless(importlib.util.find_spec('numpy'),'optional NumPy missing')
    def test_numpy_matches_scalar(self):
        rng=random.Random(42);image=Image.frombytes('RGB',(80,70),bytes(rng.randrange(256) for _ in range(80*70*3)))
        for mode in ENDPOINTS:
            for amount in (15,60,100):
                a=simulate(image,mode,amount,'numpy').tobytes();b=simulate(image,mode,amount,'scalar').tobytes()
                self.assertLessEqual(max(abs(x-y) for x,y in zip(a,b)),1)
    def test_transparency_and_metadata_export(self):
        path=self.folder/'original.png';im=Image.new('RGBA',(10,10),(255,0,255,0))
        im.putpixel((1,1),(255,0,0,255));meta=PngImagePlugin.PngInfo();meta.add_text('Comment','synthetic hidden metadata');im.save(path,pnginfo=meta)
        checksum=sha(path);result=simulate(load_image(path),'protan',100,'scalar');out=self.folder/'new.png';export_png(result,out)
        self.assertEqual(sha(path),checksum)
        with Image.open(out) as rendered:
            self.assertEqual(rendered.mode,'RGB');self.assertEqual(rendered.info,{})
            self.assertEqual(rendered.getpixel((0,0)),(255,255,255));self.assertEqual(rendered.getpixel((1,1)),(109,95,0))
        self.assertNotIn(b'synthetic hidden metadata',out.read_bytes())
    def test_exclusive_export(self):
        path=self.folder/'already.png';path.write_bytes(b'preserve this');before=sha(path)
        with self.assertRaises(FileExistsError):export_png(Image.new('RGB',(10,10)),path)
        self.assertEqual(sha(path),before)
        with self.assertRaises(ValueError):export_png(Image.new('RGB',(10,10)),self.folder/'wrong.jpg')
    def test_input_limits_and_invalid_amount(self):
        image=Image.new('RGB',(12001,1))
        with self.assertRaises(ValueError):simulate(image)
        for amount in (-1,101,1.5,True):
            with self.assertRaises(ValueError):matrix('protan',amount)
        with self.assertRaises(ValueError):matrix('invalid',50)
        with self.assertRaises(ValueError):simulate(Image.new('RGB',(3,3)),backend='invalid')
    def test_animated_rejected(self):
        path=self.folder/'animated.gif';a=Image.new('RGB',(10,10),'red');b=Image.new('RGB',(10,10),'blue');a.save(path,save_all=True,append_images=[b],duration=100)
        with self.assertRaises(ValueError):load_image(path)
    def test_cancel_before_and_during(self):
        image=Image.new('RGB',(200,200),'red')
        with self.assertRaises(Cancelled):simulate(image,cancel=lambda:True)
        flag=threading.Event()
        with self.assertRaises(Cancelled):simulate(image,backend='scalar',progress=lambda *_:flag.set(),cancel=flag.is_set)
    def test_cli_and_synthetic_fixture(self):
        path=self.folder/'palette.png';generate(path);out=self.folder/'converted.png';before=sha(path)
        run=subprocess.run([sys.executable,str(ROOT/'colorvisionpreview.py'),str(path),'--mode','tritan','--amount','65','--output',str(out),'--backend','scalar'],capture_output=True,check=True,text=True)
        self.assertIn('approximate tritan',run.stdout);self.assertEqual(sha(path),before)
        with Image.open(out) as im:self.assertEqual(im.size,(960,520));self.assertEqual(im.info,{})
        self.assertNotEqual(sha(out),before)

if __name__=='__main__':unittest.main()
