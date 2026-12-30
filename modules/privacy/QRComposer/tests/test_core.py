import ctypes
import ctypes.util
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zlib

from qrcomposer.core import (BACKENDS, contact_payload, validate_text, validate_url, make_qr,
                             complete_matrix, png_bytes, svg_bytes, write_new)


def decode_png_pixels(data):
    pos = 8
    packed = b""
    width = height = 0
    while pos < len(data):
        length, tag = struct.unpack_from(">I4s", data, pos)
        body = data[pos+8:pos+8+length]
        checksum = struct.unpack_from(">I", data, pos+8+length)[0]
        if zlib.crc32(tag+body) != checksum:
            raise ValueError("Invalid generated PNG CRC")
        if tag == b"IHDR":
            width,height,depth,kind,*_ = struct.unpack(">IIBBBBB", body)
            if depth != 8 or kind != 0:
                raise ValueError("Unexpected generated PNG format")
        elif tag == b"IDAT":
            packed += body
        pos += 12 + length
    raw = zlib.decompress(packed)
    pixels = b"".join(raw[y*(width+1)+1:(y+1)*(width+1)] for y in range(height))
    return width,height,pixels


def decode_optional(png):
    # Prefer optional OpenCV if installed. Linux test fixtures can also use
    # installed libzbar; no decoder is downloaded or bundled.
    try:
        import cv2
        import numpy as np
        image = cv2.imdecode(np.frombuffer(png,dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        content,_,_ = cv2.QRCodeDetector().detectAndDecode(image)
        return content.encode("utf-8"), "OpenCV"
    except ImportError:
        pass
    if sys.platform != "linux":
        raise unittest.SkipTest("Optional OpenCV decoder unavailable.")
    location = ctypes.util.find_library("zbar")
    if not location:
        raise unittest.SkipTest("Neither OpenCV nor libzbar decoder available.")
    c = ctypes
    lib = c.CDLL(location)
    lib.zbar_image_scanner_create.restype = c.c_void_p
    lib.zbar_image_scanner_destroy.argtypes = [c.c_void_p]
    lib.zbar_image_scanner_set_config.argtypes = [c.c_void_p,c.c_int,c.c_int,c.c_int]
    lib.zbar_image_create.restype = c.c_void_p
    lib.zbar_image_destroy.argtypes = [c.c_void_p]
    lib.zbar_image_set_format.argtypes = [c.c_void_p,c.c_ulong]
    lib.zbar_image_set_size.argtypes = [c.c_void_p,c.c_uint,c.c_uint]
    lib.zbar_image_set_data.argtypes = [c.c_void_p,c.c_void_p,c.c_ulong,c.c_void_p]
    lib.zbar_scan_image.argtypes = [c.c_void_p,c.c_void_p]
    lib.zbar_scan_image.restype = c.c_int
    lib.zbar_image_first_symbol.argtypes = [c.c_void_p]
    lib.zbar_image_first_symbol.restype = c.c_void_p
    lib.zbar_symbol_get_data.argtypes = [c.c_void_p]
    lib.zbar_symbol_get_data.restype = c.c_void_p
    lib.zbar_symbol_get_data_length.argtypes = [c.c_void_p]
    lib.zbar_symbol_get_data_length.restype = c.c_uint
    width,height,pixels = decode_png_pixels(png)
    storage = c.create_string_buffer(pixels)
    scanner = lib.zbar_image_scanner_create()
    image = lib.zbar_image_create()
    if not scanner or not image:
        raise RuntimeError("Optional decoder initialization failed")
    try:
        lib.zbar_image_scanner_set_config(scanner, 64, 0, 1)
        lib.zbar_image_set_format(image, int.from_bytes(b"Y800","little"))
        lib.zbar_image_set_size(image,width,height)
        lib.zbar_image_set_data(image,c.cast(storage,c.c_void_p),len(pixels),None)
        count = lib.zbar_scan_image(scanner,image)
        if count < 1:
            return b"", "libzbar"
        symbol = lib.zbar_image_first_symbol(image)
        return c.string_at(lib.zbar_symbol_get_data(symbol),lib.zbar_symbol_get_data_length(symbol)), "libzbar"
    finally:
        lib.zbar_image_destroy(image)
        lib.zbar_image_scanner_destroy(scanner)


def encoder_available():
    try:
        make_qr("test")
        return True
    except ValueError:
        return False

AVAILABLE = encoder_available()


class PayloadTests(unittest.TestCase):
    def test_public_text(self):
        self.assertEqual(validate_text("Привет\npublic"),"Привет\npublic")

    def test_invalid_text(self):
        for text in ("", "a\0b", "x"*2049, "WIFI:T:WPA;S:synthetic;P:fixture;;",
                     "otpauth://totp/fixture", "-----BEGIN PRIVATE KEY-----\nfixture",
                     "https://user:fixture@example.invalid/"):
            with self.subTest(text=text[:30]), self.assertRaises(ValueError):
                validate_text(text)

    def test_public_url(self):
        self.assertEqual(validate_url("https://example.com/public?q=hello"),"https://example.com/public?q=hello")

    def test_reject_url_credentials_or_unsupported(self):
        for url in ("file:///tmp/test", "javascript:alert(1)", "https://user:fixture@example.invalid/",
                    "https://example.com/?access_token=fixture", "https://example.com/#token=fixture",
                    "https://", "https://example.com/a b", "https://example.com:invalid"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_url(url)

    def test_contact_vcard(self):
        payload = contact_payload("Public Example", "+1 555 0100", "public@example.com", "Example Org",
                                  "https://example.com/")
        self.assertTrue(payload.startswith("BEGIN:VCARD\r\nVERSION:3.0\r\n"))
        self.assertIn("FN:Public Example\r\n", payload)
        self.assertIn("TEL;TYPE=VOICE:+1 555 0100\r\n", payload)
        self.assertTrue(payload.endswith("END:VCARD\r\n"))

    def test_contact_escape_line_injection(self):
        payload = contact_payload("Name\nX-FIXTURE:injected", organization="A;B,C")
        self.assertIn("FN:Name\\nX-FIXTURE:injected\r\n",payload)
        self.assertNotIn("\r\nX-FIXTURE:",payload)
        self.assertIn("ORG:A\\;B\\,C",payload)

    def test_contact_invalid(self):
        with self.assertRaises(ValueError):
            contact_payload("")
        with self.assertRaises(ValueError):
            contact_payload("Public Example", email="invalid")
        with self.assertRaises(ValueError):
            contact_payload("Public Example", website="ftp://example.com")

    def test_no_encoder_honest(self):
        def absent(*args):
            raise ImportError("fixture")
        with patch.dict(BACKENDS, {key:absent for key in BACKENDS}):
            with self.assertRaisesRegex(ValueError,"No requested QR encoder"):
                make_qr("Public")

    def test_invalid_settings(self):
        for options in ({"level":"X"},{"quiet_zone":3},{"scale":0},{"quiet_zone":True},{"scale":25}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                make_qr("Public",**options)


@unittest.skipUnless(AVAILABLE, "No optional QR encoder installed")
class GeneratedTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_matrix_dimensions_quiet_zone(self):
        result = make_qr("Public text",level="M",quiet_zone=5,scale=7)
        self.assertEqual(result.modules, 17+4*result.version)
        self.assertEqual(result.size_px,(result.modules+10)*7)
        matrix = complete_matrix(result)
        self.assertTrue(all(not cell for row in matrix[:5]+matrix[-5:] for cell in row))
        self.assertTrue(all(not cell for row in matrix for cell in row[:5]+row[-5:]))

    def test_all_error_corrections(self):
        for level in ("L","M","Q","H"):
            with self.subTest(level=level):
                result = make_qr("Public sample",level=level)
                self.assertEqual(result.error_correction,level)
                self.assertGreaterEqual(result.version,1)

    def test_png_crc_dimensions(self):
        result = make_qr("Public Example")
        png = png_bytes(result)
        width,height,pixels = decode_png_pixels(png)
        self.assertEqual((width,height),(result.size_px,result.size_px))
        self.assertEqual(len(pixels),width*height)
        self.assertEqual(set(pixels),{0,255})
        self.assertEqual(pixels[:width], b"\xff"*width)

    def test_svg_safe_geometry(self):
        payload = "Public <example> & text"
        result = make_qr(payload)
        svg = svg_bytes(result)
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["viewBox"], f"0 0 {result.full_modules} {result.full_modules}")
        self.assertNotIn(payload.encode(),svg)
        self.assertNotIn(b"<script",svg)

    def test_new_only_write(self):
        result = make_qr("Public Example")
        path = self.root / "image.png"
        write_new(result,path)
        before = path.read_bytes()
        with self.assertRaises(FileExistsError):
            write_new(result,path)
        self.assertEqual(path.read_bytes(),before)
        with self.assertRaises(ValueError):
            write_new(result,self.root/"image.exe")

    def test_optional_decode_url(self):
        payload = "https://example.com/public"
        decoded, backend = decode_optional(png_bytes(make_qr(payload,scale=8)))
        self.assertEqual(decoded,payload.encode(),backend)

    def test_optional_decode_contact(self):
        payload = contact_payload("Public Example","+1 555 0100","public@example.com")
        decoded, backend = decode_optional(png_bytes(make_qr(payload,scale=8)))
        self.assertEqual(decoded,payload.encode(),backend)

    def test_optional_decode_unicode(self):
        payload = "Public Привет"
        decoded, backend = decode_optional(png_bytes(make_qr(payload,scale=8)))
        self.assertEqual(decoded,payload.encode("utf-8"),backend)

    def test_optional_libqrencode_roundtrip(self):
        if sys.platform != "linux" or not ctypes.util.find_library("qrencode"):
            self.skipTest("Optional libqrencode unavailable")
        payload = "Public libqrencode fixture"
        code = make_qr(payload, backend="libqrencode")
        self.assertEqual(code.backend, "libqrencode")
        decoded, backend = decode_optional(png_bytes(code))
        self.assertEqual(decoded, payload.encode(), backend)

    def test_cli_json_no_raw_payload(self):
        output = self.root/"qr.svg"
        command = [sys.executable,"-m","qrcomposer","url","https://example.com/public","--output",str(output),"--json"]
        process = subprocess.run(command,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(process.stdout)["error_correction"],"M")
        self.assertNotIn("https://example.com/public",process.stdout)
        self.assertTrue(output.exists())


if __name__ == "__main__":
    unittest.main()
