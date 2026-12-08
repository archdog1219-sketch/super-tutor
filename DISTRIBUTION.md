# Pre-Distribution Checklist

**Complete these steps before releasing Super Tutor to users.**

---

## 1. Keep Personal / Copyrighted Content Out

- [ ] Run `bash scripts/prepublish-check.sh`; it must end with `READY`
- [ ] Public builds are made by GitHub Actions, without `SUPERTUTOR_PERSONAL_SEED`. Never upload an installer built with
  it: `seed-local/` holds questions you may not redistribute (it stays on your computer and out of git)

---

## 2. Legal & Licensing

- [ ] **LICENSE** — MIT license present (✓ done)
- [ ] **NOTICE** — Attribution for dependencies (✓ done)
- [ ] **PRIVACY.md** — Privacy policy added (✓ done)
- [ ] **SECURITY.md** — Security disclosure policy (✓ done)
- [ ] **Add CONTRIBUTING.md** if accepting contributions

---

## 3. Build Configuration

- [ ] **Version bump** in `pyproject.toml` and `desktop/package.json`
- [ ] **Git tag**: `git tag v1.0.0 && git push origin v1.0.0`
- [ ] **GitHub Actions** builds on tag push:
  - macOS ARM64 (.dmg)
  - macOS x64 (.dmg)
  - Windows x64 (.exe)
- [ ] **SHA256SUMS.txt** generated and attached to release
- [ ] **Build provenance attestation**: `gh attestation verify`

---

## 4. Code Signing (Strongly Recommended)

**Without signing, users see security warnings.**

### macOS
```bash
# 1. Get Apple Developer ID certificate ($99/year)
# 2. Sign the app:
codesign --deep --force --verify --verbose \
  --sign "Developer ID Application: Your Name (TEAM_ID)" \
  --options runtime \
  --entitlements desktop/entitlements.plist \
  "dist/mac-arm64/Super Tutor.app"

# 3. Notarize:
xcrun notarytool submit "Super Tutor.dmg" \
  --apple-id "you@example.com" \
  --team-id "TEAM_ID" \
  --password "app-specific-password" \
  --wait

# 4. Staple:
xcrun stapler staple "Super Tutor.dmg"
```

### Windows
```bash
# 1. Get EV code signing cert (or standard from DigiCert/Sectigo/GlobalSign)
# 2. Sign with signtool:
signtool sign /tr http://timestamp.digicert.com /td sha256 /fd sha256 "Super Tutor Setup.exe"
```

---

## 5. Release Artifacts

Attach to GitHub Release:
- [ ] `Super Tutor-arm64.dmg` (macOS Apple Silicon)
- [ ] `Super Tutor-x64.dmg` (macOS Intel)
- [ ] `Super Tutor Setup.exe` (Windows)
- [ ] `SHA256SUMS.txt` (checksums for all)
- [ ] `build-provenance.json` (from `gh attestation`)

---

## 6. Documentation for Users

- [ ] **README.md** — Quick start, install options, first run
- [ ] **PRIVACY.md** — Linked in README
- [ ] **INSTALL.md** — Detailed install (Homebrew, Scoop, manual)
- [ ] **TROUBLESHOOTING.md** — Common issues (quarantine, port conflicts, etc.)

---

## 7. Testing Before Release

- [ ] Fresh install on clean macOS VM (ARM + Intel)
- [ ] Fresh install on clean Windows VM
- [ ] First-run onboarding works
- [ ] PDF import works (user's own CB exports)
- [ ] AI providers connect (Claude Code, Anthropic, OpenAI, Gemini, Ollama)
- [ ] Desmos loads
- [ ] Offline mode works
- [ ] Data export/import round-trips

---

## 8. Post-Release

- [ ] Announce with changelog
- [ ] Monitor issues for install problems
- [ ] Update Homebrew tap / Scoop bucket if applicable

---

## What NOT to Include

| ❌ Don't Ship | Reason |
|---------------|--------|
| `seed-local/` | Contains copyrighted College Board questions |
| Your personal `secrets.json` | Contains your API keys |
| `dev-data/` | Your personal question bank |
| `.venv/` / `node_modules/` | Build artifacts |

---

## License Compliance Check

Verify all bundled dependencies allow redistribution:
```bash
# Python
pip-licenses --format=plain --no-license-path

# Node
npx license-checker --production --summary
```

All dependencies in `pyproject.toml` and `desktop/package.json` should be MIT/BSD/Apache-2.0 compatible.

---

**Once complete: tag, push, let GitHub Actions build, verify artifacts, create release.**