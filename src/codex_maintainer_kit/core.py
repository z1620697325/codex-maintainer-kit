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
    # password_assignment is handled separately below: a plain regex cannot
    # tell a literal secret from `password = None`, `password: str` or
    # `password = form["password"]`, and flagging those made the
    # fail-closed scan unusable on ordinary code.
    ("generic_secret_assignment", re.compile(r"(?i)\b(?:api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
]

# Inline allowlist: a line carrying a `cmk:allow` *comment* is skipped, for
# test fixtures and documented examples with fake values. Use sparingly —
# every allowed line is a line the scanner will never check again. The
# marker must be in comment form (`# cmk:allow`, `// cmk:allow`, …): the
# bare string appearing in prose, docs or a string literal does not skip
# the line, so merely *mentioning* the marker cannot disable the scan.
ALLOW_MARKER = "cmk:allow"
_ALLOW_RE = re.compile(r"(?:#|//|--|/\*|<!--|;|%)\s*cmk:allow\b")

# --- password_assignment: literal values only --------------------------------
# Matches quoted/unquoted literal assignments (Python, YAML and JSON
# forms, annotated defaults included), but not
# `password = None`, `password = ""`, `password: str` (annotation),
# `password = form["password"]`, `password = os.environ["PW"]` or
# `password = user_password` (variable reference).
#
# Fail-closed rule: an unquoted value passes only when it has an explicit
# reference/expression shape (call, subscript, attribute, identifier in
# code, $VAR/${VAR}/{{ var }}/<placeholder> interpolation). Everything
# else — in particular unquoted values mixing letters, digits and symbols
# like the ones real .env/YAML files contain — is treated as a literal.
# Merely *containing* a special character never makes a value pass.
#
# Pure-word values are context-dependent: in a config context (source is
# a .env/.yaml/.yml/.ini/.toml/.properties/.cfg/.conf file, the YAML
# colon form, an env-style `PASSWORD=<value>` line, or a diff hunk whose
# file is a config file) a bare word is a literal and blocks. In code
# context a bare identifier after `=` is a variable reference and passes.
# With no source at all (prompt/issue text) the code reading is the
# default, because prompts mostly carry code; config snippets pasted
# without a filename still block via the colon/env-style forms above,
# and any value with digits or symbols blocks in every context.
_PASSWORD_RE = re.compile(
    r"""(?ix)
    (?P<key>\b(?:[a-z][\w-]*[_-])?(?:password|passwd|pwd))\b["']?
    (?P<before>\s*)(?:
        :\s*[\w\[\], |.]*?=\s*          # annotation with default: password: str = …
      | (?P<op>[:=])(?P<after>\s*)      # plain assignment / YAML / JSON
    )
    (?P<value>"[^"]*"|'[^']*'|[^\s,;\)\]}]+)
    """)
_PASSWORD_NON_LITERALS = {
    "none", "null", "nil", "undefined", "true", "false", "~", "[]", "{}",
    "str", "bytes", "bytearray", "int", "float", "bool", "object", "any",
    "optional", "secretstr", "redacted", "[redacted]", "***", "xxx",
    "placeholder", "example", "your-password", "your_password",
    "…", "...",
}
# Explicit non-literal shapes. Anything unquoted that matches none of
# these (and is not a known placeholder above) is a literal.
_INTERPOLATION_RE = re.compile(
    r"^(?:\$\{?[A-Za-z_][\w]*\}?|\{\{.*|\{%.*|<[^<>]*>?|%\([A-Za-z_][\w]*\)s)$")
_CALL_OR_SUBSCRIPT_RE = re.compile(r"^[A-Za-z_][A-Za-z_.]*[\(\[]")
_ATTRIBUTE_RE = re.compile(r"^[A-Za-z_][A-Za-z_]*(?:\.[A-Za-z_][A-Za-z_]*)+$")
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z_]*$")
# `password: str` / `password: Optional[str]` / `password: SecretStr` are
# annotations. A capitalised word *with digits* after the colon is a YAML
# literal, not a type name, so it stays blocked.
_TYPE_NAME_RE = re.compile(r"^(?:[A-Z][A-Za-z]*|[A-Za-z_][\w.]*\[.*\]?)$")
_QUOTED_RE = re.compile(r"""^(?P<prefix>[A-Za-z]{0,2})(?P<quote>["'])(?P<inner>.*)(?P=quote)$""")
_CONFIG_SUFFIXES = (".env", ".yaml", ".yml", ".ini", ".toml",
                    ".properties", ".cfg", ".conf")


