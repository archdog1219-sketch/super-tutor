# Contributing

Thanks for helping. Super Tutor is a local desktop app: a Python server (`supertutor/`), a React interface (`web/`) and an
Electron shell (`desktop/`).

## Set up
```
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
cd web && npm ci && npm test && npm run typecheck
```

## Ground rules
- **Never commit** API keys, personal data, or question banks you do not own. A pre-commit hook (`scripts/check-secrets.sh`)
  blocks the obvious ones. Install it once with `ln -s ../../scripts/check-secrets.sh .git/hooks/pre-commit` (hooks are not part of a clone), or run `./scripts/check-secrets.sh all` yourself.
- **No copyrighted test content.** The College Board, DECA and other publishers' questions are not ours to redistribute.
  Starter questions must be original (`scripts/make_starter.py`).
- **Tests first.** A change to behavior comes with a test that fails without it.
- **Keys stay hidden.** Nothing may send an API key to the web page, a log, a URL, or an error message.
