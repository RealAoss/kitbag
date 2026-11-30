# Changelog

## 0.2.0 - 2026-12-01

- Full Arabic interface: a switch between English and العربية in the sidebar.
  Arabic mirrors the layout (right to left), translates every label, button,
  hint, result and error message, and uses correct Arabic plural forms. It is
  the default when the system language is Arabic; the choice is remembered.
  Currency names are shown in Arabic too. Messages written by the libraries
  (cheque mismatch reasons, hidden-character and CSV findings) stay in English,
  shown left to right.
- Errors from the app now carry a stable code, so the window can show them in
  the interface language.
- "Check for updates" button: one request to GitHub, only when clicked; it can
  open the release page of a newer version in the browser.
- "Also mask" accepts the Arabic comma (،) between terms.
- Screenshots in the README.

## 0.1.0 - 2026-11-30

First version: one window with six tools (names, amounts in words, wrong
keyboard, mask for AI, hidden characters, safe CSV) for Windows and macOS,
built by GitHub Actions.
