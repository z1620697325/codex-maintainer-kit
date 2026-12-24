import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from codex_maintainer_kit.cli import main  # noqa: E402


class CliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        out, err = io.StringIO(), io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(stdin_text)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(argv)
        finally:
            sys.stdin = old_stdin
        return code, out.getvalue(), err.getvalue()

    def test_scan_clean(self):
        code, out, _ = self.run_cli(["scan"], "plain text")
        self.assertEqual(code, 0)
        self.assertIn("clean", out)

    def test_scan_dirty_exit_2(self):
        code, _, err = self.run_cli(["scan"], "ghp_" + "D" * 36)
        self.assertEqual(code, 2)
        self.assertIn("github_token", err)

    def test_notes_from_stdin(self):
        code, out, _ = self.run_cli(["notes", "--version", "v1.0.0"], "abc1234 feat: x\n")
        self.assertEqual(code, 0)
        self.assertIn("v1.0.0", out)
        self.assertIn("### Added (1)", out)


if __name__ == "__main__":
    unittest.main()


class ScanJsonCliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_scan_json_clean_and_dirty(self):
        import json as _json
        code, out, _ = self.run_cli(["scan", "--json"], "plain")
        self.assertEqual(code, 0)
        self.assertTrue(_json.loads(out)["clean"])
        code, out, _ = self.run_cli(["scan", "--json"], "ghp_" + "E" * 36)
        self.assertEqual(code, 2)
        report = _json.loads(out)
        self.assertEqual(report["hit_count"], 1)


class ReviewBudgetCliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_max_tokens_flag(self):
        diff = "diff --git a/a.py b/a.py\n" + "\n".join("+y" * 30 for _ in range(100))
        code, out, _ = self.run_cli(["review", "--max-tokens", "250"], diff)
        self.assertEqual(code, 0)
        self.assertIn("fitted to 1000 chars", out)


class DescribeSchemaCliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_describe_and_schema(self):
        import json as _json
        diff = "diff --git a/a.py b/a.py\n+x = 1\n"
        code, out, _ = self.run_cli(["describe"], diff)
        self.assertEqual(code, 0)
        self.assertIn("pull request description", out)
        code, out, _ = self.run_cli(["triage", "--schema"], "")
        self.assertEqual(code, 0)
        self.assertIn("priority", _json.loads(out))


class ConventionsCliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_conventions_injected_and_missing_file_errors(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "AGENTS.md")
            Path(path).write_text("Always run the full test suite.\n")
            diff = "diff --git a/a.py b/a.py\n+x = 1\n"
            code, out, _ = self.run_cli(["review", "--conventions", path], diff)
            self.assertEqual(code, 0)
            self.assertIn("Repository conventions", out)
            self.assertIn("Always run the full test suite.", out)
            code, out, _ = self.run_cli(["describe", "--conventions", path], diff)
            self.assertIn("Always run the full test suite.", out)
            code, _, err = self.run_cli(
                ["review", "--conventions", os.path.join(tmp, "nope.md")], diff)
            self.assertEqual(code, 2)
            self.assertIn("error:", err)

    def test_scan_multiple_files_reports_source(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            clean = os.path.join(tmp, "clean.txt")
            dirty = os.path.join(tmp, "dirty.txt")
            Path(clean).write_text("hello\n")
            Path(dirty).write_text("ghp_" + "F" * 36 + "\n")
            code, _, err = self.run_cli(["scan", clean, dirty], "")
            self.assertEqual(code, 2)
            self.assertIn("dirty.txt", err)
            code, out, _ = self.run_cli(["scan", "--json", clean, dirty], "")
            import json as _json
            self.assertEqual(_json.loads(out)["hits"][0]["source"], dirty)


class ScanV07CliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_entropy_opt_in(self):
        token = "rNxHqvlJzjvaEO9UhGnqukkfQ5TkSRDcxkHtiMbT"
        code, out, _ = self.run_cli(["scan"], "value " + token)
        self.assertEqual(code, 0)
        code, _, err = self.run_cli(["scan", "--entropy"], "value " + token)
        self.assertEqual(code, 2)
        self.assertIn("high_entropy_string", err)
        code, out, _ = self.run_cli(
            ["scan", "--entropy"],
            "commit 978d0c0abcdef1234567890abcdef1234567890 ok")
        self.assertEqual(code, 0)

    def test_baseline_roundtrip_and_sarif(self):
        import tempfile, os, json as _json
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "fixture.txt")
            base = os.path.join(tmp, "baseline.json")
            Path(src).write_text("ghp_" + "G" * 36 + "\n")
            code, out, _ = self.run_cli(["scan", "--write-baseline", base, src], "")
            self.assertEqual(code, 0)
            self.assertNotIn("G" * 36, Path(base).read_text())
            code, out, _ = self.run_cli(["scan", "--baseline", base, src], "")
            self.assertEqual(code, 0)
            # A new secret not in the baseline still fails.
            Path(src).write_text("ghp_" + "H" * 36 + "\n")
            code, _, _ = self.run_cli(["scan", "--baseline", base, src], "")
            self.assertEqual(code, 2)
            code, out, _ = self.run_cli(["scan", "--sarif", src], "")
            self.assertEqual(code, 2)
            sarif = _json.loads(out)
            self.assertEqual(sarif["version"], "2.1.0")
            result = sarif["runs"][0]["results"][0]
            self.assertEqual(result["ruleId"], "github_token")
            self.assertEqual(
                result["locations"][0]["physicalLocation"]["region"]["startLine"], 1)


class NotesV08CliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_full_log_body_breaking_and_semver(self):
        log = (
            "abc1234def5678\n"
            "feat(api): drop v1 endpoint\n"
            "\n"
            "BREAKING CHANGE: /v1 is gone, use /v2\n"
            "\x1e\n"
            "def5678abc1234\n"
            "fix: typo\n"
            "\x1e\n"
        )
        code, out, _ = self.run_cli(
            ["notes", "--current-version", "v1.2.3"], log)
        self.assertEqual(code, 0)
        self.assertIn("### Breaking changes (1)", out)
        self.assertIn("BREAKING: /v1 is gone, use /v2", out)
        self.assertIn("Suggested next version: 2.0.0 (major bump", out)
        # 0.x: breaking bumps minor
        code, out, _ = self.run_cli(
            ["notes", "--current-version", "v0.7.0"], log)
        self.assertIn("Suggested next version: 0.8.0", out)

    def test_review_effort_signal(self):
        small = "diff --git a/a.py b/a.py\n+x = 1\n"
        code, out, _ = self.run_cli(["review"], small)
        self.assertIn("Review effort: 1/5 (trivial", out)
        big = "".join(
            f"diff --git a/src/auth_{i}.py b/src/auth_{i}.py\n"
            + "\n".join("+x" for _ in range(80)) + "\n"
            for i in range(10))
        code, out, _ = self.run_cli(["review"], big)
        self.assertIn("Review effort: 5/5", out)
        self.assertIn("security-sensitive", out)
