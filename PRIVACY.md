# Privacy Policy

Last updated: December 2026

## Summary

Super Tutor runs on your computer. It has no accounts, no analytics, no telemetry and no server of its own, so its
authors receive none of your data.

## What stays on your computer

Your question bank, answers, timing, study plan, tutor chats, notes and settings, in one folder:
`~/Library/Application Support/Super Tutor/` (Mac) or `%APPDATA%\Super Tutor\` (Windows).

## What is sent, and to whom

The app connects only to services you choose to use:

- **Your AI service** (Claude, ChatGPT or Grok through their apps, or an Anthropic, OpenAI or Gemini key). It receives
  your messages, the questions you are working on, and the study data needed to answer. Its own privacy policy applies.
- **A helper model**, if you add one (Ollama, Gemini, Groq, NVIDIA, OpenRouter or a server you name).
- **desmos.com**, to load the graphing calculator, if you add a Desmos key.
- **youtube.com**, when you import a video's captions on the Tutor brain page.

## API keys

Keys are kept in `secrets.json` in the data folder, readable only by your user. That file is not encrypted. See
[SECURITY.md](SECURITY.md) for details.

## Your data

- **Copy or back up:** copy the data folder. The database, `super-tutor.db`, is an ordinary SQLite file.
- **Delete:** delete the data folder. See [INSTALL.md](INSTALL.md#uninstall). What you already sent to an AI service is
  held under that company's policy.

## Questions

The starter questions are original. Question files you import are processed on your computer, except that files the app
cannot read by itself are sent to your AI service to be read. Only import material you have the right to use.

## Changes and contact

Changes are published in this file. For privacy questions, open a GitHub issue; report security problems as described
in [SECURITY.md](SECURITY.md).
