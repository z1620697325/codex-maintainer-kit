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
        from codex_maintainer_kit.core import TRIAGE_JSON_SCHEMA
        prompt = issue_triage_prompt("crash on startup")
        self.assertIn("single JSON object", prompt)
        self.assertIn('"needs_info"', prompt)
        self.assertIn('"priority"', prompt)
        # A real JSON Schema: draft marker, required == properties, enums.
        schema = _json.loads(_json.dumps(TRIAGE_JSON_SCHEMA))
        self.assertIn("json-schema.org", schema["$schema"])
        self.assertEqual(schema["type"], "object")
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), set(schema["properties"]))
        self.assertEqual(schema["properties"]["priority"]["enum"],
                         ["P0", "P1", "P2", "P3"])


class PasswordAssignmentV081Tests(unittest.TestCase):
    def kinds(self, text):
        return [h.kind for h in scan_secrets(text)]

    def test_non_literals_not_flagged(self):
        clean = [
            "password = None",
            'password = ""',
            "password = ''",
            'password = form["password"]',
            'password = os.environ["DB_PASSWORD"]',
            "password = get_password()",
            "password = user_password",
            "password = self.password",
            "def login(password: str) -> None:",
            "def login(password: Optional[str] = None):",
            "password: str",
            "password = $DB_PASSWORD",
            "password = ${DB_PASSWORD}",
            "password: null",
        ]
        for line in clean:
            with self.subTest(line=line):
                self.assertEqual(self.kinds(line), [])

    def test_literals_still_flagged(self):
        dirty = [
            "password = hunter2",
            'password = "hunter2"',
            "password='hunter2'",
            "password: hunter2",
            '"password": "hunter2"',
            'password: str = "hunter2"',
            "PASSWORD=hunter2",
            "passwd = correcthorsebatterystaple1",
        ]
        for line in dirty:
            with self.subTest(line=line):
                self.assertEqual(self.kinds(line), ["password_assignment"])

    def test_review_prompt_with_password_annotation(self):
        diff = ("diff --git a/auth.py b/auth.py\n"
                "+def login(password: str) -> None:\n"
                "+    password = form[\"password\"]\n")
        self.assertIn("Review this pull request", pr_review_prompt(diff))


class AllowMarkerV081Tests(unittest.TestCase):
    def test_comment_forms_skip(self):
        for marker in ["# cmk:allow", "// cmk:allow", "-- cmk:allow",
                       "/* cmk:allow */", "<!-- cmk:allow -->"]:
            with self.subTest(marker=marker):
                text = "ghp_" + "A" * 36 + " " + marker
                self.assertEqual(scan_secrets(text), [])

    def test_bare_marker_does_not_skip(self):
        for text in ["the cmk:allow marker ghp_" + "A" * 36,
                     'note = "cmk:allow"  # ghp_' + "A" * 36,
                     "`cmk:allow` ghp_" + "A" * 36]:
            with self.subTest(text=text[:30]):
                self.assertEqual([h.kind for h in scan_secrets(text)],
                                 ["github_token"])


class BaselineAndInputScanV081Tests(unittest.TestCase):
    def baseline_for(self, text, source=""):
        from codex_maintainer_kit.core import baseline_document
        return baseline_document(scan_secrets(text, source=source))

    def test_assert_clean_baseline_ignores_source(self):
        from codex_maintainer_kit.core import assert_clean
        secret = "ghp_" + "A" * 36
        baseline = self.baseline_for(secret, source="some/diff.patch")
        assert_clean(secret, baseline)  # stdin source "" still suppressed
        with self.assertRaises(SecretFoundError):
            assert_clean("ghp_" + "B" * 36, baseline)

    def test_prompt_builders_accept_baseline(self):
        from codex_maintainer_kit.core import pr_describe_prompt
        secret = "ghp_" + "A" * 36
        baseline = self.baseline_for(secret)
        diff = "diff --git a/a.py b/a.py\n+key = '" + secret + "'\n"
        self.assertIn("Review this", pr_review_prompt(diff, baseline=baseline))
        self.assertIn("pull request description",
                      pr_describe_prompt(diff, baseline=baseline))
        self.assertIn("Triage", issue_triage_prompt(
            "leaked " + secret, baseline=baseline))
        self.assertIn("release notes", release_notes_prompt(
            "abc1234 feat: x " + secret + "\n", baseline=baseline))

    def test_title_and_version_scanned(self):
        from codex_maintainer_kit.core import pr_describe_prompt
        secret = "ghp_" + "A" * 36
        with self.assertRaises(SecretFoundError):
            pr_review_prompt(DIFF, title="fix " + secret)
        with self.assertRaises(SecretFoundError):
            pr_describe_prompt(DIFF, title=secret)
        with self.assertRaises(SecretFoundError):
            release_notes_prompt("abc1234 feat: x\n", version=secret)
        with self.assertRaises(SecretFoundError):
            release_notes_prompt("abc1234 feat: x\n", current_version=secret)


