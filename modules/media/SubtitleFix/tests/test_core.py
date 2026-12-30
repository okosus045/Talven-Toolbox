from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from subtitlefix.core import parse_time,format_time,parse_text,load_document,inspect,retime,render,export,describe,visible_chars

SRT="""1
00:00:01,000 --> 00:00:02,000
Open the test window.

2
00:00:03,000 --> 00:00:05,000
The sample has ended.
"""
VTT="""WEBVTT

NOTE Synthetic test document.

STYLE
::cue { color: lime; }

cue-a
00:01.000 --> 00:03.000 align:start
Hello <00:02.000>test.

00:04.000 --> 00:06.000
Done.
"""

class TimeTests(unittest.TestCase):
    def test_srt(self):
        self.assertEqual(parse_time("01:02:03,456","srt"),3723456)
        self.assertEqual(format_time(3723456,"srt"),"01:02:03,456")
    def test_vtt_short_and_long(self):
        self.assertEqual(parse_time("02:03.456","vtt"),123456)
        self.assertEqual(parse_time("01:02:03.456","vtt"),3723456)
        self.assertEqual(format_time(123456,"vtt"),"00:02:03.456")
    def test_invalid_time(self):
        for v in ("0:00:01,000","00:60:00,000","00:00:60,000","00:00:00.001","00:00:01,01"):
            with self.assertRaises(ValueError):parse_time(v,"srt")
    def test_negative(self):
        self.assertEqual(parse_time("-00:00:01,500","srt"),-1500)
    def test_large_hour_roundtrip(self):
        v="123:45:06,789"
        self.assertEqual(format_time(parse_time(v,"srt"),"srt"),v)

