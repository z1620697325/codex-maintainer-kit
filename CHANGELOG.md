# Changelog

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
