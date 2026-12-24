# Codex Maintainer Kit

A zero-dependency Python CLI that turns everyday maintainer inputs — a git
diff, an issue report, a commit log — into ready-to-paste prompts and
checklists for [Codex](https://openai.com/codex/) (or any coding agent).

Maintainers spend their time reviewing pull requests, triaging issues and
writing release notes. Coding agents are good at all three, but only when the
prompt carries the right context and constraints. This kit builds that
prompt for you, deterministically and offline: it never calls a model itself
and never sends your code anywhere.

It also scans every input for likely secrets **fail-closed**: if a token,
key or password shows up in the diff or issue text, the kit refuses to build
the prompt instead of letting you paste credentials into an agent session.

## Install

Requires Python 3.9+. No third-party dependencies.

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

### PR review prompt

```bash
git diff main...HEAD | cmk review --title "Add retry logic"
```

Produces a maintainer review prompt with a change summary
(files, +/- lines), a review checklist (correctness, tests, security,
compatibility, docs) and the diff itself, fenced and ready to paste into
Codex.

### Issue triage prompt

```bash
cmk triage issue.md
```

Asks the agent for type, severity, missing reproduction info, a first-reply
draft and suggested labels.

### Release notes prompt

```bash
git log --oneline v0.1.0..HEAD | cmk notes --version v0.2.0
```

Groups commits into Added / Changed / Fixed / Removed, rewritten for users,
breaking changes first.

### Secret scan (pre-commit / CI friendly)

```bash
git diff --cached | cmk scan   # exit 0 = clean, exit 2 = likely secret found
```

Detects AWS keys, GitHub tokens, OpenAI keys, private-key blocks, bearer
tokens, password assignments and JWTs. Hits are reported redacted.

## Why fail-closed?

Agent prompts get copied into chats, issues and logs. One pasted credential
can outlive the session. The kit therefore blocks prompt generation on any
likely-secret hit rather than warning and continuing — remove the secret,
rotate it if it was real, then re-run.

## Development

```bash
python3 -m unittest discover -s tests -v
```

CI runs the test suite on Python 3.9–3.12 for every push and pull request.

## Roadmap

- `--json` output for editor/CI integration
- More secret patterns (Slack, Stripe, npm) with allowlist comments
- Optional `AGENTS.md` / repo-conventions injection into review prompts
- Maintainer dashboard: open PR/issue ageing summary prompt

## License

MIT — see [LICENSE](LICENSE).
