import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from configdiff.core import ConfigError, compare_files, diff, load_config, parse_text, format_report


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def create(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_json_structural_changes(self):
        a = self.create("a.json", '{"port": 8, "remove": true, "nested":{"a":1}}')
        b = self.create("b.json", '{"nested":{"a":2}, "port": 8, "added":"v"}')
        report = compare_files(a, b)
        self.assertEqual((report.added, report.removed, report.changed), (1, 1, 1))
        self.assertEqual({c.path for c in report.changes}, {"/nested/a", "/remove", "/added"})

    def test_order_and_format_ignored(self):
        self.assertEqual(diff({"a": 1, "b": 2}, {"b": 2, "a": 1}).changes, [])

    def test_type_sensitive(self):
        self.assertEqual(diff({"v": True}, {"v": 1}).changed, 1)
        self.assertEqual(diff({"v": 1}, {"v": 1.0}).changed, 1)

    def test_password_redaction_and_counts(self):
        report = diff({"db": {"password": "OLD_GENERATED_SECRET"}}, {"db": {"password": "NEW_GENERATED_SECRET"}})
        self.assertEqual(report.redacted, 1)
        row = report.changes[0]
        self.assertEqual(row.path, "/db/password")
        self.assertEqual(row.before, "<redacted>")
        self.assertEqual(row.after, "<redacted>")
        for output in (json.dumps(report.as_dict()), format_report(report)):
            self.assertNotIn("OLD_GENERATED_SECRET", output)
            self.assertNotIn("NEW_GENERATED_SECRET", output)

    def test_localized_and_camelcase_secret_names(self):
        report = diff({"apiKey": "a", "Пароль": "b", "clientSecret": "c"},
                      {"apiKey": "aa", "Пароль": "bb", "clientSecret": "cc"})
        self.assertEqual(report.redacted, 3)

    def test_secret_container_aggregate(self):
        report = diff({"auth": {"nested_secret_identifier": "old"}}, {"auth": {"new_identifier": "new"}})
        self.assertEqual(report.changed, 1)
        self.assertEqual(report.changes[0].path, "/auth")
        self.assertNotIn("nested_secret_identifier", json.dumps(report.as_dict()))
        self.assertNotIn("new_identifier", json.dumps(report.as_dict()))

    def test_redact_key_that_is_token_value(self):
        report = diff({}, {"ghp_FAKE_FIXTURE_VALUE_TEST_123": 1})
        self.assertEqual(report.changes[0].path, "/<redacted-key>")
        self.assertTrue(report.changes[0].redacted)

    def test_value_heuristics(self):
        for value in ["https://alice:fixture-password@example.invalid/", "Bearer fixtureTokenABC123",
                      "postgres://a:test@host/db", "password=fixture_test_secret",
                      "ghp_SYNTHETIC_ABCDEF0123456", "-----BEGIN PRIVATE KEY-----\nfixture"]:
            with self.subTest(value=value):
                report = diff({"endpoint": "none"}, {"endpoint": value})
                self.assertEqual(report.redacted, 1)
                self.assertNotIn(value, json.dumps(report.as_dict()))

    def test_repeated_secret_masked_elsewhere(self):
        report = diff({"secret": "fixture secret value", "note": "old"},
                      {"secret": "fixture secret value", "note": "fixture secret value"})
        self.assertEqual(report.redacted, 1)
        self.assertNotIn("fixture secret value", format_report(report))

    def test_paths_only_mode(self):
        report = diff({"a": "private arbitrary text"}, {"a": "replacement"}, paths_only=True)
        self.assertEqual(report.redacted, 1)
        self.assertNotIn("private arbitrary text", format_report(report))

    def test_arrays_indexed(self):
        report = diff({"a": [1, 2]}, {"a": [1, 3, 4]})
        self.assertEqual((report.changed, report.added), (1, 1))
        self.assertEqual([c.path for c in report.changes], ["/a/1", "/a/2"])

    def test_empty_container_added(self):
        report = diff({}, {"a": {}})
        self.assertEqual(report.added, 1)
        self.assertEqual(report.changes[0].after, "<object: 0 properties>")

    def test_pointer_escape(self):
        report = diff({}, {"a/b~c": 1})
        self.assertEqual(report.changes[0].path, "/a~1b~0c")

    def test_ini_no_interpolation(self):
        raw = "[DEFAULT]\nkey1=fixture\n[db]\nName=%(key1)s\nname=second\n"
        result = parse_text(raw, "ini")
        self.assertEqual(result["db"], {"Name": "%(key1)s", "name": "second"})
        self.assertEqual(result["DEFAULT"], {"key1": "fixture"})

    def test_toml_structural(self):
        a = parse_text('name="a"\n[server]\nport=80\n', "toml")
        b = parse_text('[server]\nport=81\n', "toml")
        report = diff(a, b, "toml", "toml")
        self.assertEqual((report.removed, report.changed), (1, 1))

    def test_toml_datetime_and_nan(self):
        a = parse_text("a=nan\nb=2026-01-01T10:00:00+02:00", "toml")
        b = parse_text("a=nan\nb=2026-01-01T08:00:00Z", "toml")
        report = diff(a, b)
        self.assertEqual(report.changed, 1)
        self.assertEqual(report.changes[0].path, "/b")

    def test_malformed_parse_does_not_leak(self):
        fixtures = [('{"token":"SENSITIVE_FIXTURE" "bad"}', "json"),
                    ('token="SENSITIVE_FIXTURE"\ninvalid bare', "toml"),
                    ('[section]\npassword=SENSITIVE_FIXTURE\npassword=SENSITIVE_FIXTURE', "ini")]
        for text, fmt in fixtures:
            with self.subTest(fmt=fmt):
                with self.assertRaises(ConfigError) as error:
                    parse_text(text, fmt)
                self.assertNotIn("SENSITIVE_FIXTURE", str(error.exception))

    def test_duplicate_json_rejected(self):
        with self.assertRaises(ConfigError):
            parse_text('{"x":1,"x":2}', "json")

    def test_depth_limit(self):
        with self.assertRaises(ConfigError):
            parse_text("["*70+"0"+"]"*70, "json")

    def test_size_limit(self):
        path = self.create("large.json", "x" * (1024*1024+1))
        with self.assertRaises(ConfigError):
            load_config(path)

    def test_truncated_counts(self):
        report = diff({}, {"a": 1, "b": 2, "c": 3}, max_changes=1)
        self.assertTrue(report.truncated)
        self.assertEqual(report.added, 3)
        self.assertEqual(len(report.changes), 1)

    def test_cancellation(self):
        report = diff({"a": 1}, {"a": 2}, cancelled=lambda: True)
        self.assertTrue(report.cancelled)
        self.assertEqual(report.changed, 0)

    def test_symlink_rejected(self):
        path = self.create("file.json", "{}")
        link = self.root / "link.json"
        try:
            link.symlink_to(path)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ConfigError):
            load_config(link)

    def test_cli_json_redacted(self):
        old = self.create("a.json", '{"token":"fixture_OLD", "port":1}')
        new = self.create("b.json", '{"token":"fixture_NEW", "port":2}')
        result = subprocess.run([sys.executable, "-m", "configdiff", str(old), str(new), "--json"],
                                capture_output=True, text=True, check=True)
        self.assertNotIn("fixture_OLD", result.stdout)
        self.assertNotIn("fixture_NEW", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["redacted"], 1)
        self.assertEqual(data["changed"], 2)
        self.assertEqual(json.loads(old.read_text())["token"], "fixture_OLD")


if __name__ == "__main__":
    unittest.main()
