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


if __name__ == "__main__":
    unittest.main()
