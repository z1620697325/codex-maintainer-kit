"""Core logic: secret scanning, diff summarising, prompt builders.

Zero dependencies. Everything here is deterministic and offline: the kit
prepares prompts and checklists for Codex (or any coding agent); it never
calls a model itself and never sends your code anywhere.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

# --- Fail-closed secret scan -------------------------------------------------
# Patterns for credentials that must never be pasted into an agent prompt,
# an issue, or a commit. Scanning is fail-closed: any hit blocks the prompt.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("github_fine_grained_token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("gitlab_token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("slack_webhook", re.compile(r"https://hooks\.slack\.com/services/T[A-Za-z0-9/]{20,}")),
    ("stripe_key", re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("npm_token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("pypi_token", re.compile(r"\bpypi-[A-Za-z0-9_-]{20,}\b")),
    ("discord_webhook", re.compile(r"https://discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}")),
    ("sendgrid_key", re.compile(r"\bSG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("password_assignment", re.compile(r"(?i)\b(?:password|passwd|pwd)\s*[:=]\s*\S+")),
    ("generic_secret_assignment", re.compile(r"(?i)\b(?:api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
]

# Inline allowlist: a line carrying `cmk:allow` is skipped, for test
# fixtures and documented examples with fake values. Use sparingly —
# every allowed line is a line the scanner will never check again.
ALLOW_MARKER = "cmk:allow"


@dataclass
class SecretHit:
    kind: str
    line: int
    excerpt: str  # redacted


def _redact(text: str) -> str:
    return text[:4] + "…[redacted]" if len(text) > 4 else "[redacted]"


def scan_secrets(text: str) -> list[SecretHit]:
    """Return every likely-secret hit. Empty list means clean.

    Lines carrying the inline allowlist marker ``cmk:allow`` are skipped
    (test fixtures, documented fake examples). Overlapping matches on the
    same span are reported once, under the first matching pattern.
    """
    hits: list[SecretHit] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARKER in line:
            continue
        spans: list[tuple[int, int]] = []
        for kind, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(line):
                start, end = match.span()
                if any(start < s_end and s_start < end for s_start, s_end in spans):
                    continue
                spans.append((start, end))
                hits.append(SecretHit(kind=kind, line=lineno, excerpt=_redact(match.group(0))))
    return hits


def scan_report(text: str) -> dict:
    """Machine-readable scan result for ``cmk scan --json`` / CI use."""
    hits = scan_secrets(text)
    return {
        "clean": not hits,
        "hit_count": len(hits),
        "hits": [
            {"kind": h.kind, "line": h.line, "excerpt": h.excerpt} for h in hits
        ],
    }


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


# --- Large-diff budgeting ----------------------------------------------------
# A huge diff pasted whole blows the agent's context and buries the signal.
# Files are included by priority (source first, generated/lockfiles last)
# until the character budget runs out; whatever does not fit degrades to a
# named list with stats, never silent loss.

DEFAULT_MAX_CHARS = 30000

_GENERATED_HINTS = (
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "Cargo.lock", "go.sum", "composer.lock", ".min.js", ".min.css",
    ".snap", "__snapshots__/", "dist/", "build/", "vendor/",
)
_DOC_SUFFIXES = (".md", ".rst", ".txt", ".adoc")
_TEST_HINTS = ("test_", "_test.", "/tests/", "tests/", "/spec/", ".spec.")


def _file_priority(path: str) -> int:
    """Lower sorts first: source < tests < docs < generated/lockfiles."""
    if any(hint in path for hint in _GENERATED_HINTS):
        return 3
    if path.endswith(_DOC_SUFFIXES):
        return 2
    if any(hint in path for hint in _TEST_HINTS):
        return 1
    return 0


def split_diff(diff_text: str) -> list[tuple[str, str]]:
    """Split a unified diff into (path, chunk) per file, order preserved."""
    chunks: list[tuple[str, str]] = []
    path, lines = "", []
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            if lines:
                chunks.append((path, "\n".join(lines)))
            parts = line.split(" b/", 1)
            path = parts[1].strip() if len(parts) == 2 else line.removeprefix("diff --git ").strip()
            lines = [line]
        elif lines:
            lines.append(line)
    if lines:
        chunks.append((path, "\n".join(lines)))
    return chunks


@dataclass
class BudgetResult:
    text: str
    included: list[str] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)
    omitted: list[str] = field(default_factory=list)

    @property
    def degraded(self) -> bool:
        return bool(self.truncated or self.omitted)


def budget_diff(diff_text: str, max_chars: int = DEFAULT_MAX_CHARS) -> BudgetResult:
    """Fit a diff into ``max_chars`` by file priority.

    Whole files are kept in priority order; a single file larger than the
    remaining budget is cut at a line boundary with an explicit marker;
    files that do not fit at all are listed as omitted with their stats.
    """
    chunks = split_diff(diff_text)
    if not chunks:  # not a recognisable diff: budget the raw text
        if len(diff_text) <= max_chars:
            return BudgetResult(text=diff_text.strip())
        cut = diff_text[:max_chars].rsplit("\n", 1)[0]
        return BudgetResult(
            text=cut + f"\n…[truncated: {len(diff_text) - len(cut)} chars omitted]",
            truncated=["(raw input)"],
        )
    stats = {f.path: f for f in summarise_diff(diff_text).files}
    ordered = sorted(chunks, key=lambda c: _file_priority(c[0]))
    kept: list[str] = []
    result = BudgetResult(text="")
    used = 0
    for path, chunk in ordered:
        if used + len(chunk) + 1 <= max_chars:
            kept.append(chunk)
            result.included.append(path)
            used += len(chunk) + 1
        elif max_chars - used > 500 and path not in result.truncated:
            room = max_chars - used
            cut = chunk[:room].rsplit("\n", 1)[0]
            kept.append(cut + f"\n…[truncated {path}: "
                               f"{len(chunk) - len(cut)} of {len(chunk)} chars omitted]")
            result.truncated.append(path)
            used = max_chars
        else:
            result.omitted.append(path)
    result.text = "\n".join(kept)
    if result.omitted:
        lines = ["", "## Omitted files (over budget — review separately)"]
        for path in result.omitted:
            f = stats.get(path)
            detail = f" (+{f.additions} / -{f.deletions})" if f else ""
            lines.append(f"- {path}{detail}")
        result.text += "\n" + "\n".join(lines)
    return result


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) for budget reporting."""
    return max(1, len(text) // 4)


def pr_review_prompt(diff_text: str, title: str = "",
                     max_chars: int = DEFAULT_MAX_CHARS) -> str:
    assert_clean(diff_text)
    summary = summarise_diff(diff_text)
    checklist = "\n".join(f"- [ ] {item}" for item in PR_CHECKLIST)
    heading = f"Review this pull request: {title}\n\n" if title else "Review this pull request.\n\n"
    budget = budget_diff(diff_text.strip(), max_chars=max_chars)
    budget_note = ""
    if budget.degraded:
        budget_note = (
            f"\n\n> Budget: diff fitted to {max_chars} chars "
            f"(~{estimate_tokens(budget.text)} tokens); "
            f"{len(budget.included)} file(s) in full, "
            f"{len(budget.truncated)} truncated, "
            f"{len(budget.omitted)} omitted and listed at the end. "
            "Flag anything you cannot judge from the included hunks."
        )
    return (
        heading
        + "You are reviewing as a maintainer. Be specific: cite file and line, "
          "separate blocking issues from suggestions, and do not invent code "
          "that is not in the diff.\n\n"
        + f"## Change summary\n{summary.render()}{budget_note}\n\n"
        + f"## Review checklist\n{checklist}\n\n"
        + f"## Diff\n```diff\n{budget.text}\n```\n"
    )


def pr_describe_prompt(diff_text: str, title: str = "",
                       max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Prompt asking the agent to draft a PR title/description from a diff."""
    assert_clean(diff_text)
    summary = summarise_diff(diff_text)
    budget = budget_diff(diff_text.strip(), max_chars=max_chars)
    title_note = f"Working title: {title}\n\n" if title else ""
    return (
        "Write a pull request description for this change, as its author.\n\n"
        + title_note
        + "Return Markdown with exactly these sections:\n"
          "1. **Title** — one Conventional Commits line (`feat(scope): …`), "
          "imperative mood, no trailing period.\n"
          "2. **Type** — one of: feature / fix / refactor / docs / test / chore, "
          "plus `breaking: yes/no`.\n"
          "3. **Summary** — what changed and why, in 2–4 sentences a reviewer "
          "can skim; no file-by-file narration.\n"
          "4. **Walkthrough** — per-file bullets for the files that matter, "
          "skipping generated/lockfiles.\n"
          "5. **Testing** — what was run and what still needs manual checking; "
          "say `not run` rather than inventing results.\n"
          "6. **Risk & rollback** — blast radius, migration/config impact, "
          "and how to revert safely.\n"
          "7. **Labels** — suggested labels from the type and touched areas.\n\n"
        + f"## Change summary\n{summary.render()}\n\n"
        + f"## Diff\n```diff\n{budget.text}\n```\n"
    )


# Fixed triage schema: agent output becomes machine-checkable (labels can be
# validated against an allowlist, priority drives escalation) instead of
# free-form prose a maintainer must re-read.
TRIAGE_SCHEMA: dict = {
    "type": "bug | feature | question | docs | security",
    "priority": "P0 | P1 | P2 | P3",
    "component": "string — affected area/module, or 'unknown'",
    "severity": "string — who is affected and how badly",
    "missing_info": ["string — each fact still needed to reproduce/decide"],
    "needs_info": "boolean — true if blocked on reporter reply",
    "duplicate_of": "string — issue ref if likely duplicate, else null",
    "suggested_labels": ["string"],
    "first_reply_draft": "string — polite maintainer reply, Markdown",
    "confidence": "high | medium | low",
}


def issue_triage_prompt(issue_text: str) -> str:
    assert_clean(issue_text)
    schema = json.dumps(TRIAGE_SCHEMA, indent=2)
    return (
        "Triage this GitHub issue as a maintainer.\n\n"
        "Reply with a single JSON object matching this schema exactly "
        "(no prose outside the JSON). Use `needs_info: true` when you "
        "cannot reproduce or decide without the reporter, list each missing "
        "fact separately, and never suggest closing a security report.\n\n"
        f"## Output schema\n```json\n{schema}\n```\n\n"
        f"## Issue\n{issue_text.strip()}\n"
    )


# --- Conventional-commit grouping for release notes --------------------------
# Deterministic pre-grouping so the agent rewrites prose instead of guessing
# categories. Breaking changes surface first; merge commits are noise and are
# dropped (counted, never silently lost).

GROUP_ORDER = ["Breaking changes", "Added", "Changed", "Fixed", "Security",
               "Removed", "Other"]

_TYPE_GROUPS = {
    "feat": "Added",
    "fix": "Fixed",
    "perf": "Changed",
    "refactor": "Changed",
    "style": "Changed",
    "security": "Security",
    "revert": "Removed",
    "remove": "Removed",
    # docs / test / chore / ci / build and anything unknown fall to Other,
    # where the prompt tells the agent to drop noise.
}

_CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[A-Za-z]+)(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?:\s*(?P<desc>.+)$"
)


@dataclass
class CommitEntry:
    subject: str
    type: str = ""
    scope: str = ""
    breaking: bool = False
    group: str = "Other"


def classify_commit(subject: str) -> CommitEntry:
    """Classify one commit subject by Conventional Commits rules."""
    breaking = "BREAKING CHANGE" in subject or "BREAKING-CHANGE" in subject
    match = _CONVENTIONAL_RE.match(subject)
    if not match:
        group = "Breaking changes" if breaking else "Other"
        return CommitEntry(subject=subject, breaking=breaking, group=group)
    ctype = match.group("type").lower()
    breaking = breaking or bool(match.group("bang"))
    group = "Breaking changes" if breaking else _TYPE_GROUPS.get(ctype, "Other")
    return CommitEntry(
        subject=subject,
        type=ctype,
        scope=match.group("scope") or "",
        breaking=breaking,
        group=group,
    )


def group_commits(subjects: list[str]) -> tuple[dict[str, list[CommitEntry]], int]:
    """Group subjects in GROUP_ORDER; returns (groups, dropped_merge_count)."""
    groups: dict[str, list[CommitEntry]] = {name: [] for name in GROUP_ORDER}
    dropped = 0
    for subject in subjects:
        if subject.startswith("Merge "):
            dropped += 1
            continue
        entry = classify_commit(subject)
        groups[entry.group].append(entry)
    return {name: entries for name, entries in groups.items() if entries}, dropped


def release_notes_prompt(log_text: str, version: str = "") -> str:
    assert_clean(log_text)
    subjects = parse_log(log_text)
    groups, dropped = group_commits(subjects)
    heading = f"Draft release notes for {version}.\n\n" if version else "Draft release notes.\n\n"
    sections = []
    for name, entries in groups.items():
        bullets = "\n".join(f"- {e.subject}" for e in entries)
        sections.append(f"### {name} ({len(entries)})\n{bullets}")
    body = "\n\n".join(sections) if sections else "(no commits)"
    dropped_note = f"\n\n({dropped} merge commit(s) dropped as noise.)" if dropped else ""
    return (
        heading
        + "The commits below are pre-grouped by Conventional Commits type, "
          "breaking changes first. Rewrite each line for users (not "
          "developers), keep the grouping, call out breaking changes and "
          "migration steps first, and drop chore/ci/test noise from Other.\n\n"
        + f"## Commits by group\n{body}{dropped_note}\n"
    )
