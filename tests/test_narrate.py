"""Tests for the AI paragraph (spec v7 H4): what is sent, what is refused, and that nothing happens unless the owner switched it on.

No network: the client is a fake. Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_narrate -v
"""
import contextlib
import datetime as dt
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_board import BoardCase  # noqa: E402
from test_fundamentals import company, make_fund  # noqa: E402
from test_scorecard import card, good  # noqa: E402

from ai_stock_scanner import cli  # noqa: E402
from ai_stock_scanner.analysis import narrate as nr  # noqa: E402

NOW = dt.datetime(2026, 12, 11, 9, 0, tzinfo=dt.timezone.utc)


class Fake:
    """Answers with the given sentences, one list per request, and keeps what it was sent."""

    def __init__(self, *answers, stop="end_turn"):
        self.answers, self.sent, self.stop = list(answers), [], stop
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **kw):
        self.sent.append(kw)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return SimpleNamespace(stop_reason=self.stop, parsed_output=nr.Note(sentences=a) if a is not None else None)


class Check(unittest.TestCase):
    SENT = "Mã AAA. Lợi nhuận Q3/2026 tăng 39,9% (8.331 tỷ)."

    def test_only_numbers_that_were_sent_and_no_advice(self):
        self.assertIsNone(nr.problem("Lợi nhuận Q3/2026 tăng 39,9%, đạt 8.331 tỷ.", self.SENT))
        self.assertIn("40", nr.problem("Lợi nhuận tăng gần 40%.", self.SENT))
        self.assertIn("39.9", nr.problem("Lợi nhuận tăng 39.9%.", self.SENT))
        self.assertIn("advice", nr.problem("Lợi nhuận tăng 39,9%, nên mua.", self.SENT))
        self.assertEqual(nr.problem(" ", self.SENT), "empty")
        self.assertEqual(nr.problem("a" * 901, self.SENT), "too long")

    def test_the_source_leaves_out_the_price_and_missing_items(self):
        fs = good()
        del fs.lines[("BS", "BS_SHORT_TERM_ASSETS")]
        a, b = (nr.source("AAA", "Thép", card(fs, close, sector=10.0)) for close in (20.0, 90.0))
        self.assertEqual(a, b)                                               # tomorrow's price does not make the paragraph old
        self.assertNotIn("P/E", a)
        self.assertNotIn("thiếu số liệu", a)
        self.assertTrue(a.startswith("Mã AAA, ngành Thép, kỳ 2026-Q3."))

    def test_a_refused_answer_is_asked_once_more_then_dropped(self):
        f = Fake(["Tăng 41%."], ["Tăng 39,9%."])
        self.assertEqual(nr.write(f, "m", self.SENT), ("Tăng 39,9%.", None))
        text, why = nr.write(Fake(["Tăng 41%."], ["Tăng 42%."]), "m", self.SENT)
        self.assertEqual((text, why), (None, "numbers that were not sent: 42"))
        self.assertEqual(nr.write(Fake([], None), "m", self.SENT), (None, "empty"))
        self.assertEqual(nr.write(Fake(["Tăng 39,9%."], ["Tăng 39,9%."], stop="schema_enforcement_failed"), "m", self.SENT), (None, "empty"))

    def test_request_and_missing_sign_in(self):
        f = Fake(["Tăng 39,9%."])
        nr.ask(f, "claude-opus-5-6", self.SENT)
        self.assertEqual((f.sent[0]["model"], f.sent[0]["output_config"], f.sent[0]["messages"]),
                         ("claude-opus-5-6", {"effort": "medium"}, [{"role": "user", "content": self.SENT}]))
        with self.assertRaises(nr.Unavailable):
            nr.ask(Fake(TypeError("Could not resolve authentication method")), "m", self.SENT)
        with self.assertRaises(TypeError):
            nr.ask(Fake(TypeError("unexpected keyword")), "m", self.SENT)

    def test_a_paragraph_belongs_to_its_figures(self):
        p = Path(tempfile.mkdtemp()) / "ai_notes.json"
        self.assertIsNone(nr.current(p, "AAA", self.SENT))
        nr.store(p, "AAA", self.SENT, "Tăng 39,9%.", "m", NOW)
        self.assertEqual(nr.current(p, "AAA", self.SENT)["at"], "2026-12-11")
        self.assertIsNone(nr.current(p, "AAA", self.SENT + " Mới."))
        p.write_text("{broken", encoding="utf-8")
        self.assertEqual(nr.load(p), {})


class Command(BoardCase):
    def setUp(self):
        super().setUp()
        f, ln = company("S30")
        make_fund(self.s.fundamentals_db, fetches=f, lines=ln)

    def run_cli(self, enabled, fake):
        s = self.s.model_copy(update={"ai": self.s.ai.model_copy(update={"enabled": enabled})})
        out = io.StringIO()
        with mock.patch.object(cli, "load_settings", return_value=s), mock.patch.object(nr, "client", return_value=fake), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["ai-notes", "--symbols", "S30"])
        return code, out.getvalue()

    def test_off_sends_nothing(self):
        f = Fake(["x"])
        code, text = self.run_cli(False, f)
        self.assertNotEqual(code, 0)
        self.assertIn("ai.enabled", text)
        self.assertEqual(f.sent, [])

    def test_on_writes_once_and_the_tab_shows_it(self):
        f = Fake(["Lợi nhuận Q3/2026 đang tăng so với cùng kỳ."])
        code, text = self.run_cli(True, f)
        self.assertEqual((code, len(f.sent)), (0, 1), text)
        sent = f.sent[0]["messages"][0]["content"]
        for private in ("S05", "vốn của bạn", "giá vốn", "20.000"):
            self.assertNotIn(private, sent)
        t = self.board(g="all", t="S30").text
        self.assertIn("Diễn giải của AI", t)
        self.assertIn("Lợi nhuận Q3/2026 đang tăng so với cùng kỳ.", t)
        self.assertIn("cách lập luận thì chưa", t)
        self.assertEqual(self.run_cli(True, f)[0], 0)
        self.assertEqual(len(f.sent), 1)                                     # same figures: nothing is asked again


if __name__ == "__main__":
    unittest.main()
