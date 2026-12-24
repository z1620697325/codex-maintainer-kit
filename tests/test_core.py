import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from codex_maintainer_kit.core import (  # noqa: E402
    SecretFoundError,
    issue_triage_prompt,
    parse_log,
    pr_review_prompt,
    release_notes_prompt,
    scan_secrets,
    summarise_diff,
)

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 def main():
-    print("old")
+    print("new")
+    return 0
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 # App
+Docs line
"""


class SecretScanTests(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(scan_secrets("hello world\nnothing to see"), [])

    def test_detects_github_token(self):
        hits = scan_secrets("token ghp_" + "A" * 36)
        self.assertEqual([h.kind for h in hits], ["github_token"])

    def test_detects_private_key_and_password(self):
        text = "-----BEGIN PRIVATE KEY-----\npassword = hunter2"
        kinds = {h.kind for h in scan_secrets(text)}
        self.assertIn("private_key_block", kinds)
        self.assertIn("password_assignment", kinds)

    def test_excerpt_is_redacted(self):
        hits = scan_secrets("ghp_" + "B" * 36)
        self.assertNotIn("B" * 10, hits[0].excerpt)


class DiffTests(unittest.TestCase):
    def test_summarise(self):
        summary = summarise_diff(DIFF)
        self.assertEqual(len(summary.files), 2)
        self.assertEqual(summary.files[0].path, "app.py")
        self.assertEqual(summary.total_additions, 3)
        self.assertEqual(summary.total_deletions, 1)

    def test_parse_log(self):
        subjects = parse_log("abc1234 feat: add thing\ndef5678 fix: bug\n")
        self.assertEqual(subjects, ["feat: add thing", "fix: bug"])


class PromptTests(unittest.TestCase):
    def test_review_prompt_contains_summary_and_checklist(self):
        prompt = pr_review_prompt(DIFF, title="Improve main")
        self.assertIn("Improve main", prompt)
        self.assertIn("2 file(s) changed", prompt)
        self.assertIn("Review checklist", prompt)

    def test_review_prompt_fails_closed_on_secret(self):
        bad = DIFF + "\n+key = 'ghp_" + "C" * 36 + "'\n"
        with self.assertRaises(SecretFoundError):
            pr_review_prompt(bad)

    def test_triage_prompt(self):
        prompt = issue_triage_prompt("App crashes on startup")
        self.assertIn("Triage this GitHub issue", prompt)
        self.assertIn("App crashes", prompt)

    def test_release_notes_prompt(self):
        prompt = release_notes_prompt("abc1234 feat: x\n", version="v0.2.0")
        self.assertIn("v0.2.0", prompt)
        self.assertIn("- feat: x", prompt)


if __name__ == "__main__":
    unittest.main()
