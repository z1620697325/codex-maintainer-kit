"""Core logic: secret scanning, diff summarising, prompt builders.

Zero dependencies. Everything here is deterministic and offline: the kit
prepares prompts and checklists for Codex (or any coding agent); it never
calls a model itself and never sends your code anywhere.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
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
    source: str = ""  # file the hit came from, when scanning files
    fingerprint: str = ""  # stable hash of kind+match, for baselines


def _redact(text: str) -> str:
    return text[:4] + "…[redacted]" if len(text) > 4 else "[redacted]"


def _fingerprint(kind: str, matched: str) -> str:
    return hashlib.sha256(f"{kind}\0{matched}".encode()).hexdigest()[:16]


def shannon_entropy(text: str) -> float:
    """Shannon entropy in bits per character."""
    if not text:
        return 0.0
    counts = Counter(text)
    n = len(text)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


# High-entropy candidates: long token-shaped strings. Pure hex (git SHAs,
# hashes) tops out at 4.0 bits/char, so the default 4.5 threshold leaves
# them alone while catching random base64-ish keys with no known prefix.
_ENTROPY_CANDIDATE = re.compile(r"[A-Za-z0-9+/=_-]{20,}")
DEFAULT_ENTROPY_THRESHOLD = 4.5


def scan_secrets(text: str, source: str = "", entropy: bool = False,
                 entropy_threshold: float = DEFAULT_ENTROPY_THRESHOLD) -> list[SecretHit]:
    """Return every likely-secret hit. Empty list means clean.

    Lines carrying the inline allowlist marker ``cmk:allow`` are skipped
    (test fixtures, documented fake examples). Overlapping matches on the
    same span are reported once, under the first matching pattern. With
    ``entropy=True``, long high-entropy strings are also reported as
    ``high_entropy_string`` (opt-in: more coverage, more false positives).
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
                hits.append(SecretHit(kind=kind, line=lineno,
                                      excerpt=_redact(match.group(0)),
                                      source=source,
                                      fingerprint=_fingerprint(kind, match.group(0))))
        if entropy:
            for match in _ENTROPY_CANDIDATE.finditer(line):
                start, end = match.span()
                if any(start < s_end and s_start < end for s_start, s_end in spans):
                    continue
                token = match.group(0)
                if shannon_entropy(token) >= entropy_threshold:
                    spans.append((start, end))
                    hits.append(SecretHit(
                        kind="high_entropy_string", line=lineno,
                        excerpt=_redact(token), source=source,
                        fingerprint=_fingerprint("high_entropy_string", token)))
    return hits


def scan_report(text: str, source: str = "") -> dict:
    """Machine-readable scan result for ``cmk scan --json`` / CI use."""
    return report_for_hits(scan_secrets(text, source=source))


def report_for_hits(hits: list[SecretHit]) -> dict:
    return {
        "clean": not hits,
        "hit_count": len(hits),
        "hits": [
            {"kind": h.kind, "line": h.line, "excerpt": h.excerpt,
             "source": h.source, "fingerprint": h.fingerprint}
            for h in hits
        ],
    }


# --- Baseline: known false positives, recorded once -------------------------
# A baseline pins hits by fingerprint (hash of kind+match, never the secret
# itself) so CI stays green on reviewed fixtures while new hits still fail.

def baseline_document(hits: list[SecretHit]) -> dict:
    return {
        "version": 1,
        "hits": [
            {"kind": h.kind, "source": h.source, "fingerprint": h.fingerprint}
            for h in hits
        ],
    }


def apply_baseline(hits: list[SecretHit], baseline: dict) -> list[SecretHit]:
    """Drop hits recorded in a baseline document; keep everything new."""
    known = {
        (entry.get("kind", ""), entry.get("source", ""), entry.get("fingerprint", ""))
        for entry in baseline.get("hits", [])
    }
    return [h for h in hits
            if (h.kind, h.source, h.fingerprint) not in known]


def sarif_report(hits: list[SecretHit], version: str = "") -> dict:
    """SARIF 2.1.0 report for GitHub code scanning / editor integration."""
    kinds = sorted({h.kind for h in hits})
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "codex-maintainer-kit",
                "version": version,
                "informationUri": "https://github.com/z1620697325/codex-maintainer-kit",
                "rules": [
                    {"id": kind,
                     "name": kind,
                     "shortDescription": {"text": f"Likely secret: {kind}"},
                     "fullDescription": {
                         "text": "Fail-closed secret scan hit; remove and rotate."}}
                    for kind in kinds
                ],
            }},
            "results": [
                {
                    "ruleId": h.kind,
                    "level": "error",
                    "message": {"text": f"Likely secret ({h.kind}): {h.excerpt}"},
                    "locations": [{
                        "physicalLocation": {
                            "artifactLocation": {"uri": h.source or "stdin"},
                            "region": {"startLine": h.line},
                        }
                    }],
                    "partialFingerprints": {"cmkFingerprint": h.fingerprint},
                }
                for h in hits
            ],
        }],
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


