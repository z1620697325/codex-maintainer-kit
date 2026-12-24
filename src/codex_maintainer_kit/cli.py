"""Command line interface: `cmk review|describe|triage|notes|scan`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (
    DEFAULT_ENTROPY_THRESHOLD,
    DEFAULT_MAX_CHARS,
    SecretFoundError,
    TRIAGE_SCHEMA,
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


def _add_conventions(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--conventions", nargs="?", const="AGENTS.md", default="",
        metavar="PATH",
        help="Inject repo conventions (default file AGENTS.md) into the prompt")


def _conventions_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace") if path else ""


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

    p_describe = sub.add_parser("describe", help="Build a PR description prompt from a git diff")
    p_describe.add_argument("file", nargs="?", help="Diff file (default: stdin)")
    p_describe.add_argument("--title", default="", help="Working pull request title")
    p_describe.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                            help=f"Diff budget in chars (default {DEFAULT_MAX_CHARS})")
    _add_conventions(p_describe)

    p_triage = sub.add_parser("triage", help="Build an issue triage prompt (structured JSON schema)")
    p_triage.add_argument("file", nargs="?", help="Issue text file (default: stdin)")
    p_triage.add_argument("--schema", action="store_true",
                          help="Print only the triage output schema as JSON and exit")

    p_notes = sub.add_parser(
        "notes",
        help="Build a release-notes prompt from git log "
             "(full: --pretty=format:'%H%n%s%n%b%x1e', or --oneline)")
    p_notes.add_argument("file", nargs="?", help="Log file (default: stdin)")
    p_notes.add_argument("--version", default="", help="Release version, e.g. v0.2.0")
    p_notes.add_argument("--current-version", default="",
                         help="Current version for semver suggestion, e.g. v0.7.0")

    p_scan = sub.add_parser("scan", help="Fail-closed secret scan; exit 2 on any hit")
    p_scan.add_argument("file", nargs="*",
                        help="File(s) to scan (default: stdin; pre-commit passes many)")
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

    args = parser.parse_args(argv)
    if args.command == "triage" and args.schema:
        print(json.dumps(TRIAGE_SCHEMA, indent=2))
        return 0

    try:
        if args.command == "scan":
            hits = []
            scan_kw = {"entropy": args.entropy,
                       "entropy_threshold": args.entropy_threshold}
            if args.file:
                for path in args.file:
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
                baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
                hits = apply_baseline(hits, baseline)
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
            print(pr_review_prompt(text, title=args.title, max_chars=max_chars,
                                   conventions=_conventions_text(args.conventions)))
        elif args.command == "describe":
            print(pr_describe_prompt(text, title=args.title, max_chars=args.max_chars,
                                     conventions=_conventions_text(args.conventions)))
        elif args.command == "triage":
            print(issue_triage_prompt(text))
        elif args.command == "notes":
            print(release_notes_prompt(text, version=args.version,
                                       current_version=args.current_version))
    except SecretFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
