# Security and privacy

## What stays on your computer
- Your question bank, answers, history and settings are stored in one folder on your own computer (see `supertutor/paths.py`).
- Super Tutor has no accounts and no server of its own. It sends text to the AI service **you** choose (Claude, ChatGPT/OpenAI or
  Gemini) and nowhere else.

## API keys
- Keys are stored in your operating system's keychain when one is available. Otherwise they are written to a file in the
  data folder that only your user can read (permissions `0600`). That file is **not encrypted**; use the keychain or an
  environment variable (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`) if that matters to you.
- Keys are never sent back to the web page, never written to logs, never placed in a URL, and are scrubbed from error messages.
- Claude through your subscription uses the Claude Code app you already signed in to. Super Tutor never sees your login.

## The local server
- It listens on `127.0.0.1` only, refuses requests that name any other host (DNS rebinding), and refuses changes that
  come from any web page other than the app's own, so a website you visit cannot change your settings or read your data.

## Reporting a problem
Please open a private security advisory on GitHub rather than a public issue if you find a way to read someone's keys or data.
