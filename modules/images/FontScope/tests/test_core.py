"""Generated metadata fixtures, deliberately not installable/commercial fonts."""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fontscope.core import codepoints, read_cmap, scan, inspect_file


def name_table(family="Synthetic", style="Regular"):
    values = {1: family, 2: style, 4: family+" "+style, 5: "Version fixture", 6: "Synthetic-Test"}
    storage = b""
    records = b""
    for name_id, value in values.items():
        raw = value.encode("utf-16be")
        records += struct.pack(">6H", 3, 1, 0x409, name_id, len(raw), len(storage))
        storage += raw
    return struct.pack(">3H", 0, len(values), 6 + len(records)) + records + storage


def format4():
    # A and two Cyrillic letters mapped to nonzero glyphs.
    segments = [(0x41, 0x41, 1 - 0x41), (0x410, 0x411, 2 - 0x410), (0xffff, 0xffff, 1)]
    count = len(segments)
    return (struct.pack(">7H", 4, 16+8*count, 0, 2*count, 0, 0, 0) +
            struct.pack(">"+str(count)+"H", *(s[1] for s in segments)) + b"\0\0" +
            struct.pack(">"+str(count)+"H", *(s[0] for s in segments)) +
            struct.pack(">"+str(count)+"h", *(s[2] for s in segments)) +
            b"\0\0"*count)


def format12():
    return struct.pack(">HHIII", 12, 0, 28, 0, 1) + struct.pack(">III", 0x1f600, 0x1f600, 4)


def cmap_table(*subtables):
    offset = 4 + 8*len(subtables)
    records, data = b"", b""
    for platform, encoding, sub in subtables:
        records += struct.pack(">HHI", platform, encoding, offset + len(data))
        data += sub
    return struct.pack(">HH", 0, len(subtables)) + records + data


def sfnt(tables, base=0):
    output = struct.pack(">4s4H", b"\x00\x01\x00\x00", len(tables), 0, 0, 0)
    offset = base + 12 + 16*len(tables)
    body = b""
    for tag, data in tables:
        output += struct.pack(">4sIII", tag, 0, offset + len(body), len(data))
        body += data
    return output + body


def fixture(family="Synthetic", extra=None, base=0):
    tables = extra or [(b"name", name_table(family)), (b"maxp", struct.pack(">IH", 0x00010000, 5)),
                       (b"cmap", cmap_table((3, 1, format4()), (3, 10, format12())))]
    return sfnt(tables, base=base)


class FontTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def create(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_metadata_and_unicode_coverage(self):
        path = self.create("fixture.ttf", fixture())
        face = scan([path], "AАБВ😀").files[0].faces[0]
        self.assertEqual(face.family, "Synthetic")
        self.assertEqual(face.style, "Regular")
        self.assertEqual(face.glyph_count, 5)
        self.assertEqual(face.covered, [ord(c) for c in "AАБ😀"])
        self.assertEqual(face.missing, [ord("В")])
        self.assertEqual(face.unknown, [])

    def test_exact_hash_duplicate(self):
        first = self.create("a.ttf", fixture())
        second = self.create("b.otf", fixture())
        self.create("c.ttf", fixture("Other"))
        report = scan([self.root], "A")
        self.assertEqual(len(report.duplicates), 1)
        self.assertEqual(set(report.duplicates[0]), {str(first), str(second)})

    def test_ttc_faces(self):
        base1 = 20
        first = fixture("First", base=base1)
        base2 = base1 + len(first)
        second = fixture("Second", base=base2)
        data = b"ttcf" + struct.pack(">4I", 0x10000, 2, base1, base2) + first + second
        faces = scan([self.create("test.ttc", data)], "А").files[0].faces
        self.assertEqual([f.family for f in faces], ["First", "Second"])

    def test_unknown_when_unsupported_subtable(self):
        unsupported = struct.pack(">HH", 2, 4)
        cmap = cmap_table((3, 1, format4()), (0, 0, unsupported))
        data = fixture(extra=[(b"cmap", cmap)])
        face = scan([self.create("font.ttf", data)], "AB").files[0].faces[0]
        self.assertEqual(face.covered, [ord("A")])
        self.assertEqual(face.missing, [])
        self.assertEqual(face.unknown, [ord("B")])

    def test_symbol_only_unknown(self):
        cmap = cmap_table((3, 0, format4()))
        face = scan([self.create("font.ttf", fixture(extra=[(b"cmap", cmap)]))], "A").files[0].faces[0]
        self.assertEqual(face.unknown, [ord("A")])
        self.assertEqual(face.missing, [])

    def test_invalid_group_range_unknown(self):
        bad = struct.pack(">HHIII", 12, 0, 28, 0, 1) + struct.pack(">III", 0, 0xffffffff, 1)
        result = read_cmap(cmap_table((3, 10, bad)), [65], None)
        self.assertEqual(result[2], [65])

    def test_format4_glyph_array(self):
        # two segments, A maps via idRangeOffset to glyph 3; sentinel maps zero
        fmt = struct.pack(">7H", 4, 34, 0, 4, 0, 0, 0)
        fmt += struct.pack(">2H", 0x41, 0xffff) + b"\0\0"
        fmt += struct.pack(">2H", 0x41, 0xffff)
        fmt += struct.pack(">2h", 0, 1)
        fmt += struct.pack(">2H", 4, 0) + struct.pack(">H", 3)
        result = read_cmap(cmap_table((3, 1, fmt)), [0x41, 0x42], 5)
        self.assertEqual(result[0], [0x41])
        self.assertEqual(result[1], [0x42])

    def test_glyph_zero_missing(self):
        covered, missing, unknown, _ = read_cmap(cmap_table((3, 1, format4())), [0xffff], 5)
        self.assertEqual((covered, missing, unknown), ([], [0xffff], []))

    def test_bad_font_table_bounds(self):
        data = bytearray(fixture())
        struct.pack_into(">I", data, 20, 0xffffffff)
        file = scan([self.create("bad.ttf", data)], "A").files[0]
        self.assertEqual(file.faces[0].unknown, [65])
        self.assertTrue(file.faces[0].notes)

    def test_woff_hash_only(self):
        file = scan([self.create("test.woff2", b"wOF2" + b"fixture data")], "A").files[0]
        self.assertEqual(file.format, "WOFF2")
        self.assertTrue(file.sha256)
        self.assertEqual(file.faces, [])

    def test_excluded_controls_variation(self):
        requested, excluded = codepoints("AA\n\u200d\ufe0f😀")
        self.assertEqual(requested, [65, 0x1f600])
        self.assertEqual(excluded, [10, 0x200d, 0xfe0f])

    def test_sample_limit(self):
        with self.assertRaises(ValueError):
            scan([self.root], "x"*4097)

    def test_optional_dependency_missing(self):
        path = self.create("font.ttf", fixture())
        with patch.dict(sys.modules, {"fontTools": None}):
            report = scan([path], "A", use_fonttools=True)
        self.assertEqual(report.files[0].faces[0].covered, [65])
        self.assertTrue(any("unavailable" in note for note in report.notes))

    def test_optional_axes_if_installed(self):
        try:
            import fontTools
        except ImportError:
            self.skipTest("Optional fontTools unavailable")
        fvar = struct.pack(">I6H", 0x10000, 16, 2, 1, 20, 0, 8)
        fvar += struct.pack(">4siiiHH", b"wght", 100*65536, 400*65536, 900*65536, 0, 256)
        tables = [(b"name", name_table()), (b"maxp", struct.pack(">IH", 0x00010000, 5)),
                  (b"cmap", cmap_table((3, 1, format4()))), (b"fvar", fvar)]
        path = self.create("variable.ttf", fixture(extra=tables))
        face = scan([path], "A", use_fonttools=True).files[0].faces[0]
        self.assertEqual(face.axes, [{"tag": "wght", "minimum": 100.0, "default": 400.0, "maximum": 900.0}])

    def test_symlink_skipped(self):
        path = self.create("font.ttf", fixture())
        try:
            (self.root / "link.ttf").symlink_to(path)
        except OSError as error:
            self.skipTest(str(error))
        report = scan([self.root], "A")
        self.assertEqual(len(report.files), 1)
        self.assertEqual(report.skipped, 1)

    def test_no_font_byte_export(self):
        file = self.create("font.ttf", fixture())
        report = scan([file], "A")
        data = json.dumps(report.as_dict())
        self.assertNotIn("base64", data)
        self.assertIn("sha256", data)
        self.assertEqual(file.read_bytes(), fixture())

    def test_cancel(self):
        path = self.create("font.ttf", fixture())
        report = scan([path], "A", cancelled=lambda: True)
        self.assertTrue(report.cancelled)
        self.assertEqual(report.files, [])

    def test_bounded_walk(self):
        for i in range(10):
            self.create(f"{i}.ttf", fixture())
        report = scan([self.root], "A", max_entries=3)
        self.assertTrue(report.truncated)
        self.assertLessEqual(report.visited, 3)

    def test_cli_json_sample(self):
        path = self.create("font.ttf", fixture())
        # Use UTF-8 sample file to avoid legacy shell encodings.
        sample = self.create("sample.txt", "АБ😀".encode("utf-8"))
        process = subprocess.run([sys.executable, "-m", "fontscope", str(path), "--sample-file", str(sample), "--json"],
                                 capture_output=True, text=True, check=True)
        report = json.loads(process.stdout)
        self.assertEqual(len(report["files"][0]["faces"][0]["covered"]), 3)


if __name__ == "__main__":
    unittest.main()