def _is_config_source(source: str) -> bool:
    """True when a scan source names a config file (.env, YAML, …)."""
    name = source.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name == ".env" or name.startswith(".env.") \
        or name.endswith(_CONFIG_SUFFIXES)


def _is_literal_password(op: str, value: str,
                         config_context: bool = False) -> bool:
    """True when an assigned password value looks like a real literal."""
    # Markdown prose wraps examples in backticks: `password = None`.
    stripped = value.rstrip("`.")
    if stripped:
        value = stripped
    quoted = _QUOTED_RE.match(value)
    if quoted and quoted.group("prefix").lower() in ("", "r", "b", "u",
                                                      "rb", "br", "f",
                                                      "fr", "rf"):
        inner = quoted.group("inner").strip()
        if "f" in quoted.group("prefix").lower() and "{" in inner:
            return False  # f-string expression, not a literal
        return bool(inner) and inner.lower() not in _PASSWORD_NON_LITERALS \
            and not _INTERPOLATION_RE.match(inner)
    if value.lower() in _PASSWORD_NON_LITERALS:
        return False
    if _INTERPOLATION_RE.match(value):
        return False  # $VAR, ${VAR}, {{ var }}, <placeholder>, %(var)s
    if config_context:
        # In config files there are no variable references: a bare word,
        # a dotted word or a call-shaped value is the literal password.
        return True
    if _CALL_OR_SUBSCRIPT_RE.match(value):
        return False  # get_password(), form["password"], os.environ["PW"]
    if _ATTRIBUTE_RE.match(value):
        return False  # self.password, config.password
    if op == ":":
        # Annotation (`password: str`) passes; any other colon value is
        # the YAML form and blocks, bare words included.
        return not _TYPE_NAME_RE.match(value)
    # Code context: a pure identifier after `=` is a variable reference
    # (`password = user_password`). Identifiers containing digits and
    # every value mixing in symbols are literals.
    return not _IDENTIFIER_RE.match(value)


def _password_hits(line: str, lineno: int, source: str,
                   spans: list[tuple[int, int]]) -> list[SecretHit]:
    hits = []
    for match in _PASSWORD_RE.finditer(line):
        op = match.group("op") or "="
        # Env-style `PASSWORD=<value>` (upper-case key, no spaces) is a
        # config line even when no filename is known.
        env_style = op == "=" and not match.group("before") \
            and not match.group("after") and match.group("key").isupper()
        config_context = env_style or _is_config_source(source)
        if not _is_literal_password(op, match.group("value"),
                                    config_context=config_context):
            continue
        start, end = match.span()
        if any(start < s_end and s_start < end for s_start, s_end in spans):
            continue
        spans.append((start, end))
        hits.append(SecretHit(kind="password_assignment", line=lineno,
                              excerpt=_redact(match.group(0)),
                              source=source,
                              fingerprint=_fingerprint(
                                  "password_assignment", match.group(0))))
    return hits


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


