from pathlib import Path
import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from audiolevel.core import analyze,decode_pcm,Stats,write_report,describe,AudioError,Cancelled

def write_wav(path,values,width=2,channels=1,rate=8000):
    """Only silence and isolated/simple synthetic sample values."""
    if width==1:raw=bytes(v+128 for v in values)
    else:raw=b"".join(int(v).to_bytes(width,"little",signed=True) for v in values)
    with wave.open(str(path),"wb") as w:
        w.setnchannels(channels);w.setsampwidth(width);w.setframerate(rate);w.writeframes(raw)

class DecodeTests(unittest.TestCase):
    def test_widths(self):
        for width in (1,2,3,4):
            scale=1<<(width*8-1)
            vals=[-scale,-1,0,1,scale-1]
            raw=bytes(x+128 for x in vals) if width==1 else b"".join(x.to_bytes(width,"little",signed=True) for x in vals)
            self.assertEqual(list(decode_pcm(raw,width)),vals)
    def test_stats_rails(self):
        s=Stats();s.add([-128,127,0],128)
        self.assertEqual(s.report(128)["rail_samples"],2)
        self.assertEqual(s.report(128)["peak_dbfs"],0)
    def test_null_silence(self):
        s=Stats();s.add([0,0],32768)
        self.assertIsNone(s.report(32768)["rms_dbfs"])
        self.assertIsNone(s.report(32768)["peak_dbfs"])

class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.path=self.root/"fixture.wav"
    def tearDown(self):self.temp.cleanup()
    def test_silence(self):
        write_wav(self.path,[0]*100)
        r=analyze(self.path)
        self.assertTrue(r["complete"]);self.assertEqual(r["overall"]["samples"],100)
        self.assertIsNone(r["overall"]["peak_dbfs"]);self.assertEqual(r["overall"]["rail_samples"],0)
    def test_half_scale_constant(self):
        write_wav(self.path,[16384]*50)
        r=analyze(self.path)
        self.assertAlmostEqual(r["overall"]["peak_dbfs"],20*math.log10(.5))
        self.assertAlmostEqual(r["overall"]["rms_dbfs"],20*math.log10(.5))
    def test_stereo_channels(self):
        write_wav(self.path,[-32768,0,32767,0],channels=2)
        r=analyze(self.path)
        self.assertEqual(r["channels"][0]["rail_samples"],2)
        self.assertEqual(r["channels"][1]["rail_samples"],0)
        self.assertIsNone(r["channels"][1]["peak_dbfs"])
        self.assertEqual(r["overall"]["samples"],4)
    def test_all_pcm_widths(self):
        for width in (1,2,3,4):
            scale=1<<(width*8-1);write_wav(self.path,[-scale,scale-1,0],width=width)
            r=analyze(self.path)
            self.assertEqual(r["format"]["sample_bits"],width*8)
            self.assertEqual(r["overall"]["rail_samples"],2);self.assertEqual(r["overall"]["peak_dbfs"],0)
    def test_bins(self):
        write_wav(self.path,[0]*1000+[1000]*1000+[0]*500,rate=1000)
        r=analyze(self.path)
        self.assertEqual(len(r["bins"]),3)
        self.assertEqual(r["bins"][0]["end_seconds"],1)
        self.assertIsNone(r["bins"][0]["overall"]["rms_dbfs"])
        self.assertIsNotNone(r["bins"][1]["overall"]["rms_dbfs"])
        self.assertEqual(r["bins"][2]["overall"]["samples"],500)
    def test_max_bins(self):
        # 250 seconds of silence represented at one sample/second; no music.
        write_wav(self.path,[0]*250,rate=1)
        r=analyze(self.path)
        self.assertLessEqual(len(r["bins"]),120)
    def test_truncated(self):
        write_wav(self.path,[0]*100)
        raw=self.path.read_bytes();self.path.write_bytes(raw[:-10])
        r=analyze(self.path)
        self.assertFalse(r["complete"]);self.assertEqual(r["format"]["analyzed_frames"],95)
    def test_nonaligned_data_partial(self):
        write_wav(self.path,[1,2],width=2)
        raw=bytearray(self.path.read_bytes());struct.pack_into("<I",raw,40,3)
        self.path.write_bytes(raw)
        r=analyze(self.path);self.assertFalse(r["complete"])
    def test_float_or_extensible_refused(self):
        write_wav(self.path,[0]*100,width=4)
        raw=bytearray(self.path.read_bytes())
        for tag in (3,0xfffe):
            struct.pack_into("<H",raw,20,tag);self.path.write_bytes(raw)
            with self.assertRaises(AudioError):analyze(self.path)
    def test_bad_bit_depth_refused(self):
        write_wav(self.path,[0]*10,width=3)
        raw=bytearray(self.path.read_bytes());struct.pack_into("<H",raw,34,20);self.path.write_bytes(raw)
        with self.assertRaises(AudioError):analyze(self.path)
    def test_cancel(self):
        write_wav(self.path,[0]*100)
        with self.assertRaises(Cancelled):analyze(self.path,cancel=lambda:True)
    def test_unchanged_and_privacy(self):
        write_wav(self.path,[0]*20);before=self.path.read_bytes()
        r=analyze(self.path)
        self.assertEqual(before,self.path.read_bytes())
        text=json.dumps(r)
        self.assertNotIn(str(self.root),text);self.assertNotIn("fixture.wav",text)
        self.assertIn("no audio samples exported",describe(r))
    def test_report_no_overwrite(self):
        p=self.root/"report.json";write_report({"a":1},p)
        with self.assertRaises(FileExistsError):write_report({"a":2},p)
        self.assertEqual(json.loads(p.read_text()),{"a":1})
    def test_symlink_refused(self):
        write_wav(self.path,[0]*100);p=self.root/"link.wav"
        try:p.symlink_to(self.path)
        except (OSError,NotImplementedError):self.skipTest("symlink not available")
        with self.assertRaises(AudioError):analyze(p)

class CliTests(unittest.TestCase):
    def test_actual_local_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"silence.wav";o=root/"summary.json"
            write_wav(p,[0]*100)
            x=subprocess.run([sys.executable,"-m","audiolevel","inspect",str(p),"--output",str(o)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertEqual(json.loads(o.read_text())["overall"]["samples"],100)

if __name__=="__main__":unittest.main()