class ParseTests(unittest.TestCase):
    def test_srt_parse(self):
        d=parse_text(SRT,"srt");self.assertEqual(len(d.cues),2)
        self.assertEqual(d.cues[0].identifier,"1");self.assertEqual(d.cues[1].start,3000)
        self.assertEqual(d.cues[0].text,("Open the test window.",))
    def test_vtt_metadata(self):
        d=parse_text(VTT,"vtt")
        self.assertEqual(len(d.cues),2);self.assertEqual(d.cues[0].settings," align:start")
        result=render(d)
        self.assertIn("NOTE Synthetic test document.",result);self.assertIn("STYLE",result);self.assertIn("cue-a",result)
    def test_invalid_timecode_blocks_export(self):
        d=parse_text("1\n00:00:99,000 --> 00:00:02,000\nInvalid.\n","srt")
        self.assertTrue(any(i.code=="timecode" for i in inspect(d)))
        with self.assertRaises(ValueError):render(d)
    def test_missing_index(self):
        d=parse_text("00:00:01,000 --> 00:00:02,000\nTest.","srt")
        self.assertTrue(any(i.code=="index" for i in inspect(d)))
    def test_missing_vtt_header(self):
        d=parse_text("00:01.000 --> 00:02.000\nTest.","vtt")
        self.assertTrue(any(i.code=="header" for i in inspect(d)))
        with self.assertRaises(ValueError):render(d)
    def test_header_missing_separator(self):
        d=parse_text("WEBVTT\n00:01.000 --> 00:02.000\nTest.","vtt")
        self.assertTrue(any(i.code=="header" for i in inspect(d)))
    def test_duplicate_index(self):
        d=parse_text(SRT.replace("\n2\n","\n1\n"),"srt")
        self.assertTrue(any(i.code=="duplicate_index" for i in inspect(d)))
    def test_crlf_bom(self):
        d=parse_text("\ufeff"+SRT.replace("\n","\r\n"),"srt")
        self.assertEqual(len(d.cues),2)
    def test_utf16_import(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.srt";p.write_bytes(SRT.encode("utf-16"))
            self.assertEqual(len(load_document(p).cues),2)

class InspectTransformTests(unittest.TestCase):
    def test_shift_and_stretch(self):
        d=retime(parse_text(SRT,"srt"),500,"1.5")
        self.assertEqual((d.cues[0].start,d.cues[0].end),(2000,3500))
        self.assertEqual(d.cues[0].text,("Open the test window.",))
    def test_negative_output_reject(self):
        d=retime(parse_text(SRT,"srt"),-1500)
        self.assertTrue(any(i.code=="negative" for i in inspect(d)))
        with self.assertRaises(ValueError):render(d)
    def test_negative_input_can_shift(self):
        d=parse_text("1\n-00:00:01,000 --> 00:00:02,000\nTest.\n","srt")
        self.assertTrue(any(i.code=="negative" for i in inspect(d)))
        self.assertIn("00:00:00,000 --> 00:00:03,000",render(retime(d,1000)))
    def test_duration_zero_and_negative(self):
        for end in ("00:00:01,000","00:00:00,000"):
            d=parse_text(f"1\n00:00:01,000 --> {end}\nTest.","srt")
            self.assertTrue(any(i.code=="duration" for i in inspect(d)))
            with self.assertRaises(ValueError):render(d)
    def test_overlap(self):
        d=parse_text(SRT.replace("00:00:03,000","00:00:01,500"),"srt")
        self.assertTrue(any(i.code=="overlap" for i in inspect(d)))
        render(d) # overlap advisory, can be deliberate.
    def test_exact_boundary_no_overlap(self):
        d=parse_text(SRT.replace("00:00:03,000","00:00:02,000"),"srt")
        self.assertFalse(any(i.code=="overlap" for i in inspect(d)))
    def test_reading_speed(self):
        d=parse_text(SRT,"srt")
        self.assertTrue(any(i.code=="reading_speed" for i in inspect(d,4)))
        self.assertEqual(visible_chars(("<i>Hello</i> &amp; test",)),12)
    def test_inline_timestamp_retimed(self):
        d=retime(parse_text(VTT,"vtt"),1000,"2")
        self.assertIn("<00:00:05.000>",render(d))
    def test_inline_timestamp_outside(self):
        d=parse_text(VTT.replace("<00:02.000>","<00:09.000>"),"vtt")
        self.assertTrue(any(i.code=="inline_timestamp" for i in inspect(d)))
        with self.assertRaises(ValueError):render(d)
    def test_invalid_parameters(self):
        d=parse_text(SRT,"srt")
        for shift,stretch in ((86400001,1),(0,0),(0,"nan"),(0,"bad"),(0,11)):
            with self.assertRaises(ValueError):retime(d,shift,stretch)
    def test_half_up(self):
        d=parse_text("1\n00:00:00,001 --> 00:00:00,003\nX","srt")
        new=retime(d,0,"0.5")
        self.assertEqual((new.cues[0].start,new.cues[0].end),(1,2))
    def test_no_text_in_preview(self):
        d=parse_text(SRT,"srt")
        self.assertNotIn("Open the test window",describe(d,retime(d,100)))
    def test_no_overwrite_and_format_match(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"out.srt"
            d=parse_text(SRT,"srt")
            export(d,p);old=p.read_bytes()
            with self.assertRaises(FileExistsError):export(retime(d,500),p)
            self.assertEqual(p.read_bytes(),old)
            with self.assertRaises(ValueError):export(d,Path(td)/"out.vtt")

class CliTests(unittest.TestCase):
    def test_preview_and_apply(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.srt";p.write_text(SRT);o=Path(td)/"shift.srt"
            def cmd(*args):return subprocess.run([sys.executable,"-m","subtitlefix",*map(str,args)],capture_output=True,text=True,timeout=10)
            preview=cmd("preview",p,"--shift-ms","500")
            self.assertEqual(preview.returncode,0,preview.stderr);self.assertIn("00:00:01,500",preview.stdout)
            no=cmd("export",p,o,"--shift-ms","500")
            self.assertEqual(no.returncode,2);self.assertFalse(o.exists())
            yes=cmd("export",p,o,"--shift-ms","500","--apply")
            self.assertEqual(yes.returncode,0,yes.stderr)
            self.assertIn("00:00:01,500",o.read_text());self.assertEqual(p.read_text(),SRT)

if __name__=="__main__":unittest.main()
