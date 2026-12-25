# Changelog

## 0.10.0 — 2026-12-25

Workflow integration (staged scanning, modelled on dedicated secret
scanners such as gitleaks):

- New `cmk scan --staged`: runs `git diff --cached` itself (external
  diff drivers/textconv disabled) and scans only added lines,
  reported at their line number in the new file. Removed/context
  lines are ignored, so deleting a leaked secret no longer blocks
  the commit that removes it, and pre-existing content does not
  re-trigger the hook. Missing/failing git fails closed (exit 2),
  never a false "clean". Composes with `--json`/`--sarif`/
  `--baseline`/`--entropy`; cannot combine with file arguments.
- New `cmk scan --added-only`: same added-lines rule for a diff on
  stdin or in a file, for CI PR-diff scans. Prompt commands still
  scan the whole input — a secret anywhere in a pasted diff would
  leak into the prompt.
- The pre-commit hook now runs `cmk scan --staged` with
  `pass_filenames: false` (previously it scanned whole staged
  files); example pin updated to `rev: v0.10.0`. The GitHub Action
  example scans with `--added-only`.

## 0.9.1 — 2026-12-24

Security fix (password false negatives):

- `password_assignment` no longer waves through unquoted values just
  because they contain a special character. Only explicit
  reference/expression shapes pass (calls, subscripts, attributes,
  `$VAR`/`${VAR}`/`{{ var }}`/`<placeholder>` interpolation, type
  annotations, `None`/empty); unquoted values mixing letters, digits
  and symbols — the shape real `.env`/YAML passwords take — block.
- Bare-word values are context-aware: in config context (`.env`, YAML,
  INI, TOML, properties/cfg/conf sources, the YAML colon form,
  env-style upper-case assignments, or a diff hunk touching a config
  file) they are literals and block; in code a bare identifier after
  `=` remains a variable reference. Compound keys such as
  `DB_PASSWORD` are now matched too.
- Diff input without a filename (stdin/prompts) now tracks each hunk's
  file from its `diff --git`/`+++` header, so config hunks get config
  rules and hits name the real file.
- First release tag: the pre-commit example now pins `rev: v0.9.1`
  instead of tracking `main`.

## 0.9.0 — 2026-12-24

Review-fix release, part 3 (scan directories, real JSON Schema):

- `cmk scan` accepts directories and scans them recursively
  (`.git`/caches/`node_modules` and binary files skipped), so the
  documented `cmk scan src/` / `cmk scan --sarif src/` /
  `cmk scan --baseline … tests/` examples work as written.
- Triage output contract is now a real JSON Schema (draft 2020-12):
  `cmk triage --schema` prints it, the prompt embeds it, and the new
  `cmk triage --validate-output PATH|-` checks an agent reply against
  it (required fields, types, enums, no extra fields; exit 2 invalid).
  `TRIAGE_SCHEMA` remains as an alias of `TRIAGE_JSON_SCHEMA`.
- Password rule: markdown-wrapped examples (`` `password = None` ``)
  and ellipsis placeholders (`password = "…"`) no longer false-positive;
  the repo now passes its own scan over README/CHANGELOG/src/examples.

## 0.8.2 — 2026-12-24

Review-fix release, part 2 (correctness and docs):

- `cmk notes` semver: `--version` is the target release and is no longer
  fed into the next-version arithmetic as if it were the current
  version. Without `--current-version` only the bump type is suggested.
- `cmk describe` gains `--max-tokens` (parity with `review`) and its
  prompt now carries the same truncation/omission budget warning when
  the diff is degraded.
- `--conventions` injection is size-capped (default 8000 chars,
  `--conventions-max-chars`, 0 = no cap), cut at a line boundary with an
  explicit marker; the full text is still secret-scanned first.
- Diff parsing hardened: paths containing spaces or `" b/"`, renames,
  deletions (`+++ /dev/null`) and plain `diff -u` output (no
  `diff --git` lines) all parse; the `+++` header is authoritative.
- `cmk notes --oneline` parsing: only a hex first token counts as a
  commit hash, so `security: rotate tokens` is no longer truncated.
- Docs: README badge now Python 3.10+ (matching pyproject/CI),
  CONTRIBUTING likewise; `.pre-commit-hooks.yaml` example uses
  `rev: main` with a note that no release tags exist yet.

## 0.8.1 — 2026-12-24

Review-fix release (external code review of v0.8.0):

- `password_assignment` no longer false-positives on non-literals:
  `password = None` / `""`, `password: str` annotations,
  `password = form["password"]` and other references pass; literal
  assignments (`password = "…"`, YAML/JSON forms) still block.
- `cmk:allow` must be a comment (`# cmk:allow`, `// cmk:allow`, …); the
  bare string in prose or code no longer skips the line.
- `--baseline` now works on `review` / `describe` / `triage` / `notes`
  too (matched by kind+fingerprint, so a baseline recorded from a diff
  file suppresses the same hit when the diff arrives via stdin).
- All prompt inputs are scanned, including `--title`, `--version` and
  `--current-version` — previously only the body text was.
- `examples/github-action.yml`: PR title / base ref pass via `env:`
  (no shell interpolation of untrusted text) and the pip install is
  pinned to a full commit SHA placeholder.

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
