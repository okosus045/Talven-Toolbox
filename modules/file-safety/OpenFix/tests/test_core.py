import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib

from openfix.core import diagnose, copy_corrected


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png():
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + png_chunk(b"IDAT", zlib.compress(b"\0\xff\0\0")) + png_chunk(b"IEND", b"")


def zip_bytes(entries):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, contents in entries:
            archive.writestr(name, contents)
    return output.getvalue()


class DiagnosisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def create(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_png_signature_and_crc(self):
        report = diagnose(self.create("picture.dat", png()))
        self.assertEqual(report.format, "PNG")
        self.assertEqual(report.status, "recognized")
        self.assertTrue(report.extension_mismatch)
        self.assertTrue(report.copy_allowed)

    def test_png_bad_crc(self):
        data = bytearray(png())
        data[29] ^= 0x80
        report = diagnose(self.create("picture.bin", data))
        self.assertEqual(report.status, "suspect")
        self.assertTrue(any("CRC" in problem for problem in report.issues))
        self.assertFalse(report.copy_allowed)

    def test_png_truncated(self):
        report = diagnose(self.create("picture.png", png()[:-3]))
        self.assertEqual(report.status, "suspect")

    def test_copy_no_overwrite(self):
        source = self.create("picture.bin", png())
        output = self.root / "picture.png"
        before = source.read_bytes()
        result = copy_corrected(source, output)
        self.assertEqual(result.status, "recognized")
        self.assertEqual(output.read_bytes(), before)
        self.assertEqual(source.read_bytes(), before)
        self.assertIn(hashlib.sha256(before).hexdigest(), result.facts[-1])
        with self.assertRaises(FileExistsError):
            copy_corrected(source, output)

    def test_copy_reject_wrong_ext(self):
        source = self.create("picture.bin", png())
        out = self.root / "out.exe"
        with self.assertRaises(ValueError):
            copy_corrected(source, out)
        self.assertFalse(out.exists())

    def test_copy_reject_corrupt(self):
        source = self.create("picture.bin", png()[:-12])
        with self.assertRaises(ValueError):
            copy_corrected(source, self.root / "copy.png")

    def test_pdf_trailer(self):
        report = diagnose(self.create("document.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nstartxref\n9\n%%EOF\n"))
        self.assertEqual(report.format, "PDF")
        self.assertEqual(report.status, "partial")
        self.assertFalse(report.extension_mismatch)

    def test_pdf_truncated(self):
        report = diagnose(self.create("document.dat", b"%PDF-1.4\n"))
        self.assertEqual(report.status, "suspect")
        self.assertFalse(report.copy_allowed)

    def test_zip(self):
        report = diagnose(self.create("file.dat", zip_bytes([("hello.txt", "hello")])))
        self.assertEqual(report.format, "ZIP")
        self.assertEqual(report.status, "partial")
        self.assertTrue(report.copy_allowed)
        self.assertFalse((self.root / "hello.txt").exists())

    def test_zip_office(self):
        for kind, filename, ext in [("DOCX", "word/document.xml", ".docx"), ("XLSX", "xl/workbook.xml", ".xlsx"), ("PPTX", "ppt/presentation.xml", ".pptx")]:
            with self.subTest(kind=kind):
                path = self.create(kind+".dat", zip_bytes([("[Content_Types].xml", "<Types/>"), (filename, "<dummy/>")]))
                report = diagnose(path)
                self.assertEqual(report.format, kind)
                self.assertEqual(report.expected, [ext])

    def test_zip_traversal_warning(self):
        report = diagnose(self.create("file.zip", zip_bytes([("../escape.txt", "not extracted")])))
        self.assertEqual(report.status, "suspect")
        self.assertTrue(any("traversal" in issue for issue in report.issues))

    def test_zip_truncated(self):
        report = diagnose(self.create("file.zip", zip_bytes([("test.txt", "a")])[:-15]))
        self.assertEqual(report.status, "suspect")

    def test_utf16(self):
        report = diagnose(self.create("note.txt", "Привет".encode("utf-16")))
        self.assertEqual(report.format, "Text")
        self.assertFalse(report.extension_mismatch)

    def test_json(self):
        report = diagnose(self.create("config.dat", b'{"a": 1}'))
        self.assertEqual(report.format, "JSON")
        self.assertTrue(report.copy_allowed)

    def test_json_invalid(self):
        report = diagnose(self.create("config.json", b'{"a": missing}'))
        self.assertEqual(report.status, "suspect")

    def test_unknown_binary(self):
        self.assertEqual(diagnose(self.create("random.bin", b"\0\1\x99\x80")).format, "Unknown")

    def test_empty(self):
        self.assertEqual(diagnose(self.create("empty.txt", b"")).status, "unknown")

    def test_executable_no_copy(self):
        fixture = bytearray(80)
        fixture[:2] = b"MZ"
        struct.pack_into("<I", fixture, 60, 64)
        fixture[64:68] = b"PE\0\0"
        report = diagnose(self.create("unknown.txt", fixture))
        self.assertEqual(report.format, "PE executable")
        self.assertFalse(report.copy_allowed)

    def test_gif(self):
        report = diagnose(self.create("image.gif", b"GIF89a\x01\0\x01\0\0\0\0;"))
        self.assertEqual(report.format, "GIF")
        self.assertEqual(report.status, "partial")

    def test_webp_bad_length(self):
        report = diagnose(self.create("image.webp", b"RIFF\xff\0\0\0WEBPVP8 \x00\0\0\0"))
        self.assertEqual(report.format, "WebP")
        self.assertEqual(report.status, "suspect")

    def test_jpeg_markers(self):
        fixture = b"\xff\xd8\xff\xc0\0\x08\x08\0\x01\0\x01\x01\xff\xda\0\x02\xff\xd9"
        report = diagnose(self.create("image.jpg", fixture))
        self.assertEqual(report.status, "partial")
        self.assertEqual(report.format, "JPEG")

    def test_symlink_rejected(self):
        source = self.create("file.txt", b"hello")
        link = self.root / "link.txt"
        try:
            link.symlink_to(source)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            diagnose(link)

    def test_cleanup_does_not_remove_replaced_destination(self):
        from unittest import mock
        source = self.create("race.dat", png())
        destination = self.root / "race.png"
        replaced = []
        def replace_and_fail(*args):
            destination.unlink()
            destination.write_bytes(b"FOREIGN-SYNTHETIC")
            replaced.append(True)
            raise OSError("synthetic verification failure")
        with mock.patch("openfix.core.hashlib.file_digest", side_effect=replace_and_fail, create=True):
            with self.assertRaises(OSError):
                copy_corrected(source, destination)
        if not replaced:
            self.skipTest("Host prevents replacement of open output handle")
        self.assertEqual(destination.read_bytes(), b"FOREIGN-SYNTHETIC")

    def test_unproven_output_identity_is_not_removed(self):
        from openfix.core import _remove_owned_output
        destination = self.create("foreign.bin", b"FOREIGN")
        self.assertFalse(_remove_owned_output(destination, None))
        self.assertEqual(destination.read_bytes(), b"FOREIGN")

    def test_cli_json(self):
        source = self.create("picture.dat", png())
        result = subprocess.run([sys.executable, "-m", "openfix", str(source), "--json"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["format"], "PNG")


if __name__ == "__main__":
    unittest.main()