_HUNK_HEADER_RE = re.compile(
    r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def scan_secrets(text: str, source: str = "", entropy: bool = False,
                 entropy_threshold: float = DEFAULT_ENTROPY_THRESHOLD,
                 added_only: bool = False) -> list[SecretHit]:
    """Return every likely-secret hit. Empty list means clean.

    Lines carrying an inline allowlist comment (``# cmk:allow``,
    ``// cmk:allow``, …) are skipped (test fixtures, documented fake
    examples); the bare marker in prose does not skip. Overlapping matches on the
    same span are reported once, under the first matching pattern. With
    ``entropy=True``, long high-entropy strings are also reported as
    ``high_entropy_string`` (opt-in: more coverage, more false positives).

    When ``source`` is empty but the text is a diff, the file named by
    each ``diff --git`` / ``+++`` header becomes the source for the lines
    that follow, so a hunk touching a config file gets config-context
    password rules (and hits name the real file) even via stdin/prompts.

    With ``added_only=True`` the text is treated as a unified diff and
    only added (``+``) lines are scanned, reported at their line number
    in the new file. Removed and context lines are ignored, so a commit
    that *deletes* a leaked secret is not blocked by the very line it
    removes — the mode ``cmk scan --staged`` (pre-commit) uses. Prompt
    building keeps the default whole-text scan: a secret anywhere in a
    pasted diff would still leak into the prompt.
    """
    hits: list[SecretHit] = []
    current_source = source
    in_hunk = False
    new_lineno = 0
    old_remaining = new_remaining = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        if line.startswith("diff --git "):
            in_hunk = False
            if not source:
                current_source = _diff_git_path(line)
        elif not in_hunk and line.startswith("+++ "):
            if not source:
                header = _header_path(line)
                if header and header != "/dev/null":
                    current_source = header
        if added_only:
            hunk = _HUNK_HEADER_RE.match(line)
            if hunk:
                in_hunk = True
                # Counts default to 1 when omitted; tracking them is
                # what tells a following file's ---/+++ headers apart
                # from hunk content in plain `diff -u` output.
                old_remaining = int(hunk.group(1) or 1)
                new_lineno = int(hunk.group(2))
                new_remaining = int(hunk.group(3) or 1)
                continue
            if not in_hunk:
                continue  # headers/metadata carry no added content
            if line.startswith("+"):
                # Inside a hunk every '+' line is content, even one
                # whose text itself starts with '++'.
                line = line[1:]
                lineno = new_lineno
                new_lineno += 1
                new_remaining -= 1
            elif line.startswith("-"):
                old_remaining -= 1
                if old_remaining <= 0 and new_remaining <= 0:
                    in_hunk = False
                continue  # removed line: deleting a secret must pass
            elif line.startswith("\\"):
                continue  # "\ No newline at end of file"
            else:
                new_lineno += 1  # context line (or blank context)
                old_remaining -= 1
                new_remaining -= 1
                if old_remaining <= 0 and new_remaining <= 0:
                    in_hunk = False
                continue
            if old_remaining <= 0 and new_remaining <= 0:
                in_hunk = False
        if _ALLOW_RE.search(line):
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
                                      source=current_source,
                                      fingerprint=_fingerprint(kind, match.group(0))))
        # After the specific patterns, so a known token inside a password
        # assignment is reported under its own kind, not the generic one.
        hits.extend(_password_hits(line, lineno, current_source, spans))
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
                        excerpt=_redact(token), source=current_source,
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


def apply_baseline(hits: list[SecretHit], baseline: dict,
                   ignore_source: bool = False) -> list[SecretHit]:
    """Drop hits recorded in a baseline document; keep everything new.

    With ``ignore_source``, hits match on (kind, fingerprint) alone. Prompt
    builders use that: a baseline recorded by scanning a diff *file* must
    still suppress the same hit when the diff arrives via stdin
    (``git diff | cmk review --baseline baseline.json``), where the source
    is empty.
    """
    if ignore_source:
        known = {(entry.get("kind", ""), entry.get("fingerprint", ""))
                 for entry in baseline.get("hits", [])}
        return [h for h in hits if (h.kind, h.fingerprint) not in known]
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


def assert_clean(text: str, baseline: dict | None = None) -> None:
    """Fail closed on likely secrets, minus baseline-recorded false positives."""
    hits = scan_secrets(text)
    if baseline:
        hits = apply_baseline(hits, baseline, ignore_source=True)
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


def _unquote_git_path(token: str) -> str:
    """Undo git's C-style quoting of paths with special characters."""
    token = token.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        try:
            return bytes(token[1:-1], "utf-8").decode("unicode_escape")
        except (UnicodeDecodeError, ValueError):
            return token[1:-1]
    return token


def _strip_ab_prefix(path: str) -> str:
    return path[2:] if path.startswith(("a/", "b/")) else path


