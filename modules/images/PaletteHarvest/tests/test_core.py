import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from paletteharvest.core import quantize,harvest,open_image,sample_dimensions,save_new,svg,ase,MAX_SAMPLES
try:from PIL import Image
except ImportError:Image=None
class PaletteTests(unittest.TestCase):
    def test_exact_colors(self):
        p=quantize([(255,0,0,255)]*3+[(0,0,255,255)],2)
        self.assertEqual(p.colors[0].hex,"#FF0000");self.assertAlmostEqual(p.colors[0].percentage,75)
        self.assertEqual(p.colors[1].hex,"#0000FF")
    def test_transparent_excluded(self):
        p=quantize([(255,0,0,255),(0,255,0,0)],8)
        self.assertEqual(len(p.colors),1);self.assertEqual(p.excluded_samples,1)
    def test_alpha_weight(self):
        p=quantize([(255,0,0,255),(0,0,255,128)],2)
        self.assertAlmostEqual(p.colors[0].percentage,255/383*100)
    def test_threshold(self):
        p=quantize([(255,0,0,255),(0,0,255,128)],2,200)
        self.assertEqual([x.hex for x in p.colors],["#FF0000"])
    def test_all_transparent(self):
        with self.assertRaises(ValueError):quantize([(255,0,0,0)])
    def test_determinism(self):
        pixels=[(i,i//2,255-i,255) for i in range(256)]
        self.assertEqual(quantize(pixels,6).obj(),quantize(list(reversed(pixels)),6).obj())
    def test_percentage_sum(self):
        p=quantize([(i,i//2,255-i,100+i%155) for i in range(256)],8)
        self.assertAlmostEqual(sum(c.percentage for c in p.colors),100)
        self.assertLessEqual(len(p.colors),8)
    def test_mean(self):
        p=quantize([(0,0,0,255),(255,255,255,255)],1)
        self.assertEqual(p.colors[0].hex,"#808080")
    def test_sample_limits(self):
        for w,h in ((1000000,1),(10000,10000),(1,1000000),(500,500),(20,10)):
            a,b=sample_dimensions(w,h);self.assertLessEqual(a*b,MAX_SAMPLES)
            self.assertGreaterEqual(a,1);self.assertGreaterEqual(b,1)
        self.assertEqual(sample_dimensions(20,10),(20,10))
    def test_bad_params(self):
        for count,alpha in ((0,1),(25,1),(8,0),(8,256)):
            with self.assertRaises(ValueError):quantize([(1,2,3,255)],count,alpha)
    def test_edit_preserves_share(self):
        p=quantize([(1,2,3,255)],1)
        p.edit(0,"#aabbcc")
        self.assertEqual(p.colors[0].hex,"#AABBCC");self.assertTrue(p.colors[0].edited)
        self.assertEqual(p.colors[0].percentage,100);self.assertEqual(p.colors[0].original_hex,"#010203")
        with self.assertRaises(ValueError):p.edit(0,"not a hex")
    def test_svg(self):
        p=quantize([(1,2,3,255)],1);payload=svg(p)
        self.assertIn(b"#010203",payload);self.assertNotIn(b"<image",payload)
    def test_ase_structure(self):
        p=quantize([(255,0,0,255),(0,255,0,255)],2)
        data=ase(p);magic,major,minor,blocks=struct.unpack_from(">4sHHI",data)
        self.assertEqual((magic,major,minor,blocks),(b"ASEF",1,0,2))
        offset=12
        for _ in range(blocks):
            kind,length=struct.unpack_from(">HI",data,offset);self.assertEqual(kind,1)
            offset+=6;block=data[offset:offset+length];name_len=struct.unpack_from(">H",block)[0]
            self.assertEqual(block[2+name_len*2:6+name_len*2],b"RGB ")
            offset+=length
        self.assertEqual(offset,len(data))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.json";palette=quantize([(1,2,3,255)],1)
            save_new(palette,p)
            with self.assertRaises(FileExistsError):save_new(palette,p)
            self.assertEqual(json.loads(p.read_text())["colors"][0]["hex"],"#010203")
@unittest.skipIf(Image is None,"Pillow optional")
class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve();self.path=self.root/"synthetic.png"
        im=Image.new("RGBA",(100,100),(255,0,0,255));im.paste((0,0,255,255),(50,0,100,100));im.save(self.path)
    def tearDown(self):self.tmp.cleanup()
    def test_harvest(self):
        old=self.path.read_bytes();p=harvest(open_image(self.path),2)
        self.assertEqual({c.hex for c in p.colors},{"#FF0000","#0000FF"})
        self.assertEqual(p.colors[0].percentage,50);self.assertEqual(self.path.read_bytes(),old)
    def test_exif_orientation(self):
        p=self.root/"rotate.jpg";im=Image.new("RGB",(20,40),"red");exif=im.getexif();exif[274]=6;im.save(p,exif=exif)
        self.assertEqual(open_image(p).size,(40,20))
    def test_cli_export(self):
        out=self.root/"palette.svg"
        r=subprocess.run([sys.executable,"-m","paletteharvest",str(self.path),"--colors","2","--output",str(out),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(len(json.loads(r.stdout)["colors"]),2)
        self.assertTrue(out.exists());self.assertNotIn(str(self.path),out.read_text())
if __name__=="__main__":unittest.main()