class DiffParsingV082Tests(unittest.TestCase):
    def test_path_containing_b_slash_and_spaces(self):
        from codex_maintainer_kit.core import split_diff
        diff = ("diff --git a/x b/y.py b/x b/y.py\n"
                "--- a/x b/y.py\n+++ b/x b/y.py\n@@ -1 +1 @@\n-old\n+new\n"
                "diff --git a/my file.py b/my file.py\n"
                "--- a/my file.py\n+++ b/my file.py\n@@ -1 +1 @@\n-a\n+b\n")
        self.assertEqual([p for p, _ in split_diff(diff)],
                         ["x b/y.py", "my file.py"])
        summary = summarise_diff(diff)
        self.assertEqual([f.path for f in summary.files],
                         ["x b/y.py", "my file.py"])
        self.assertEqual((summary.total_additions, summary.total_deletions), (2, 2))

    def test_rename_and_delete_paths(self):
        from codex_maintainer_kit.core import split_diff
        diff = ("diff --git a/old name.py b/new name.py\n"
                "similarity index 90%\nrename from old name.py\n"
                "rename to new name.py\n--- a/old name.py\n+++ b/new name.py\n"
                "@@ -1 +1 @@\n-a\n+b\n"
                "diff --git a/gone.py b/gone.py\ndeleted file mode 100644\n"
                "--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-bye\n")
        self.assertEqual([p for p, _ in split_diff(diff)],
                         ["new name.py", "gone.py"])

    def test_plain_unified_diff(self):
        from codex_maintainer_kit.core import split_diff
        diff = ("--- a/one.py\t2026-12-24\n+++ b/one.py\t2026-12-24\n"
                "@@ -1 +1 @@\n-old\n+new\n"
                "--- a/two.py\n+++ b/two.py\n@@ -1,2 +1 @@\n-x\n-y\n+z\n")
        self.assertEqual([p for p, _ in split_diff(diff)], ["one.py", "two.py"])
        summary = summarise_diff(diff)
        self.assertEqual([(f.path, f.additions, f.deletions)
                          for f in summary.files],
                         [("one.py", 1, 1), ("two.py", 1, 2)])

    def test_non_diff_text_no_chunks(self):
        from codex_maintainer_kit.core import split_diff
        self.assertEqual(split_diff("just some prose\n+not a diff\n"), [])
        self.assertEqual(summarise_diff("prose").files, [])

    def test_parse_log_hex_only(self):
        self.assertEqual(
            parse_log("security: rotate tokens\nabc1234 feat: x\n"
                      "deadbeefcafe fix: y\nshort fix: z\n"),
            ["security: rotate tokens", "feat: x", "fix: y", "short fix: z"])
        prompt = release_notes_prompt("security: rotate tokens\n")
        self.assertIn("- security: rotate tokens", prompt)
        self.assertIn("### Security (1)", prompt)


