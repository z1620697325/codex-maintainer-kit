# Changelog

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
