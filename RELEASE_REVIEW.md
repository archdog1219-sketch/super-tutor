# Release Review Report

Reviewed 2026-12-08, code at `d62b5fc` on `main`. Unfinished tutor tools were moved to branch `wip/tutor-app-tools`.

## Recommendation: NOT READY for public release

Fine to build and use yourself. The course notes question below must be settled before others download it.

## Security: PASS
- Secrets: gitleaks and the repo's pre-publish check found nothing (the 11 trufflehog hits are test function names).
- Network: tested on a running server, a foreign Host gets 421 and a foreign-origin POST gets 403.
- Electron: contextIsolation, sandbox and webSecurity on; nodeIntegration and packaged DevTools off.
- Dependencies: no HIGH or CRITICAL. web 0, Python release pins 0, desktop build tools 11 moderate.

## Legal: FAIL
- License compatibility: PASS. No GPL or LGPL library ships. PyInstaller is GPL with an exception that allows this use.
  `certifi` is MPL-2.0, which is fine unmodified. The LGPL `sharp` packages in the web lockfile are not in the app.
- License notices: FIXED. The app now carries LICENSE, NOTICE and THIRD_PARTY_LICENSES.txt in `Resources/legal`.
  Five MIT web packages publish no license file and are listed by name and license only.
- Copyrighted content: no College Board records in any commit; only the starter set ships; screenshots show original
  questions. The course notes question below is open.
- Privacy policy: PASS after rewrite. There is no in-app export button; the policy now says to copy the data folder.
- Trademark disclaimer: PASS.

## Publish readiness: PARTLY CHECKED
- Versions: all 0.1.0.
- Tests: 601 backend and 232 frontend pass.
- Source build from a fresh clone: PASS.
- Mac arm64 DMG: built, and its packaged server answers. The app window was not opened or clicked through.
- Intel Mac and Windows installers, checksums, attestation: not checked (they come from GitHub Actions on a tag).
- Documentation: INSTALL.md, PRIVACY.md and DISTRIBUTION.md corrected and committed.

## Blockers
- [ ] Course notes: `supertutor/vault_notes.py` summarizes James Lu's "The 1550 Formula" course through a third
  party's MIT-licensed vault, which may not cover Lu's material. Get permission or remove it.

## Before tagging
- Pick the version (0.1.0 now).
- The repository is private, so a published release is visible only to people with access.
- Use `archdog1219-sketch/super-tutor` in release commands, and do not overwrite the workflow's `SHA256SUMS.txt`.
