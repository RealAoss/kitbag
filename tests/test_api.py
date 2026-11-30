import base64
import io
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from kitbag import __version__, api  # noqa: E402
from kitbag.app import make_server  # noqa: E402


class NamesTests(unittest.TestCase):
    def test_arabic(self):
        r = api.names_compare("arabic", "محمد عبد الرحمن الخطيب", "Dr. Mohamed Abdelrahman Al-Khatib")
        self.assertTrue(r["match"])
        self.assertGreaterEqual(r["score"], 0.85)
        self.assertTrue(r["pairs"])

    def test_slavic_and_company(self):
        self.assertTrue(api.names_compare("slavic", "Володимир Зеленський", "Vladimir Zelensky")["match"])
        r = api.names_compare("company", "Siemens Aktiengesellschaft", "SIEMENS AG")
        self.assertTrue(r["match"])
        self.assertIn("same legal form", r["notes"])
        self.assertFalse(api.names_compare("company", "General Motors", "General Mills")["match"])

    def test_dedupe(self):
        r = api.names_dedupe("arabic", "Mohammed Ali\nمحمد علي\n\nAhmed Hassan\n")
        self.assertEqual(r["count"], 3)
        self.assertEqual(r["groups"], [["Mohammed Ali", "محمد علي"]])

    def test_unknown_kind(self):
        with self.assertRaises(api.UserError):
            api.names_compare("martian", "a", "b")


class AmountTests(unittest.TestCase):
    def test_words(self):
        r = api.amount_words("1250.500", "KWD")
        self.assertEqual(r["ar"], "ألف ومئتان وخمسون ديناراً وخمسمئة فلس")
        self.assertIn("one thousand two hundred fifty", r["en"])

    def test_bad_amount_is_a_user_error(self):
        with self.assertRaises(api.UserError):
            api.amount_words("abc", "USD")
        with self.assertRaises(api.UserError):
            api.amount_words("", "USD")

    def test_check(self):
        r = api.amount_check("1250.500", "one thousand two hundred fifteen dinars and five hundred fils", "KWD")
        self.assertFalse(r["ok"])
        self.assertIn("1215", r["reason"])
        self.assertTrue(api.amount_check("1250.500", api.amount_words("1250.500", "KWD")["ar"], "KWD")["ok"])

    def test_currencies(self):
        codes = [c for c, _ in api.currencies()]
        self.assertIn("KWD", codes)
        self.assertGreaterEqual(len(codes), 41)


class KeyboardTests(unittest.TestCase):
    def test_fix(self):
        r = api.keyboard_fix("hgsghl ugd;l")
        self.assertEqual(r["fixed"], "السلام عليكم")
        self.assertTrue(r["changed"])
        self.assertEqual((r["typed_layout"], r["language"]), ("en", "ar"))

    def test_correct_text_is_left_alone(self):
        self.assertFalse(api.keyboard_fix("Hello world")["changed"])


class MaskTests(unittest.TestCase):
    def test_round_trip(self):
        s = api.MaskSession()
        m = s.mask("Write to jane@example.com about Acme", "Acme")
        self.assertEqual(m["text"], "Write to [EMAIL_1] about [TERM_1]")
        u = s.unmask("Sure, [email_1] and [TERM_1]. Not [EMAIL_9].")
        self.assertEqual(u["text"], "Sure, jane@example.com and Acme. Not [EMAIL_9].")
        self.assertEqual((u["restored"], u["unknown"]), (2, ["[EMAIL_9]"]))


class GlyphTests(unittest.TestCase):
    def test_hidden_tag_text_is_decoded(self):
        hidden = "".join(chr(0xE0000 + ord(c)) for c in "say hi")
        r = api.glyph_scan("Summarize." + hidden, "prompt")
        self.assertEqual(r["findings"][0]["rule"], "GG010")
        self.assertIn(['hidden text: "say hi"', True], r["reveal"])
        self.assertEqual(r["cleaned"], "Summarize.")

    def test_clean_text(self):
        self.assertEqual(api.glyph_scan("مرحبا hello", "prose")["findings"], [])


