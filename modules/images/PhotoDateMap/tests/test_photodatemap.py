import datetime as dt,hashlib,json,os,subprocess,sys,tempfile,threading,unittest
from pathlib import Path
from PIL import Image
from photodatemap import capture_datetime,read_item,scan,thumbnail,export
ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/synthetic_photos"
class Tests(unittest.TestCase):
    def test_valid_offset(self):
        value=capture_datetime("2024:05:01 10:11:12","+03:30");self.assertEqual(value.utcoffset(),dt.timedelta(hours=3,minutes=30))
    def test_unknown_offset(self):
        for offset in (None,"bad","+14:01","+02:99"):
            self.assertIsNone(capture_datetime("2024:05:01 10:11:12",offset).tzinfo)
    def test_invalid_date(self):
        for date in ("2024:02:30 10:11:12","2024-01-01","0000:00:00 00:00:00",None):
            self.assertIsNone(capture_datetime(date))
    def test_demo(self):
        r=scan(DEMO);self.assertEqual(len(r.items),4)
        counts={(x["month"],x["date_source"],x["timezone"]):x["count"] for x in r.report()["months"]}
        self.assertEqual(counts[("2024-05","exif_capture","known")],1)
        self.assertEqual(counts[("2024-05","exif_capture","unknown")],1)
        self.assertEqual(counts[("2025-01","exif_capture","known")],1)
        self.assertEqual(counts[("unknown","unknown","unknown")],1)
    def test_modified_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fictional.png";Image.new("RGB",(20,10)).save(p);stamp=dt.datetime(2020,2,2,tzinfo=dt.timezone.utc).timestamp();os.utime(p,(stamp,stamp))
            self.assertEqual(read_item(p).source,"unknown");i=read_item(p,True);self.assertEqual((i.month,i.source,i.timezone_known),("2020-02","filesystem_modified",True))
    def test_exif_ifd(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"nested.jpg";exif=Image.Exif();exif[34665]={36867:"2023:08:03 03:00:00",36881:"-04:00"};Image.new("RGB",(20,20)).save(p,exif=exif);i=read_item(p)
            self.assertEqual((i.month,i.timezone_known),("2023-08",True))
    def test_recursion_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"sub").mkdir();Image.new("RGB",(8,8)).save(p/"sub"/"image.png");self.assertEqual(len(scan(p).items),0);self.assertEqual(len(scan(p,True).items),1)
    def test_limit(self):
        self.assertEqual(len(scan(DEMO,limit=1).items),1);self.assertTrue(scan(DEMO,limit=1).truncated)
    def test_cancellation(self):
        e=threading.Event();e.set();r=scan(DEMO,cancel=e);self.assertTrue(r.cancelled);self.assertEqual(r.items,[])
    def test_thumbnail(self):
        item=read_item(DEMO/"synthetic-1.jpg");im=thumbnail(item);self.assertLessEqual(im.width,120);self.assertLessEqual(im.height,90);self.assertEqual(im.info,{})
    def test_thumbnail_rejects_replaced_unsupported_image(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"candidate.jpg"
            Image.new("RGB",(20,20)).save(p,format="JPEG")
            item=read_item(p)
            Image.new("RGB",(20,20)).save(p,format="GIF")
            with self.assertRaises((ValueError,OSError)):thumbnail(item)
    def test_privacy_export(self):
        before={p.name:hashlib.sha256(p.read_bytes()).digest() for p in DEMO.iterdir()}
        r=scan(DEMO)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";export(r,p);text=p.read_text();self.assertNotIn("synthetic-",text);self.assertNotIn("10:11:12",text);self.assertNotIn("+03:00",text);self.assertEqual(json.loads(text)["photo_count"],4)
            with self.assertRaises(FileExistsError):export(r,p)
        self.assertEqual(before,{p.name:hashlib.sha256(p.read_bytes()).digest() for p in DEMO.iterdir()})
    def test_invalid_photo(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.jpg";p.write_text("invalid");r=scan(d);self.assertEqual(r.skipped,1);self.assertEqual(r.items,[])
    def test_links_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);target=p/"target";target.mkdir();Image.new("RGB",(8,8)).save(target/"x.png");link=p/"link.png"
            try:link.symlink_to(target/"x.png")
            except OSError:self.skipTest("symlink not available")
            self.assertEqual(len(scan(p).items),0)
    def test_cli(self):
        p=subprocess.run([sys.executable,"-m","photodatemap","scan",str(DEMO)],cwd=ROOT,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout)["photo_count"],4);self.assertNotIn("synthetic-",p.stdout)
if __name__=="__main__":unittest.main()
