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

## Tests

Run all tests:

```bash
python tests/run.py
```

The suite is also compatible with pytest directly.

## Type annotations

Use explicit annotations for public functions, callbacks, collections, and return values. Prefer concrete domain types such as `GamePlayer`, `Evaluation`, `AttackParse`, and `Mapping[str, float]` over untyped `dict` and `object`.

The engine should stay independent of Discord. Discord message and interaction types belong in the formatter and bot modules.

## Documentation

Markdown source lives in `docs/src/`. Navigation is configured in `docs/config.json`. The existing GitHub Pages workflow builds and deploys the site on pushes to `main`.

Build locally with:

```bash
cd docs && fr-docs build --config config.json
```