class SemverAndDescribeV082Tests(unittest.TestCase):
    def test_version_is_target_not_current(self):
        prompt = release_notes_prompt("abc1234 feat: x\n", version="v0.8.0")
        self.assertIn("Draft release notes for v0.8.0.", prompt)
        self.assertIn("Suggested bump: minor", prompt)
        self.assertNotIn("Suggested next version", prompt)
        self.assertNotIn("0.9.0", prompt)
        both = release_notes_prompt("abc1234 feat: x\n", version="v0.8.0",
                                    current_version="v0.7.0")
        self.assertIn("Suggested next version: 0.8.0 (minor bump from v0.7.0)",
                      both)

    def test_describe_budget_warning(self):
        from codex_maintainer_kit.core import pr_describe_prompt
        big = BudgetTests.big_diff(self)
        prompt = pr_describe_prompt(big, max_chars=1500)
        self.assertIn("Budget: diff fitted to 1500 chars", prompt)
        self.assertIn("omitted and listed", prompt)
        self.assertNotIn("Budget:", pr_describe_prompt(DIFF))

    def test_conventions_cap(self):
        from codex_maintainer_kit.core import conventions_section
        text = "\n".join(f"rule {i}: do the thing" for i in range(100))
        section = conventions_section(text, max_chars=200)
        self.assertIn("conventions truncated:", section)
        self.assertIn("rule 0:", section)
        self.assertNotIn("rule 99:", section)
        self.assertLess(len(section), 600)
        # 0 disables the cap; short text is untouched.
        self.assertIn("rule 99:", conventions_section(text, max_chars=0))
        self.assertNotIn("truncated", conventions_section("short rules"))
        # A secret beyond the cap still blocks (scan runs before truncation).
        with self.assertRaises(SecretFoundError):
            conventions_section(text + "\nghp_" + "A" * 36, max_chars=50)


class TriageValidatorV090Tests(unittest.TestCase):
    VALID = {
        "type": "bug", "priority": "P1", "component": "cli",
        "severity": "all users crash", "missing_info": ["version"],
        "needs_info": True, "duplicate_of": None,
        "suggested_labels": ["bug"], "first_reply_draft": "Thanks!",
        "confidence": "high",
    }

    def test_valid_output(self):
        from codex_maintainer_kit.core import validate_triage_output
        self.assertEqual(validate_triage_output(dict(self.VALID)), [])
        dup = dict(self.VALID, duplicate_of="#42")
        self.assertEqual(validate_triage_output(dup), [])

    def test_invalid_outputs(self):
        from codex_maintainer_kit.core import validate_triage_output
        cases = [
            ("not a dict", "nope"),
            ("missing", {k: v for k, v in self.VALID.items() if k != "type"}),
            ("extra", dict(self.VALID, surprise=1)),
            ("bad enum", dict(self.VALID, priority="P9")),
            ("bad type", dict(self.VALID, needs_info="yes")),
            ("bad array item", dict(self.VALID, suggested_labels=[1])),
            ("bad null", dict(self.VALID, duplicate_of=42)),
        ]
        for name, data in cases:
            with self.subTest(name=name):
                self.assertTrue(validate_triage_output(data))


class PasswordMarkdownV090Tests(unittest.TestCase):
    def test_markdown_examples_not_flagged(self):
        for line in ["`password = None`, `password: str` annotations",
                     '`password = "…"` blocks, `password = "..."` too']:
            with self.subTest(line=line):
                self.assertEqual(scan_secrets(line), [])


class PasswordLiteralV091Tests(unittest.TestCase):
    """Unquoted literals with symbols must block (fail-closed).

    Regression: any value containing one of ``([.$<{*`` used to pass, so
    real unquoted .env/YAML passwords were waved through.
    """

    def kinds(self, text, source=""):
        return [h.kind for h in scan_secrets(text, source=source)]

    def test_unquoted_symbol_literals_blocked(self):
        dirty = [
            "password: My$ecret.123",
            "password=abc*999",
            "password = My$ecret.123",
            "password = p@ssw0rd!",
            "password: Hunter2",
            "password = abc.def123",
            "DB_PASSWORD=abc*999",
        ]
        for line in dirty:
            with self.subTest(line=line):
                self.assertEqual(self.kinds(line), ["password_assignment"])

    def test_config_context_bare_word_blocked(self):
        for source in [".env", "prod.env", ".env.local", "config.yaml",
                       "app.yml", "settings.ini", "pyproject.toml",
                       "app.properties"]:
            with self.subTest(source=source):
                self.assertEqual(
                    self.kinds("password = mysecret", source=source),
                    ["password_assignment"])
        # YAML colon form and env-style lines are config context even
        # without a filename (prompt/issue text).
        self.assertEqual(self.kinds("password: mysecret"),
                         ["password_assignment"])
        self.assertEqual(self.kinds("PASSWORD=mysecret"),
                         ["password_assignment"])
        self.assertEqual(self.kinds("DB_PASSWORD=mysecret"),
                         ["password_assignment"])
        # A diff hunk touching a config file gets config rules via stdin.
        diff = ("diff --git a/.env b/.env\n--- a/.env\n+++ b/.env\n"
                "@@ -1 +1 @@\n+password = mysecret\n")
        hits = scan_secrets(diff)
        self.assertEqual([h.kind for h in hits], ["password_assignment"])
        self.assertEqual(hits[0].source, ".env")

    def test_references_and_expressions_still_pass(self):
        clean = [
            "password = None",
            'password = ""',
            "password: str",
            "password: Optional[str]",
            'password = form["password"]',
            'password = os.environ["PW"]',
            "password = get_password()",
            "password = user_password",
            "password = self.password",
            "password = ${VAR}",
            "password = $VAR",
            "password = {{ vault_password }}",
            "password = <placeholder>",
        ]
        for line in clean:
            with self.subTest(line=line):
                self.assertEqual(self.kinds(line), [])
        # Interpolation still passes inside config files; references do
        # not (config files have no variables to reference).
        self.assertEqual(self.kinds("password = ${VAR}", source=".env"), [])
        self.assertEqual(
            self.kinds("password = user_password", source=".env"),
            ["password_assignment"])
        # Code-context bare identifier remains a variable reference.
        self.assertEqual(self.kinds("password = mysecret", source="app.py"),
                         [])


