import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from keyboardrescue.core import (EN_ROWS, RU_ROWS, EN_KEYS, RU_KEYS, convert, preview, suggest,
                                 read_local, write_new, MAX_CHARS, MAX_BYTES)

class KeyboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_complete_row_mapping(self):
        self.assertEqual(len(EN_KEYS), 94)
        self.assertEqual(len(RU_KEYS), 94)
        for en, ru in zip(EN_ROWS, RU_ROWS):
            self.assertEqual(convert(en, "en-ru"), ru)
            self.assertEqual(convert(ru, "ru-en"), en)

    def test_inverse_supported_keys(self):
        for source, direction, inverse in [(EN_KEYS, "en-ru", "ru-en"), (RU_KEYS, "ru-en", "en-ru")]:
            self.assertEqual(convert(convert(source, direction), inverse), source)

    def test_russian_hello(self):
        self.assertEqual(convert("Ghbdtn", "en-ru"), "Привет")
        self.assertEqual(convert("GHBDTN", "en-ru"), "ПРИВЕТ")
        self.assertEqual(convert("Ghbdtn! Rfr ltkf&", "en-ru"), "Привет! Как дела?")

    def test_english_hello(self):
        self.assertEqual(convert("Руддщ цщкдв!", "ru-en"), "Hello world!")

    def test_shifted_punctuation(self):
        self.assertEqual(convert('~@#$%^&*()_+', "en-ru"), 'Ё"№;%:?*()_+')
        self.assertEqual(convert("?", "en-ru"), ",")
        self.assertEqual(convert(",", "ru-en"), "?")
        self.assertEqual(convert("`~", "en-ru"), "ёЁ")

    def test_unmapped_unicode_and_whitespace(self):
        value = "Ghbdtn\r\n\t😀 café\n\u200d中文"
        result = convert(value, "en-ru")
        self.assertEqual(result, "Привет\r\n\t😀 сфаé\n\u200d中文")
        self.assertEqual(convert("🙂\r\n\t中", "ru-en"), "🙂\r\n\t中")

    def test_other_script_passes_through(self):
        self.assertEqual(convert("Привет", "en-ru"), "Привет")
        self.assertEqual(convert("Hello", "ru-en"), "Hello")

    def test_preview_both(self):
        result = preview("Ghbdtn")
        self.assertEqual(result.original, "Ghbdtn")
        self.assertEqual(result.en_ru, "Привет")
        self.assertEqual(result.ru_en, "Ghbdtn")
        self.assertIsNone(result.hint)

    def test_uncertain_hint_en_ru(self):
        result = suggest("Ghbdtn! Rfr ltkf&")
        self.assertEqual(result.direction, "en-ru")
        self.assertIn("Uncertain", result.message)

    def test_uncertain_hint_ru_en(self):
        self.assertEqual(suggest("Руддщ цщкдв").direction, "ru-en")

    def test_valid_language_no_hint(self):
        self.assertIsNone(suggest("Hello world").direction)
        self.assertIsNone(suggest("Привет мир").direction)

    def test_mixed_or_short_uncertain(self):
        self.assertIsNone(suggest("Привет hello").direction)
        self.assertIsNone(suggest("x").direction)
        self.assertIsNone(suggest("123!?").direction)

    def test_direction_validation(self):
        with self.assertRaises(ValueError):
            convert("hi", "auto")

    def test_length_limit(self):
        with self.assertRaises(ValueError):
            convert("x"*(MAX_CHARS+1), "en-ru")

    def test_file_bom_and_crlf(self):
        path = self.root / "source.txt"
        path.write_bytes(b"\xef\xbb\xbfGhbdtn\r\n")
        self.assertEqual(read_local(path), "Ghbdtn\r\n")
        self.assertEqual(convert(read_local(path),"en-ru"), "Привет\r\n")
        self.assertEqual(path.read_bytes(), b"\xef\xbb\xbfGhbdtn\r\n")

    def test_invalid_utf8(self):
        path = self.root / "source.txt"
        path.write_bytes(b"\xff\xfe\xff")
        with self.assertRaises(ValueError):
            read_local(path)

    def test_size_limit(self):
        path = self.root / "source.txt"
        path.write_bytes(b"a"*(MAX_BYTES+1))
        with self.assertRaises(ValueError):
            read_local(path)

    def test_symlink_rejected(self):
        path = self.root / "source.txt"
        path.write_bytes(b"hello")
        link = self.root / "link.txt"
        try:
            link.symlink_to(path)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            read_local(link)

    def test_write_explicit_new_no_overwrite(self):
        path = self.root / "new.txt"
        write_new(path, "Привет\r\n")
        self.assertEqual(path.read_bytes(), "Привет\r\n".encode("utf-8"))
        with self.assertRaises(FileExistsError):
            write_new(path, "different")
        self.assertEqual(path.read_bytes(), "Привет\r\n".encode("utf-8"))

    def test_cli_raw_utf8_no_added_newline(self):
        result = subprocess.run([sys.executable, "-m", "keyboardrescue", "--stdin", "--direction", "en-ru"],
                                input=b"Ghbdtn\r\nX", capture_output=True, check=True)
        self.assertEqual(result.stdout, "Привет\r\nЧ".encode("utf-8"))

    def test_cli_json_hint(self):
        result = subprocess.run([sys.executable, "-m", "keyboardrescue", "--text", "Ghbdtn", "--json", "--suggest"],
                                capture_output=True, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["en_ru"], "Привет")
        self.assertEqual(data["hint"]["direction"], "en-ru")

    def test_cli_explicit_output(self):
        destination = self.root / "result.txt"
        subprocess.run([sys.executable, "-m", "keyboardrescue", "--text", "Ghbdtn", "--direction", "en-ru",
                        "--output", str(destination)], capture_output=True, check=True)
        self.assertEqual(destination.read_text(encoding="utf-8"), "Привет")


if __name__ == "__main__":
    unittest.main()
