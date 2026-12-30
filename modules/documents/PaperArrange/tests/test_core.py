from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
import shutil
from types import SimpleNamespace
from unittest.mock import patch
from pypdf import PdfReader,PdfWriter
from pypdf.annotations import Text
from pypdf.generic import NameObject,DictionaryObject,DecodedStreamObject
from paperarrange.core import (read_pdf,prepare,export,page_spec,preview_text,PDFError,Cancelled,audit_graph,publish_new)

def blank(path,sizes=((100,200),(300,400)),configure=None):
    writer=PdfWriter()
    for w,h in sizes:writer.add_blank_page(w,h)
    if configure:configure(writer)
    writer.write(path)

def sizes(path):
    r=PdfReader(path)
    return [(float(p.mediabox.width),float(p.mediabox.height)) for p in r.pages]

class SelectionTests(unittest.TestCase):
    def test_all(self):
        self.assertEqual(page_spec("all",3),[1,2,3])
    def test_order_and_duplicates(self):
        self.assertEqual(page_spec("3,1,3-1,2",3),[3,1,3,2,1,2])
    def test_invalid_page(self):
        for v in ("0","4","1-x","-1","", "1-4"):
            with self.assertRaises(PDFError):page_spec(v,3)
    def test_limit(self):
        with self.assertRaises(PDFError):page_spec("1-500,1",500)

class PaperTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.a=self.root/"a.pdf";self.b=self.root/"b.pdf";self.out=self.root/"out.pdf"
    def tearDown(self):self.temp.cleanup()
    def test_blank_reorder_merge(self):
        blank(self.a);blank(self.b,((500,600),))
        plan=prepare([(self.a,"2,1,2"),(self.b,"all")])
        self.assertEqual(plan.output_pages,4);self.assertIn("input 1, page 2",preview_text(plan))
        originals=(self.a.read_bytes(),self.b.read_bytes())
        self.assertEqual(export(plan,self.out),4)
        self.assertEqual(sizes(self.out),[(300.,400.),(100.,200.),(300.,400.),(500.,600.)])
        self.assertEqual((self.a.read_bytes(),self.b.read_bytes()),originals)
    def test_source_metadata_not_copied(self):
        blank(self.a,configure=lambda w:w.add_metadata({"/Author":"PRIVATE-NAME","/Title":"PRIVATE-TITLE"}))
        export(prepare([(self.a,"1")]),self.out)
        self.assertNotIn(b"PRIVATE",self.out.read_bytes())
    def test_no_overwrite(self):
        blank(self.a);plan=prepare([(self.a,"all")]);export(plan,self.out);old=self.out.read_bytes()
        with self.assertRaises(FileExistsError):export(plan,self.out)
        self.assertEqual(old,self.out.read_bytes())
        with self.assertRaises(FileExistsError):export(plan,self.a)
    def test_refuse_javascript(self):
        blank(self.a,configure=lambda w:w.add_js("void(0);"))
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_refuse_attachment(self):
        blank(self.a,configure=lambda w:w.add_attachment("example.txt",b"synthetic fixture"))
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_refuse_annotation(self):
        blank(self.a,configure=lambda w:w.add_annotation(0,Text(rect=(0,0,10,10),text="synthetic fixture")))
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_refuse_encrypted(self):
        blank(self.a,configure=lambda w:w.encrypt("test-password"))
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_refuse_external_stream(self):
        def config(w):
            stream=DecodedStreamObject()
            stream.set_data(b"")
            stream[NameObject("/F")]=NameObject("/external")
            w.pages[0][NameObject("/Contents")]=stream
        blank(self.a,configure=config)
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_invalid_pdf(self):
        self.a.write_bytes(b"%PDF-1.7\ninvalid")
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_cancel_before_output(self):
        blank(self.a);p=prepare([(self.a,"all")])
        with self.assertRaises(Cancelled):export(p,self.out,cancel=lambda:True)
        self.assertFalse(self.out.exists());self.assertEqual(list(self.root.glob(".paperarrange-*")),[])
    def test_symlink_refused(self):
        blank(self.a)
        try:self.b.symlink_to(self.a)
        except (OSError,NotImplementedError):self.skipTest("symlink not available")
        with self.assertRaises(PDFError):read_pdf(self.b)
    def test_size_limit(self):
        with self.a.open("wb") as f:f.seek(17*1024*1024);f.write(b"0")
        with self.assertRaises(PDFError):read_pdf(self.a)
    def test_temp_cleanup_preserves_replacement(self):
        blank(self.a);plan=prepare([(self.a,"all")]);replacement=[]
        def raced_publish(temp,target,cancel):
            shutil.copyfile(temp,target)
            # Keep our original inode alive at a different name. A distinct
            # foreign inode appears at the temporary pathname before cleanup.
            temp.rename(temp.with_suffix(".original"))
            temp.write_bytes(b"foreign replacement");replacement.append(temp)
        with patch("paperarrange.core.publish_new",side_effect=raced_publish):
            export(plan,self.out)
        self.assertEqual(replacement[0].read_bytes(),b"foreign replacement")
    def test_fallback_zero_inode_does_not_remove_foreign_file(self):
        import os,stat
        temp=self.root/"stage.pdf";target=self.root/"target.pdf"
        temp.write_bytes(b"synthetic stage")
        real_open=Path.open;real_lstat=Path.lstat
        zero=SimpleNamespace(st_dev=1,st_ino=0,st_mode=stat.S_IFREG)
        def raced_open(path,mode="r",*args,**kwargs):
            if path==temp and mode=="rb":
                target.rename(self.root/"original-target.pdf")
                target.write_bytes(b"foreign replacement")
                raise OSError("synthetic read failure")
            return real_open(path,mode,*args,**kwargs)
        def zero_lstat(path,*args,**kwargs):
            if path==target:return zero
            return real_lstat(path,*args,**kwargs)
        with patch("paperarrange.core.os.link",side_effect=OSError("no hard links")), \
             patch("paperarrange.core.os.fstat",return_value=zero), \
             patch("paperarrange.core.Path.open",new=raced_open), \
             patch("paperarrange.core.Path.lstat",new=zero_lstat):
            with self.assertRaises(OSError):publish_new(temp,target,lambda:False)
        self.assertEqual(target.read_bytes(),b"foreign replacement")
    def test_verified_output_graph(self):
        blank(self.a);export(prepare([(self.a,"all")]),self.out)
        audit_graph(PdfReader(self.out,strict=True))
    def test_duplicate_part(self):
        blank(self.a);export(prepare([(self.a,"1"),(self.a,"2")]),self.out)
        self.assertEqual(sizes(self.out),[(100.,200.),(300.,400.)])

class CliTests(unittest.TestCase):
    def test_explicit_apply(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);i=root/"input.pdf";o=root/"out.pdf";blank(i)
            cmd=[sys.executable,"-m","paperarrange","merge","--part",str(i),"2,1","--output",str(o)]
            x=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,2);self.assertFalse(o.exists())
            x=subprocess.run(cmd+["--apply"],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertEqual(sizes(o),[(300.,400.),(100.,200.)])

if __name__=="__main__":unittest.main()
