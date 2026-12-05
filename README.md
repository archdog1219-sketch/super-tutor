# Super Tutor

A private study app for the digital SAT, with an AI tutor that works with **Claude, ChatGPT or Gemini**. It runs on your
own computer (Mac or Windows): no account, no website, nothing hosted.

- **Practice by skill.** A roadmap walks you through each area. A skill is finished when you get 4 of your last 5 right,
  with a checkpoint quiz after every few skills and an area test at the end.
- **Right or wrong, then why.** After each answer you see the result, the official explanation if the question has one,
  and can ask the tutor for an explanation and keep asking follow-up questions. "I don't know" shows the answer and starts
  the explanation for you.
- **Your own questions.** A small original starter set is included. Upload PDFs of questions you own and the app files
  them by skill.
- **Your AI, your key.** Use your Claude subscription (through the Claude Code app), or an API key for Claude, OpenAI or
  Gemini. Keys stay on your computer in a file only you can read. See [SECURITY.md](SECURITY.md).

![Practice](docs/screenshots/practice.png)

![Settings: choose Claude, ChatGPT or Gemini](docs/screenshots/settings.png)

## Run from source
```
pip install -e .                # add ".[keychain]" to keep AI keys in your keychain instead
cd web && npm ci && npm run build && cd ..
python -m supertutor            # then open http://127.0.0.1:18801
```
Desktop app: `cd desktop && npm install && npm run dev`. Installers: push a `v*` tag and download them from the draft release.
They are unsigned, so your operating system will warn the first time you open them.

## Your own preloaded question collection
`python scripts/export-seed.py --db <your bank .db> --out seed-local`, then build with
`SUPERTUTOR_PERSONAL_SEED=../seed-local node desktop/scripts/stage.mjs`. Keep that build to yourself: question banks from
the College Board and other publishers are not yours to redistribute.

Not affiliated with or endorsed by the College Board. "SAT" is a registered trademark of the College Board. See NOTICE.
