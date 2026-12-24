# Security Policy

## Scope

Codex Maintainer Kit runs fully offline, has zero third-party
dependencies, never calls a model, and never sends your code anywhere.
The security-relevant surface is therefore narrow:

- **Secret-scan bypasses** — an input containing a real credential that
  `cmk scan` (or a prompt builder) fails to flag, letting it be pasted
  into an agent session.
- **Redaction leaks** — a scan report or error message that prints more
  of a detected secret than the short redacted excerpt.
- **Unsafe handling of untrusted input** — crashes or code execution
  triggered by a crafted diff, issue text, or commit log.

## Reporting

Please report suspected issues privately via GitHub's
[private vulnerability reporting](https://github.com/z1620697325/codex-maintainer-kit/security/advisories/new)
instead of a public issue. Do **not** include a real credential in your
report — describe the pattern shape or use a revoked/fake value with the
same format.

## Supported versions

Only the latest release is supported; fixes land on `main` and ship in
the next version.

## A note on the scanner

The scan is a fail-closed safety net, not a guarantee: pattern-based
detection cannot catch every credential format. If a real secret was
pasted anywhere — prompt, issue, or commit — rotate it; do not rely on
deletion.
