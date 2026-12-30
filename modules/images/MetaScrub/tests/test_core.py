import json
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from metascrub.core import audit,export_png,pixel_checksum,verify_png_chunks,save_report,Cancelled
try:from PIL import Image,PngImagePlugin,TiffImagePlugin
except ImportError:Image=None
@unittest.skipIf(Image is None,"Pillow optional")
class MetaScrubTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
    def tearDown(self):self.tmp.cleanup()
    def png(self):
        p=self.root/"synthetic.png";im=Image.new("RGBA",(24,32),(30,70,120,128))
        info=PngImagePlugin.PngInfo();info.add_text("Author","Fake private author");info.add_text("SecretCustomKey","Fake private value")
        im.save(p,pnginfo=info);return p
    def jpeg(self):
        p=self.root/"synthetic.jpg";im=Image.new("RGB",(20,40),"blue");exif=im.getexif()
        exif[274]=6;exif[271]="Fake camera";exif[272]="Fake model";exif[315]="Fake owner"
        im.save(p,exif=exif);return p
    def test_png_presence_not_values(self):
        item=audit(self.png());r=item.report
        self.assertIn("Author",r["known_text_keys"])
        self.assertEqual(r["other_text_key_count"],1)
        payload=json.dumps(r)
        self.assertNotIn("Fake private author",payload);self.assertNotIn("Fake private value",payload)
        self.assertNotIn("SecretCustomKey",payload)
    def test_gps_presence_no_coordinates(self):
        p=self.root/"gps.jpg";im=Image.new("RGB",(10,10),"red");exif=im.getexif()
        r=TiffImagePlugin.IFDRational
        exif[34853]={1:"N",2:(r(11),r(22),r(33)),3:"E",4:(r(44),r(55),r(66))}
        im.save(p,exif=exif)
        item=audit(p)
        self.assertTrue(item.report["gps_present"]);self.assertIn("GPSInfo",item.report["exif_keys"])
        self.assertNotIn("GPSLatitude",json.dumps(item.report));self.assertNotIn("GPSLongitude",json.dumps(item.report))
        self.assertTrue(export_png(item,self.root/"gps-clean.png")["only_ihdr_idat_iend"])
    def test_jpeg_orientation(self):
        item=audit(self.jpeg())
        self.assertEqual(item.report["source_pixels"],[20,40]);self.assertEqual(item.report["decoded_pixels"],[40,20])
        self.assertIn("Orientation",item.report["exif_keys"])
        for value in ("Fake camera","Fake model","Fake owner"):self.assertNotIn(value,json.dumps(item.report))
    def test_png_export_chunk_allowlist(self):
        p=self.png();item=audit(p);target=self.root/"clean.png"
        result=export_png(item,target)
        self.assertTrue(result["only_ihdr_idat_iend"]);self.assertTrue(result["decoded_pixels_match"])
        with Image.open(target) as clean:
            self.assertEqual(clean.info,{});self.assertEqual(clean.size,(24,32))
            self.assertEqual(clean.getpixel((1,1)),(30,70,120,128))
    def test_jpeg_export_checksum(self):
        p=self.jpeg();before=p.read_bytes()
        item=audit(p);target=self.root/"clean.png";result=export_png(item,target)
        self.assertEqual(result["decoded_rgba_sha256"],item.report["decoded_rgba_sha256"])
        self.assertEqual(before,p.read_bytes())
        self.assertTrue(any("Format conversion" in w for w in item.report["warnings"]))
    def test_no_overwrite(self):
        item=audit(self.png());target=self.root/"exists.png";target.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):export_png(item,target)
        self.assertEqual(target.read_bytes(),b"existing")
    def test_reject_ancillary_chunks(self):
        p=self.png()
        with self.assertRaisesRegex(ValueError,"ancillary"):verify_png_chunks(p)
    def test_reject_trailing_bytes(self):
        item=audit(self.png());p=self.root/"clean.png";export_png(item,p)
        with p.open("ab") as f:f.write(b"trailing")
        with self.assertRaises(ValueError):verify_png_chunks(p)
    def test_crc_failure(self):
        item=audit(self.png());p=self.root/"clean.png";export_png(item,p)
        data=bytearray(p.read_bytes());data[-1]^=1;p.write_bytes(data)
        with self.assertRaisesRegex(ValueError,"CRC"):verify_png_chunks(p)
    def test_cancel_before_output(self):
        item=audit(self.png());p=self.root/"cancel.png";event=threading.Event();event.set()
        with self.assertRaises(Cancelled):export_png(item,p,event)
        self.assertFalse(p.exists())
    def test_verification_failure_removes_new_file(self):
        item=audit(self.png());p=self.root/"bad.png"
        with patch("metascrub.core.pixel_checksum",return_value="wrong"):
            with self.assertRaisesRegex(ValueError,"checksum"):export_png(item,p)
        self.assertFalse(p.exists())
    def test_dimension_bound(self):
        p=self.png()
        with patch("metascrub.core.MAX_PIXELS",10):
            with self.assertRaises(ValueError):audit(p)
    def test_report_new_only(self):
        item=audit(self.png());p=self.root/"report.json"
        save_report(item.report,p)
        with self.assertRaises(FileExistsError):save_report(item.report,p)
        self.assertNotIn("Fake private",p.read_text())
    def test_cli_inspect(self):
        p=self.png()
        r=subprocess.run([sys.executable,"-m","metascrub",str(p),"--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn("Fake private",r.stdout)
    def test_cli_confirmation(self):
        p=self.png();out=self.root/"clean.png"
        cmd=[sys.executable,"-m","metascrub",str(p),"--output-png",str(out),"--json"]
        cwd=Path(__file__).resolve().parents[1]
        r=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True);self.assertEqual(r.returncode,1);self.assertFalse(out.exists())
        r=subprocess.run(cmd+["--confirm-conversion"],cwd=cwd,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout)["export"]["decoded_pixels_match"])
    def test_webp_if_available(self):
        p=self.root/"synthetic.webp"
        try:Image.new("RGB",(12,12),"red").save(p,format="WEBP")
        except OSError:self.skipTest("WebP support unavailable")
        item=audit(p);self.assertEqual(item.report["format"],"WEBP")
        self.assertTrue(export_png(item,self.root/"from-webp.png")["decoded_pixels_match"])
if __name__=="__main__":unittest.main()