def _diff_git_path(line: str) -> str:
    """Best-effort new-side path from a ``diff --git a/… b/…`` line.

    Paths may contain spaces or even ``" b/"`` itself, so a naive split
    mis-parses them. When both sides name the same file (the common
    case), the separator is the ``" b/"`` where a-side == b-side. The
    ``+++`` header, when present, overrides this provisional path.
    """
    rest = line.removeprefix("diff --git ").strip()
    if rest.startswith('"'):
        # Quoted paths: "a/my file.py" "b/my file.py"
        tokens = re.findall(r'"(?:[^"\\]|\\.)*"', rest)
        if tokens:
            return _strip_ab_prefix(_unquote_git_path(tokens[-1]))
    candidates = [m.start() for m in re.finditer(r" b/", rest)]
    for idx in candidates:
        if rest.startswith("a/") and rest[2:idx] == rest[idx + 3:]:
            return rest[idx + 3:]
    if candidates:
        return rest[candidates[0] + 3:]
    return _strip_ab_prefix(rest)


def _header_path(line: str) -> str:
    """Path from a ``--- a/…`` / ``+++ b/…`` header (tab timestamp dropped)."""
    rest = line[4:].split("\t", 1)[0].strip()
    return _strip_ab_prefix(_unquote_git_path(rest))


def _parse_diff_chunks(diff_text: str) -> list[tuple[str, list[str]]]:
    """Split git or plain unified diffs into (path, lines) per file.

    Plain ``diff -u`` output (no ``diff --git`` lines) is recognised by
    its ``---``/``+++`` header pairs. The ``+++`` header is authoritative
    for the new-side path; ``+++ /dev/null`` (deletion) keeps the old
    path. Text that is not a diff at all yields no chunks.
    """
    lines = diff_text.splitlines()
    chunks: list[tuple[str, list[str]]] = []
    path, buf, seen_hunk = "", [], False

    def flush() -> None:
        nonlocal path, buf, seen_hunk
        if buf:
            chunks.append((path, buf))
        path, buf, seen_hunk = "", [], False

    for i, line in enumerate(lines):
        if line.startswith("diff --git "):
            flush()
            path, buf = _diff_git_path(line), [line]
        elif (line.startswith("--- ")
              and i + 1 < len(lines) and lines[i + 1].startswith("+++ ")
              and (not buf or seen_hunk)):
            flush()  # plain unified diff: new file starts here
            old = _header_path(line)
            path, buf = ("" if old == "/dev/null" else old), [line]
        elif line.startswith("--- ") and buf and not seen_hunk:
            old = _header_path(line)
            if not path and old != "/dev/null":
                path = old
            buf.append(line)
        elif line.startswith("+++ ") and buf and not seen_hunk:
            new = _header_path(line)
            if new and new != "/dev/null":
                path = new
            buf.append(line)
        elif buf:
            if line.startswith("@@"):
                seen_hunk = True
            buf.append(line)
    flush()
    return chunks


def summarise_diff(diff_text: str) -> DiffSummary:
    """Summarise a unified diff without needing a git checkout."""
    summary = DiffSummary()
    for path, chunk_lines in _parse_diff_chunks(diff_text):
        change = FileChange(path=path)
        for line in chunk_lines:
            if line.startswith("+") and not line.startswith("+++"):
                change.additions += 1
            elif line.startswith("-") and not line.startswith("---"):
                change.deletions += 1
        summary.files.append(change)
    return summary


def parse_log(log_text: str) -> list[str]:
    """Parse `git log --oneline` output into commit subjects."""
    subjects = []
    for line in log_text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(" ", 1)
        # Only a hex token is a commit hash: "security: rotate tokens"
        # is a subject, not hash "security:" + subject "rotate tokens".
        if len(parts) == 2 and re.fullmatch(r"[0-9a-fA-F]{7,40}", parts[0]):
            subjects.append(parts[1])
        else:
            subjects.append(line)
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
    return [(path, "\n".join(lines))
            for path, lines in _parse_diff_chunks(diff_text)]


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


DEFAULT_MAX_CONVENTIONS_CHARS = 8000


