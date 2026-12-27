# Development

## Layout

```text
src/
  bot/          Discord integration and event coordination
  engine/       Parsing, judging, scoring, match rules, SQLite
  formatter/    Reusable discord.py message formatter
  config.py     Environment-backed settings
  main.py       python -m src.main entry point
tests/          Unit tests and tests/run.py
docs/
  config.json
  src/          fr-docs Markdown source
  site/         Generated documentation output
```

## Supported Python versions

The test workflow covers Python 3.12, 3.13, 3.14, and 3.15, plus the 3.15 free-threaded build (`3.15t`). The free-threaded job is an explicit compatibility check: dependencies and runtime behavior can still differ from the standard GIL-enabled build.

## Tests

Run all tests:

```bash
python tests/run.py
```

The suite is also compatible with pytest directly.

## Type checking and lint

Basedpyright is configured in `pyproject.toml` with `typeCheckingMode = "basic"`, targeting both `src/` and `tests/`. Ruff handles static lint checks.

Run both locally:

```bash
basedpyright
ruff check src tests
```

## Type annotations

Use explicit annotations for public functions, callbacks, collections, and return values. Prefer concrete domain types such as `GamePlayer`, `Evaluation`, `AttackParse`, and `Mapping[str, float]` over untyped `dict` and `object`.

The engine should stay independent of Discord. Discord message and interaction types belong in the formatter and bot modules.

## Documentation

Markdown source lives in `docs/src/`. Navigation is configured in `docs/config.json`. The existing GitHub Pages workflow builds and deploys the site on pushes to `main`.

Build locally with:

```bash
cd docs && fr-docs build --config config.json
```
