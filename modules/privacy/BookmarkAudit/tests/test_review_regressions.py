import subprocess,sys,tempfile,unittest
from pathlib import Path
class Review(unittest.TestCase):
 def test_default_cli_error_no_path(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'FIXTURE_ONLY_PRIVATE.html'
   r=subprocess.run([sys.executable,'-m','bookmarkaudit','audit',str(p)],capture_output=True)
   self.assertEqual(r.returncode,2);self.assertNotIn(b'FIXTURE_ONLY_PRIVATE',r.stderr)
