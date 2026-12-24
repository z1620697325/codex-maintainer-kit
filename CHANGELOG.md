# Changelog

## 0.8.0 — 2026-12-24

- `cmk notes` reads commit bodies: full-log input
  (`git log --pretty=format:'%H%n%s%n%b%x1e'`) surfaces
  `BREAKING CHANGE:` footers under their commits; `--oneline` still works.
- Semver suggestion: breaking → major, `feat` → minor, else patch
  (0.x breaking → minor); `--current-version v0.7.0` prints the exact
  next version in the prompt.
- Review-effort signal: `cmk review` grades the diff 1–5
  (trivial → extra-large, with a time estimate) from files/lines, raised
  when security-sensitive paths (auth, workflows, migrations…) change.

## 0.7.0 — 2026-12-24

- `cmk scan --entropy`: opt-in Shannon-entropy detection of long
  high-entropy strings with no known prefix (`--entropy-threshold`,
  default 4.5 bits/char; pure-hex hashes stay under it).
- Baseline files: `--write-baseline PATH` records current hits by
  fingerprint (hash of kind+match, never the secret); `--baseline PATH`
  suppresses exactly those known false positives, new hits still fail.
- `cmk scan --sarif`: SARIF 2.1.0 report for GitHub code scanning and
  editor integration, with rules, locations and partial fingerprints.

## 0.6.0 — 2026-12-24

- CI fixed: Python 3.9 dropped (matrix 3.10–3.12, `fail-fast: false`);
  `requires-python` is now `>=3.10`.
- `--conventions [PATH]` for `cmk review` / `cmk describe`: injects repo
  conventions (default `./AGENTS.md`) into the prompt so the agent judges
  against your rules; the conventions text is secret-scanned too.
- GitHub Action example (`examples/github-action.yml`): scans the PR diff
  and uploads a review prompt artifact — no model call, no API key.
- `.pre-commit-hooks.yaml` ships a `cmk-scan` hook; `cmk scan` now accepts
  multiple files (as pre-commit passes them) and reports the source file
  in text and `--json` output.

## 0.5.0 — 2026-12-24

- New `cmk describe`: PR description prompt from a diff (Conventional
  Commits title, type, summary, walkthrough, testing, risk & rollback,
  labels), with the same diff budgeting as `review`.
- `cmk triage` now embeds a fixed structured output schema (type,
  priority, component, severity, missing_info, needs_info, duplicate_of,
  suggested_labels, first_reply_draft, confidence) and asks for a single
  JSON object; `cmk triage --schema` prints the schema alone.

## 0.4.0 — 2026-12-24

- `cmk review` large-diff budgeting: `--max-chars` (default 30000) /
  `--max-tokens` fit the diff by file priority (source > tests > docs >
  generated/lockfiles); oversized files are truncated with a marker and
  files over budget degrade to a named list with +/- stats — never
  silent loss. The prompt reports the budget and token estimate.

## 0.3.0 — 2026-12-24

- `cmk scan --json`: machine-readable report
  (`{clean, hit_count, hits:[{kind, line, excerpt}]}`), same exit codes.
- Inline allowlist: lines carrying `cmk:allow` are skipped (test
  fixtures / documented fake examples); everything else still scans.
- More secret patterns: GitHub fine-grained PATs, GitLab, Anthropic,
  Google API keys, Slack tokens/webhooks, Stripe, npm, PyPI, Discord
  webhooks, SendGrid. Overlapping matches report once.

## 0.2.0 — 2026-12-24

- README overhaul: real sample output for every subcommand (folded),
  comparison table (offline / zero-dependency / no model call / no API
  key), links to `examples/`, badges, and an FAQ.
- New `CONTRIBUTING.md` and `SECURITY.md`.

## 0.1.1 — 2026-12-24

- `cmk notes` now pre-groups commits by Conventional Commits type
  (Breaking changes / Added / Changed / Fixed / Security / Removed /
  Other, `!` and `BREAKING CHANGE` honoured, merge commits dropped
  with a count) instead of handing the agent a flat list.

## 0.1.0 — 2026-12-24

- Initial release.
- `cmk review`: PR review prompt from a git diff, with change summary and
  maintainer checklist.
- `cmk triage`: issue triage prompt (type, severity, missing info, reply
  draft, labels).
- `cmk notes`: release-notes prompt from `git log --oneline`.
- `cmk scan`: fail-closed secret scan, exit code 2 on any hit; all prompt
  builders refuse secret-bearing input.
- Zero dependencies, Python 3.9+, unittest suite, GitHub Actions CI.
