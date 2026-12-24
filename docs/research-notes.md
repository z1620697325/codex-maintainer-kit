# Research notes: neighbouring open-source tools

Surveyed 2026-12-24 to guide small, daily improvements to
codex-maintainer-kit. Ideas below are paraphrased design lessons, not
copied code or text. Our niche stays distinct: deterministic, offline,
zero-dependency prompt building with fail-closed secret scanning — we
never call a model and never write to GitHub ourselves.

## What the neighbours do

### PR review — PR-Agent (Qodo, formerly CodiumAI)
Splits PR help into named tools: `/describe` (title, type, summary, code
walkthrough, labels), `/review` (theme, tests, security, review-effort
score), `/improve` (committable suggestions), `/ask`, and
`/update_changelog`. Lessons: one verb per job beats one mega-prompt;
a review-effort/size signal helps maintainers prioritise; structured
sections (type, labels) make agent output machine-checkable.

### Secret scanning — Gitleaks, TruffleHog, detect-secrets
Gitleaks: regex rules + keyword prefilter + per-rule Shannon-entropy
thresholds, allowlists by path/regex/stopword, inline `gitleaks:allow`
comments, fingerprint ignore files, baselines (a previous report
suppresses known findings), JSON/CSV/JUnit/SARIF output, stdin/dir/git
modes, and decoding of base64/hex-wrapped text. TruffleHog: 800+
per-provider detectors plus optional live verification
(verified/unverified/unknown) — out of scope for us (network), but the
classification vocabulary is useful. detect-secrets: an audited
`.secrets.baseline` committed to the repo and `pragma: allowlist secret`
comments. Lessons: false-positive management (allowlist, baseline,
inline suppression) is what makes a scanner survivable in CI; entropy
works best as a filter on a captured group, not a detector alone;
machine-readable output (JSON/SARIF) unlocks editor and CI integration.

### Release notes — git-cliff, Release Drafter, Release Please
git-cliff parses Conventional Commits (or custom regex parsers) into
ordered groups, flags breaking changes, filters noise types, renders
from a template. Release Drafter groups merged PRs by label and infers
the next version from major/minor/patch labels. Release Please opens a
release PR from conventional commits. Lessons: pre-grouping commits
deterministically before handing them to an agent gives better notes
than asking the agent to group raw subjects; breaking-change markers
(`!`, `BREAKING CHANGE:`) deserve first-class handling; label/type
vocabularies should be configurable, not hardcoded.

### Issue triage — Probot apps, actions/labeler, actions/stale, AI triage designs
Classic bots: request-info (empty/default issues), no-response closing,
path-based PR labelling, two-phase stale marking with exempt labels.
Newer AI triage designs classify component + priority, suggest
good-first-issue/help-wanted, detect duplicates, and escalate only
P0/P1 or low-confidence items to humans, with all mutations validated
against label allowlists. Lessons: triage output should be a fixed
schema (type, priority, component, labels, missing info); duplicate
detection and "needs-info" lifecycle are the highest-value asks;
exempt/security labels must never be auto-closed.

### Agent repo conventions — AGENTS.md
Codex and other agents read `AGENTS.md` (root, then nested, 32 KiB cap)
for build/test commands, repo map and never-rules. Lessons: injecting
the target repo's `AGENTS.md` (or a `--conventions` file) into review
prompts makes agent reviews respect local rules; shipping our own
`AGENTS.md` also helps agents contribute to this repo correctly.

## Next 10 small improvements, ranked by value

1. **`--json` output for `scan`** (inspiration: Gitleaks/TruffleHog
   machine-readable reports). Emit hits as JSON with kind/line/redacted
   excerpt; enables CI annotations and editor integration. Small,
   testable, unlocks several later items.
2. **Inline allowlist comment** (inspiration: `gitleaks:allow`,
   detect-secrets pragma). Lines containing `cmk:allow` are skipped by
   the scanner, documented as "reviewed false positive", with tests.
   Biggest false-positive pain reliever per line of code.
3. **More secret patterns + entropy filter** (inspiration: Gitleaks
   rule catalog). Add Slack/Stripe/npm/PyPI token shapes; apply a
   Shannon-entropy threshold to generic assignments so
   `password = "changeme"` stops firing while random strings still do.
4. **`AGENTS.md` / `--conventions` injection into `review`**
   (inspiration: AGENTS.md convention). Optional file whose contents
   are added as a "Repository conventions" section, size-capped and
   secret-scanned like everything else.
5. **Conventional-commit pre-grouping in `notes`** (inspiration:
   git-cliff). Parse `feat/fix/docs/...` prefixes and `!` breaking
   markers locally; hand the agent pre-grouped commits with breaking
   changes first, unknown subjects in an "Other" group.
6. **Review-effort signal in `review`** (inspiration: PR-Agent
   `/review`). From the diff summary, add a deterministic size/risk
   hint (files touched, lines, test files present or absent) so the
   agent and maintainer can prioritise.
7. **`describe` command: PR description prompt** (inspiration:
   PR-Agent `/describe`). New subcommand building a prompt for title,
   type, summary, walkthrough and suggested labels from a diff —
   reuses existing summary/checklist machinery.
8. **Structured triage schema + duplicate check** (inspiration: AI
   triage designs, Probot request-info). Tighten `triage` prompt to a
   fixed schema (type/priority/component/labels/missing-info/first
   reply) and accept an optional list of open-issue titles to ask for
   likely duplicates.
9. **Baseline file for `scan`** (inspiration: Gitleaks baseline,
   detect-secrets `.secrets.baseline`). `--baseline` reads fingerprints
   (kind + hashed excerpt, never the secret) to suppress known
   findings while still failing on new ones.
10. **SARIF output + pre-commit hook example** (inspiration: Gitleaks
    SARIF, pre-commit ecosystem). `--format sarif` for GitHub code
    scanning upload, plus a documented `.pre-commit-config.yaml`
    snippet in the README so adoption is one copy-paste.

Each item is sized for one daily update: implement, add tests, update
CHANGELOG/README, push. Order may shuffle if a bug or user request
outranks the list.
