# Installation Guide

## Install

Download from the [latest release](https://github.com/archdog1219-sketch/super-tutor/releases/latest):

| Computer | File |
|----------|------|
| Mac, Apple Silicon | `Super-Tutor-<version>-mac-arm64.dmg` |
| Mac, Intel | `Super-Tutor-<version>-mac-x64.dmg` |
| Windows | `Super-Tutor-<version>-win-x64.exe` |

The installers are not signed, so your computer warns you the first time.

- **Mac:** drag **Super Tutor** to Applications. If macOS says it "is damaged" or "can't be checked", run this once in
  Terminal, then open it again:
  ```bash
  xattr -dr com.apple.quarantine "/Applications/Super Tutor.app"
  ```
- **Windows:** run the installer. On the SmartScreen warning choose **More info → Run anyway**.

## Run from source

Needs Python 3.12+, Node 22+ and Git.

```bash
git clone https://github.com/archdog1219-sketch/super-tutor.git
cd super-tutor
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e .                 # for OS keychain storage: pip install -e ".[keychain]"
cd web && npm ci && npm run build && cd ..
python -m supertutor
```

Then open http://127.0.0.1:18801.

## Build the Mac app yourself

After the steps above, from the repository folder:

```bash
pip install -c requirements-release.txt -e . pyinstaller
pyinstaller --noconfirm --onedir --name super-tutor-server --distpath desktop/stage/backend --paths . \
  --collect-submodules uvicorn --collect-all pypdfium2 \
  --add-data "supertutor/seed:supertutor/seed" --add-data "supertutor/assets:supertutor/assets" \
  supertutor/__main__.py
python scripts/third_party_licenses.py
cd desktop && npm ci && node scripts/stage.mjs && CSC_IDENTITY_AUTO_DISCOVERY=false npm run dist:mac
```

The installer is written to `desktop/dist/`. For Windows, see `.github/workflows/release.yml`.

## Connect an AI

Pick one in Settings, then use **Test connection**.

- **A subscription you already have:** Claude through the Claude Code app (`npm i -g @anthropic-ai/claude-code`, run
  `claude`, then `/login`), ChatGPT through the Codex app, or Grok through the Grok CLI. These need an account or plan
  with that company.
- **An API key:** Anthropic, OpenAI or Gemini. The provider may charge for use.
- **A helper model (optional):** Ollama on your computer, or Gemini, Groq, NVIDIA, OpenRouter or a server you name.

## Where your data is

| What | Mac | Windows |
|------|-----|---------|
| Database, settings, keys | `~/Library/Application Support/Super Tutor/` | `%APPDATA%\Super Tutor\` |
| Server log | `~/Library/Logs/super-tutor-desktop/` | `%APPDATA%\super-tutor-desktop\logs\` |

## Uninstall

Delete the app (Mac) or use Settings → Apps (Windows). To also erase your data, delete the folders above, and on a Mac
`~/Library/Application Support/super-tutor-desktop/`.

## Check a download (optional)

Compare against `SHA256SUMS.txt` on the release page, or verify the build provenance:

```bash
shasum -a 256 <file>
gh attestation verify <file> --repo archdog1219-sketch/super-tutor
```
