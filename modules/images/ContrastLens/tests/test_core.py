import colorsys
import json
import random
import subprocess
import sys
import unittest

from contrastlens.core import Color, parse_hex, luminance, ratio, assess, suggest, parse_palette, palette_matrix


class ContrastTests(unittest.TestCase):
    def test_hex_normalization(self):
        self.assertEqual(parse_hex("#AbC").hex, "#AABBCC")
        self.assertEqual(parse_hex("123456").hex, "#123456")
        self.assertEqual(parse_hex("  #000  "), Color(0, 0, 0))

    def test_invalid_hex_alpha(self):
        for value in ("red", "#12", "#abcd", "#12345678", "##000", "#abcdefg", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_hex(value)

    def test_invalid_channel(self):
        for value in (-1, 256, 1.1, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Color(value, 0, 0)

    def test_known_luminance(self):
        self.assertAlmostEqual(luminance(parse_hex("#000")), 0)
        self.assertAlmostEqual(luminance(parse_hex("#fff")), 1)
        self.assertAlmostEqual(luminance(parse_hex("#f00")), 0.2126)
        self.assertAlmostEqual(luminance(parse_hex("#0f0")), 0.7152)
        self.assertAlmostEqual(luminance(parse_hex("#00f")), 0.0722)

    def test_srgb_low_channel(self):
        self.assertAlmostEqual(luminance(Color(10, 0, 0)), 0.2126 * (10/255)/12.92)

    def test_black_white_21(self):
        report = assess(parse_hex("#000"), parse_hex("#fff"))
        self.assertAlmostEqual(report.ratio, 21)
        self.assertTrue(all(report.passes.values()))

    def test_identical_one(self):
        report = assess(parse_hex("#abc"), parse_hex("#abc"))
        self.assertEqual(report.ratio, 1)
        self.assertFalse(any(report.passes.values()))

    def test_gray_threshold_no_rounding(self):
        fail = assess(parse_hex("#777"), parse_hex("#fff"))
        passed = assess(parse_hex("#767676"), parse_hex("#fff"))
        self.assertAlmostEqual(fail.ratio, 4.478089453577214)
        self.assertFalse(fail.passes["AA normal"])
        self.assertTrue(fail.passes["AA large"])
        self.assertTrue(passed.passes["AA normal"])
        self.assertTrue(passed.passes["AAA large"])
        self.assertFalse(passed.passes["AAA normal"])

    def test_red_white(self):
        result = assess(parse_hex("#f00"), parse_hex("#fff"))
        self.assertAlmostEqual(result.ratio, 3.9984767707539985)
        self.assertTrue(result.passes["AA large"])
        self.assertFalse(result.passes["AA normal"])

    def test_blue_white(self):
        result = assess(parse_hex("#00f"), parse_hex("#fff"))
        self.assertAlmostEqual(result.ratio, 8.592471358428805)
        self.assertTrue(all(result.passes.values()))

    def test_symmetry(self):
        a,b = parse_hex("#123456"), parse_hex("#abcdef")
        self.assertEqual(ratio(a,b), ratio(b,a))

    def test_suggest_nearest_gray(self):
        result = suggest(parse_hex("#777"), parse_hex("#fff"), 4.5)
        self.assertTrue(result.attainable)
        self.assertEqual(result.alternatives[0].color, "#767676")
        self.assertGreaterEqual(result.alternatives[0].ratio, 4.5)

    def test_suggest_hue(self):
        original, bg = parse_hex("#77AAEE"), parse_hex("#fff")
        result = suggest(original, bg, 4.5)
        option = result.alternatives[0]
        self.assertTrue(option.hue_preserved)
        self.assertGreaterEqual(ratio(parse_hex(option.color), bg), 4.5)

    def test_suggest_background(self):
        fg, bg = parse_hex("#555555"), parse_hex("#666666")
        result = suggest(fg, bg, 4.5, "background")
        self.assertTrue(result.attainable)
        self.assertTrue(all(ratio(fg, parse_hex(c.color)) >= 4.5 for c in result.alternatives))

    def test_impossible_aaa_fixed_background(self):
        result = suggest(parse_hex("#888"), parse_hex("#777"), 7)
        self.assertFalse(result.attainable)
        self.assertEqual(result.alternatives, [])
        self.assertLess(result.best_possible_ratio, 7)

    def test_already_passes(self):
        result = suggest(parse_hex("#000"), parse_hex("#fff"), 7)
        self.assertEqual(result.alternatives[0].direction, "unchanged")
        self.assertEqual(result.alternatives[0].color, "#000000")

    def test_target21_endpoint(self):
        result = suggest(parse_hex("#555555"), parse_hex("#fff"), 21)
        self.assertTrue(result.attainable)
        self.assertEqual(result.alternatives[0].color, "#000000")
        self.assertEqual(result.alternatives[0].ratio, 21)

    def test_invalid_target(self):
        for value in (True, float("nan"), float("inf"), 0.9, 21.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                suggest(Color(0,0,0), Color(255,255,255), value)

    def test_random_alternatives_pass_raw(self):
        rng = random.Random(37)
        for _ in range(24):
            fg = Color(*(rng.randrange(256) for _ in range(3)))
            bg = Color(*(rng.randrange(256) for _ in range(3)))
            target = rng.choice([3,4.5,7])
            result = suggest(fg,bg,target)
            self.assertEqual(result.attainable, result.best_possible_ratio >= target)
            for option in result.alternatives:
                self.assertGreaterEqual(ratio(parse_hex(option.color),bg), target)

    def test_palette_matrix(self):
        result = palette_matrix(parse_palette("#000; #fff, #777"), 4.5)
        self.assertEqual(result["colors"], ["#000000","#FFFFFF","#777777"])
        self.assertEqual(result["matrix"][0][1]["ratio"],21)
        self.assertTrue(result["matrix"][0][1]["passes"])
        self.assertFalse(result["matrix"][2][1]["passes"])
        self.assertEqual(result["matrix"][1][2],result["matrix"][2][1])

    def test_palette_bounds(self):
        for values in ("#fff", " ".join(["#fff"]*25)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                parse_palette(values)

    def test_cli_json(self):
        process = subprocess.run([sys.executable, "-m", "contrastlens", "check", "#777", "#fff", "--json"],
                                 capture_output=True, text=True, check=True)
        result = json.loads(process.stdout)
        self.assertFalse(result["assessment"]["passes"]["AA normal"])
        self.assertTrue(result["suggestions"]["attainable"])


if __name__ == "__main__":
    unittest.main()
