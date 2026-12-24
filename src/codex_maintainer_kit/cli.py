"""Command line interface: `cmk review|triage|notes|scan`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import (
    SecretFoundError,
    issue_triage_prompt,
    pr_review_prompt,
    release_notes_prompt,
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

    p_triage = sub.add_parser("triage", help="Build an issue triage prompt")
    p_triage.add_argument("file", nargs="?", help="Issue text file (default: stdin)")

    p_notes = sub.add_parser("notes", help="Build a release-notes prompt from git log --oneline")
    p_notes.add_argument("file", nargs="?", help="Log file (default: stdin)")
    p_notes.add_argument("--version", default="", help="Release version, e.g. v0.2.0")

    p_scan = sub.add_parser("scan", help="Fail-closed secret scan; exit 2 on any hit")
    p_scan.add_argument("file", nargs="?", help="File to scan (default: stdin)")

    args = parser.parse_args(argv)
    text = _read(getattr(args, "file", None))

    try:
        if args.command == "review":
            print(pr_review_prompt(text, title=args.title))
        elif args.command == "triage":
            print(issue_triage_prompt(text))
        elif args.command == "notes":
            print(release_notes_prompt(text, version=args.version))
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