class ScanAddedOnlyV010Tests(unittest.TestCase):
    SECRET = "ghp_" + "A" * 36

    def test_removed_and_context_secrets_do_not_block(self):
        diff = (
            "diff --git a/app.py b/app.py\n"
            "--- a/app.py\n"
            "+++ b/app.py\n"
            "@@ -1,3 +1,2 @@\n"
            " keep = 1  # " + self.SECRET + "\n"
            "-key = '" + self.SECRET + "'\n"
            "+key = load_key()\n"
        )
        # Deleting a leaked secret (and untouched context) must pass
        # the staged scan, while the whole-text prompt scan still
        # blocks because the secret would be pasted into the prompt.
        self.assertEqual(scan_secrets(diff, added_only=True), [])
        self.assertTrue(scan_secrets(diff))

    def test_added_secret_reports_new_file_line_and_source(self):
        diff = (
            "diff --git a/app.py b/app.py\n"
            "--- a/app.py\n"
            "+++ b/app.py\n"
            "@@ -10,2 +10,3 @@\n"
            " a = 1\n"
            " b = 2\n"
            "+key = '" + self.SECRET + "'\n"
        )
        hits = scan_secrets(diff, added_only=True)
        self.assertEqual([h.kind for h in hits], ["github_token"])
        self.assertEqual(hits[0].source, "app.py")
        self.assertEqual(hits[0].line, 12)

    def test_added_config_password_and_allow_marker(self):
        diff = (
            "diff --git a/.env b/.env\n"
            "--- a/.env\n"
            "+++ b/.env\n"
            "@@ -1 +1,2 @@\n"
            " DEBUG=1\n"
            "+password = mysecret\n"  # cmk:allow
        )
        hits = scan_secrets(diff, added_only=True)
        self.assertEqual([h.kind for h in hits], ["password_assignment"])
        self.assertEqual(hits[0].source, ".env")
        allowed = diff.replace("+password = mysecret",  # cmk:allow
                               "+password = mysecret  # cmk:allow")
        self.assertEqual(scan_secrets(allowed, added_only=True), [])

    def test_plain_diff_headers_are_not_added_content(self):
        # Second file's +++ header follows the first hunk with no
        # `diff --git` line; hunk counts must keep it out of the scan.
        diff = (
            "--- a/one.py\n"
            "+++ b/one.py\n"
            "@@ -1 +1 @@\n"
            "-x = 1\n"
            "+x = 2\n"
            "--- a/" + self.SECRET + ".py\n"
            "+++ b/" + self.SECRET + ".py\n"
            "@@ -1 +1 @@\n"
            "-y = 1\n"
            "+y = 2\n"
        )
        self.assertEqual(scan_secrets(diff, added_only=True), [])
        # But an added content line starting with '++' is still scanned.
        diff2 = diff.replace("+y = 2", "++" + self.SECRET)
        hits = scan_secrets(diff2, added_only=True)
        self.assertEqual([h.kind for h in hits], ["github_token"])
