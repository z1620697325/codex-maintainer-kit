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
