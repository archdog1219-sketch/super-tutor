# Publishing plan: from private fork to a public SAT study app

Status: draft for discussion. Nothing here has been done yet except the three design mockups in `design/mockups/`.

## Goal
A public GitHub repository anyone can clone or install to study for the SAT with an AI tutor, that works with the AI
service the student already has, and that is clearly its own project, not a DeepTutor skin.

## 1. Separating from DeepTutor
Facts: DeepTutor is Apache-2.0. We may fork, change, rename and publish, provided we keep its LICENSE, keep copyright
notices on any files we reuse, state that we changed them, and do not use its name or logo to suggest endorsement.

Today the repo is the whole DeepTutor tree (hundreds of modules, 270+ web test files) with our study app on top, and
the shipped app hides what it doesn't use. That is the thing to fix before publishing.

Options:
- **A. Trim the fork.** Delete unused DeepTutor modules, rename the `deeptutor` package. Fast, but the leftovers are hard
  to be sure about and the history is still DeepTutor's.
- **B. Clean extraction (recommended).** New repository containing only: our study logic (`sat/`), a small LLM layer,
  a thin API, our UI components and the desktop shell. Reuse DeepTutor code only where we need it, with attribution.
  More work up front (about 2 to 3 days), far smaller and clearer afterwards, and the history starts clean (no personal data).

## 2. Name, logo, UI
Three directions are mocked up (Slope, Dry Run, Lamplight). Pick one or mix. Before committing to a name: search
GitHub and the app stores, and check it isn't a trademark. "SAT" is the College Board's mark, so keep it out of the
product name and describe the app as "for SAT prep" with a "not affiliated with the College Board" line.

## 3. Many LLMs
Today `sat/llm.py` is built around Claude Code (the signed-in CLI) and Anthropic model names. Plan:
- Replace model names with three tiers: **fast** (explanations, hints), **balanced** (tutor chat, quizzes), **deep**
  (study plan, long PDFs), each mapped to a provider and model in Settings.
- Providers behind one interface: Claude Code (subscription), Anthropic API, OpenAI, Google Gemini, OpenRouter, and any
  OpenAI-compatible local server (Ollama, LM Studio) so a student can use it free and offline.
- Keep the guardrails that already exist: ask before using the expensive tier, show usage, cache explanations,
  fake mode for tests.
- Verify that prompts and JSON outputs work on at least three providers before release (JSON repair and retries).

## 4. Reaching more students
- Windows and Linux builds next to macOS (the shell is already cross-platform; only macOS is built today).
- A no-install option: `pip install` plus a local web page, or a Docker command.
- First-run path for students with no AI subscription: local model or a free API tier, with plain instructions.
- Keyboard and screen-reader support, visible focus, light and dark, reduced motion (the mockups already follow these).
- Language: English first; leave strings in one place so translations can come later.

## 5. Content and legal
- Ship no College Board questions. The importer reads PDFs the student already has; include a handful of original
  practice questions so the app is usable on first launch.
- Remove anything personal from the repository and its history (Compass link, student id, local paths, backups).
- Add LICENSE (ours), NOTICE (DeepTutor attribution), CONTRIBUTING, SECURITY, a privacy note ("everything stays on your
  computer; prompts go to the AI service you choose").

## 6. Order of work (about five days)
1. Choose the design and name; draw the logo; settle the colors and type.
2. Build the LLM layer and Settings screen; test on three providers.
3. Extract to the new repository; rename packages; delete everything unused; clean history.
4. Restyle the UI to the chosen design; accessibility pass; sample questions.
5. Windows and Linux builds, CI (tests, lint, build), README with screenshots, tag a release, publish.

## Decisions needed from Archer
- Which design direction, and the name.
- Approach B (clean extraction) or A (trim).
- Which providers matter most for launch.
- Whether the repo is under your GitHub account or an organization, and which license for our own code (MIT or Apache-2.0).
