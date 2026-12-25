"""Command line interface: `cmk review|describe|triage|notes|scan`."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import __version__
from .core import (
    DEFAULT_ENTROPY_THRESHOLD,
    DEFAULT_MAX_CONVENTIONS_CHARS,
    DEFAULT_MAX_CHARS,
    SecretFoundError,
    TRIAGE_JSON_SCHEMA,
    validate_triage_output,
    issue_triage_prompt,
    pr_describe_prompt,
    pr_review_prompt,
    apply_baseline,
    baseline_document,
    release_notes_prompt,
    report_for_hits,
    sarif_report,
    scan_secrets,
)


def _read(path: str | None) -> str:
    if path and path != "-":
        return Path(path).read_text(encoding="utf-8", errors="replace")
    return sys.stdin.read()


_SCAN_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv",
                   ".tox", ".mypy_cache", ".pytest_cache"}
_SCAN_BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".gz", ".bz2",
    ".xz", ".7z", ".tar", ".pyc", ".so", ".dll", ".exe", ".class", ".jar",
    ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".mp4", ".mov", ".bin",
}


def _expand_scan_paths(paths: list[str]) -> list[str]:
    """Expand scan arguments: directories are walked recursively.

    VCS/cache/vendor directories and binary-looking files (by suffix or a
    NUL byte in the first chunk) are skipped, so `cmk scan src/` and
    `cmk scan tests/` behave the way the README examples suggest.
    """
    expanded: list[str] = []
    for raw in paths:
        path = Path(raw)
        if not path.is_dir():
            expanded.append(raw)  # file (or missing: _read raises OSError)
            continue
        for child in sorted(path.rglob("*")):
            if not child.is_file():
                continue
            if any(part in _SCAN_SKIP_DIRS for part in child.parts):
                continue
            if child.suffix.lower() in _SCAN_BINARY_SUFFIXES:
                continue
            try:
                with child.open("rb") as fh:
                    if b"\0" in fh.read(8192):
                        continue
            except OSError:
                continue
            expanded.append(str(child))
    return expanded


def _add_conventions(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--conventions", nargs="?", const="AGENTS.md", default="",
        metavar="PATH",
        help="Inject repo conventions (default file AGENTS.md) into the prompt")
    parser.add_argument(
        "--conventions-max-chars", type=int,
        default=DEFAULT_MAX_CONVENTIONS_CHARS, metavar="N",
        help=f"Cap injected conventions at N chars "
             f"(default {DEFAULT_MAX_CONVENTIONS_CHARS}; 0 = no cap)")


def _conventions_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace") if path else ""


def _add_baseline(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--baseline", default="", metavar="PATH",
        help="Baseline JSON of known false positives to suppress "
             "(recorded by `cmk scan --write-baseline`)")


def _baseline(path: str) -> dict | None:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _staged_diff() -> str:
    """Return `git diff --cached` output for `cmk scan --staged`.

    Fail-closed: a missing git binary or a non-zero git exit (not a
    repository, corrupt index, …) raises OSError so the caller exits 2
    instead of reporting a clean scan that never ran. External diff
    drivers and textconv filters are disabled so repo config cannot
    rewrite (or execute code over) what gets scanned.
    """
    try:
        proc = subprocess.run(
            ["git", "diff", "--cached", "--no-color", "--no-ext-diff",
             "--no-textconv", "--unified=0"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OSError(f"cannot run git for --staged scan: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.strip().splitlines()
        raise OSError("git diff --cached failed"
                      + (f": {detail[0]}" if detail else ""))
    return proc.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cmk",
        description="Turn diffs, issues and commit logs into Codex-ready maintainer prompts.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_review = sub.add_parser("review", help="Build a PR review prompt from a git diff")
    p_review.add_argument("file", nargs="?", help="Diff file (default: stdin, e.g. `git diff | cmk review`)")
    p_review.add_argument("--title", default="", help="Pull request title")
    p_review.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                          help=f"Diff budget in chars (default {DEFAULT_MAX_CHARS}); "
                               "files kept by priority, rest listed as omitted")
    p_review.add_argument("--max-tokens", type=int, default=0,
                          help="Diff budget in approx tokens (overrides --max-chars; ~4 chars/token)")
    _add_conventions(p_review)
    _add_baseline(p_review)

    p_describe = sub.add_parser("describe", help="Build a PR description prompt from a git diff")
    p_describe.add_argument("file", nargs="?", help="Diff file (default: stdin)")
    p_describe.add_argument("--title", default="", help="Working pull request title")
    p_describe.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                            help=f"Diff budget in chars (default {DEFAULT_MAX_CHARS})")
    p_describe.add_argument("--max-tokens", type=int, default=0,
                            help="Diff budget in approx tokens (overrides --max-chars; ~4 chars/token)")
    _add_conventions(p_describe)
    _add_baseline(p_describe)

    p_triage = sub.add_parser("triage", help="Build an issue triage prompt (structured JSON schema)")
    p_triage.add_argument("file", nargs="?", help="Issue text file (default: stdin)")
    p_triage.add_argument("--schema", action="store_true",
                          help="Print the triage output JSON Schema and exit")
    p_triage.add_argument("--validate-output", default="", metavar="PATH",
                          help="Validate a triage JSON reply against the "
                               "schema (PATH or - for stdin); exit 2 if invalid")
    _add_baseline(p_triage)

    p_notes = sub.add_parser(
        "notes",
        help="Build a release-notes prompt from git log "
             "(full: --pretty=format:'%H%n%s%n%b%x1e', or --oneline)")
    p_notes.add_argument("file", nargs="?", help="Log file (default: stdin)")
    p_notes.add_argument("--version", default="", help="Release version, e.g. v0.2.0")
    p_notes.add_argument("--current-version", default="",
                         help="Current version for semver suggestion, e.g. v0.7.0")
    _add_baseline(p_notes)

    p_scan = sub.add_parser("scan", help="Fail-closed secret scan; exit 2 on any hit")
    p_scan.add_argument("file", nargs="*",
                        help="File(s) or directory(ies) to scan recursively "
                             "(default: stdin; pre-commit passes many files)")
    fmt = p_scan.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true",
                     help="Print a JSON report ({clean, hit_count, hits}) instead of text")
    fmt.add_argument("--sarif", action="store_true",
                     help="Print a SARIF 2.1.0 report (GitHub code scanning)")
    p_scan.add_argument("--entropy", action="store_true",
                        help="Also flag long high-entropy strings (opt-in)")
    p_scan.add_argument("--entropy-threshold", type=float,
                        default=DEFAULT_ENTROPY_THRESHOLD,
                        help=f"Entropy threshold bits/char (default {DEFAULT_ENTROPY_THRESHOLD})")
    p_scan.add_argument("--baseline", default="", metavar="PATH",
                        help="Baseline JSON of known false positives to suppress")
    p_scan.add_argument("--write-baseline", default="", metavar="PATH",
                        help="Write current hits as a baseline JSON and exit 0")
    p_scan.add_argument("--added-only", action="store_true",
                        help="Treat input as a unified diff and scan only "
                             "added (+) lines (for CI PR-diff scans); "
                             "removed/context lines are ignored")
    p_scan.add_argument("--staged", action="store_true",
                        help="Scan only lines added in the git index "
                             "(git diff --cached); removed/context lines "
                             "are ignored, so deleting a leaked secret "
                             "is not blocked. Cannot combine with files")

    args = parser.parse_args(argv)
    if args.command == "triage" and args.schema:
        print(json.dumps(TRIAGE_JSON_SCHEMA, indent=2))
        return 0
    if args.command == "triage" and args.validate_output:
        try:
            raw = _read(args.validate_output)
            errors = validate_triage_output(json.loads(raw))
        except (OSError, ValueError) as exc:
            print(f"invalid: not readable JSON ({exc})", file=sys.stderr)
            return 2
        if errors:
            for error in errors:
                print(f"invalid: {error}", file=sys.stderr)
            return 2
        print("valid: matches the triage JSON Schema")
        return 0

    try:
        if args.command == "scan":
            hits = []
            scan_kw = {"entropy": args.entropy,
                       "entropy_threshold": args.entropy_threshold,
                       "added_only": args.added_only or args.staged}
            if args.staged and args.file:
                print("error: --staged cannot be combined with file "
                      "arguments", file=sys.stderr)
                return 2
            if args.staged:
                hits = scan_secrets(_staged_diff(), **scan_kw)
            elif args.file:
                for path in _expand_scan_paths(args.file):
                    hits += scan_secrets(_read(path), source=path, **scan_kw)
            else:
                hits = scan_secrets(sys.stdin.read(), **scan_kw)
            if args.write_baseline:
                Path(args.write_baseline).write_text(
                    json.dumps(baseline_document(hits), indent=2) + "\n",
                    encoding="utf-8")
                print(f"baseline written: {len(hits)} hit(s) -> {args.write_baseline}")
                return 0
            if args.baseline:
                hits = apply_baseline(hits, _baseline(args.baseline))
            if args.sarif:
                print(json.dumps(sarif_report(hits, version=__version__), indent=2))
                return 0 if not hits else 2
            if args.json:
                report = report_for_hits(hits)
                print(json.dumps(report, indent=2))
                return 0 if report["clean"] else 2
            if hits:
                for hit in hits:
                    where = f"{hit.source}:" if hit.source else ""
                    print(f"SECRET {hit.kind} {where}line {hit.line}: {hit.excerpt}",
                          file=sys.stderr)
                return 2
            print("clean: no likely secrets found")
            return 0

        text = _read(getattr(args, "file", None))
        if args.command == "review":
            max_chars = args.max_tokens * 4 if args.max_tokens else args.max_chars
            print(pr_review_prompt(
                text, title=args.title, max_chars=max_chars,
                conventions=_conventions_text(args.conventions),
                baseline=_baseline(args.baseline),
                conventions_max_chars=args.conventions_max_chars))
        elif args.command == "describe":
            max_chars = args.max_tokens * 4 if args.max_tokens else args.max_chars
            print(pr_describe_prompt(
                text, title=args.title, max_chars=max_chars,
                conventions=_conventions_text(args.conventions),
                baseline=_baseline(args.baseline),
                conventions_max_chars=args.conventions_max_chars))
        elif args.command == "triage":
            print(issue_triage_prompt(text, baseline=_baseline(args.baseline)))
        elif args.command == "notes":
            print(release_notes_prompt(text, version=args.version,
                                       current_version=args.current_version,
                                       baseline=_baseline(args.baseline)))
    except SecretFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        # Unreadable file or malformed baseline JSON. SecretFoundError is a
        # ValueError too but is caught above, first.
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
