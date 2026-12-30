import json
import tempfile
import unittest
from pathlib import Path
from mailinspect.core import inspect

class ReviewRegression(unittest.TestCase):
    def test_custom_content_type_not_exported_verbatim(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"fixture.eml"
            path.write_bytes(b"From: fixture@example.test\r\nContent-Type: application/x-FIXTURE-ONLY-123\r\n\r\nsynthetic")
            result=inspect(path)
            self.assertEqual(result["parts"][0]["mime_type"],"application/other")
            self.assertNotIn("fixture-only-123",json.dumps(result).lower())
            path.write_bytes(b"From: fixture@example.test\r\nContent-Type: application/pdf\r\n\r\nsynthetic")
            self.assertEqual(inspect(path)["parts"][0]["mime_type"],"application/pdf")
