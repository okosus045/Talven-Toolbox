from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from markdownoutline.core import analyze, load, toc, write_toc, slug, format_report


class OutlineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def create(self, name, data):
        path = self.root / name
        path.write_bytes(data.encode("utf-8") if isinstance(data,str) else data)
        return path

    def test_atx_and_closing_hashes(self):
        result = analyze("# First ###\n  ## Second\n### ###\n#not-heading\n####### not-heading\n")
        self.assertEqual([(h.level,h.title,h.line) for h in result.headings],
                         [(1,"First",1),(2,"Second",2),(3,"",3)])

    def test_atx_escaped_closing(self):
        h = analyze(r"# Heading \###").headings[0]
        self.assertEqual(h.title,r"Heading \###")

    def test_setext_multiline(self):
        result = analyze("First title\nsecond line\n====\n\nChild\n---\n")
        self.assertEqual([(h.level,h.line,h.end_line,h.title) for h in result.headings],
                         [(1,1,3,"First title second line"),(2,5,6,"Child")])

    def test_fenced_code_ignored(self):
        result = analyze("# Actual\n````md\n# fake\n```\nFake\n---\n````\n~~~text\n# fake2\n~~~~\n## Actual child\n")
        self.assertEqual([h.title for h in result.headings],["Actual","Actual child"])

    def test_unclosed_fence(self):
        result = analyze("# Top\n~~~\n# hidden\n")
        self.assertEqual(len(result.headings),1)
        self.assertIn("UNCLOSED_FENCE", [i.category for i in result.issues])

    def test_indented_code_ignored(self):
        result = analyze("    # Hidden\n\t# Also hidden\n\n# Visible")
        self.assertEqual([h.title for h in result.headings],["Visible"])
        self.assertEqual(result.word_count,1)

    def test_html_comments_ignored(self):
        result = analyze("<!--\n# Hidden\n-->\n# Visible")
        self.assertEqual([h.title for h in result.headings],["Visible"])

    def test_hierarchy_gaps(self):
        result = analyze("## Start\n#### Deep\n### Middle\n# Top\n## Child")
        self.assertEqual([h.parent for h in result.headings],[None,0,0,None,3])
        self.assertEqual([h.depth for h in result.headings],[0,1,1,0,1])
        self.assertEqual([i.line for i in result.issues if i.category=="HEADING_GAP"],[1,2])

    def test_duplicate_anchor_unique_suffix(self):
        result = analyze("# Same\n# Same\n# Same-1\n# Same")
        slugs=[h.anchor for h in result.headings]
        self.assertEqual(slugs,["same","same-1","same-1-1","same-2"])
        self.assertEqual(len(set(slugs)),len(slugs))
        self.assertEqual(result.duplicate_groups,1)
        self.assertEqual(sum(i.category=="DUPLICATE_ANCHOR" for i in result.issues),3)

    def test_unicode_slug_and_markup(self):
        self.assertEqual(slug("**Привет**, [мир](https://example.com/) &amp; text"),"привет-мир-text")
        self.assertEqual(slug("my_function"),"my_function")

    def test_word_counts_sections(self):
        result = analyze("Intro words\n\n# First title\nbody text\n## Child\nthree prose words\n# Last\nend")
        self.assertEqual(result.word_count,12)
        self.assertEqual(result.prose_words,8)
        self.assertEqual(result.introduction_words,2)
        self.assertEqual([h.direct_words for h in result.headings],[2,3,1])
        self.assertEqual([h.subtree_words for h in result.headings],[5,3,1])

    def test_line_endings_normalized_for_navigation(self):
        result=analyze("# One\r\nBody\r## Two\r")
        self.assertEqual(result.text,"# One\nBody\n## Two\n")
        self.assertEqual([h.line for h in result.headings],[1,3])
        self.assertEqual(result.total_lines,3)

    def test_default_report_no_titles_or_anchors(self):
        result=analyze("# PRIVATE_FIXTURE_HEADING\n# PRIVATE_FIXTURE_HEADING")
        output=json.dumps(result.report())
        self.assertNotIn("PRIVATE_FIXTURE_HEADING",output)
        self.assertNotIn("private_fixture_heading",output)
        self.assertNotIn("PRIVATE_FIXTURE_HEADING",format_report(result))
        self.assertIn("PRIVATE_FIXTURE_HEADING",json.dumps(result.report(include_headings=True)))

    def test_toc_hierarchy_and_safe_labels(self):
        result=analyze("# Привет\n### A &lt;unsafe&gt; [label](https://example.com/)\n")
        fragment=toc(result)
        self.assertIn("- [Привет](#%D0%BF",fragment)
        self.assertIn("  - [A &lt;unsafe&gt; label]",fragment)
        self.assertNotIn("https://example.com/",fragment)
        self.assertNotIn("<unsafe>",fragment)

    def test_toc_new_only_and_original_unchanged(self):
        input_file=self.create("original.md","# Heading\nbody\n")
        result=load(input_file)
        target=self.root/"toc.md"
        write_toc(result,target)
        self.assertEqual(target.read_text(),"- [Heading](#heading)\n")
        self.assertEqual(input_file.read_bytes(),b"# Heading\nbody\n")
        with self.assertRaises(FileExistsError):
            write_toc(result,target)
        with self.assertRaises(FileExistsError):
            write_toc(result,input_file)

    def test_heading_limit_partial(self):
        with patch("markdownoutline.core.MAX_HEADINGS",2):
            result=analyze("# A\n# B\n# C")
        self.assertTrue(result.partial)
        self.assertEqual(len(result.headings),2)
        with self.assertRaises(ValueError):
            toc(result)

    def test_title_limit_partial(self):
        with patch("markdownoutline.core.MAX_TITLE",5):
            result=analyze("# long heading")
        self.assertTrue(result.partial)
        with self.assertRaises(ValueError):
            toc(result)

    def test_cancel(self):
        result=analyze("# A",cancelled=lambda:True)
        self.assertTrue(result.cancelled)
        self.assertTrue(result.partial)

    def test_invalid_utf8_and_link(self):
        path=self.create("bad.md",b"\xff")
        with self.assertRaises(ValueError):
            load(path)
        good=self.create("good.md","# Good")
        try:
            link=self.root/"link.md"
            link.symlink_to(good)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            load(link)

    def test_thematic_break_no_prior_paragraph(self):
        result=analyze("---\n\n***\n\n# Actual")
        self.assertEqual([h.title for h in result.headings],["Actual"])

    def test_cli_default_json_privacy(self):
        source=self.create("doc.md","# PRIVATE_FIXTURE_HEADING\nbody")
        output=subprocess.run([sys.executable,"-m","markdownoutline",str(source),"--json"],capture_output=True,check=True)
        self.assertNotIn(b"PRIVATE_FIXTURE_HEADING",output.stdout)
        self.assertEqual(json.loads(output.stdout)["heading_count"],1)

    def test_cli_explicit_include(self):
        source=self.create("doc.md","# Explicit")
        output=subprocess.run([sys.executable,"-m","markdownoutline",str(source),"--include-headings","--json"],capture_output=True,check=True)
        self.assertEqual(json.loads(output.stdout)["headings"][0]["title"],"Explicit")


if __name__ == "__main__":
    unittest.main()
