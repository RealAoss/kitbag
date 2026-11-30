"""The functions behind the window.

Every function takes plain JSON values and returns a JSON-ready dict, so the
same code serves the desktop window (pywebview) and the browser fallback
(a local HTTP server). The only network request is ``check_update``, and it
runs only when the person clicks "Check for updates".
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

import blackbar
import cellsafe
import ghostglyph
import ismatch
import samename
import spelledout
import tradename
import wrongkeys
from cellsafe import _io as csv_io

NAME_KINDS = {"arabic": ismatch, "slavic": samename, "company": tradename}
MAX_CSV_BYTES = 50 * 1024 * 1024


REPO = "RealAoss/kitbag"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
_RELEASE_PATH = re.compile(r"^/RealAoss/kitbag/releases(/latest|/tag/[A-Za-z0-9._-]+)?/?$")


class UserError(ValueError):
    """A message meant for the person using the app.

    ``code`` is stable, so the page can show the message in the interface
    language; ``str(exc)`` is the English text; ``params`` fill the
    translated text (and ``detail`` carries a library's own message).
    """

    def __init__(self, code: str, message: str, **params) -> None:
        super().__init__(message)
        self.code = code
        self.params = params


def _kind(kind: str):
    try:
        return NAME_KINDS[kind]
    except KeyError:
        raise UserError("unknown_kind", f"unknown kind of name: {kind!r}", value=str(kind)) from None


# -- names -------------------------------------------------------------------

def names_compare(kind: str, a: str, b: str) -> dict:
    lib = _kind(kind)
    m = lib.compare(a or "", b or "")
    flags = []  # kitbag's own notes, as codes the page translates
    if lib is tradename:
        pairs = [list(p) for p in (m.core_pairs + m.descriptor_pairs)]
        only_a, only_b = list(m.only_a), list(m.only_b)
        legal_text = {"same": "same legal form", "different": "different legal forms",
                      "compatible": "compatible legal forms"}
        legal = legal_text.get(m.legal, m.legal or "")
        lib_notes = [n for n in m.notes if n not in legal_text.values()]
        notes = list(m.notes) + ([legal] if legal else [])
        if m.legal in legal_text:
            flags.append("legal_" + m.legal)
        elif legal:
            lib_notes.append(legal)
    else:
        pairs = [list(p) for p in m.pairs]
        only_a, only_b = list(m.unmatched_a), list(m.unmatched_b)
        notes = list(getattr(m, "notes", []) or [])
        lib_notes = list(notes)
        if m.reordered:
            notes.append("parts are in a different order")
            flags.append("reordered")
    return {
        "flags": flags,
        "lib_notes": [str(n) for n in lib_notes],
        "score": round(m.score, 3),
        "match": m.score >= m.threshold,
        "threshold": m.threshold,
        "pairs": [[str(x), str(y), round(s, 3)] for x, y, s in pairs],
        "only_a": [str(t) for t in only_a],
        "only_b": [str(t) for t in only_b],
        "notes": [str(n) for n in notes],
    }


def names_dedupe(kind: str, text: str) -> dict:
    lib = _kind(kind)
    names = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if len(names) > 20000:
        raise UserError("too_many_names", "at most 20,000 names at a time", max=20000)
    groups = lib.dedupe(names)
    return {"count": len(names), "groups": [[names[i] for i in g] for g in groups]}


# -- amounts -----------------------------------------------------------------

def currencies() -> list:
    return [[c.code, c.name] for c in spelledout.currencies().values()]


def amount_words(amount: str, currency: str) -> dict:
    amount = (amount or "").strip()
    if not amount:
        raise UserError("no_amount", "type an amount")
    try:
        return {"ar": spelledout.money(amount, currency, lang="ar"),
                "en": spelledout.money(amount, currency, lang="en")}
    except spelledout.SpelledOutError as exc:
        raise UserError("amount_error", str(exc), detail=str(exc)) from None


def amount_check(figure: str, words: str, currency: str) -> dict:
    if not (figure or "").strip() or not (words or "").strip():
        raise UserError("need_figure_and_words", "type both the figure and the words")
    try:
        r = spelledout.check(figure.strip(), words.strip(), currency or None)
    except spelledout.SpelledOutError as exc:
        raise UserError("amount_error", str(exc), detail=str(exc)) from None
    parsed = None
    if r.parsed is not None:
        parsed = f"{r.parsed.amount} {r.parsed.currency or ''}".strip()
    return {"ok": bool(r.ok), "reason": r.reason or "", "parsed": parsed}


# -- keyboard ----------------------------------------------------------------

def keyboard_fix(text: str) -> dict:
    text = text or ""
    fixed = wrongkeys.fix(text)
    g = wrongkeys.detect(text) if "\n" not in text.strip() else None
    return {
        "fixed": fixed,
        "changed": fixed != text,
        "language": g.language if g else None,
        "typed_layout": g.typed_layout if g else None,
        "confidence": round(g.confidence, 2) if g else None,
    }


# -- masking -----------------------------------------------------------------

class MaskSession:
    """Keeps the vault of the last masked text, in memory only."""

    def __init__(self) -> None:
        self.vault = blackbar.Vault()

    def mask(self, text: str, terms: str) -> dict:
        # a comma or an Arabic comma separates the terms
        names = [t.strip() for t in re.split(r"[,،]", terms or "") if t.strip()]
        m = blackbar.mask(text or "", terms=names)
        self.vault = m.vault
        return {
            "text": m.text,
            "counts": m.counts,
            "vault": [[p, kind, v] for p, kind, v in m.vault.items()],
        }

    def unmask(self, text: str) -> dict:
        r = blackbar.unmask_report(text or "", self.vault)
        return {"text": r.text, "restored": r.restored, "unknown": list(r.unknown)}


# -- hidden characters -------------------------------------------------------

def _reveal(text: str, findings) -> list:
    from ghostglyph.chars import safe_text
    marks = {}
    for f in findings:
        end = f.offset + f.length
        if f.rule == "GG010":
            hidden = "".join(chr(ord(c) - 0xE0000) for c in text[f.offset:end]
                             if 0xE0020 <= ord(c) <= 0xE007E)
            marks[f.offset] = (end, f'hidden text: "{hidden}"')
            continue
        for i in range(f.offset, end):
            if not f.rule.startswith("GG06") or ord(text[i]) > 127:
                marks.setdefault(i, (i + 1, safe_text(text[i])))
    segs, plain, i = [], [], 0
    while i < len(text):
        if i in marks:
            if plain:
                segs.append(["".join(plain), False])
                plain = []
            end, label = marks[i]
            segs.append([label, True])
            i = end
        else:
            plain.append(text[i])
            i += 1
    if plain:
        segs.append(["".join(plain), False])
    return segs


def glyph_scan(text: str, profile: str = "prompt") -> dict:
    text = text or ""
    if profile not in ("code", "prose", "prompt"):
        raise UserError("unknown_profile", f"unknown profile: {profile!r}", value=str(profile))
    findings = ghostglyph.scan_text(text, profile=profile, min_severity="info")
    return {
        "chars": len(text),
        "findings": [f.to_dict() for f in findings],
        "reveal": _reveal(text, findings),
        "cleaned": ghostglyph.strip_text(text, findings),
    }


# -- CSV -----------------------------------------------------------------------

def _decode_upload(data_b64: str) -> bytes:
    try:
        data = base64.b64decode(data_b64 or "", validate=True)
    except ValueError:
        raise UserError("unreadable_file", "the file could not be read") from None
    if len(data) > MAX_CSV_BYTES:
        raise UserError("file_too_large", "the file is larger than 50 MB", max_mb=50)
    return data


def _target(target: str) -> None:
    if target not in cellsafe.TARGETS:
        raise UserError("unknown_target", f"unknown target: {target!r}", value=str(target))


def csv_audit(name: str, data_b64: str, target: str = "excel") -> dict:
    data = _decode_upload(data_b64)
    _target(target)
    report = cellsafe.audit(data, target=target)
    d = report.to_dict()
    return {
        "name": name,
        "ok": d["ok"],
        "rows": d["rows"],
        "columns": d["columns"],
        "encoding": d["encoding"],
        "delimiter": d["delimiter"],
        "counts": dict(d["counts"]),
        "findings": d.get("findings", [])[:500],
        "more": max(0, len(d.get("findings", [])) - 500),
    }


def csv_fix(name: str, data_b64: str, target: str = "excel") -> dict:
    data = _decode_upload(data_b64)
    _target(target)
    decoded = csv_io.decode_bytes(data, "cp1252")
    hinted, text = csv_io.split_sep_hint(decoded.text)
    delimiter = hinted if hinted is not None else csv_io.sniff_delimiter(text)
    rows = csv_io.parse_rows(text, delimiter)
    out = io.BytesIO()
    w = cellsafe.Writer(out, target=target)
    w.writerows(rows)
    w.close()  # flushes; a stream cellsafe did not open stays open
    stem, ext = os.path.splitext(os.path.basename(name or "data.csv"))
    return {
        "name": f"{stem}.safe{ext or '.csv'}",
        "data": base64.b64encode(out.getvalue()).decode("ascii"),
        "rows": w.rows,
        "changed": w.changed,
        "encoding": w.encoding,
    }


# -- update check --------------------------------------------------------------

def _version_tuple(text) -> tuple | None:
    """``"v0.10.2"`` -> ``(0, 10, 2)``; None when it is not a plain version."""
    m = re.fullmatch(r"\s*[vV]?(\d+(?:\.\d+)*)\s*", str(text or ""))
    if not m:
        return None
    parts = [int(p) for p in m.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_release_url(url) -> bool:
    """True only for a release page of this app on github.com."""
    if not isinstance(url, str) or len(url) > 300:
        return False
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return (u.scheme == "https" and u.netloc == "github.com" and not u.query
            and not u.fragment and bool(_RELEASE_PATH.match(u.path)))


def check_update() -> dict:
    """Ask GitHub for the latest release. One request, made only on a click.

    Never raises: a failure comes back as ``{"status": "failed", "reason": ...}``
    with reason ``offline``, ``rate_limited``, ``no_release`` or ``bad_response``.
    """
    from . import __version__
    current = __version__
    req = urllib.request.Request(RELEASES_API, headers={
        "User-Agent": f"kitbag/{current}", "Accept": "application/vnd.github+json"})
    fail = lambda reason: {"status": "failed", "reason": reason, "current": current}  # noqa: E731
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            raw = res.read(1024 * 1024)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (403, 429):
            return fail("rate_limited")
        if code == 404:
            return fail("no_release")
        return fail("bad_response")
    except (urllib.error.URLError, OSError, ValueError):  # offline, DNS, timeout, TLS
        return fail("offline")
    try:
        data = json.loads(raw.decode("utf-8"))
        tag = data["tag_name"]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return fail("bad_response")
    latest, mine = _version_tuple(tag), _version_tuple(current)
    if latest is None or mine is None:
        return fail("bad_response")
    url = data.get("html_url")
    if not is_release_url(url):
        url = RELEASES_PAGE
    status = "newer" if latest > mine else ("current" if latest == mine else "ahead")
    return {"status": status, "current": current, "latest": str(tag).strip().lstrip("vV"),
            "url": url}


def open_release(url: str) -> dict:
    """Open a release page of this app in the default browser, nothing else."""
    if not is_release_url(url):
        raise UserError("bad_url", "only the kitbag release page on github.com can be opened")
    webbrowser.open(url)
    return {"opened": url}


# -- dispatch ----------------------------------------------------------------

class Api:
    """One object per window: holds the masking vault."""

    def __init__(self) -> None:
        self.masking = MaskSession()
        self._table = {
            "names_compare": names_compare,
            "names_dedupe": names_dedupe,
            "currencies": currencies,
            "amount_words": amount_words,
            "amount_check": amount_check,
            "keyboard_fix": keyboard_fix,
            "mask": self.masking.mask,
            "unmask": self.masking.unmask,
            "glyph_scan": glyph_scan,
            "csv_audit": csv_audit,
            "csv_fix": csv_fix,
            "versions": versions,
            "check_update": check_update,
            "open_release": open_release,
        }

    def dispatch(self, name: str, args) -> dict:
        """Run one call; errors come back as ``{"error": message, "code": ...}``.

        ``error`` is English; ``code`` and ``params`` let the page show it in
        the interface language.
        """
        fn = self._table.get(name)
        if fn is None:  # a programming error, not something to translate
            return {"error": f"unknown call {name!r}"}
        if not isinstance(args, list):
            return {"error": "arguments must be a list", "code": "bad_args", "params": {}}
        try:
            return {"result": fn(*args)}
        except UserError as exc:
            return {"error": str(exc), "code": exc.code, "params": exc.params}
        except TypeError as exc:
            return {"error": f"bad arguments for {name}: {exc}", "code": "bad_args", "params": {}}
        except Exception as exc:  # a library bug must not close the window
            detail = f"{type(exc).__name__}: {exc}"
            return {"error": detail, "code": "internal", "params": {"detail": detail}}


def versions() -> dict:
    from . import __version__
    return {
        "kitbag": __version__,
        "ismatch": ismatch.__version__, "samename": samename.__version__,
        "tradename": tradename.__version__, "spelledout": spelledout.__version__,
        "wrongkeys": wrongkeys.__version__, "blackbar": blackbar.__version__,
        "ghostglyph": ghostglyph.__version__, "cellsafe": cellsafe.__version__,
    }
