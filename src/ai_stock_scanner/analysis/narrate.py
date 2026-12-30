"""The AI paragraph of the "Hồ sơ" tab (spec v7 H4): Claude puts the answers of analysis/scorecard.py into a few plain sentences.

Off by default (`ai.enabled`). What leaves this computer: the ticker, its sector and the sentences of `source` (figures of the
statements). Never a holding, a cost, equity, a plan or anything about the owner. What comes back is kept only when every
number in it is a number that was sent and no advice word is used (`problem`); the screen then shows it below the rule-made
sentences, which stay the reference. The check covers the numbers, not the reasoning, and the screen says so.

A paragraph belongs to the exact figures it was written from (`key`): new statements make a new key, and the old paragraph is no
longer shown. Stored in data/ai_notes.json; it can be deleted at any time and is written again on request.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

from pydantic import BaseModel

from ai_stock_scanner.analysis.commentary import FORBIDDEN

PROMPT_VERSION = "1"
PRICE_ITEM = 10                       # P/E or P/B changes with the price every day: left out, so a paragraph lasts a quarter
ADVICE = FORBIDDEN + ("mục tiêu giá", "giá mục tiêu", "sẽ tăng", "sẽ giảm", "cơ hội mua", "tích lũy", "chốt lời", "cắt lỗ")
NUMBER = re.compile(r"\d+(?:[.,/]\d+)*")
MAX_CHARS = 900
ATTEMPTS = 2
SYSTEM = """Bạn viết phần diễn giải báo cáo tài chính cho một công cụ phân tích cá nhân. Người đọc không chuyên về tài chính.

Bạn nhận mã, ngành và các câu đã tính sẵn từ báo cáo. Hãy viết 3 đến 5 câu tiếng Việt ngắn, nối các số lại với nhau: điều gì đang tốt lên, điều gì đang xấu đi, chúng liên quan thế nào, và người đọc nên mở phần nào của báo cáo để kiểm tra tiếp.

Quy tắc:
- Chỉ dùng số có trong dữ liệu và chép đúng nguyên dạng (dấu phẩy, dấu chấm, đơn vị). Không tính ra số mới, không làm tròn, không thêm số từ kiến thức của bạn.
- Không nêu sự kiện, tin tức hay nguyên nhân không có trong dữ liệu. Khi nguyên nhân chưa rõ, nói là chưa rõ và chỉ chỗ cần đọc.
- Không đưa lời gợi ý mua bán, không dự đoán giá, không xếp hạng cổ phiếu.
- Nếu dữ liệu quá ít để nói điều gì có ích, trả về danh sách rỗng."""


class Note(BaseModel):
    sentences: list[str]


class Unavailable(RuntimeError):
    """The service cannot be used now (not installed, not signed in, no network): stop asking for the other names."""


def source(symbol: str, sector: str, card: dict) -> str:
    """The text that is sent: the answers with a figure, without the one that depends on the price."""
    lines = [f"- {x['label']}: {'có' if x['points'] == 1 else 'một nửa' if x['points'] else 'không'}. {x['text']}."
             for x in card["items"] if x["points"] is not None and x["n"] != PRICE_ITEM]
    return "\n".join([f"Mã {symbol}, ngành {sector}, kỳ {card['period']}.", *lines])


def key(text: str) -> str:
    return hashlib.sha256(f"{PROMPT_VERSION}\n{text}".encode()).hexdigest()[:16]


def problem(text: str, sent: str) -> str | None:
    """Why the paragraph may not be shown; None when it may."""
    extra = sorted(set(NUMBER.findall(text)) - set(NUMBER.findall(sent)))
    if extra:
        return f"numbers that were not sent: {', '.join(extra)}"
    low = text.lower()
    words = [w for w in ADVICE if w in low]
    if words:
        return f"advice words: {', '.join(words)}"
    return "empty" if not text.strip() else "too long" if len(text) > MAX_CHARS else None


def ask(client, model: str, sent: str) -> str:
    """One request; the paragraph, or "" when there is no usable answer."""
    import anthropic
    try:
        r = client.beta.messages.parse(
            model=model, max_tokens=8000, system=SYSTEM, messages=[{"role": "user", "content": sent}], output_format=Note,
            output_config={"effort": "medium"}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    except ValueError:                                                     # cut-off JSON; the SDK's typed errors are not ValueErrors
        return ""
    except TypeError as exc:                                               # how the SDK says that it found no sign-in at all
        if "authentication" not in str(exc):
            raise
        raise Unavailable("not signed in") from exc
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError, anthropic.NotFoundError, anthropic.RateLimitError,
            anthropic.APIConnectionError) as exc:
        raise Unavailable(type(exc).__name__) from exc
    except anthropic.APIStatusError as exc:
        raise Unavailable(f"{type(exc).__name__} {exc.status_code}") from exc
    return " ".join(x.strip() for x in r.parsed_output.sentences) if r.stop_reason == "end_turn" and r.parsed_output else ""


def client():
    """The SDK finds the owner's own sign-in (`ant auth login` or ANTHROPIC_API_KEY); this tool never sees or stores it."""
    try:
        import anthropic
    except ImportError as exc:
        raise Unavailable("the anthropic package is not installed") from exc
    try:
        return anthropic.Anthropic(timeout=120.0)
    except anthropic.AnthropicError as exc:
        raise Unavailable("not signed in") from exc


def write(cl, model: str, sent: str) -> tuple[str | None, str | None]:
    """(paragraph, None) or (None, why every attempt was refused)."""
    why = None
    for _ in range(ATTEMPTS):
        text = ask(cl, model, sent)
        why = problem(text, sent)
        if why is None:
            return text, None
    return None, why


def load(path: Path) -> dict:
    """{symbol: {key, text, model, at}}; {} when there is no file or it cannot be read."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def store(path: Path, symbol: str, sent: str, text: str, model: str, now: dt.datetime) -> None:
    d = load(path) | {symbol: {"key": key(sent), "text": text, "model": model, "at": now.date().isoformat()}}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def current(path: Path, symbol: str, sent: str) -> dict | None:
    """The stored paragraph of `symbol`, only when it was written from exactly these figures and still passes the check."""
    n = load(path).get(symbol)
    return n if isinstance(n, dict) and n.get("key") == key(sent) and problem(str(n.get("text")), sent) is None else None