def conventions_section(conventions: str) -> str:
    """Render repo conventions (e.g. AGENTS.md) for injection into a prompt.

    The conventions text is secret-scanned like everything else: an
    AGENTS.md that accidentally contains a credential must not leak into
    the prompt either.
    """
    if not conventions.strip():
        return ""
    assert_clean(conventions)
    return (
        "## Repository conventions\n"
        "The repository's own conventions follow. Judge the change against "
        "them, cite the rule when you flag a violation, and do not suggest "
        "anything they forbid.\n\n"
        f"{conventions.strip()}\n\n"
    )


# --- Review-effort signal ----------------------------------------------------
# A 1-5 effort grade from diff scale, so maintainers can triage their queue
# and agents know how deep to go. Security-sensitive paths raise the grade.

_SENSITIVE_HINTS = ("auth", "login", "password", "token", "secret",
                    "migration", ".github/workflows/", "Dockerfile",
                    "permissions", "crypto")

_EFFORT_LEVELS = [
    (1, "trivial", "~5 min"),
    (2, "small", "~15 min"),
    (3, "moderate", "~30-45 min"),
    (4, "large", "~1-2 h"),
    (5, "extra-large", "half a day; consider splitting"),
]


@dataclass
class ReviewEffort:
    level: int
    label: str
    estimate: str
    reasons: list[str] = field(default_factory=list)

    def render(self) -> str:
        detail = "; ".join(self.reasons)
        return (f"Review effort: {self.level}/5 ({self.label}, {self.estimate})"
                + (f" — {detail}" if detail else ""))


def review_effort(summary: DiffSummary) -> ReviewEffort:
    lines = summary.total_additions + summary.total_deletions
    files = len(summary.files)
    source_files = sum(1 for f in summary.files if _file_priority(f.path) == 0)
    sensitive = [f.path for f in summary.files
                 if any(h in f.path.lower() for h in _SENSITIVE_HINTS)]
    score = 1
    if lines > 50 or files > 3:
        score = 2
    if lines > 200 or files > 8:
        score = 3
    if lines > 600 or files > 20:
        score = 4
    if lines > 1500 or files > 40:
        score = 5
    reasons = [f"{files} file(s), {lines} changed line(s)"]
    if sensitive and score < 5:
        score += 1
        reasons.append(f"security-sensitive path(s): {', '.join(sensitive[:3])}")
    if source_files == 0 and files:
        reasons.append("no source files (docs/tests/generated only)")
    level, label, estimate = _EFFORT_LEVELS[score - 1]
    return ReviewEffort(level=level, label=label, estimate=estimate,
                        reasons=reasons)


def pr_review_prompt(diff_text: str, title: str = "",
                     max_chars: int = DEFAULT_MAX_CHARS,
                     conventions: str = "") -> str:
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
        + conventions_section(conventions)
        + f"## Change summary\n{summary.render()}\n"
        + f"{review_effort(summary).render()}{budget_note}\n\n"
        + f"## Review checklist\n{checklist}\n\n"
        + f"## Diff\n```diff\n{budget.text}\n```\n"
    )


def pr_describe_prompt(diff_text: str, title: str = "",
                       max_chars: int = DEFAULT_MAX_CHARS,
                       conventions: str = "") -> str:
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
        + conventions_section(conventions)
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
    body: str = ""
    breaking_note: str = ""


_BREAKING_FOOTER_RE = re.compile(
    r"^BREAKING[ -]CHANGE:\s*(.+)$", re.MULTILINE)


