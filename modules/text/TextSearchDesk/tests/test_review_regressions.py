import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from textsearchdesk.core import search
class Review(unittest.TestCase):
 def test_prefixed_fixture_filenames_excluded(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   for stem in ('ghp_FIXTURE_ONLY_123456789','github_pat_FIXTURE_ONLY_abcdefghijk','sk-FIXTURE_ONLY_123456789'):
    (p/(stem+'.txt')).write_text('needle')
   r=search(p,'needle')
   self.assertEqual(len(r.results),0);self.assertEqual(r.skip['excluded_name'],3)
   self.assertNotIn('FIXTURE_ONLY',json.dumps(r.metadata()))
 def test_default_cli_error_no_path(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'FIXTURE_ONLY_PRIVATE'
   r=subprocess.run([sys.executable,'-m','textsearchdesk','search',str(p),'needle'],capture_output=True)
   self.assertEqual(r.returncode,2);self.assertNotIn(b'FIXTURE_ONLY_PRIVATE',r.stderr)
