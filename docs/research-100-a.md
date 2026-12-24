# Research: 100 neighbouring GitHub projects

Surveyed 2026-12-24 via GitHub Search API (`api.github.com/search/repositories`, unauthenticated, rate-limit respecting) plus direct lookups of canonical projects the searches missed. Filtered by stars and recent activity, de-duplicated, forks/archived excluded, balanced across themes. Ideas are paraphrased design lessons; no code or text copied. Our niche stays distinct: deterministic, offline, zero-dependency prompt building with fail-closed secret scanning — we never call a model and never write to GitHub ourselves.

## Theme balance

- PR review: 20
- Secret scanner: 20
- Release notes: 25
- Issue triage: 10
- Agent maintainer: 15
- Conventional / pre-commit: 10

## The 100 projects

| # | Project | Stars | Last push | Theme | What it does | Borrowable idea |
|---|---|---:|---|---|---|---|
| 1 | [The-PR-Agent/pr-agent](https://github.com/The-PR-Agent/pr-agent) | 17234 | 2026-12-23 | PR review | 🚀 PR Agent: The Original Open-Source PR Reviewer. This project is not the Qodo free tier. | review 分工（describe/review/improve）与结构化输出 |
| 2 | [reviewdog/reviewdog](https://github.com/reviewdog/reviewdog) | 9828 | 2026-12-24 | PR review | 🐶 Automated code review tool integrated with any code analysis tools regardless of programming language | review 分工（describe/review/improve）与结构化输出 |
| 3 | [danger/danger-js](https://github.com/danger/danger-js) | 5523 | 2026-12-22 | PR review | ⚠️ Stop saying "you forgot to …" in code review | review 分工（describe/review/improve）与结构化输出 |
| 4 | [sourcery-ai/sourcery](https://github.com/sourcery-ai/sourcery) | 1897 | 2026-11-10 | PR review | Instant AI code reviews | review 分工（describe/review/improve）与结构化输出 |
| 5 | [kodustech/kodus-ai](https://github.com/kodustech/kodus-ai) | 1758 | 2026-12-24 | PR review | Open source, self-hosted AI code review. Bring your own LLM. | 离线/自带模型定位（我们更进一步：不调模型） |
| 6 | [Nikita-Filonov/ai-review](https://github.com/Nikita-Filonov/ai-review) | 623 | 2026-11-21 | PR review | 🚀 AI-powered code review tool for GitHub, GitLab, Bitbucket Cloud, Bitbucket Server, Azure DevOps and Gitea —  | review 分工（describe/review/improve）与结构化输出 |
| 7 | [gwendall/superclaude](https://github.com/gwendall/superclaude) | 324 | 2025-06-25 | PR review | 🚀 Give Claude AI superpowers for GitHub workflows. Transform "fix stuff" commits into professional messages, g | review 分工（describe/review/improve）与结构化输出 |
| 8 | [truongnh1992/gemini-ai-code-reviewer](https://github.com/truongnh1992/gemini-ai-code-reviewer) | 261 | 2026-10-16 | PR review | A GitHub Action that automatically reviews pull requests using Google's Gemini AI. | GitHub Action 接入形态 |
| 9 | [areibman/bottleneck](https://github.com/areibman/bottleneck) | 160 | 2025-12-04 | PR review | Code review for AI native teams. Native Electron app for reviewing pull requests dramatically faster than Gith | review 分工（describe/review/improve）与结构化输出 |
| 10 | [baz-scm/awesome-reviewers](https://github.com/baz-scm/awesome-reviewers) | 157 | 2026-12-06 | PR review | Ready-to-use system prompts for Agentic Code Review. | review 分工（describe/review/improve）与结构化输出 |
| 11 | [review-bench/ReviewBench](https://github.com/review-bench/ReviewBench) | 141 | 2026-12-20 | PR review | ReviewBench is an open, reproducible benchmark for evaluating AI code review systems on real-world pull reques | review 分工（describe/review/improve）与结构化输出 |
| 12 | [BridgLabs/opencodereview](https://github.com/BridgLabs/opencodereview) | 140 | 2026-12-20 | PR review | Source-available AI code review for GitHub pull requests. Runs Claude Code, OpenCode or Codex on your own mach | review 分工（describe/review/improve）与结构化输出 |
| 13 | [d-kavinraja/revora](https://github.com/d-kavinraja/revora) | 140 | 2026-12-23 | PR review | Revora is an open-source, self-hosted AI code review platform. On every pull request, it clones the repo, buil | 离线/自带模型定位（我们更进一步：不调模型） |
| 14 | [devarshishimpi/codra](https://github.com/devarshishimpi/codra) | 131 | 2026-12-23 | PR review | Self-hosted AI code review for GitHub pull requests. | 离线/自带模型定位（我们更进一步：不调模型） |
| 15 | [little-fort/ado-copilot-code-review](https://github.com/little-fort/ado-copilot-code-review) | 126 | 2026-11-07 | PR review | Use GitHub Copilot or Claude Code to get automatic code reviews in your Azure DevOps repos | review 分工（describe/review/improve）与结构化输出 |
| 16 | [Habitat-Thinking/ai-literacy-superpowers](https://github.com/Habitat-Thinking/ai-literacy-superpowers) | 126 | 2026-12-01 | PR review | A set of Claude Code and GitHub Copilot plugins providing the AI Literacy framework's complete development wor | review 分工（describe/review/improve）与结构化输出 |
| 17 | [fiorastudio/buddy](https://github.com/fiorastudio/buddy) | 120 | 2026-12-23 | PR review | A virtual pet companion for your AI — Designed to provide in-context code review feedback with personality. Gr | review 分工（describe/review/improve）与结构化输出 |
| 18 | [rtCamp/action-phpcs-code-review](https://github.com/rtCamp/action-phpcs-code-review) | 116 | 2026-11-25 | PR review | Github Action to perform automated code review on pull requests | GitHub Action 接入形态 |
| 19 | [mikelgarciaurbina/adar](https://github.com/mikelgarciaurbina/adar) | 91 | 2026-12-23 | PR review | Free, open-source Git GUI for macOS, Windows and Linux. Visual commit graph, pull request reviews, Git worktre | review 分工（describe/review/improve）与结构化输出 |
| 20 | [antongulin/robin](https://github.com/antongulin/robin) | 79 | 2026-12-22 | PR review | Free AI code reviews on every pull request. Bring your own key (OpenRouter free tier works), runs in your repo | 离线/自带模型定位（我们更进一步：不调模型） |
| 21 | [aquasecurity/trivy](https://github.com/aquasecurity/trivy) | 41327 | 2026-12-23 | Secret scanner | Find vulnerabilities, misconfigurations, secrets, SBOM in containers, Kubernetes, code repositories, clouds an | 规则目录+误报管理+机器可读报告 |
| 22 | [gitleaks/gitleaks](https://github.com/gitleaks/gitleaks) | 32066 | 2026-12-09 | Secret scanner | Find secrets with Gitleaks 🔑 | 规则目录+误报管理+机器可读报告 |
| 23 | [trufflesecurity/trufflehog](https://github.com/trufflesecurity/trufflehog) | 30313 | 2026-12-23 | Secret scanner | Find, verify, and analyze leaked credentials | 规则目录+误报管理+机器可读报告 |
| 24 | [awslabs/git-secrets](https://github.com/awslabs/git-secrets) | 13470 | 2025-09-17 | Secret scanner | Prevents you from committing secrets and credentials into git repositories | 规则目录+误报管理+机器可读报告 |
| 25 | [Yelp/detect-secrets](https://github.com/Yelp/detect-secrets) | 4698 | 2026-04-02 | Secret scanner | An enterprise friendly way of detecting and preventing secrets in code. | 规则目录+误报管理+机器可读报告 |
| 26 | [edoardottt/cariddi](https://github.com/edoardottt/cariddi) | 3985 | 2026-12-03 | Secret scanner | Take a list of domains, crawl urls and scan for endpoints, secrets, api keys, file extensions, tokens and more | 规则目录+误报管理+机器可读报告 |
| 27 | [GitGuardian/ggshield](https://github.com/GitGuardian/ggshield) | 2033 | 2026-12-23 | Secret scanner | Detect and validate 500+ types of hardcoded secrets with advanced checks. Use it as a pre-commit hook, GitHub  | pre-commit 一键接入示例 |
| 28 | [openqodex/openqodex](https://github.com/openqodex/openqodex) | 1684 | 2026-12-23 | Secret scanner | Open source AI code review (Apache 2.0), an alternative to CodeRabbit and Greptile. Choose your review model o | GitHub Action 接入形态 |
| 29 | [erkamyaman/safe-anything](https://github.com/erkamyaman/safe-anything) | 1349 | 2026-12-22 | Secret scanner | Find the holes before someone else does. A security reviewer for your code and your AI agent: 110 rules · 9 la | 安全专项 review 清单 |
| 30 | [mongodb/kingfisher](https://github.com/mongodb/kingfisher) | 1342 | 2026-12-22 | Secret scanner | Detect secrets. Validate them live. Map blast radius. Revoke fast. Run the CLI or embed in Rust, Python, or No | 规则目录+误报管理+机器可读报告 |
| 31 | [secfoo-com/secfoo](https://github.com/secfoo-com/secfoo) | 1114 | 2026-12-24 | Secret scanner | The open-source cybersecurity digital worker: an AI security engineer for developers, citizen developers and s | SARIF/机器可读输出进 CI |
| 32 | [Pantheon-Security/medusa](https://github.com/Pantheon-Security/medusa) | 1036 | 2026-08-10 | Secret scanner | AI-first security scanner. NEW in v2026.7: Claude Code compromise detection — vet .claude/ hooks, permissions  | 规则目录+误报管理+机器可读报告 |
| 33 | [awarexone/AXguard](https://github.com/awarexone/AXguard) | 987 | 2026-11-02 | Secret scanner | Open-source AI security tool to scan and fix vulnerabilities in your vibe-coded projects before you ship. AXgu | 规则目录+误报管理+机器可读报告 |
| 34 | [MaxHu-xuan/chat-archive-guard](https://github.com/MaxHu-xuan/chat-archive-guard) | 983 | 2026-11-02 | Secret scanner | Audit AI chat exports locally before sharing or migration. Find possible secrets, personal-data patterns, brok | 规则目录+误报管理+机器可读报告 |
| 35 | [duriantaco/skylos](https://github.com/duriantaco/skylos) | 967 | 2026-12-24 | Secret scanner | Free, open-source (Apache-2.0) CLI and PR gate that checks what AI coding agents changed before merge: deleted | 规则目录+误报管理+机器可读报告 |
| 36 | [sgasser/pasteguard](https://github.com/sgasser/pasteguard) | 866 | 2026-12-21 | Secret scanner | AI gets the context. Not your private data. Local-first privacy proxy for browser chat, AI APIs, and coding ag | 规则目录+误报管理+机器可读报告 |
| 37 | [Aletheore/Aletheore](https://github.com/Aletheore/Aletheore) | 766 | 2026-12-24 | Secret scanner | Open-source code intelligence for AI agents and PR review. Scans a repo into evidence-backed context: dependen | GitHub Action 接入形态 |
| 38 | [gitleaks/gitleaks-action](https://github.com/gitleaks/gitleaks-action) | 701 | 2026-12-21 | Secret scanner | Protect your secrets using Gitleaks-Action | 规则目录+误报管理+机器可读报告 |
| 39 | [trufflesecurity/force-push-scanner](https://github.com/trufflesecurity/force-push-scanner) | 493 | 2025-07-03 | Secret scanner | Scan for secrets in dangling commits on GitHub using GH Archive data. | 规则目录+误报管理+机器可读报告 |
| 40 | [jasonzhang06-source/sharelint](https://github.com/jasonzhang06-source/sharelint) | 394 | 2026-11-01 | Secret scanner | Local privacy preflight for files, folders, and archives—catch secrets, PII, metadata, and hidden document con | 规则目录+误报管理+机器可读报告 |
| 41 | [semantic-release/semantic-release](https://github.com/semantic-release/semantic-release) | 24243 | 2026-12-23 | Release notes | 📦🚀 Fully automated version management and package publishing | 确定性预分组后再让 agent 改写 |
| 42 | [changesets/changesets](https://github.com/changesets/changesets) | 12638 | 2026-12-21 | Release notes | 🦋 A tool to manage versioning and changelogs with a focus on monorepos | monorepo/scope 分组 |
| 43 | [release-it/release-it](https://github.com/release-it/release-it) | 9087 | 2026-12-18 | Release notes | 🚀 Automate versioning and package publishing | 确定性预分组后再让 agent 改写 |
| 44 | [github-changelog-generator/github-changelog-generator](https://github.com/github-changelog-generator/github-changelog-generator) | 7534 | 2026-12-15 | Release notes | Automatically generate change log from your tags, issues, labels and pull requests on GitHub. | 标签驱动分类（triage/notes 共用词表） |
| 45 | [olivierlacan/keep-a-changelog](https://github.com/olivierlacan/keep-a-changelog) | 6779 | 2026-11-10 | Release notes | If you build software, keep a changelog. | 确定性预分组后再让 agent 改写 |
| 46 | [release-drafter/release-drafter](https://github.com/release-drafter/release-drafter) | 3960 | 2026-12-23 | Release notes | Drafts your next release notes as pull requests are merged into master. | 确定性预分组后再让 agent 改写 |
| 47 | [twisted/towncrier](https://github.com/twisted/towncrier) | 940 | 2026-12-08 | Release notes | Manage the release notes for your project. | 确定性预分组后再让 agent 改写 |
| 48 | [made-in-common/changelogithub](https://github.com/made-in-common/changelogithub) | 933 | 2026-11-24 | Release notes | Generate changelog for GitHub | 确定性预分组后再让 agent 改写 |
| 49 | [miniscruff/changie](https://github.com/miniscruff/changie) | 931 | 2026-12-19 | Release notes | Automated changelog tool for preparing releases with lots of customization options | 可配置模板/分组词表 |
| 50 | [mikepenz/release-changelog-builder-action](https://github.com/mikepenz/release-changelog-builder-action) | 873 | 2026-12-21 | Release notes | A GitHub action that builds your release notes / changelog fast, easy and exactly the way you want. | GitHub Action 接入形态 |
| 51 | [babel/lerna-changelog](https://github.com/babel/lerna-changelog) | 803 | 2026-12-10 | Release notes | :book: PR-based changelog generator with monorepo support | monorepo/scope 分组 |
| 52 | [fabiospampinato/bump](https://github.com/fabiospampinato/bump) | 417 | 2026-07-17 | Release notes | Bump updates the project's version, updates/creates the changelog, makes the bump commit, tags the bump commit | 确定性预分组后再让 agent 改写 |
| 53 | [ossjs/release](https://github.com/ossjs/release) | 382 | 2026-09-15 | Release notes | Minimalistic, opinionated, and predictable release automation tool. | 确定性预分组后再让 agent 改写 |
| 54 | [JonasHiltl/openchangelog](https://github.com/JonasHiltl/openchangelog) | 347 | 2026-08-12 | Release notes | Easy to configure & self hostable Changelog Website | 确定性预分组后再让 agent 改写 |
| 55 | [orhun/git-cliff-action](https://github.com/orhun/git-cliff-action) | 218 | 2026-11-28 | Release notes | GitHub action to generate a changelog based on the Git history | GitHub Action 接入形态 |
| 56 | [pawamoy/git-changelog](https://github.com/pawamoy/git-changelog) | 187 | 2026-12-21 | Release notes | Automatic Changelog generator using Jinja2 templates. | 可配置模板/分组词表 |
| 57 | [antham/chyle](https://github.com/antham/chyle) | 165 | 2026-11-20 | Release notes | Changelog generator : use a git repository and various data sources and publish the result on external service | 确定性预分组后再让 agent 改写 |
| 58 | [nytimes/Chronicler](https://github.com/nytimes/Chronicler) | 161 | 2026-04-11 | Release notes | A better way to write your release notes. | 确定性预分组后再让 agent 改写 |
| 59 | [metcalfc/changelog-generator](https://github.com/metcalfc/changelog-generator) | 149 | 2026-12-17 | Release notes | GitHub Action to generate changelogs, release notes, whatever | GitHub Action 接入形态 |
| 60 | [spring-io/github-changelog-generator](https://github.com/spring-io/github-changelog-generator) | 117 | 2026-04-14 | Release notes | Generates release notes that can be published to GitHub | 确定性预分组后再让 agent 改写 |
| 61 | [rhysd/changelog-from-release](https://github.com/rhysd/changelog-from-release) | 111 | 2025-10-19 | Release notes | Simple changelog generator from GitHub releases | 确定性预分组后再让 agent 改写 |
| 62 | [ffurrer2/extract-release-notes](https://github.com/ffurrer2/extract-release-notes) | 71 | 2026-12-23 | Release notes | A GitHub Action to extract release notes from a "Keep a Changelog" formatted changelog file | GitHub Action 接入形态 |
| 63 | [fastify/releasify](https://github.com/fastify/releasify) | 65 | 2026-12-03 | Release notes | A tool to release in a simpler way your module | 确定性预分组后再让 agent 改写 |
| 64 | [jenkinsci/git-changelog-plugin](https://github.com/jenkinsci/git-changelog-plugin) | 59 | 2026-12-14 | Release notes | Creates a changelog, or release notes, based on Git commits between 2 revisions. | 确定性预分组后再让 agent 改写 |
| 65 | [necoz-oss/changelog-bot](https://github.com/necoz-oss/changelog-bot) | 54 | 2026-12-23 | Release notes | Automatic create changelog with AI. 🤖 It provides CLI and github actions. 🚀  https://www.npmjs.com/package/@ny | GitHub Action 接入形态 |
| 66 | [probot/probot](https://github.com/probot/probot) | 9653 | 2026-12-20 | Issue triage | 🤖 A framework for building GitHub Apps to automate and improve your workflow | 固定 schema 分类+缺失信息追问 |
| 67 | [actions/labeler](https://github.com/actions/labeler) | 2529 | 2026-12-14 | Issue triage | An action for automatically labelling pull requests | 标签驱动分类（triage/notes 共用词表） |
| 68 | [actions/stale](https://github.com/actions/stale) | 1746 | 2026-12-17 | Issue triage | Marks issues and pull requests that have not had recent interaction | stale/needs-info 生命周期与豁免标签 |
| 69 | [kentaro-m/auto-assign](https://github.com/kentaro-m/auto-assign) | 254 | 2026-11-28 | Issue triage | 🤖 A Probot app that adds reviewers to pull requests when pull requests are opened. | 固定 schema 分类+缺失信息追问 |
| 70 | [vercel-labs/issue-graph](https://github.com/vercel-labs/issue-graph) | 231 | 2026-12-22 | Issue triage | Find related issues, competing changes, and unresolved follow-ups before you start work. | 重复/相关 issue 检测 |
| 71 | [probot/unfurl](https://github.com/probot/unfurl) | 114 | 2026-11-07 | Issue triage | a GitHub App built with Probot that unfurls links on Issues and Pull Request discussions | 固定 schema 分类+缺失信息追问 |
| 72 | [probot/adapter-github-actions](https://github.com/probot/adapter-github-actions) | 91 | 2026-12-18 | Issue triage | :electric_plug: An adapter that takes a Probot app and makes it compatible with GitHub Actions | GitHub Action 接入形态 |
| 73 | [openfabriq/openfabriq](https://github.com/openfabriq/openfabriq) | 63 | 2026-12-23 | Issue triage | Your AI software factory, as code: agents that triage, implement, review and fix your GitHub repository, descr | 固定 schema 分类+缺失信息追问 |
| 74 | [sanitizers/octomachinery](https://github.com/sanitizers/octomachinery) | 59 | 2026-11-14 | Issue triage | 🤖 Invisible engine driving octobot machines. Simple, yet powerful. [DEMO BOT @ https://github.com/sanitizers/c | 固定 schema 分类+缺失信息追问 |
| 75 | [bradshjg/flask-githubapp](https://github.com/bradshjg/flask-githubapp) | 56 | 2026-05-25 | Issue triage | Flask extension for rapid Github app development in Python,  in the spirit of probot (https://probot.github.io | 固定 schema 分类+缺失信息追问 |
| 76 | [anthropics/claude-code-security-review](https://github.com/anthropics/claude-code-security-review) | 7449 | 2026-12-22 | Agent maintainer | An AI-powered security review GitHub Action using Claude to analyze code changes for security vulnerabilities. | 安全专项 review 清单 |
| 77 | [EricTechPro/super-board](https://github.com/EricTechPro/super-board) | 955 | 2026-10-29 | Agent maintainer | Autonomous GitHub Project build → QA → review loop for Claude Code. One-line install. | 仓库规范/上下文打包进提示 |
| 78 | [rajucs/shiporix-ai-engineering-toolkit](https://github.com/rajucs/shiporix-ai-engineering-toolkit) | 757 | 2026-12-21 | Agent maintainer | Shiporix: an open-source AI engineering toolkit with verified AI coding tool data, reusable prompts, agentic w | AGENTS.md/skill 规范注入提示 |
| 79 | [mxyhi/ok-skills](https://github.com/mxyhi/ok-skills) | 521 | 2026-12-22 | Agent maintainer | Curated AI coding agent skills and AGENTS.md playbooks for Codex, Claude Code, Cursor, OpenClaw, and other SKI | AGENTS.md/skill 规范注入提示 |
| 80 | [Community-Access/accessibility-agents](https://github.com/Community-Access/accessibility-agents) | 480 | 2026-12-23 | Agent maintainer | WCAG 2.2 AA accessibility review for AI coding tools: Agent Skills, an edit gate and accessibility scanners fo | AGENTS.md/skill 规范注入提示 |
| 81 | [modulestf/modulestf](https://github.com/modulestf/modulestf) | 394 | 2026-12-08 | Agent maintainer | Agent skills for Claude Code and Codex that review, change and create reusable Terraform modules by the rules  | AGENTS.md/skill 规范注入提示 |
| 82 | [finna/Finn-loop](https://github.com/finna/Finn-loop) | 328 | 2026-07-23 | Agent maintainer | The Finn-loop: a 3-skill AI software factory for Claude Code — spec, build, review. Humans merge. | 仓库规范/上下文打包进提示 |
| 83 | [reposwarm/reposwarm](https://github.com/reposwarm/reposwarm) | 325 | 2026-12-24 | Agent maintainer | Open-source multi-repo architecture discovery for AI coding agents. Analyze repositories, generate standardize | 仓库规范/上下文打包进提示 |
| 84 | [cbeeswax/karkhana](https://github.com/cbeeswax/karkhana) | 163 | 2026-12-24 | Agent maintainer | Karkhana, the software factory for Claude Code: GitHub issues in, reviewed pull requests out. | 仓库规范/上下文打包进提示 |
| 85 | [hermes-labs-ai/lintlang](https://github.com/hermes-labs-ai/lintlang) | 159 | 2026-12-22 | Agent maintainer | Linter for AI agent instructions, system prompts and MCP tool definitions. Scans AGENTS.md, CLAUDE.md and SKIL | AGENTS.md/skill 规范注入提示 |
| 86 | [taskade/awesome-vibe-coding](https://github.com/taskade/awesome-vibe-coding) | 153 | 2026-12-23 | Agent maintainer | A curated list of vibe-coding tools and resources: build software with AI from plain-language prompts. Maintai | 仓库规范/上下文打包进提示 |
| 87 | [reviu-dev/reviu](https://github.com/reviu-dev/reviu) | 118 | 2026-12-23 | Agent maintainer | The review app for code your agent writes. Native Rust/GPUI desktop app with real Git workflows. | 仓库规范/上下文打包进提示 |
| 88 | [Juror-AI/juror](https://github.com/Juror-AI/juror) | 99 | 2026-10-06 | Agent maintainer | Cheaper and better Greptile alternative runs on your own github actions. | GitHub Action 接入形态 |
| 89 | [Ischca/awesome-agents-md](https://github.com/Ischca/awesome-agents-md) | 97 | 2025-08-20 | Agent maintainer | Curated list of real‑world AGENTS.md files, templates, guides & tools for OpenAI Codex‑based agents. | AGENTS.md/skill 规范注入提示 |
| 90 | [jcesarperez/claude-em](https://github.com/jcesarperez/claude-em) | 96 | 2026-06-14 | Agent maintainer | Turns Claude Code into an Engineering Manager operating system: your team's context plus skills for planning,  | 仓库规范/上下文打包进提示 |
| 91 | [pre-commit/pre-commit](https://github.com/pre-commit/pre-commit) | 15746 | 2026-12-22 | Conventional / pre-commit | A framework for managing and maintaining multi-language pre-commit hooks. | pre-commit 一键接入示例 |
| 92 | [orhun/git-cliff](https://github.com/orhun/git-cliff) | 12507 | 2026-12-05 | Conventional / pre-commit | A highly customizable Changelog Generator that follows Conventional Commit specifications ⛰️ | Conventional Commits 预分组/校验 |
| 93 | [conventional-commits/conventionalcommits.org](https://github.com/conventional-commits/conventionalcommits.org) | 9439 | 2026-03-11 | Conventional / pre-commit | The conventional commits specification | Conventional Commits 预分组/校验 |
| 94 | [conventional-changelog/conventional-changelog](https://github.com/conventional-changelog/conventional-changelog) | 8540 | 2026-12-21 | Conventional / pre-commit | Generate changelogs and release notes from a project's commit messages and metadata. | Conventional Commits 预分组/校验 |
| 95 | [conventional-changelog/standard-version](https://github.com/conventional-changelog/standard-version) | 7985 | 2026-12-16 | Conventional / pre-commit | :trophy: Automate versioning and CHANGELOG generation, with semver.org and conventionalcommits.org | Conventional Commits 预分组/校验 |
| 96 | [googleapis/release-please](https://github.com/googleapis/release-please) | 7913 | 2026-12-18 | Conventional / pre-commit | generate release PRs based on the conventionalcommits.org spec | Conventional Commits 预分组/校验 |
| 97 | [commitizen-tools/commitizen](https://github.com/commitizen-tools/commitizen) | 3563 | 2026-12-23 | Conventional / pre-commit | Create committing rules for projects :rocket: auto bump versions :arrow_up: and auto changelog generation :ope | 提交规范校验与本地钩子接入 |
| 98 | [amannn/action-semantic-pull-request](https://github.com/amannn/action-semantic-pull-request) | 1429 | 2026-11-24 | Conventional / pre-commit | A GitHub Action that ensures that your PR title matches the Conventional Commits spec | Conventional Commits 预分组/校验 |
| 99 | [cocogitto/cocogitto](https://github.com/cocogitto/cocogitto) | 1248 | 2026-12-20 | Conventional / pre-commit | The Conventional Commits toolbox | Conventional Commits 预分组/校验 |
| 100 | [alirezanet/Husky.Net](https://github.com/alirezanet/Husky.Net) | 869 | 2026-12-08 | Conventional / pre-commit | Lint your commit messages, run tests, format or analyze code, and perform any other checks automatically when  | 提交规范校验与本地钩子接入 |

## Improvement opportunities Top 20 (by how many of the 100 do it)

Counts are keyword matches over name/description/topics of the 100 above — a popularity signal, not proof of quality.

| Rank | Opportunity | Projects doing it | Fit for cmk |
|---:|---|---:|---|
| 1 | GitHub Action / CI 接入 | 39 | 出 action.yml 示例即可 |
| 2 | AGENTS.md / agent 规范注入 | 29 | --conventions 注入 review |
| 3 | 安全专项审查 | 17 | review 清单加安全专项段 |
| 4 | 插件/扩展生态 | 13 | 暂缓，零依赖优先 |
| 5 | 可配置模板/规则/词表 | 13 | 分组/标签词表可配置 |
| 6 | 离线/自托管/自带模型 | 11 | 我们定位更强，写进 README 对比 |
| 7 | pre-commit 本地钩子 | 9 | README 给配置片段 |
| 8 | Conventional Commits 分组/校验 | 8 | notes 已做，补校验命令 |
| 9 | 版本推断 semver | 7 | notes 建议下一版本号 |
| 10 | 多平台（GitLab/Bitbucket） | 6 | 提示层无关平台，文档说明 |
| 11 | 机器可读输出（JSON/SARIF/报告） | 4 | scan/review 加 --json，小步高价值 |
| 12 | 标签驱动分类 | 3 | triage/notes 共用标签词表 |
| 13 | monorepo/scope 支持 | 2 | notes 按 scope 二级分组 |
| 14 | 重复/相关 issue 检测 | 1 | triage 接受 open issue 标题列表 |
| 15 | stale/needs-info 生命周期 | 1 | triage 提示加生命周期建议 |
| 16 | PR 描述生成 describe | 1 | 新增 describe 子命令 |
| 17 | 误报管理 allowlist/baseline | 0 | cmk:allow 行内白名单优先 |
| 18 | 熵/启发式降误报 | 0 | scan 通用赋值加熵阈值 |
| 19 | review 工作量/风险信号 | 0 | review 加 size/risk 提示 |
| 20 | breaking change 标记 | 0 | notes 已做，review 也标 |

## Takeaway

The crowd converges on: machine-readable output, CI/Action packaging, configurable vocabularies, and false-positive management. None of the 100 occupies our exact niche (offline deterministic prompt building + fail-closed scan, no model call, no GitHub write), so daily updates should steal the packaging lessons (JSON, allowlist, conventions injection, describe) while keeping that niche sharp.