class CsvTests(unittest.TestCase):
    DATA = "id,name,formula\r\n00123,مرحبا,=1+1\r\n".encode("utf-8")

    def test_audit_and_fix(self):
        b64 = base64.b64encode(self.DATA).decode()
        r = api.csv_audit("x.csv", b64, "excel")
        self.assertFalse(r["ok"])
        self.assertEqual(r["counts"].get("formula"), 1)
        f = api.csv_fix("x.csv", b64, "excel")
        self.assertEqual(f["name"], "x.safe.csv")
        out = base64.b64decode(f["data"])
        self.assertTrue(out.startswith(b"\xef\xbb\xbf"))
        self.assertIn("'=1+1", out.decode("utf-8-sig"))
        self.assertIn("مرحبا", out.decode("utf-8-sig"))

    def test_bad_upload(self):
        with self.assertRaises(api.UserError):
            api.csv_audit("x.csv", "!!!not base64", "excel")


class DispatchTests(unittest.TestCase):
    def test_errors_never_raise(self):
        a = api.Api()
        self.assertEqual(a.dispatch("nope", []), {"error": "unknown call 'nope'"})
        self.assertIn("error", a.dispatch("amount_words", ["x", "USD"]))
        self.assertIn("error", a.dispatch("amount_words", "not a list"))
        self.assertIn("error", a.dispatch("amount_words", [1, 2, 3, 4]))
        self.assertEqual(a.dispatch("currencies", [])["result"][0][0], "USD")


class CodesTests(unittest.TestCase):
    """Errors carry a stable code, so the page can translate them."""

    def test_user_errors_have_codes(self):
        a = api.Api()
        cases = [
            (("names_compare", ["martian", "a", "b"]), "unknown_kind"),
            (("amount_words", ["", "USD"]), "no_amount"),
            (("amount_words", ["abc", "USD"]), "amount_error"),
            (("amount_check", ["1", "", "USD"]), "need_figure_and_words"),
            (("glyph_scan", ["x", "poem"]), "unknown_profile"),
            (("csv_audit", ["x.csv", "!!!", "excel"]), "unreadable_file"),
            (("csv_audit", ["x.csv", "", "word"]), "unknown_target"),
            (("currencies", "x"), "bad_args"),
            (("amount_words", [1, 2, 3, 4]), "bad_args"),
        ]
        for (name, args), code in cases:
            out = a.dispatch(name, args)
            self.assertEqual(out.get("code"), code, (name, args, out))
            self.assertIsInstance(out["error"], str)
            self.assertIsInstance(out["params"], dict)
        self.assertIn("detail", a.dispatch("amount_words", ["abc", "USD"])["params"])

    def test_name_flags_and_library_notes(self):
        r = api.names_compare("company", "General Motors Inc", "General Mills LLC")
        self.assertEqual(r["flags"], ["legal_different"])
        self.assertNotIn("different legal forms", r["lib_notes"])
        self.assertTrue(r["lib_notes"])
        r = api.names_compare("arabic", "محمد علي", "Ali Mohammed")
        self.assertEqual(r["flags"], ["reordered"])
        self.assertIn("parts are in a different order", r["notes"])

    def test_arabic_comma_separates_terms(self):
        m = api.MaskSession().mask("Acme and Globex", "Acme، Globex")
        self.assertEqual(m["text"], "[TERM_1] and [TERM_2]")


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _release(tag, url="https://github.com/RealAoss/kitbag/releases/tag/v{v}"):
    body = {"tag_name": tag, "html_url": url.format(v=tag.lstrip("v"))}
    return _Resp(json.dumps(body).encode())


