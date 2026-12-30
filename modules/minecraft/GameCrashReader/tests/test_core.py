import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from gamecrashreader.core import analyze,read_log,MAX_BYTES,MAX_FINDINGS

def cats(text): return set(analyze(text)["category_counts"])
class CrashTests(unittest.TestCase):
    def test_dependency(self): self.assertIn("dependency",cats("Incompatible mods found!"))
    def test_dependency_requirement(self): self.assertIn("dependency",cats("mod example requires any version of example-api which is missing"))
    def test_versions(self): self.assertIn("mod-version",cats("Mod example requires Minecraft 1.2"))
    def test_java_version(self): self.assertIn("java-version",cats("java.lang.UnsupportedClassVersionError"))
    def test_heap(self): self.assertIn("heap-memory",cats("java.lang.OutOfMemoryError: Java heap space"))
    def test_native(self): self.assertIn("native-memory",cats("java.lang.OutOfMemoryError: Direct buffer memory"))
    def test_native_distinct(self): self.assertNotIn("heap-memory",cats("java.lang.OutOfMemoryError: Metaspace"))
    def test_mixin(self): self.assertIn("mixin",cats("MixinApplyError: example"))
    def test_injection(self): self.assertIn("mixin",cats("Critical injection failure"))
    def test_class(self): self.assertIn("missing-class",cats("java.lang.NoSuchMethodError: example"))
    def test_graphics(self): self.assertIn("renderer",cats("GLFW error 65542"))
    def test_shader(self): self.assertIn("shader",cats("Failed to compile shader"))
    def test_resource(self): self.assertIn("resource",cats("Resource reload failed"))
    def test_world(self): self.assertIn("world-save",cats("Failed to read chunk"))
    def test_jvm(self): self.assertIn("jvm-launch",cats("Could not create the Java Virtual Machine"))
    def test_jvm_not_graphics(self): self.assertNotIn("renderer",cats("Could not create the Java Virtual Machine"))
    def test_generic(self): self.assertIn("generic-crash",cats("---- Minecraft Crash Report ----"))
    def test_benign(self): self.assertFalse(cats("Loaded all synthetic data successfully"))
    def test_line(self): self.assertEqual(analyze("test\nMixinApplyError")["findings"][0]["line"],2)
    def test_no_raw(self):
        value="MixinApplyError password=FIXTURE_ONLY /home/example/private 123e4567-e89b-12d3-a456-426614174000 playerFake"
        report=json.dumps(analyze(value))
        for marker in ["FIXTURE_ONLY","/home","playerFake","123e4567"]: self.assertNotIn(marker,report)
    def test_cap(self):
        r=analyze("MixinApplyError\n"*(MAX_FINDINGS+7))
        self.assertEqual(r["findings_count"],MAX_FINDINGS); self.assertEqual(r["omitted_findings"],7)
        self.assertEqual(r["category_counts"]["mixin"],MAX_FINDINGS+7)
    def test_bound(self):
        with self.assertRaises(ValueError): analyze("A"*(MAX_BYTES+1))
    def test_file_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.txt"; p.write_bytes("тест".encode())
            self.assertEqual(read_log(str(p)),"тест")
    def test_file_binary(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.txt"; p.write_bytes(b"\x00")
            with self.assertRaises(ValueError): read_log(str(p))
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.txt"; p.write_text("MixinApplyError FIXTURE_ONLY",encoding="utf-8")
            r=subprocess.run([sys.executable,"-m","gamecrashreader","--file",str(p),"--json"],capture_output=True)
            self.assertEqual(r.returncode,0); self.assertNotIn(b"FIXTURE_ONLY",r.stdout)
            self.assertEqual(json.loads(r.stdout)["findings_count"],1)
if __name__=="__main__": unittest.main()