def classify_commit(subject: str, body: str = "") -> CommitEntry:
    """Classify one commit by Conventional Commits rules.

    Breaking is detected from the ``!`` marker, a ``BREAKING CHANGE:``
    footer in the body, or the marker appearing in the subject.
    """
    footer = _BREAKING_FOOTER_RE.search(body)
    breaking = bool(footer) or "BREAKING CHANGE" in subject \
        or "BREAKING-CHANGE" in subject
    note = footer.group(1).strip() if footer else ""
    match = _CONVENTIONAL_RE.match(subject)
    if not match:
        group = "Breaking changes" if breaking else "Other"
        return CommitEntry(subject=subject, breaking=breaking, group=group,
                           body=body, breaking_note=note)
    ctype = match.group("type").lower()
    breaking = breaking or bool(match.group("bang"))
    group = "Breaking changes" if breaking else _TYPE_GROUPS.get(ctype, "Other")
    return CommitEntry(
        subject=subject,
        type=ctype,
        scope=match.group("scope") or "",
        breaking=breaking,
        group=group,
        body=body,
        breaking_note=note,
    )


def parse_commits(log_text: str) -> list[CommitEntry]:
    """Parse git log output into classified entries with bodies.

    Full format (recommended, keeps bodies and BREAKING footers)::

        git log --pretty=format:'%H%n%s%n%b%x1e'

    Plain ``git log --oneline`` still works (subjects only).
    """
    if "\x1e" in log_text:
        entries = []
        for record in log_text.split("\x1e"):
            lines = [ln for ln in record.strip().splitlines()]
            if not lines:
                continue
            # First line is the hash when it looks like one.
            if re.fullmatch(r"[0-9a-f]{7,40}", lines[0].strip()):
                lines = lines[1:]
            if not lines:
                continue
            subject, body = lines[0].strip(), "\n".join(lines[1:]).strip()
            entries.append(classify_commit(subject, body))
        return entries
    return [classify_commit(subject) for subject in parse_log(log_text)]


def group_commits(items) -> tuple[dict[str, list[CommitEntry]], int]:
    """Group subjects/entries in GROUP_ORDER; returns (groups, merge_count)."""
    groups: dict[str, list[CommitEntry]] = {name: [] for name in GROUP_ORDER}
    dropped = 0
    for item in items:
        entry = item if isinstance(item, CommitEntry) else classify_commit(item)
        if entry.subject.startswith("Merge "):
            dropped += 1
            continue
        groups[entry.group].append(entry)
    return {name: entries for name, entries in groups.items() if entries}, dropped


def suggest_semver(entries: list[CommitEntry],
                   current: str = "") -> tuple[str, str]:
    """Suggest (bump, next_version) from classified commits.

    Breaking -> major, feat -> minor, anything else -> patch. On 0.x
    versions breaking changes bump minor instead (semver spec item 4).
    ``next_version`` is empty when ``current`` is not a parseable x.y.z.
    """
    if any(e.breaking for e in entries):
        bump = "major"
    elif any(e.type == "feat" for e in entries):
        bump = "minor"
    else:
        bump = "patch"
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", current.strip())
    if not match:
        return bump, ""
    major, minor, patch = (int(g) for g in match.groups())
    if bump == "major" and major > 0:
        return bump, f"{major + 1}.0.0"
    if bump in ("major", "minor"):
        return bump, f"{major}.{minor + 1}.0"
    return bump, f"{major}.{minor}.{patch + 1}"


def release_notes_prompt(log_text: str, version: str = "",
                         current_version: str = "") -> str:
    assert_clean(log_text)
    entries = parse_commits(log_text)
    groups, dropped = group_commits(entries)
    bump, suggested = suggest_semver(entries, current_version or version)
    if suggested:
        semver_note = (f"Suggested next version: {suggested} "
                       f"({bump} bump from {current_version or version}).\n\n")
    else:
        semver_note = f"Suggested bump: {bump} (pass --current-version for a number).\n\n"
    heading = f"Draft release notes for {version}.\n\n" if version else "Draft release notes.\n\n"
    sections = []
    for name, group_entries in groups.items():
        bullets = []
        for e in group_entries:
            bullets.append(f"- {e.subject}")
            if e.breaking_note:
                bullets.append(f"  - BREAKING: {e.breaking_note}")
        sections.append(f"### {name} ({len(group_entries)})\n" + "\n".join(bullets))
    body = "\n\n".join(sections) if sections else "(no commits)"
    dropped_note = f"\n\n({dropped} merge commit(s) dropped as noise.)" if dropped else ""
    return (
        heading
        + "The commits below are pre-grouped by Conventional Commits type, "
          "breaking changes first. Rewrite each line for users (not "
          "developers), keep the grouping, call out breaking changes and "
          "migration steps first, and drop chore/ci/test noise from Other.\n\n"
        + semver_note
        + f"## Commits by group\n{body}{dropped_note}\n"
    )
