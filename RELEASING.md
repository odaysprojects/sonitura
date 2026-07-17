# Releasing Sonitura

Two install channels ship from this repo:

| Channel | Audience | Artifact |
|---|---|---|
| `install.sh` one-liner | developers / terminal users | `~/.sonitura/app` checkout + `sonitura` command |
| `Sonitura.app` DMG | everyone else | menu-bar app, built by `packaging/build.sh` |

## One-time Apple setup (needed for a public DMG)

1. Join the Apple Developer Program ($99/yr) — gives Developer ID certificates
   and notarization access.
2. In Xcode (or developer.apple.com): create a **Developer ID Application**
   certificate; install it in your login keychain. Find its name:
   `security find-identity -v -p codesigning`
3. Store notary credentials once (app-specific password from appleid.apple.com):
   `xcrun notarytool store-credentials sonitura-notary --apple-id you@example.com --team-id TEAMID`

Why no Mac App Store: the sandbox forbids the Accessibility API that dictation
and the screen agent need. Every comparable app (Highlight, Granola, LM Studio…)
ships Developer-ID direct for the same reason.

## Cutting a release

```bash
# 0. sanity
.venv/bin/python main.py --selftest
.venv/bin/python -m memory ingest --dry-run

# 1. bump + tag
echo "0.2.0" > VERSION
git commit -am "release 0.2.0" && git tag v0.2.0

# 2. build, sign, notarize (arm64; build on an Apple Silicon Mac)
export SONITURA_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
export SONITURA_NOTARY_PROFILE=sonitura-notary
bash packaging/build.sh              # → dist/Sonitura-0.2.0-arm64.dmg (stapled)

# 3. publish
git push && git push --tags
gh release create v0.2.0 dist/Sonitura-*.dmg --title "Sonitura 0.2.0" --generate-notes

# 4. landing page: the Download button links to .../releases/latest — nothing to update.
```

Unsigned test builds: run `bash packaging/build.sh` with no env vars; Gatekeeper
will warn, right-click → Open bypasses it locally. Never ship unsigned.

## Post-release checklist

- [ ] DMG opens on a clean machine; drag-install; first-run permission flow works
      (mic prompt is native; Screen Recording/Accessibility/Input Monitoring are
      manual grants in System Settings — the app keeps working read-only until granted).
- [ ] `sonitura setup` / menu-bar "Memory" item completes on a machine with no history.
- [ ] macOS Tahoe note: screen-capture permission re-confirms ~monthly; this is
      OS-wide behavior, not a bug — the FAQ on the landing page covers it.
- [ ] Homebrew cask (once the DMG is signed + notarized and hosted on GitHub
      releases): submit `sonitura` cask to homebrew/cask or a self-hosted tap.

## Known packaging caveats

- **arm64 only**: ctranslate2 (faster-whisper's engine) has no universal2 wheels.
  Intel Macs use the `install.sh` channel.
- The overlay (pointer + status card) is AppKit-native and works in both the
  .app and the terminal edition; tkinter is no longer used or bundled.
- TCC permissions bind to bundle ID + signature: keep the signing identity stable
  across releases or users re-grant everything.
- Sparkle auto-update is the next packaging milestone (see BLUEPRINT M4); until
  then the menu-bar About item links to the releases page.
