import os
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from mediadoctor.core import normalize,rate,bounded_run,inspect,save_new,input_path,Cancelled,trusted_ffprobe

FIXTURE={
 "format":{"format_name":"mov,mp4","duration":"12.5","bit_rate":"1000000","filename":"/private/path/video","tags":{"title":"Private"}},
 "streams":[{"index":0,"codec_type":"video","codec_name":"hevc","width":1920,"height":1080,"pix_fmt":"yuv420p10le","avg_frame_rate":"30000/1001",
             "duration":"12.5","nb_read_packets":"375","side_data_list":[{"rotation":-90}],"tags":{"comment":"private-tag"}},
            {"index":1,"codec_type":"audio","codec_name":"aac","channels":2,"sample_rate":"48000","duration":"12.5","nb_read_packets":"587"}]
}
class MetadataTests(unittest.TestCase):
    def test_normalize(self):
        r=normalize(FIXTURE,1024,".mp4",True)
        self.assertEqual(len(r["streams"]),2)
        self.assertEqual(r["duration"],12.5)
        self.assertAlmostEqual(r["streams"][0]["average_fps"],29.97002997)
        self.assertEqual(r["streams"][0]["rotation"],-90)
        self.assertEqual(r["streams"][0]["packets"],375)
    def test_privacy(self):
        s=json.dumps(normalize(FIXTURE,1024,".mp4"))
        for private in ("/private/path","private-tag","Private"):
            self.assertNotIn(private,s)
    def test_compat(self):
        r=normalize(FIXTURE,1024,".mp4")
        codes={x["code"] for x in r["findings"]}
        self.assertTrue({"video-compat","pixel-format","rotation"}<=codes)
    def test_invalid_fps(self):
        self.assertIsNone(rate("0/0"));self.assertIsNone(rate("nan/1"));self.assertIsNone(rate("bogus"))
    def test_unknown_duration(self):
        r=normalize({"streams":[],"format":{"duration":"N/A"}},0,".mp4")
        self.assertIn("no-streams",{f["code"] for f in r["findings"]})
        self.assertIsNone(r["duration"])
    def test_error_diagnostics(self):
        r=normalize(FIXTURE,100,".mp4",True,True)
        self.assertEqual(r["integrity"],"diagnostics reported")
    def test_bad_metadata(self):
        with self.assertRaises(ValueError):normalize({"streams":"bad"},1,".mp4")
    def test_numeric_fields(self):
        r=normalize({"streams":[{"index":0,"codec_type":"audio","sample_rate":"NaN","bit_rate":"-1"}]},1,".mp3")
        self.assertNotIn("sample_rate",r["streams"][0]);self.assertNotIn("bit_rate",r["streams"][0])
    def test_bound_stdout(self):
        with self.assertRaisesRegex(RuntimeError,"output"):
            bounded_run([sys.executable,"-c","print('x'*20000)"],4,stdout_limit=512)
    def test_bound_stderr(self):
        with self.assertRaisesRegex(RuntimeError,"output"):
            bounded_run([sys.executable,"-c","import sys;sys.stderr.write('x'*20000)"],4,stderr_limit=512)
    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError,"timed out"):
            bounded_run([sys.executable,"-c","import time;time.sleep(5)"],1)
    def test_precancel(self):
        e=threading.Event();e.set()
        with self.assertRaises(Cancelled):bounded_run([sys.executable,"-c","pass"],2,e)
    def test_bounded_success(self):
        rc,out,diagnostics=bounded_run([sys.executable,"-c","import sys;print('ok');sys.stderr.write('warn')"],3)
        self.assertEqual(rc,0);self.assertEqual(out.strip(),b"ok");self.assertTrue(diagnostics)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";save_new(normalize(FIXTURE,1024,".mp4"),p)
            with self.assertRaises(FileExistsError):save_new({},p)
    def test_playlist_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"index.m3u8";p.write_text("https://example.invalid/a.ts")
            with self.assertRaises(ValueError):input_path(p)
    def test_untrusted_path(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);exe=folder/("ffprobe.exe" if os.name=="nt" else "ffprobe")
            exe.write_text("not executable");exe.chmod(0o700)
            with patch.dict(os.environ,{"PATH":d}):
                with self.assertRaises(RuntimeError):trusted_ffprobe(folder/"media.mp4")

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg/FFprobe optional")
class SilentVideoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
        self.media=self.root/"synthetic.mp4"
        proc=subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=64x64:d=0.25:r=10","-an","-c:v","mpeg4",str(self.media)],capture_output=True,timeout=15)
        if proc.returncode:self.skipTest("Synthetic MPEG4 encoder unavailable")
    def tearDown(self):self.tmp.cleanup()
    def test_metadata(self):
        before=self.media.read_bytes();r=inspect(self.media)
        self.assertEqual(r["streams"][0]["codec"],"mpeg4")
        self.assertEqual(r["streams"][0]["width"],64)
        self.assertEqual(r["probe_mode"],"metadata")
        self.assertEqual(before,self.media.read_bytes())
    def test_silent_wav(self):
        path=self.root/"synthetic.wav"
        with wave.open(str(path),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b"\0"*1600)
        r=inspect(path)
        self.assertEqual(r["streams"][0]["codec"],"pcm_s16le")
        self.assertEqual(r["streams"][0]["sample_rate"],8000)
    def test_packets(self):
        r=inspect(self.media,True)
        self.assertEqual(r["integrity"],"packet walk completed")
        self.assertGreater(r["streams"][0]["packets"],0)
    def test_cli(self):
        p=subprocess.run([sys.executable,"-m","mediadoctor",str(self.media),"--packet-check","--json"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(json.loads(p.stdout)["streams"][0]["width"],64)
    def test_malformed_mp4(self):
        path=self.root/"bad.mp4";path.write_bytes(b"not media")
        with self.assertRaises(RuntimeError):inspect(path)
if __name__=="__main__":unittest.main()
