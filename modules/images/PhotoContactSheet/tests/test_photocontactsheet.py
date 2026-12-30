import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from PIL import Image,PngImagePlugin
from photocontactsheet import Layout,Sheet,ordered_unique,collect_folder,render_sheet,export_png,Cancelled,safe_basename
from examples.generate_demo import generate

ROOT=Path(__file__).resolve().parents[1]

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

class SheetTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def img(self,name,color,size=(30,30)):
        path=self.root/name;Image.new('RGB',size,color).save(path);return path
    def test_exact_grid_geometry_and_margins(self):
        layout=Layout(303,205,2,3,7,5).validate();boxes=layout.boxes()
        self.assertEqual(len(boxes),6);self.assertEqual(boxes[0][:2],(7,7));self.assertEqual(boxes[-1][2:],(296,198))
        for a,b in zip(boxes[:2],boxes[1:3]):self.assertEqual(b[0]-a[2],5)
        self.assertEqual(boxes[3][1]-boxes[0][3],5)
    def test_fit_whole_photo_vs_cover(self):
        image=self.img('red.png','red',(40,20))
        fit=render_sheet([image],Layout(100,100,1,1,0,0,'fit')).image
        cover=render_sheet([image],Layout(100,100,1,1,0,0,'cover')).image
        self.assertEqual(fit.getpixel((50,5)),(242,244,245));self.assertEqual(fit.getpixel((50,50)),(255,0,0))
        self.assertEqual(cover.getpixel((50,5)),(255,0,0));self.assertEqual(cover.getpixel((50,50)),(255,0,0))
    def test_order_and_pagination(self):
        red=self.img('red.png','red');blue=self.img('blue.png','blue');green=self.img('green.png','green')
        layout=Layout(160,80,1,2,0,0)
        first=render_sheet([blue,red,green],layout,1);second=render_sheet([blue,red,green],layout,2)
        self.assertEqual(first.page_count,2);self.assertEqual(second.count,1)
        self.assertEqual(first.image.getpixel((40,40)),(0,0,255));self.assertEqual(first.image.getpixel((120,40)),(255,0,0))
        self.assertEqual(second.image.getpixel((40,40)),(0,128,0));self.assertEqual(second.image.getpixel((120,40)),(255,255,255))
    def test_labels_off_default_and_opt_in(self):
        a=self.img('private-name.png','blue');b=self.img('other-private-name.png','blue')
        layout=Layout(180,160,1,1,0,0)
        self.assertFalse(layout.labels);self.assertEqual(render_sheet([a],layout).image.tobytes(),render_sheet([b],layout).image.tobytes())
        labelled=Layout(180,160,1,1,0,0,labels=True)
        self.assertNotEqual(render_sheet([a],labelled).image.tobytes(),render_sheet([b],labelled).image.tobytes())
        self.assertEqual(safe_basename(Path('folder')/'secret.png'),'secret.png')
    def test_preview_scales_page_only(self):
        image=self.img('blue.png','blue');layout=Layout(1000,1500,2,2,40,12)
        preview=render_sheet([image],layout,preview_max=600)
        self.assertEqual(preview.image.size,(400,600));self.assertEqual(preview.count,1)
    def test_folder_sorted_and_recursive_opt_in(self):
        self.img('z.png','red');self.img('a.png','blue');sub=self.root/'nested';sub.mkdir();Image.new('RGB',(16,16)).save(sub/'inner.png')
        found,_=collect_folder(self.root);self.assertEqual([p.name for p in found],['a.png','z.png'])
        found,_=collect_folder(self.root,True);self.assertEqual([p.name for p in found],['a.png','inner.png','z.png'])
    def test_duplicate_order_preserved(self):
        a=self.img('a.png','blue');b=self.img('b.png','red');self.assertEqual(ordered_unique([b,a,b]),[b,a])
    def test_symlink_skips(self):
        target=self.img('a.png','blue')
        try:(self.root/'linked.png').symlink_to(target)
        except OSError:self.skipTest('Host symlink unavailable')
        found,_=collect_folder(self.root);self.assertEqual([p.name for p in found],['a.png'])
        sheet=render_sheet([self.root/'linked.png'],Layout(100,100,1,1,0,0));self.assertEqual(len(sheet.issues),1)
    def test_placeholder_requires_confirmation(self):
        a=self.root/'fake-secret.png';a.write_bytes(b'Not an image');b=self.root/'other-secret.png';b.write_bytes(b'Not an image')
        layout=Layout(150,150,1,1,0,0);sheet=render_sheet([a],layout)
        self.assertEqual(len(sheet.issues),1);self.assertEqual(sheet.image.tobytes(),render_sheet([b],layout).image.tobytes())
        out=self.root/'placeholder.png'
        with self.assertRaises(ValueError):export_png(sheet,out)
        self.assertFalse(out.exists());export_png(sheet,out,allow_missing=True);self.assertTrue(out.exists())
    def test_metadata_strip_and_no_source_mutation(self):
        original=self.root/'source.png';im=Image.new('RGBA',(30,30),(250,0,250,0));meta=PngImagePlugin.PngInfo();meta.add_text('Comment','synthetic-private metadata');im.save(original,pnginfo=meta)
        checksum=sha(original);sheet=render_sheet([original],Layout(100,100,1,1,0,0));out=self.root/'output.png';export_png(sheet,out)
        self.assertEqual(sha(original),checksum);self.assertNotIn(b'synthetic-private metadata',out.read_bytes())
        with Image.open(out) as rendered:self.assertEqual(rendered.mode,'RGB');self.assertEqual(rendered.info,{});self.assertEqual(rendered.getpixel((50,50)),(255,255,255))
        with self.assertRaises(FileExistsError):export_png(sheet,original)
        self.assertEqual(sha(original),checksum)
    def test_layout_limits(self):
        for layout in (Layout(width=12001),Layout(width=12000,height=12000),Layout(rows=0),Layout(cols=11),Layout(width=100,height=100,rows=10,cols=10),Layout(mode='unknown')):
            with self.assertRaises(ValueError):layout.validate()
        img=self.img('a.png','blue')
        with self.assertRaises(ValueError):render_sheet([img],Layout(),2)
        with self.assertRaises(ValueError):ordered_unique([self.root/f'{i}.png' for i in range(201)])
    def test_cancel_before_and_between_images(self):
        img=self.img('a.png','red');flag=threading.Event()
        with self.assertRaises(Cancelled):render_sheet([img],Layout(),cancel=lambda:True)
        with self.assertRaises(Cancelled):render_sheet([img,img],Layout(150,150,2,1,0,0),cancel=flag.is_set,progress=lambda *_:flag.set())
    def test_cli_selected_page(self):
        folder=self.root/'photos';generate(folder);out=self.root/'second.png';before={p.name:sha(p) for p in folder.iterdir()}
        run=subprocess.run([sys.executable,str(ROOT/'photocontactsheet.py'),'--folder',str(folder),'--rows','2','--cols','2','--width','500','--height','400','--margin','20','--gap','10','--page','2','--output',str(out)],capture_output=True,check=True,text=True)
        self.assertIn('page 2/2',run.stdout)
        with Image.open(out) as im:self.assertEqual(im.size,(500,400));self.assertEqual(im.info,{})
        self.assertEqual(before,{p.name:sha(p) for p in folder.iterdir()})

if __name__=='__main__':unittest.main()
