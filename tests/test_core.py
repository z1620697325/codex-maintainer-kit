import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from codex_maintainer_kit.core import (  # noqa: E402
    SecretFoundError,
    classify_commit,
    group_commits,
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
        self.assertIn("### Added (1)", prompt)
        self.assertIn("- feat: x", prompt)


class ConventionalCommitTests(unittest.TestCase):
    def test_classify_types_and_scope(self):
        entry = classify_commit("feat(cli): add --json flag")
        self.assertEqual((entry.type, entry.scope, entry.group),
                         ("feat", "cli", "Added"))
        self.assertEqual(classify_commit("fix: crash on empty diff").group, "Fixed")
        self.assertEqual(classify_commit("perf: faster scan").group, "Changed")
        self.assertEqual(classify_commit("security: rotate tokens").group, "Security")
        self.assertEqual(classify_commit("revert: bad change").group, "Removed")
        self.assertEqual(classify_commit("chore: bump deps").group, "Other")
        self.assertEqual(classify_commit("random subject").group, "Other")

    def test_breaking_bang_and_footer_marker(self):
        bang = classify_commit("feat(api)!: drop v1 endpoints")
        self.assertTrue(bang.breaking)
        self.assertEqual(bang.group, "Breaking changes")
        footer = classify_commit("refactor: new config BREAKING CHANGE: renamed keys")
        self.assertEqual(footer.group, "Breaking changes")

    def test_group_order_and_merge_dropped(self):
        groups, dropped = group_commits([
            "fix: a", "feat: b", "Merge branch 'main'", "feat!: c",
            "docs: readme",
        ])
        self.assertEqual(list(groups),
                         ["Breaking changes", "Added", "Fixed", "Other"])
        self.assertEqual(dropped, 1)

    def test_release_notes_grouped_with_dropped_note(self):
        log = ("aaa1111 feat: new flag\nbbb2222 fix: crash\n"
               "ccc3333 Merge pull request #1\n")
        prompt = release_notes_prompt(log, version="v0.2.0")
        self.assertIn("### Added (1)", prompt)
        self.assertIn("### Fixed (1)", prompt)
        self.assertIn("1 merge commit(s) dropped", prompt)
        self.assertNotIn("Merge pull request", prompt)

    def test_release_notes_empty_log(self):
        self.assertIn("(no commits)", release_notes_prompt(""))


if __name__ == "__main__":
    unittest.main()


class ScanV03Tests(unittest.TestCase):
    def test_more_patterns(self):
        cases = {
            "slack_token": "xoxb-" + "1" * 12,
            "stripe_key": "sk_live_" + "A" * 24,
            "npm_token": "npm_" + "A" * 36,
            "google_api_key": "AIza" + "A" * 35,
            "gitlab_token": "glpat-" + "A" * 20,
            "anthropic_key": "sk-ant-" + "A" * 30,
            "github_fine_grained_token": "github_pat_" + "A" * 30,
        }
        for kind, value in cases.items():
            with self.subTest(kind=kind):
                self.assertEqual([h.kind for h in scan_secrets(value)], [kind])

    def test_allow_marker_skips_line(self):
        text = "fixture ghp_" + "A" * 36 + "  # cmk:allow\nreal ghp_" + "B" * 36
        hits = scan_secrets(text)
        self.assertEqual([(h.kind, h.line) for h in hits], [("github_token", 2)])

    def test_scan_report_shape(self):
        from codex_maintainer_kit.core import scan_report
        clean = scan_report("hello")
        self.assertEqual(clean, {"clean": True, "hit_count": 0, "hits": []})
        dirty = scan_report("ghp_" + "A" * 36)
        self.assertFalse(dirty["clean"])
        self.assertEqual(dirty["hits"][0]["kind"], "github_token")
        self.assertNotIn("A" * 10, dirty["hits"][0]["excerpt"])


class BudgetTests(unittest.TestCase):
    def big_diff(self):
        parts = []
        for name in ["src/app.py", "tests/test_app.py", "README.md", "package-lock.json"]:
            body = "\n".join(f"+line {i} of {name}" for i in range(60))
            parts.append(f"diff --git a/{name} b/{name}\n--- a/{name}\n+++ b/{name}\n{body}")
        return "\n".join(parts)

    def test_priority_order(self):
        from codex_maintainer_kit.core import budget_diff
        result = budget_diff(self.big_diff(), max_chars=100000)
        self.assertEqual(result.included,
                         ["src/app.py", "tests/test_app.py", "README.md", "package-lock.json"])
        self.assertFalse(result.degraded)

    def test_omitted_listed_with_stats(self):
        from codex_maintainer_kit.core import budget_diff
        result = budget_diff(self.big_diff(), max_chars=1500)
        self.assertIn("src/app.py", result.included)
        self.assertIn("package-lock.json", result.omitted)
        self.assertIn("Omitted files", result.text)
        self.assertIn("package-lock.json (+60 / -0)", result.text)

    def test_single_huge_file_truncated(self):
        from codex_maintainer_kit.core import budget_diff
        diff = "diff --git a/big.py b/big.py\n" + "\n".join("+x" * 40 for _ in range(200))
        result = budget_diff(diff, max_chars=2000)
        self.assertEqual(result.truncated, ["big.py"])
        self.assertIn("truncated big.py", result.text)
        self.assertLessEqual(len(result.text), 2200)

    def test_review_prompt_budget_note(self):
        prompt = pr_review_prompt(self.big_diff(), max_chars=1500)
        self.assertIn("Budget: diff fitted to 1500 chars", prompt)
        self.assertIn("omitted and listed", prompt)
        small = pr_review_prompt(DIFF)
        self.assertNotIn("Budget:", small)


class DescribeAndSchemaTests(unittest.TestCase):
    def test_describe_prompt_sections(self):
        from codex_maintainer_kit.core import pr_describe_prompt
        prompt = pr_describe_prompt(DIFF, title="Improve main")
        for section in ["**Title**", "**Type**", "**Summary**", "**Walkthrough**",
                        "**Testing**", "**Risk & rollback**", "**Labels**"]:
            self.assertIn(section, prompt)
        self.assertIn("Working title: Improve main", prompt)
        self.assertIn("2 file(s) changed", prompt)

    def test_describe_fails_closed(self):
        from codex_maintainer_kit.core import pr_describe_prompt
        with self.assertRaises(SecretFoundError):
            pr_describe_prompt(DIFF + "\n+ghp_" + "F" * 36)

    def test_triage_schema_embedded(self):
        import json as _json
        from codex_maintainer_kit.core import TRIAGE_SCHEMA
        prompt = issue_triage_prompt("crash on startup")
        self.assertIn("single JSON object", prompt)
        self.assertIn('"needs_info"', prompt)
        self.assertIn('"priority"', prompt)
        # schema itself is JSON-serialisable and complete
        self.assertEqual(set(_json.loads(_json.dumps(TRIAGE_SCHEMA))),
                         {"type", "priority", "component", "severity",
                          "missing_info", "needs_info", "duplicate_of",
                          "suggested_labels", "first_reply_draft", "confidence"})
