import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cablecheck.core import (Snapshot, USBDevice, compare, load_snapshot, parse_windows,
                              scan_linux, scan_windows, speed_text, number_speed, max_power)
from cablecheck.__main__ import save_snapshot


class CableTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def device(self, topology, **attributes):
        path = self.root / topology
        path.mkdir()
        for attr, value in attributes.items():
            (path / attr).write_text(value, encoding="utf-8")
        return path

    def test_negotiated_speed(self):
        self.device("1-2", idVendor="1234", idProduct="abcd", product="Synthetic drive",
                    speed="5000", bMaxPower="896mA", version=" 3.20", authorized="1")
        d = scan_linux(self.root).devices[0]
        self.assertEqual(d.negotiated_mbps, 5000.0)
        self.assertEqual(d.speed_source, "sysfs speed")
        self.assertEqual(d.descriptor_max_power_ma, 896)
        self.assertEqual(d.usb_descriptor, "3.20")
        self.assertEqual(d.status, "Authorized")
        self.assertEqual(speed_text(d.negotiated_mbps), "5 Gbit/s")

    def test_root_hub_no_negotiated_claim(self):
        self.device("usb1", idVendor="1d6b", idProduct="0002", speed="480", bMaxPower="0mA")
        d = scan_linux(self.root).devices[0]
        self.assertEqual(d.category, "Root hub")
        self.assertIsNone(d.negotiated_mbps)
        self.assertIsNone(d.descriptor_max_power_ma)

    def test_ignore_interface_and_serial(self):
        self.device("1-2:1.0", idVendor="1234", idProduct="5678", speed="480")
        self.device("1-2", idVendor="1234", idProduct="5678", serial="SECRET_SERIAL_FIXTURE", speed="12")
        s = scan_linux(self.root)
        self.assertEqual(len(s.devices), 1)
        self.assertNotIn("SECRET_SERIAL_FIXTURE", json.dumps(s.as_dict()))

    def test_unknown_speed_no_guess(self):
        self.device("1-1", idVendor="abcd", idProduct="ef12", version=" 3.20", product="USB4 device")
        device = scan_linux(self.root).devices[0]
        self.assertIsNone(device.negotiated_mbps)
        self.assertEqual(speed_text(device.negotiated_mbps), "Unknown")

    def test_hub_and_authorization(self):
        self.device("2-3.1", idVendor="abcd", idProduct="1234", bDeviceClass="09", authorized="0")
        device = scan_linux(self.root).devices[0]
        self.assertEqual(device.category, "Hub")
        self.assertEqual(device.status, "Not authorized")

    def test_missing_sysfs(self):
        s = scan_linux(self.root / "no-such-directory")
        self.assertFalse(s.complete)
        self.assertEqual(s.devices, [])

    def test_invalid_speed(self):
        for example in ("", "NaN", "inf", "0", "-1", "unknown", True):
            with self.subTest(example=example):
                self.assertIsNone(number_speed(example))
        self.assertEqual(number_speed("1.5"), 1.5)
        self.assertIsNone(max_power("unknown"))

    def test_windows_pnp_privacy_and_speed(self):
        payload = {"backend": "Get-PnpDevice", "devices": [
            {"instance": r"USB\VID_1234&PID_5678\SERIAL_FIXTURE", "name": "USB storage", "location": "Port A", "status": "OK"},
            {"instance": r"USB\VID_1234&PID_5678&MI_00\INTERFACE_FIXTURE", "name": "Interface"}]}
        s = parse_windows(payload)
        self.assertEqual(len(s.devices), 1)
        d = s.devices[0]
        self.assertEqual(d.vendor_id, "1234")
        self.assertEqual(d.product_id, "5678")
        self.assertIsNone(d.negotiated_mbps)
        self.assertNotIn("SERIAL_FIXTURE", json.dumps(s.as_dict()))
        self.assertEqual(d.key, parse_windows(payload).devices[0].key)

    def test_windows_root(self):
        s = parse_windows({"devices": [{"instance": r"USB\ROOT_HUB30\DEVICE_FIXTURE", "name": "USB root hub"}]})
        self.assertEqual(s.devices[0].category, "Root hub")
        self.assertIsNone(s.devices[0].negotiated_mbps)

    def test_windows_failure(self):
        with patch("cablecheck.core.subprocess.run", side_effect=OSError("test fixture")):
            s = scan_windows()
        self.assertFalse(s.complete)
        self.assertEqual(s.devices, [])

    def test_windows_subprocess_contract(self):
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps({"backend": "Get-PnpDevice", "devices": []}), stderr="")
        with patch("cablecheck.core.subprocess.run", return_value=result) as mocked:
            s = scan_windows()
        self.assertTrue(s.complete)
        arguments = mocked.call_args.args[0]
        self.assertIn("-NoProfile", arguments)
        self.assertIn("-NonInteractive", arguments)
        self.assertEqual(mocked.call_args.kwargs["timeout"], 25)
        self.assertNotIn("Set-PnpDevice", arguments[-1])

    def test_snapshot_comparison_speed_changed(self):
        path = self.device("1-2", idVendor="1234", idProduct="5678", speed="5000")
        first = scan_linux(self.root)
        (path / "speed").write_text("480")
        second = scan_linux(self.root)
        result = compare(first, second)
        self.assertEqual(len(result.changes), 1)
        self.assertEqual(result.changes[0].fields, ["negotiated_mbps"])
        self.assertEqual(result.changes[0].before.negotiated_mbps, 5000.0)
        self.assertEqual(result.changes[0].after.negotiated_mbps, 480.0)

    def test_added_removed_unknown(self):
        before = Snapshot("Linux", "a", "fixture", [USBDevice("a", "A", None, None, "A", "Device")], complete=False)
        after = Snapshot("Linux", "b", "fixture", [USBDevice("b", "B", None, None, "B", "Device")])
        changes = compare(before, after)
        self.assertEqual({c.kind for c in changes.changes}, {"added", "removed"})
        self.assertTrue(any("incomplete" in note for note in changes.notes))

    def test_cross_os_rejected(self):
        with self.assertRaises(ValueError):
            compare(Snapshot("Linux", "a", "fixture"), Snapshot("Windows", "a", "fixture"))

    def test_save_reload_no_overwrite(self):
        self.device("1-2", idVendor="1234", idProduct="5678", speed="12")
        original = scan_linux(self.root)
        path = self.root / "snapshot.json"
        save_snapshot(original, path)
        self.assertEqual(load_snapshot(path).devices, original.devices)
        with self.assertRaises(FileExistsError):
            save_snapshot(original, path)

    def test_reject_duplicate_device_keys(self):
        snap = Snapshot("Linux", "a", "fixture", [USBDevice("a", "x", None, None, "x", "Device")]*2)
        path = self.root / "snap.json"
        save_snapshot(snap, path)
        with self.assertRaises(ValueError):
            load_snapshot(path)

    def test_reject_invalid_speed(self):
        path = self.root / "snap.json"
        s = Snapshot("Linux", "a", "fixture", [USBDevice("a", "x", None, None, "x", "Device", float("nan"))])
        path.write_text(json.dumps(s.as_dict()))
        with self.assertRaises(ValueError):
            load_snapshot(path)

    def test_cli_compare(self):
        a = self.root / "a.json"
        b = self.root / "b.json"
        before = Snapshot("Linux", "a", "fixture")
        after = Snapshot("Linux", "b", "fixture", [USBDevice("a", "x", None, None, "x", "Device")])
        save_snapshot(before, a)
        save_snapshot(after, b)
        process = subprocess.run([sys.executable, "-m", "cablecheck", "compare", str(a), str(b), "--json"],
                                 capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(process.stdout)["changes"][0]["kind"], "added")


if __name__ == "__main__":
    unittest.main()