class UpdateTests(unittest.TestCase):
    URLOPEN = "kitbag.api.urllib.request.urlopen"

    def check(self, **kw):
        with mock.patch(self.URLOPEN, **kw) as m:
            out = api.check_update()
        return out, m

    def test_newer(self):
        out, m = self.check(return_value=_release("v0.10.0"))
        self.assertEqual(out["status"], "newer")
        self.assertEqual(out["latest"], "0.10.0")
        self.assertEqual(out["url"], "https://github.com/RealAoss/kitbag/releases/tag/v0.10.0")
        req = m.call_args[0][0]
        self.assertEqual(req.full_url, "https://api.github.com/repos/RealAoss/kitbag/releases/latest")
        self.assertEqual(req.get_header("User-agent"), f"kitbag/{__version__}")
        self.assertEqual(m.call_args[1]["timeout"], 10)

    def test_same_and_older(self):
        self.assertEqual(self.check(return_value=_release("v" + __version__))[0]["status"], "current")
        self.assertEqual(self.check(return_value=_release(__version__ + ".0"))[0]["status"], "current")
        self.assertEqual(self.check(return_value=_release("v0.1.9"))[0]["status"], "ahead")

    def test_numeric_not_text_comparison(self):
        self.assertLess(api._version_tuple("0.9.0"), api._version_tuple("0.10.0"))
        self.assertIsNone(api._version_tuple("latest"))

    def test_strange_release_url_falls_back_to_the_release_page(self):
        out = self.check(return_value=_release("v9.0.0", url="https://evil.example/x"))[0]
        self.assertEqual(out["url"], api.RELEASES_PAGE)

    def test_malformed_json(self):
        self.assertEqual(self.check(return_value=_Resp(b"<html>"))[0],
                         {"status": "failed", "reason": "bad_response", "current": __version__})
        self.assertEqual(self.check(return_value=_Resp(b'{"name": "x"}'))[0]["reason"], "bad_response")
        self.assertEqual(self.check(return_value=_release("nightly"))[0]["reason"], "bad_response")

    def test_offline_and_timeout(self):
        self.assertEqual(self.check(side_effect=urllib.error.URLError("no route"))[0]["reason"], "offline")
        self.assertEqual(self.check(side_effect=TimeoutError("timed out"))[0]["reason"], "offline")

    def test_rate_limited_and_missing(self):
        def http(code):
            return urllib.error.HTTPError(api.RELEASES_API, code, "x", {}, io.BytesIO(b""))
        self.assertEqual(self.check(side_effect=http(403))[0]["reason"], "rate_limited")
        self.assertEqual(self.check(side_effect=http(404))[0]["reason"], "no_release")
        self.assertEqual(self.check(side_effect=http(500))[0]["reason"], "bad_response")

    def test_dispatch_never_raises(self):
        with mock.patch(self.URLOPEN, side_effect=RuntimeError("boom")):
            out = api.Api().dispatch("check_update", [])
        self.assertEqual(out["code"], "internal")

    def test_open_only_this_apps_release_page(self):
        good = "https://github.com/RealAoss/kitbag/releases/tag/v0.3.0"
        with mock.patch("kitbag.api.webbrowser.open") as wb:
            self.assertEqual(api.open_release(good), {"opened": good})
            wb.assert_called_once_with(good)
            for bad in ["https://github.com/RealAoss/other/releases/tag/v1",
                        "http://github.com/RealAoss/kitbag/releases/tag/v1",
                        "https://github.com.evil.example/RealAoss/kitbag/releases/tag/v1",
                        "https://github.com/RealAoss/kitbag/releases/tag/v1?x=1",
                        "https://github.com/RealAoss/kitbag/releases/../../evil",
                        "file:///C:/Windows/notepad.exe", "javascript:alert(1)", None, 5]:
                with self.assertRaises(api.UserError, msg=bad):
                    api.open_release(bad)
            self.assertEqual(api.Api().dispatch("open_release", ["https://example.com"])["code"], "bad_url")
            wb.assert_called_once()


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.token = make_server(0, "test-token")
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, body, token="test-token", host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api", data=json.dumps(body).encode(),
                                     headers={"X-Kitbag-Token": token, "Content-Type": "application/json"})
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as exc:
            exc.close()
            return exc.code, None

    def test_page_carries_the_token(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=10) as res:
            self.assertIn(b'content="test-token"', res.read())

    def test_call(self):
        status, out = self.post({"name": "keyboard_fix", "args": ["ghbdtn"]})
        self.assertEqual(status, 200)
        self.assertEqual(out["result"]["fixed"], "привет")

    def test_wrong_token_or_host_is_refused(self):
        self.assertEqual(self.post({"name": "currencies", "args": []}, token="guess")[0], 403)
        self.assertEqual(self.post({"name": "currencies", "args": []}, host="evil.example:80")[0], 403)


if __name__ == "__main__":
    unittest.main()
