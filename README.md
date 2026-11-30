# kitbag

[![Build apps](https://github.com/RealAoss/kitbag/actions/workflows/build.yml/badge.svg)](https://github.com/RealAoss/kitbag/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A small desktop app for Windows and macOS with six offline text tools. It
works without internet; nothing you type leaves the computer.

<p align="center"><img src="packaging/kitbag.png" width="96" alt=""></p>

| Tool | What it does | Library |
|---|---|---|
| **Names** | Are two names the same person or company? محمد = Mohammed = Muhammad, Володимир = Vladimir, `Siemens AG` = `Siemens Aktiengesellschaft`. Also finds duplicates in a list. | [ismatch](https://github.com/RealAoss/ismatch), [samename](https://github.com/RealAoss/samename), [tradename](https://github.com/RealAoss/tradename) |
| **Amounts in words** | `1250.500 KWD` → ألف ومئتان وخمسون ديناراً وخمسمئة فلس, and in English; checks that a cheque's figure matches its words. 41 currencies. | [spelledout](https://github.com/RealAoss/spelledout) |
| **Wrong keyboard** | `hgsghl ugd;l` → السلام عليكم. Arabic, Hebrew, Russian, Ukrainian, Greek and English. | [wrongkeys](https://github.com/RealAoss/wrongkeys) |
| **Mask for AI** | Replaces emails, phone numbers, cards, IBANs and secrets with placeholders before you paste text into an AI chat, then puts them back into the answer. | [blackbar](https://github.com/RealAoss/blackbar) |
| **Hidden characters** | Shows invisible and look-alike characters in a prompt or code, decodes hidden text, and gives you a cleaned copy. | [ghostglyph](https://github.com/RealAoss/ghostglyph) |
| **Safe CSV** | Checks a CSV file before you open it in Excel or Google Sheets, and saves a copy without formula injection and with Arabic intact. | [cellsafe](https://github.com/RealAoss/cellsafe) |

Each tool is the real library, so its README tells you exactly what it does
and what it does not do. In particular, **Mask for AI does not find names of
people**: type them in the "Also mask" box, and read the masked text before
you send it.

## Download

From the [latest release](https://github.com/RealAoss/kitbag/releases/latest):

- **Windows 10 and 11:** `kitbag-windows.exe`. Double-click it. Windows
  SmartScreen may say it protected your PC, because the app is not signed:
  choose *More info*, then *Run anyway*. The window uses Microsoft Edge
  WebView2, which Windows 10 and 11 already have.
  If **Smart App Control** is on (Windows 11: *Windows Security → App &
  browser control*), it blocks unsigned apps outright and offers no
  *Run anyway*. The app is not code-signed yet, so with Smart App Control
  on, use [Run from source](#run-from-source) instead.
- **macOS (Apple silicon, M1 and later):** `kitbag-macos-apple-silicon.zip`.
- **macOS (Intel):** `kitbag-macos-intel.zip`.

  Unzip it and move `kitbag.app` to Applications. The app is not notarised by
  Apple, so the first time macOS refuses to open it: open *System Settings →
  Privacy & Security*, scroll down and click *Open Anyway* (on older macOS,
  right-click the app and choose *Open*).

Every build is made from this repository by
[GitHub Actions](.github/workflows/build.yml), and the release page lists
which commit it came from.

## Run from source

Python 3.10 or newer:

```
pip install "kitbag[window] @ git+https://github.com/RealAoss/kitbag"
kitbag
```

Without `pywebview` (or with `kitbag --browser`) the same page opens in your
default browser, served from `127.0.0.1` only. That local server answers
only requests that carry a random token made for each run, so other web pages
cannot use it.

## Build the apps yourself

```
pip install . "pywebview>=5" "pyinstaller>=6.10"
pyinstaller packaging/kitbag.spec
```

The result is `dist/kitbag.exe` on Windows and `dist/kitbag.app` on macOS.
PyInstaller does not cross-compile: build the Windows app on Windows and the
macOS app on a Mac.

## Privacy

This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or
operating it.

kitbag makes no network connections. Text and files stay in memory or are
saved only where you choose. The masking vault lives in memory and is gone
when you close the window.

## Uninstall

kitbag is not installed into the system and changes no system settings.

- **Windows:** delete `kitbag-windows.exe`.
- **macOS:** drag `kitbag.app` from Applications to the Trash.
- **From source:** `pip uninstall kitbag`.

## License

MIT
