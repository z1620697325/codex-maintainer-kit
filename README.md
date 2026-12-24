# Codex Maintainer Kit

[![CI](https://github.com/z1620697325/codex-maintainer-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/z1620697325/codex-maintainer-kit/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Zero dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](pyproject.toml)

A zero-dependency Python CLI that turns everyday maintainer inputs — a git
diff, an issue report, a commit log — into ready-to-paste prompts and
checklists for [Codex](https://openai.com/codex/) (or any coding agent).

Maintainers spend their time reviewing pull requests, triaging issues and
writing release notes. Coding agents are good at all three, but only when the
prompt carries the right context and constraints. This kit builds that
prompt for you, deterministically and offline: **it never calls a model,
never needs an API key, and never sends your code anywhere.**

It also scans every input for likely secrets **fail-closed**: if a token,
key or password shows up in the diff or issue text, the kit refuses to build
the prompt instead of letting you paste credentials into an agent session.

## How it compares

|  | Codex Maintainer Kit | AI PR-review bots | Secret scanners |
| --- | --- | --- | --- |
| Calls a model | **No — builds the prompt only** | Yes | No |
| Needs an API key | **No** | Yes | No |
| Works fully offline | **Yes** | No | Mostly |
| Dependencies | **None (stdlib only)** | Service / app install | Binary or package |
| Writes to GitHub | **Never** | Comments, labels | CI status |
| Secret scan before prompting | **Built in, fail-closed** | Rarely | n/a |
| Review / describe / triage / notes prompts | **All four** | Review mainly | No |

Use it when you want the agent's help but keep control of what leaves your
machine: you review the generated prompt, then paste it into whichever agent
you already use.

## Install

Requires Python 3.10+. No third-party dependencies.

```bash
git clone https://github.com/z1620697325/codex-maintainer-kit.git
cd codex-maintainer-kit
pip install .
```

Or run it straight from the checkout:

```bash
PYTHONPATH=src python3 -m codex_maintainer_kit --help
```

## Usage

Sample inputs live in [`examples/`](examples/):
[`sample.diff`](examples/sample.diff) and
[`sample-issue.md`](examples/sample-issue.md). Every output below is real —
produced by running the command on those files.

### PR review prompt

```bash
git diff main...HEAD | cmk review --title "Add retry logic"
git diff main...HEAD | cmk review --conventions   # inject ./AGENTS.md rules
# or: cmk review examples/sample.diff --title "Add retry logic"
```

Produces a maintainer review prompt with a change summary
(files, +/- lines), a review checklist (correctness, tests, security,
compatibility, docs), a 1–5 **review-effort** grade from diff scale
(security-sensitive paths raise it) and the diff itself, fenced and ready
to paste into
Codex.

Large diffs are fitted to a budget (default 30,000 chars) instead of being
pasted whole: files are kept by priority — source first, then tests, docs,
and generated/lockfiles last — a single oversized file is cut with an
explicit marker, and files that do not fit are listed at the end with
their +/- stats for separate review. Tune it with `--max-chars N` or
`--max-tokens N` (~4 chars per token).

<details>
<summary>Sample output</summary>

````markdown
Review this pull request: Add retry logic

You are reviewing as a maintainer. Be specific: cite file and line, separate blocking issues from suggestions, and do not invent code that is not in the diff.

## Change summary
1 file(s) changed, +5 / -1
- retry.py (+5 / -1)

## Review checklist
- [ ] Correctness: does the change do what the PR description claims?
- [ ] Tests: are new behaviours covered, and do existing tests still pass?
- [ ] Security: input validation, auth checks, no secrets in code or logs?
- [ ] Compatibility: public API / config / migration impact called out?
- [ ] Docs: README or changelog updated when behaviour changes?

## Diff
```diff
diff --git a/retry.py b/retry.py
--- a/retry.py
+++ b/retry.py
@@ -1,3 +1,5 @@
 def fetch(url):
-    return http_get(url)
+    for attempt in range(3):
+        result = http_get(url)
+        if result.ok:
+            return result
+    raise RuntimeError("fetch failed after 3 attempts")
```
````

</details>

### PR description prompt

```bash
git diff main...HEAD | cmk describe
cmk describe examples/sample.diff
```

Asks the agent to draft the PR itself: Conventional Commits title, type,
summary, per-file walkthrough, testing notes, risk & rollback, labels.
Same diff budget flags as `review`.

<details>
<summary>Sample output</summary>

````markdown
Write a pull request description for this change, as its author.

Return Markdown with exactly these sections:
1. **Title** — one Conventional Commits line (`feat(scope): …`), imperative mood, no trailing period.
2. **Type** — one of: feature / fix / refactor / docs / test / chore, plus `breaking: yes/no`.
3. **Summary** — what changed and why, in 2–4 sentences a reviewer can skim; no file-by-file narration.
4. **Walkthrough** — per-file bullets for the files that matter, skipping generated/lockfiles.
5. **Testing** — what was run and what still needs manual checking; say `not run` rather than inventing results.
6. **Risk & rollback** — blast radius, migration/config impact, and how to revert safely.
7. **Labels** — suggested labels from the type and touched areas.

## Change summary
1 file(s) changed, +5 / -1
- retry.py (+5 / -1)

## Diff
```diff
diff --git a/retry.py b/retry.py
--- a/retry.py
+++ b/retry.py
@@ -1,3 +1,5 @@
 def fetch(url):
-    return http_get(url)
+    for attempt in range(3):
+        result = http_get(url)
+        if result.ok:
+            return result
+    raise RuntimeError("fetch failed after 3 attempts")
```
````

</details>

### Issue triage prompt

```bash
cmk triage examples/sample-issue.md
cmk triage --schema   # print just the output schema as JSON
```

Asks the agent to reply with a single JSON object matching a fixed schema
(type, priority, component, severity, missing info, needs-info flag,
duplicate hint, labels, first-reply draft, confidence) — machine-checkable
output instead of free-form prose.

<details>
<summary>Sample output</summary>

````markdown
Triage this GitHub issue as a maintainer.

Reply with a single JSON object matching this schema exactly (no prose outside the JSON). Use `needs_info: true` when you cannot reproduce or decide without the reporter, list each missing fact separately, and never suggest closing a security report.

## Output schema
```json
{
  "type": "bug | feature | question | docs | security",
  "priority": "P0 | P1 | P2 | P3",
  "component": "string \u2014 affected area/module, or 'unknown'",
  "severity": "string \u2014 who is affected and how badly",
  "missing_info": [
    "string \u2014 each fact still needed to reproduce/decide"
  ],
  "needs_info": "boolean \u2014 true if blocked on reporter reply",
  "duplicate_of": "string \u2014 issue ref if likely duplicate, else null",
  "suggested_labels": [
    "string"
  ],
  "first_reply_draft": "string \u2014 polite maintainer reply, Markdown",
  "confidence": "high | medium | low"
}
```

## Issue
Title: CLI crashes when config file is empty

Steps: create an empty config.toml, run `app start`.
Expected: defaults are used. Actual: traceback, exit code 1.
Version: 0.4.2, Python 3.11, Linux.
````

</details>

### Release notes prompt

Feed it a full log so bodies and `BREAKING CHANGE:` footers are read
(`git log --pretty=format:'%H%n%s%n%b%x1e'`), or plain `--oneline`.
With `--current-version` it also suggests the next semver
(breaking → major, `feat` → minor, else patch; 0.x breaking → minor).


```bash
git log --oneline v0.1.0..HEAD | cmk notes --version v0.2.0
```

Pre-groups commits by Conventional Commits type — Breaking changes first,
then Added / Changed / Fixed / Security / Removed / Other, with merge
commits dropped as noise — so the agent only rewrites each line for users.

<details>
<summary>Sample output</summary>

```markdown
Draft release notes for v0.2.0.

The commits below are pre-grouped by Conventional Commits type, breaking changes first. Rewrite each line for users (not developers), keep the grouping, call out breaking changes and migration steps first, and drop chore/ci/test noise from Other.

## Commits by group
### Breaking changes (1)
- feat!: drop Python 3.8

### Added (1)
- feat(cli): add scan command

### Fixed (1)
- fix: crash on empty diff

(1 merge commit(s) dropped as noise.)
```

</details>

### Secret scan (pre-commit / CI friendly)

```bash
git diff --cached | cmk scan   # exit 0 = clean, exit 2 = likely secret found
cmk scan examples/sample.diff
cmk scan --json examples/sample.diff   # {"clean": true, "hit_count": 0, "hits": []}
cmk scan --entropy .env.example        # also flag high-entropy strings
cmk scan --sarif src/ > cmk.sarif      # SARIF for GitHub code scanning
cmk scan --write-baseline baseline.json tests/   # record known fixtures
cmk scan --baseline baseline.json tests/         # suppress only those
```

Detects AWS, GitHub (classic + fine-grained), GitLab, OpenAI, Anthropic,
Google, Slack (tokens + webhooks), Stripe, npm, PyPI, Discord webhooks and
SendGrid keys, plus private-key blocks, bearer tokens, password assignments
and JWTs. Hits are reported redacted, and `--json` gives a machine-readable
report for CI/editor integration, and `--sarif` emits SARIF 2.1.0 for
GitHub code scanning. `--entropy` additionally flags long high-entropy
strings with no known prefix (opt-in; pure-hex hashes stay under the
default 4.5 bits/char threshold). Reviewed false positives can be pinned
in a baseline file by fingerprint — the secret itself is never stored —
and `--baseline` then suppresses exactly those hits while new ones fail.

Test fixtures with fake values can opt out per line with an inline
allowlist marker — the rest of the file is still scanned:

```python
FIXTURE_TOKEN = "ghp_…"  # cmk:allow
```

<details>
<summary>Sample output</summary>

```text
$ cmk scan examples/sample.diff
clean: no likely secrets found

$ echo "ghp_…" | cmk scan ; echo "exit=$?"
SECRET github_token line 1: ghp_…[redacted]
exit=2
```

</details>

## Why fail-closed?

Agent prompts get copied into chats, issues and logs. One pasted credential
can outlive the session. The kit therefore blocks prompt generation on any
likely-secret hit rather than warning and continuing — remove the secret,
rotate it if it was real, then re-run.

## FAQ

**Does it call OpenAI / Codex for me?**
No. It only builds prompts locally. You paste them into Codex, Claude, or
any other agent yourself.

**Does it need an API key or network access?**
No. Zero dependencies, Python standard library only, fully offline.

**Which agents does it work with?**
Anything that accepts a pasted prompt. The prompts are plain Markdown with
no vendor-specific syntax.

**What if the secret scan false-positives on a test fixture?**
Add the inline marker `cmk:allow` to that line; only that line is skipped.
Use it sparingly — an allowed line is never checked again.

**Can I use it in CI?**
Yes — `cmk scan` exits `2` on a hit and `0` when clean. A ready-made
workflow lives in [`examples/github-action.yml`](examples/github-action.yml)
(scans the PR diff, uploads a review prompt as an artifact), and the repo
ships [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) so
[pre-commit](https://pre-commit.com) users can add the `cmk-scan` hook.

**How is this different from a PR-review bot?**
Bots post comments and need repo access plus a model key. This kit never
touches GitHub and never calls a model; it prepares a better prompt and
leaves every decision with the maintainer.

## Development

```bash
python3 -m unittest discover -s tests -v
```

CI runs the test suite on Python 3.10–3.12 for every push and pull request.
See [CONTRIBUTING.md](CONTRIBUTING.md) for how to propose changes and
[SECURITY.md](SECURITY.md) for reporting security issues. Design notes from
surveying neighbouring tools live in
[`docs/research-notes.md`](docs/research-notes.md).

## Roadmap

- Maintainer dashboard: open PR/issue ageing summary prompt

## License

MIT — see [LICENSE](LICENSE).