def conventions_section(conventions: str,
                        baseline: dict | None = None,
                        max_chars: int = DEFAULT_MAX_CONVENTIONS_CHARS) -> str:
    """Render repo conventions (e.g. AGENTS.md) for injection into a prompt.

    The conventions text is secret-scanned like everything else (in full,
    before truncation): an AGENTS.md that accidentally contains a
    credential must not leak into the prompt either. Text over
    ``max_chars`` is cut at a line boundary with an explicit marker, so a
    huge AGENTS.md cannot crowd out the diff itself.
    """
    text = conventions.strip()
    if not text:
        return ""
    assert_clean(conventions, baseline)
    if max_chars > 0 and len(text) > max_chars:
        cut = text[:max_chars].rsplit("\n", 1)[0] or text[:max_chars]
        text = (cut + f"\n…[conventions truncated: {len(text) - len(cut)} "
                      f"of {len(text)} chars omitted; raise "
                      "--conventions-max-chars to include more]")
    return (
        "## Repository conventions\n"
        "The repository's own conventions follow. Judge the change against "
        "them, cite the rule when you flag a violation, and do not suggest "
        "anything they forbid.\n\n"
        f"{text}\n\n"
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


def _budget_note(budget: "BudgetResult", max_chars: int) -> str:
    """Truncation/omission warning shared by review and describe prompts."""
    if not budget.degraded:
        return ""
    return (
        f"\n\n> Budget: diff fitted to {max_chars} chars "
        f"(~{estimate_tokens(budget.text)} tokens); "
        f"{len(budget.included)} file(s) in full, "
        f"{len(budget.truncated)} truncated, "
        f"{len(budget.omitted)} omitted and listed at the end. "
        "Flag anything you cannot judge from the included hunks."
    )

def pr_review_prompt(diff_text: str, title: str = "",
                     max_chars: int = DEFAULT_MAX_CHARS,
                     conventions: str = "",
                     baseline: dict | None = None,
                     conventions_max_chars: int = DEFAULT_MAX_CONVENTIONS_CHARS) -> str:
    # Every user-supplied string that lands in the prompt is scanned,
    # including the title — not just the diff body.
    assert_clean(diff_text, baseline)
    assert_clean(title, baseline)
    summary = summarise_diff(diff_text)
    checklist = "\n".join(f"- [ ] {item}" for item in PR_CHECKLIST)
    heading = f"Review this pull request: {title}\n\n" if title else "Review this pull request.\n\n"
    budget = budget_diff(diff_text.strip(), max_chars=max_chars)
    budget_note = _budget_note(budget, max_chars)
    return (
        heading
        + "You are reviewing as a maintainer. Be specific: cite file and line, "
          "separate blocking issues from suggestions, and do not invent code "
          "that is not in the diff.\n\n"
        + conventions_section(conventions, baseline,
                            max_chars=conventions_max_chars)
        + f"## Change summary\n{summary.render()}\n"
        + f"{review_effort(summary).render()}{budget_note}\n\n"
        + f"## Review checklist\n{checklist}\n\n"
        + f"## Diff\n```diff\n{budget.text}\n```\n"
    )


def pr_describe_prompt(diff_text: str, title: str = "",
                       max_chars: int = DEFAULT_MAX_CHARS,
                       conventions: str = "",
                       baseline: dict | None = None,
                       conventions_max_chars: int = DEFAULT_MAX_CONVENTIONS_CHARS) -> str:
    """Prompt asking the agent to draft a PR title/description from a diff."""
    assert_clean(diff_text, baseline)
    assert_clean(title, baseline)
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
        + conventions_section(conventions, baseline,
                            max_chars=conventions_max_chars)
        + f"## Change summary\n{summary.render()}"
        + f"{_budget_note(budget, max_chars)}\n\n"
        + f"## Diff\n```diff\n{budget.text}\n```\n"
    )


