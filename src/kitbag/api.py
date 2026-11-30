"""The functions behind the window.

Every function takes plain JSON values and returns a JSON-ready dict, so the
same code serves the desktop window (pywebview) and the browser fallback
(a local HTTP server). Nothing here touches the network.
"""

from __future__ import annotations

import base64
import io
import os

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


class UserError(ValueError):
    """A message meant for the person using the app."""


def _kind(kind: str):
    try:
        return NAME_KINDS[kind]
    except KeyError:
        raise UserError(f"unknown kind of name: {kind!r}") from None


# -- names -------------------------------------------------------------------

def names_compare(kind: str, a: str, b: str) -> dict:
    lib = _kind(kind)
    m = lib.compare(a or "", b or "")
    if lib is tradename:
        pairs = [list(p) for p in (m.core_pairs + m.descriptor_pairs)]
        only_a, only_b = list(m.only_a), list(m.only_b)
        legal = {"same": "same legal form", "different": "different legal forms",
                 "compatible": "compatible legal forms"}.get(m.legal, m.legal or "")
        notes = list(m.notes) + ([legal] if legal else [])
    else:
        pairs = [list(p) for p in m.pairs]
        only_a, only_b = list(m.unmatched_a), list(m.unmatched_b)
        notes = list(getattr(m, "notes", []) or [])
        if m.reordered:
            notes.append("parts are in a different order")
    return {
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
        raise UserError("at most 20,000 names at a time")
    groups = lib.dedupe(names)
    return {"count": len(names), "groups": [[names[i] for i in g] for g in groups]}


# -- amounts -----------------------------------------------------------------

def currencies() -> list:
    return [[c.code, c.name] for c in spelledout.currencies().values()]


def amount_words(amount: str, currency: str) -> dict:
    amount = (amount or "").strip()
    if not amount:
        raise UserError("type an amount")
    try:
        return {"ar": spelledout.money(amount, currency, lang="ar"),
                "en": spelledout.money(amount, currency, lang="en")}
    except spelledout.SpelledOutError as exc:
        raise UserError(str(exc)) from None


def amount_check(figure: str, words: str, currency: str) -> dict:
    if not (figure or "").strip() or not (words or "").strip():
        raise UserError("type both the figure and the words")
    try:
        r = spelledout.check(figure.strip(), words.strip(), currency or None)
    except spelledout.SpelledOutError as exc:
        raise UserError(str(exc)) from None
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
        names = [t.strip() for t in (terms or "").split(",") if t.strip()]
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
        raise UserError(f"unknown profile: {profile!r}")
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
        raise UserError("the file could not be read") from None
    if len(data) > MAX_CSV_BYTES:
        raise UserError("the file is larger than 50 MB")
    return data


def csv_audit(name: str, data_b64: str, target: str = "excel") -> dict:
    data = _decode_upload(data_b64)
    if target not in cellsafe.TARGETS:
        raise UserError(f"unknown target: {target!r}")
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
    if target not in cellsafe.TARGETS:
        raise UserError(f"unknown target: {target!r}")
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
        }

    def dispatch(self, name: str, args) -> dict:
        """Run one call; errors come back as ``{"error": message}``."""
        fn = self._table.get(name)
        if fn is None:
            return {"error": f"unknown call {name!r}"}
        if not isinstance(args, list):
            return {"error": "arguments must be a list"}
        try:
            return {"result": fn(*args)}
        except UserError as exc:
            return {"error": str(exc)}
        except TypeError as exc:
            return {"error": f"bad arguments for {name}: {exc}"}
        except Exception as exc:  # a library bug must not close the window
            return {"error": f"{type(exc).__name__}: {exc}"}


def versions() -> dict:
    from . import __version__
    return {
        "kitbag": __version__,
        "ismatch": ismatch.__version__, "samename": samename.__version__,
        "tradename": tradename.__version__, "spelledout": spelledout.__version__,
        "wrongkeys": wrongkeys.__version__, "blackbar": blackbar.__version__,
        "ghostglyph": ghostglyph.__version__, "cellsafe": cellsafe.__version__,
    }
