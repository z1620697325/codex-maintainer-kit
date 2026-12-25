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
        self.assertIn("priority", _json.loads(out)["properties"])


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


class BaselineCliV081Tests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_review_baseline_via_stdin_and_title_scan(self):
        import tempfile, os
        secret = "ghp_" + "A" * 36
        diff = "diff --git a/a.py b/a.py\n+key = '" + secret + "'\n"
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "change.patch")
            base = os.path.join(tmp, "baseline.json")
            Path(src).write_text(diff)
            code, _, _ = self.run_cli(["scan", "--write-baseline", base, src], "")
            self.assertEqual(code, 0)
            # Same diff via stdin (source differs) is suppressed by baseline.
            code, out, _ = self.run_cli(["review", "--baseline", base], diff)
            self.assertEqual(code, 0)
            self.assertIn("Review this", out)
            for cmd in (["describe", "--baseline", base],
                        ["triage", "--baseline", base],
                        ["notes", "--baseline", base]):
                code, _, _ = self.run_cli(cmd, diff)
                self.assertEqual(code, 0, cmd)
            # A different secret is not suppressed.
            code, _, _ = self.run_cli(
                ["review", "--baseline", base],
                diff.replace(secret, "ghp_" + "B" * 36))
            self.assertEqual(code, 2)
        # Title is scanned too.
        code, _, err = self.run_cli(
            ["review", "--title", "fix " + secret],
            "diff --git a/a.py b/a.py\n+x = 1\n")
        self.assertEqual(code, 2)
        self.assertIn("github_token", err)
        code, _, _ = self.run_cli(
            ["notes", "--version", secret], "abc1234 feat: x\n")
        self.assertEqual(code, 2)

    def test_action_example_no_shell_injection(self):
        text = (Path(__file__).resolve().parents[1]
                / "examples" / "github-action.yml").read_text()
        run_lines = [ln for ln in text.splitlines()
                     if ln.strip().startswith(("run:", "|")) or "cmk review" in ln
                     or "git diff" in ln]
        for line in run_lines:
            self.assertNotIn("${{", line)
        self.assertIn("PR_TITLE: ${{ github.event.pull_request.title }}", text)
        self.assertIn('--title "$PR_TITLE"', text)
        self.assertIn("codex-maintainer-kit.git@<full-commit-sha>", text)