# Triage output contract: a real JSON Schema (draft 2020-12), so agent
# output is machine-checkable — `cmk triage --schema` prints it for any
# JSON Schema validator, and `cmk triage --validate-output` checks a
# reply against it with the built-in validator below (no dependencies).
TRIAGE_JSON_SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://github.com/z1620697325/codex-maintainer-kit/triage.schema.json",
    "title": "cmk issue triage output",
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "priority", "component", "severity", "missing_info",
                 "needs_info", "duplicate_of", "suggested_labels",
                 "first_reply_draft", "confidence"],
    "properties": {
        "type": {"type": "string",
                 "enum": ["bug", "feature", "question", "docs", "security"],
                 "description": "Issue category"},
        "priority": {"type": "string", "enum": ["P0", "P1", "P2", "P3"],
                     "description": "P0 = drop everything, P3 = whenever"},
        "component": {"type": "string",
                      "description": "Affected area/module, or 'unknown'"},
        "severity": {"type": "string",
                     "description": "Who is affected and how badly"},
        "missing_info": {"type": "array", "items": {"type": "string"},
                         "description": "Each fact still needed to "
                                        "reproduce/decide"},
        "needs_info": {"type": "boolean",
                       "description": "True if blocked on reporter reply"},
        "duplicate_of": {"type": ["string", "null"],
                         "description": "Issue ref if likely duplicate, "
                                        "else null"},
        "suggested_labels": {"type": "array", "items": {"type": "string"}},
        "first_reply_draft": {"type": "string",
                              "description": "Polite maintainer reply, "
                                             "Markdown"},
        "confidence": {"type": "string",
                       "enum": ["high", "medium", "low"]},
    },
}

# Backwards-compatible alias (pre-0.9 this held a descriptive sketch).
TRIAGE_SCHEMA = TRIAGE_JSON_SCHEMA


def validate_triage_output(data) -> list[str]:
    """Validate a triage reply against TRIAGE_JSON_SCHEMA.

    Returns a list of human-readable errors; empty means valid. This is a
    deliberately small validator for exactly this schema (required keys,
    no extra keys, types, enums, string arrays) — feed the schema itself
    to a full JSON Schema validator if you need one.
    """
    if not isinstance(data, dict):
        return [f"top level must be a JSON object, got {type(data).__name__}"]
    errors: list[str] = []
    props = TRIAGE_JSON_SCHEMA["properties"]
    for key in TRIAGE_JSON_SCHEMA["required"]:
        if key not in data:
            errors.append(f"missing required field: {key}")
    for key in data:
        if key not in props:
            errors.append(f"unexpected field: {key}")
    for key, spec in props.items():
        if key not in data:
            continue
        value = data[key]
        types = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
        type_ok = any(
            (t == "string" and isinstance(value, str))
            or (t == "boolean" and isinstance(value, bool))
            or (t == "array" and isinstance(value, list))
            or (t == "null" and value is None)
            for t in types)
        if not type_ok:
            errors.append(f"{key}: expected {'/'.join(types)}, "
                          f"got {type(value).__name__}")
            continue
        if "enum" in spec and value not in spec["enum"]:
            errors.append(f"{key}: {value!r} not in {spec['enum']}")
        if spec["type"] == "array" and not all(
                isinstance(item, str) for item in value):
            errors.append(f"{key}: every item must be a string")
    return errors


def issue_triage_prompt(issue_text: str,
                        baseline: dict | None = None) -> str:
    assert_clean(issue_text, baseline)
    schema = json.dumps(TRIAGE_JSON_SCHEMA, indent=2)
    return (
        "Triage this GitHub issue as a maintainer.\n\n"
        "Reply with a single JSON object matching this JSON Schema exactly "
        "(no prose outside the JSON). Use `needs_info: true` when you "
        "cannot reproduce or decide without the reporter, list each missing "
        "fact separately, and never suggest closing a security report.\n\n"
        f"## Output schema (JSON Schema)\n```json\n{schema}\n```\n\n"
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
                         current_version: str = "",
                         baseline: dict | None = None) -> str:
    assert_clean(log_text, baseline)
    assert_clean(version, baseline)
    assert_clean(current_version, baseline)
    entries = parse_commits(log_text)
    groups, dropped = group_commits(entries)
    # --version names the release being drafted (the target); only
    # --current-version may seed the next-version arithmetic. Feeding the
    # target in as "current" suggested a version past the target itself.
    bump, suggested = suggest_semver(entries, current_version)
    if suggested:
        semver_note = (f"Suggested next version: {suggested} "
                       f"({bump} bump from {current_version}).\n\n")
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
