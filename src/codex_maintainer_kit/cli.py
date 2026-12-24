"""Command line interface: `cmk review|describe|triage|notes|scan`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import (
    DEFAULT_MAX_CHARS,
    SecretFoundError,
    TRIAGE_SCHEMA,
    issue_triage_prompt,
    pr_describe_prompt,
    pr_review_prompt,
    release_notes_prompt,
    scan_report,
    scan_secrets,
)


def _read(path: str | None) -> str:
    if path and path != "-":
        return Path(path).read_text(encoding="utf-8")
    return sys.stdin.read()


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

    p_describe = sub.add_parser("describe", help="Build a PR description prompt from a git diff")
    p_describe.add_argument("file", nargs="?", help="Diff file (default: stdin)")
    p_describe.add_argument("--title", default="", help="Working pull request title")
    p_describe.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                            help=f"Diff budget in chars (default {DEFAULT_MAX_CHARS})")

    p_triage = sub.add_parser("triage", help="Build an issue triage prompt (structured JSON schema)")
    p_triage.add_argument("file", nargs="?", help="Issue text file (default: stdin)")
    p_triage.add_argument("--schema", action="store_true",
                          help="Print only the triage output schema as JSON and exit")

    p_notes = sub.add_parser("notes", help="Build a release-notes prompt from git log --oneline")
    p_notes.add_argument("file", nargs="?", help="Log file (default: stdin)")
    p_notes.add_argument("--version", default="", help="Release version, e.g. v0.2.0")

    p_scan = sub.add_parser("scan", help="Fail-closed secret scan; exit 2 on any hit")
    p_scan.add_argument("file", nargs="?", help="File to scan (default: stdin)")
    p_scan.add_argument("--json", action="store_true",
                        help="Print a JSON report ({clean, hit_count, hits}) instead of text")

    args = parser.parse_args(argv)
    if args.command == "triage" and args.schema:
        print(json.dumps(TRIAGE_SCHEMA, indent=2))
        return 0
    text = _read(getattr(args, "file", None))

    try:
        if args.command == "review":
            max_chars = args.max_tokens * 4 if args.max_tokens else args.max_chars
            print(pr_review_prompt(text, title=args.title, max_chars=max_chars))
        elif args.command == "describe":
            print(pr_describe_prompt(text, title=args.title, max_chars=args.max_chars))
        elif args.command == "triage":
            print(issue_triage_prompt(text))
        elif args.command == "notes":
            print(release_notes_prompt(text, version=args.version))
        elif args.command == "scan" and args.json:
            report = scan_report(text)
            print(json.dumps(report, indent=2))
            return 0 if report["clean"] else 2
        elif args.command == "scan":
            hits = scan_secrets(text)
            if hits:
                for hit in hits:
                    print(f"SECRET {hit.kind} line {hit.line}: {hit.excerpt}", file=sys.stderr)
                return 2
            print("clean: no likely secrets found")
    except SecretFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
