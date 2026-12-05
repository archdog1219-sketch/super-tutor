# Security and privacy

## What stays on your computer
- Your question bank, answers, history and settings are stored in one folder on your own computer (see `supertutor/paths.py`).
- Super Tutor has no accounts and no server of its own. It only contacts:
  - the AI service **you** choose (Claude through the Claude Code app, ChatGPT through the Codex app, Grok through the
    Grok CLI, or an Anthropic, OpenAI or Gemini API key), which receives your questions and messages. The Grok CLI only
    accepts the conversation as a command-line argument, so other accounts on the same computer could see it in the
    process list while it runs; the other apps receive it privately;
  - any free or local **helper** model you add in Settings (Ollama on this computer, Gemini, Groq, NVIDIA, OpenRouter or a
    server you name), which receives hints and short explanations;
  - **desmos.com**, to load the graphing calculator (only if you add a Desmos key);
  - **youtube.com**, only when you import a video's captions on the Tutor brain page.

## API keys
- Keys are written to `secrets.json` in the data folder, readable only by your user (permissions `0600`). That file is
  **not encrypted**. You can use an environment variable (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`) instead.
  If you run from source with the optional `[keychain]` extra installed, AI service keys go to your operating system's
  keychain instead. The installers don't include it: an unsigned app that is rebuilt or updated makes the keychain ask
  for permission again, which would stall the app.
- AI service and helper keys are never sent back to the web page, never written to logs, never placed in a URL, and are
  scrubbed from error messages. A helper's key is only ever sent to that helper's own server, and only over https (or to a
  server on this computer).
- The Desmos key is different: Desmos issues it as a page key that their calculator script loads in the page's address, so
  the calculator page receives it. It runs in a sandboxed frame of its own.
- Claude through your subscription uses the Claude Code app you already signed in to. Super Tutor never sees your login.

## The local server
- It listens on `127.0.0.1` only, refuses requests that name any other host (DNS rebinding), refuses changes that come
  from any web page other than the app's own, and can't be framed by another site, so a website you visit cannot change
  your settings or read your data.

## The desktop app
- The window is sandboxed with context isolation, cannot navigate away from the app, opens outside links (https only) in
  your browser, has no developer tools, and its Electron "run as Node" and inspector switches are turned off.
- Installers are built on clean GitHub machines from a tagged commit. Each release lists SHA-256 checksums
  (`SHA256SUMS.txt`) and a build provenance attestation: `gh attestation verify <file> --repo <owner>/super-tutor`.
- They are not signed or notarized, so macOS and Windows will warn the first time you open them.

## Reporting a problem
Please open a private security advisory on GitHub rather than a public issue if you find a way to read someone's keys or data.
