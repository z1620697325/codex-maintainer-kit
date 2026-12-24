# Contributing

Thanks for helping improve Codex Maintainer Kit.

## Ground rules

- **Zero dependencies.** Standard library only; the kit must stay runnable
  offline with nothing but Python 3.10+.
- **Never call a model, never write to GitHub.** This tool builds prompts
  and checklists locally; the maintainer decides what to paste where.
- **Fail-closed on secrets.** New prompt builders must run the secret scan
  on their input and refuse secret-bearing text.
- **No real credentials in tests or examples.** Use obviously fake values
  (e.g. `"ghp_" + "A" * 36` built at runtime) so the repo itself stays
  scannable.

## Development

```bash
git clone https://github.com/z1620697325/codex-maintainer-kit.git
cd codex-maintainer-kit
python3 -m unittest discover -s tests -v
```

Or run the CLI from the checkout without installing:

```bash
PYTHONPATH=src python3 -m codex_maintainer_kit --help
```

## Making a change

1. Open an issue first for anything larger than a small fix, so the design
   can be agreed before code is written.
2. Keep changes small and focused — one verb/behaviour per pull request.
3. Add or update tests for every behaviour change; the suite must pass on
   Python 3.10–3.12 (CI checks this).
4. Update `README.md` (including sample outputs, which must be real output
   from the current code) and add a `CHANGELOG.md` entry.
5. Use Conventional Commits subjects (`feat:`, `fix:`, `docs:`, …) — the
   release-notes grouping depends on them.

## Reporting bugs

Include the command you ran, the input shape (redact anything sensitive —
never paste a real secret), expected vs actual output, and your Python
version.