class DescribeAndDocsV082Tests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_describe_max_tokens(self):
        diff = "diff --git a/a.py b/a.py\n" + "\n".join("+y" * 30 for _ in range(100))
        code, out, _ = self.run_cli(["describe", "--max-tokens", "250"], diff)
        self.assertEqual(code, 0)
        self.assertIn("fitted to 1000 chars", out)

    def test_conventions_max_chars_flag(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "AGENTS.md")
            Path(path).write_text("\n".join(f"rule {i}" for i in range(200)))
            diff = "diff --git a/a.py b/a.py\n+x = 1\n"
            code, out, _ = self.run_cli(
                ["review", "--conventions", path,
                 "--conventions-max-chars", "100"], diff)
            self.assertEqual(code, 0)
            self.assertIn("conventions truncated:", out)

    def test_docs_consistent(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text()
        self.assertIn("python-3.10%2B", readme)
        self.assertNotIn("3.9", readme)
        self.assertNotIn("3.9", (root / "CONTRIBUTING.md").read_text())
        hooks = (root / ".pre-commit-hooks.yaml").read_text()
        # The pre-commit example pins the current release tag, never a
        # floating branch.
        from codex_maintainer_kit import __version__
        self.assertIn(f"rev: v{__version__}", hooks)
        self.assertNotIn("rev: main", hooks)


class ScanDirAndValidateV090Tests(unittest.TestCase):
    def run_cli(self, argv, stdin_text):
        return CliTests.run_cli(self, argv, stdin_text)

    def test_scan_directory_recursive(self):
        import tempfile, os, json as _json
        with tempfile.TemporaryDirectory() as tmp:
            sub = os.path.join(tmp, "pkg", "sub")
            os.makedirs(sub)
            Path(os.path.join(tmp, "pkg", "clean.py")).write_text("x = 1\n")
            Path(os.path.join(sub, "dirty.py")).write_text(
                "ghp_" + "A" * 36 + "\n")
            # Binary and .git contents are skipped.
            Path(os.path.join(tmp, "pkg", "img.png")).write_bytes(
                b"\x89PNG" + ("ghp_" + "B" * 36).encode())
            git = os.path.join(tmp, ".git")
            os.makedirs(git)
            Path(os.path.join(git, "config")).write_text("ghp_" + "C" * 36)
            code, out, _ = self.run_cli(
                ["scan", "--json", os.path.join(tmp, "pkg")], "")
            self.assertEqual(code, 2)
            report = _json.loads(out)
            self.assertEqual(report["hit_count"], 1)
            self.assertTrue(report["hits"][0]["source"].endswith("dirty.py"))
            # Clean directory and --sarif on a directory both work.
            clean_dir = os.path.join(tmp, "clean")
            os.makedirs(clean_dir)
            Path(os.path.join(clean_dir, "a.txt")).write_text("hello\n")
            code, out, _ = self.run_cli(["scan", clean_dir], "")
            self.assertEqual(code, 0)
            code, out, _ = self.run_cli(["scan", "--sarif", tmp], "")
            self.assertEqual(code, 2)
            self.assertEqual(_json.loads(out)["version"], "2.1.0")

    def test_triage_schema_and_validate_output(self):
        import json as _json, tempfile, os
        code, out, _ = self.run_cli(["triage", "--schema"], "")
        self.assertEqual(code, 0)
        schema = _json.loads(out)
        self.assertIn("$schema", schema)
        self.assertEqual(schema["properties"]["type"]["enum"][0], "bug")
        valid = {
            "type": "bug", "priority": "P2", "component": "cli",
            "severity": "minor", "missing_info": [], "needs_info": False,
            "duplicate_of": None, "suggested_labels": [],
            "first_reply_draft": "Hi", "confidence": "low",
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "reply.json")
            Path(path).write_text(_json.dumps(valid))
            code, out, _ = self.run_cli(["triage", "--validate-output", path], "")
            self.assertEqual(code, 0)
            self.assertIn("valid", out)
            Path(path).write_text(_json.dumps(dict(valid, priority="urgent")))
            code, _, err = self.run_cli(["triage", "--validate-output", path], "")
            self.assertEqual(code, 2)
            self.assertIn("priority", err)
            Path(path).write_text("not json")
            code, _, _ = self.run_cli(["triage", "--validate-output", path], "")
            self.assertEqual(code, 2)
        code, out, _ = self.run_cli(
            ["triage", "--validate-output", "-"], _json.dumps(valid))
        self.assertEqual(code, 0)


class ScanStagedV010Tests(unittest.TestCase):
    run_cli = CliTests.run_cli

    def _git(self, cwd, *args):
        import subprocess
        subprocess.run(["git", *args], cwd=cwd, check=True,
                       capture_output=True, text=True)

    def test_staged_scan_blocks_added_but_not_removed_secret(self):
        import os, tempfile
        secret = "ghp_" + "A" * 36
        with tempfile.TemporaryDirectory() as tmp:
            self._git(tmp, "init", "-q")
            self._git(tmp, "config", "user.email", "t@example.com")
            self._git(tmp, "config", "user.name", "t")
            app = Path(tmp) / "app.py"
            app.write_text("key = '" + secret + "'\n")
            self._git(tmp, "add", "app.py")
            old = os.getcwd()
            os.chdir(tmp)
            try:
                code, _, err = self.run_cli(["scan", "--staged"], "")
                self.assertEqual(code, 2)
                self.assertIn("app.py:line 1", err)
                # Commit it, then stage its removal: must pass.
                self._git(tmp, "commit", "-qm", "init")
                app.write_text("key = load_key()\n")
                self._git(tmp, "add", "app.py")
                code, out, _ = self.run_cli(["scan", "--staged"], "")
                self.assertEqual(code, 0)
                self.assertIn("clean", out)
                # --json composes with --staged; files do not.
                code, out, _ = self.run_cli(["scan", "--staged", "--json"], "")
                self.assertEqual(code, 0)
                code, _, err = self.run_cli(
                    ["scan", "--staged", "app.py"], "")
                self.assertEqual(code, 2)
                self.assertIn("--staged cannot be combined", err)
            finally:
                os.chdir(old)

    def test_staged_outside_repo_fails_closed(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            os.chdir(tmp)
            try:
                code, out, err = self.run_cli(["scan", "--staged"], "")
            finally:
                os.chdir(old)
            self.assertEqual(code, 2)
            self.assertNotIn("clean", out)
            self.assertIn("error:", err)

    def test_precommit_hook_uses_staged(self):
        hooks = (Path(__file__).resolve().parents[1]
                 / ".pre-commit-hooks.yaml").read_text()
        self.assertIn("entry: cmk scan --staged", hooks)
        self.assertIn("pass_filenames: false", hooks)


class ScanAddedOnlyCliV010Tests(unittest.TestCase):
    run_cli = CliTests.run_cli

    def test_added_only_flag_on_stdin_diff(self):
        secret = "ghp_" + "B" * 36
        diff = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
                "@@ -1 +1 @@\n-key = '" + secret + "'\n+key = load()\n")
        code, _, _ = self.run_cli(["scan"], diff)
        self.assertEqual(code, 2)  # whole-text scan still blocks
        code, out, _ = self.run_cli(["scan", "--added-only"], diff)
        self.assertEqual(code, 0)
        self.assertIn("clean", out)
