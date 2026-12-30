import hashlib, json, random, subprocess, sys, tempfile, unittest
from pathlib import Path
from PIL import Image,PngImagePlugin
from videocropplanner import plan,read_still,render,preview_export
ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/synthetic-landscape.png"
class Tests(unittest.TestCase):
    def test_portrait_crop(self):self.assertEqual(plan(1920,1080,1080,1920).crop,(656,0,1264,1080))
    def test_landscape_crop(self):self.assertEqual(plan(1080,1920,1920,1080).crop,(0,656,1080,1264))
    def test_exact_ratio(self):
        p=plan(1920,1080,1080,1080);self.assertEqual(p.crop,(420,0,1500,1080));self.assertTrue(p.exact_aspect)
    def test_focal_edges(self):
        self.assertEqual(plan(200,100,100,100,fx=0).crop,(0,0,100,100));self.assertEqual(plan(200,100,100,100,fx=1).crop,(100,0,200,100))
    def test_letterbox(self):
        p=plan(1920,1080,1080,1920,"letterbox");self.assertEqual(p.crop,(0,0,1920,1080));self.assertEqual(p.placement,(0,656,1080,1264));self.assertFalse(p.exact_aspect)
    def test_odd_padding(self):self.assertEqual(plan(4,3,7,9,"letterbox").placement,(0,2,7,7))
    def test_no_unnecessary_crop(self):
        p=plan(3000,2000,1921,1080);self.assertEqual(p.crop[2]-p.crop[0],3000)
    def test_limits(self):
        for inputs in ((0,1,1,1),(20000,1,1,1),(4000,8000,1,1),(100,100,100,100,"crop",float("nan"),.5)):
            with self.assertRaises(ValueError):plan(*inputs)
    def test_random_rectangles(self):
        r=random.Random(23)
        for _ in range(500):
            w,h,ow,oh=[r.randint(1,3000) for _ in range(4)]
            for mode in ("crop","letterbox"):
                p=plan(w,h,ow,oh,mode,r.random(),r.random());l,t,a,b=p.crop;x,y,c,d=p.placement
                self.assertTrue(0<=l<a<=w and 0<=t<b<=h and 0<=x<c<=ow and 0<=y<d<=oh)
                if mode=="crop":self.assertTrue(a-l==w or b-t==h)
                else:self.assertTrue(c-x==ow or d-y==oh)
    def test_render_pixels(self):
        im=Image.new("RGB",(20,10),"red")
        p=plan(20,10,20,20,"letterbox");out=render(im,p)
        self.assertEqual(out.getpixel((0,0)),(0,0,0));self.assertEqual(out.getpixel((10,10)),(255,0,0));self.assertEqual(out.size,(20,20))
    def test_export_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"still.png";dst=Path(d)/"out.png"
            meta=PngImagePlugin.PngInfo();meta.add_text("fictional","synthetic")
            Image.new("RGB",(120,80),"blue").save(src,pnginfo=meta)
            digest=hashlib.sha256(src.read_bytes()).digest();im=read_still(src);p=plan(*im.size,100,100)
            preview_export(im,p,dst)
            with Image.open(dst) as out:self.assertEqual(out.size,(100,100));self.assertNotIn("fictional",out.info)
            self.assertEqual(hashlib.sha256(src.read_bytes()).digest(),digest)
            with self.assertRaises(FileExistsError):preview_export(im,p,dst)
    def test_animation_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"anim.png";Image.new("RGB",(8,8),"red").save(p,save_all=True,append_images=[Image.new("RGB",(8,8),"blue")],duration=100)
            with self.assertRaises(ValueError):read_still(p)
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"out.png";p=subprocess.run([sys.executable,"-m","videocropplanner","plan","--image",str(DEMO),"--output","320","480","--preview",str(dest)],cwd=ROOT,capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(p.stdout)["output"],[320,480]);self.assertTrue(dest.exists())
    def test_cli_no_image_export(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"out.png";p=subprocess.run([sys.executable,"-m","videocropplanner","plan","--size","1920","1080","--output","1080","1920","--preview",str(dest)],cwd=ROOT,capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0);self.assertFalse(dest.exists())
if __name__=="__main__":unittest.main()
