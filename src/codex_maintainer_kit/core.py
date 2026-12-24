"""Core logic: secret scanning, diff summarising, prompt builders.

Zero dependencies. Everything here is deterministic and offline: the kit
prepares prompts and checklists for Codex (or any coding agent); it never
calls a model itself and never sends your code anywhere.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- Fail-closed secret scan -------------------------------------------------
# Patterns for credentials that must never be pasted into an agent prompt,
# an issue, or a commit. Scanning is fail-closed: any hit blocks the prompt.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("password_assignment", re.compile(r"(?i)\b(?:password|passwd|pwd)\s*[:=]\s*\S+")),
    ("generic_secret_assignment", re.compile(r"(?i)\b(?:api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
]


@dataclass
class SecretHit:
    kind: str
    line: int
    excerpt: str  # redacted


def _redact(text: str) -> str:
    return text[:4] + "…[redacted]" if len(text) > 4 else "[redacted]"


def scan_secrets(text: str) -> list[SecretHit]:
    """Return every likely-secret hit. Empty list means clean."""
    hits: list[SecretHit] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(line):
                hits.append(SecretHit(kind=kind, line=lineno, excerpt=_redact(match.group(0))))
    return hits


class SecretFoundError(ValueError):
    def __init__(self, hits: list[SecretHit]):
        self.hits = hits
        detail = ", ".join(f"{h.kind} (line {h.line})" for h in hits)
        super().__init__(f"Refusing to build prompt: possible secrets detected: {detail}")


def assert_clean(text: str) -> None:
    hits = scan_secrets(text)
    if hits:
        raise SecretFoundError(hits)


# --- Diff / log parsing ------------------------------------------------------

@dataclass
class FileChange:
    path: str
    additions: int = 0
    deletions: int = 0


@dataclass
class DiffSummary:
    files: list[FileChange] = field(default_factory=list)

    @property
    def total_additions(self) -> int:
        return sum(f.additions for f in self.files)

    @property
    def total_deletions(self) -> int:
        return sum(f.deletions for f in self.files)

    def render(self) -> str:
        lines = [f"{len(self.files)} file(s) changed, "
                 f"+{self.total_additions} / -{self.total_deletions}"]
        for f in self.files:
            lines.append(f"- {f.path} (+{f.additions} / -{f.deletions})")
        return "\n".join(lines)


def summarise_diff(diff_text: str) -> DiffSummary:
    """Summarise a unified git diff without needing a git checkout."""
    summary = DiffSummary()
    current: FileChange | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split(" b/", 1)
            path = parts[1] if len(parts) == 2 else line.removeprefix("diff --git ")
            current = FileChange(path=path.strip())
            summary.files.append(current)
        elif current is not None and line.startswith("+") and not line.startswith("+++"):
            current.additions += 1
        elif current is not None and line.startswith("-") and not line.startswith("---"):
            current.deletions += 1
    return summary


def parse_log(log_text: str) -> list[str]:
    """Parse `git log --oneline` output into commit subjects."""
    subjects = []
    for line in log_text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(" ", 1)
        subjects.append(parts[1] if len(parts) == 2 and len(parts[0]) >= 7 else line)
    return subjects


# --- Prompt builders ---------------------------------------------------------

PR_CHECKLIST = [
    "Correctness: does the change do what the PR description claims?",
    "Tests: are new behaviours covered, and do existing tests still pass?",
    "Security: input validation, auth checks, no secrets in code or logs?",
    "Compatibility: public API / config / migration impact called out?",
    "Docs: README or changelog updated when behaviour changes?",
]


def pr_review_prompt(diff_text: str, title: str = "") -> str:
    assert_clean(diff_text)
    summary = summarise_diff(diff_text)
    checklist = "\n".join(f"- [ ] {item}" for item in PR_CHECKLIST)
    heading = f"Review this pull request: {title}\n\n" if title else "Review this pull request.\n\n"
    return (
        heading
        + "You are reviewing as a maintainer. Be specific: cite file and line, "
          "separate blocking issues from suggestions, and do not invent code "
          "that is not in the diff.\n\n"
        + f"## Change summary\n{summary.render()}\n\n"
        + f"## Review checklist\n{checklist}\n\n"
        + f"## Diff\n```diff\n{diff_text.strip()}\n```\n"
    )


def issue_triage_prompt(issue_text: str) -> str:
    assert_clean(issue_text)
    return (
        "Triage this GitHub issue as a maintainer.\n\n"
        "Return: (1) type: bug / feature / question / docs, "
        "(2) severity and who is affected, (3) information still missing to "
        "reproduce or decide, (4) a polite first reply draft, "
        "(5) suggested labels.\n\n"
        f"## Issue\n{issue_text.strip()}\n"
    )


def release_notes_prompt(log_text: str, version: str = "") -> str:
    assert_clean(log_text)
    subjects = parse_log(log_text)
    bullets = "\n".join(f"- {s}" for s in subjects)
    heading = f"Draft release notes for {version}.\n\n" if version else "Draft release notes.\n\n"
    return (
        heading
        + "Group the commits below into Added / Changed / Fixed / Removed, "
          "rewrite each line for users (not developers), flag breaking changes "
          "first, and drop merge/chore noise.\n\n"
        + f"## Commits\n{bullets}\n"
    )
