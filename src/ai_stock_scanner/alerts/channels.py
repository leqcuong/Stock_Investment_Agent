"""External channels (spec v4 F12, F13): the Telegram and Zalo bot APIs, and where their credentials live.

Both APIs put the bot token in the URL, so nothing here ever logs or re-raises a URL: every failure becomes a SendError
that carries only a short code. Standard library only; redirects are refused so the token cannot follow one.
The token and the chat id are kept in Windows Credential Manager (ADR-005), never in a file or a database.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from ai_stock_scanner.alerts.outbox import TransportError

CHANNELS = ("telegram", "zalo")
TITLE = {"telegram": "Telegram", "zalo": "Zalo"}
BASE = {"telegram": "https://api.telegram.org", "zalo": "https://bot-api.zaloplatforms.com"}
MAX_TEXT = 1900                       # Zalo accepts 2,000 characters and Telegram 4,096: one limit for both
SEND_TIMEOUT_S = 10
TOKEN = re.compile(r"[0-9]+:[A-Za-z0-9_-]{10,}")
SERVICE = "ai-stock-scanner"

# API error code -> what it means for us. Anything not listed is transient (worth another try).
#   AUTH: token or chat is wrong, only the owner can fix it. QUOTA: monthly quota used up. REJECTED: this text was refused.
_CODES = {"telegram": {401: "AUTH", 403: "AUTH", 404: "AUTH", 400: "REJECTED"},
          "zalo": {401: "AUTH", 404: "AUTH", 410: "AUTH", 422: "AUTH", 429: "QUOTA", 400: "REJECTED", 423: "REJECTED"}}


class SendError(TransportError):
    """kind: AUTH | QUOTA | REJECTED | TRANSIENT | TIMEOUT (the message may have arrived). str() is safe to store."""
    def __init__(self, kind: str, code: int | str = "", retry_after: int | None = None):
        super().__init__(f"{kind}_{code}" if code != "" else kind)
        self.kind, self.code, self.retry_after = kind, code, retry_after


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class BotApi:
    def __init__(self, channel: str, token: str, chat_id: str | None = None, *, base: str | None = None):
        if not TOKEN.fullmatch(token or ""):
            raise SendError("AUTH", "TOKEN_FORMAT")
        self.channel, self.chat_id = channel, chat_id
        self._token, self._base = token, base or BASE[channel]
        self._open = urllib.request.build_opener(_NoRedirect).open

    def __repr__(self) -> str:
        return f"BotApi({self.channel})"

    def call(self, method: str, params: dict | None = None, timeout: float = SEND_TIMEOUT_S):
        req = urllib.request.Request(f"{self._base}/bot{self._token}/{method}", data=json.dumps(params or {}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        status, body, failure = 0, b"", None
        try:
            with self._open(req, timeout=timeout) as r:
                status, body = r.status, r.read(1_000_000)
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                body = exc.read(100_000)
            except OSError:
                body = b""
        except TimeoutError:
            failure = SendError("TIMEOUT")
        except urllib.error.URLError as exc:              # raised while connecting: nothing was delivered
            failure = SendError("TRANSIENT", "NETWORK" if not isinstance(exc.reason, TimeoutError) else "CONNECT_TIMEOUT")
        except (OSError, ValueError):                       # the connection broke after the request went out
            failure = SendError("TIMEOUT", "CONNECTION_LOST")
        except Exception:                                   # noqa: BLE001 - http.client errors may quote the URL
            failure = SendError("TIMEOUT", "PROTOCOL")
        if failure:
            raise failure                                   # outside the except block: no chained exception with the URL
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if isinstance(data, dict) and data.get("ok") is True:
            return data.get("result")
        code = data.get("error_code") if isinstance(data, dict) else None
        code = code if isinstance(code, int) else status
        if code == 200:                                     # accepted, but the answer is unreadable
            raise SendError("TIMEOUT", "BAD_ANSWER")
        extra = data.get("parameters") if isinstance(data, dict) else None
        wait = extra.get("retry_after") if isinstance(extra, dict) else None
        raise SendError(_CODES[self.channel].get(code, "TRANSIENT"), code, wait if isinstance(wait, int) else None)

    def send(self, text: str) -> str:
        params = {"chat_id": self.chat_id, "text": text[:MAX_TEXT]}
        if self.channel == "telegram":
            params |= {"link_preview_options": {"is_disabled": True}}
        res = self.call("sendMessage", params)
        return str(res.get("message_id", "")) if isinstance(res, dict) else ""

    def name(self) -> str:
        """The bot's public name; also proves that the token works."""
        me = self.call("getMe")
        me = me if isinstance(me, dict) else {}
        return str(me.get("username") or me.get("account_name") or me.get("display_name") or me.get("first_name") or "bot")

    def messages(self, offset: int | None = None, wait_s: int = 20) -> tuple[list[dict], int | None]:
        """New private messages as {chat_id, text}, used only while pairing. Returns (messages, next offset)."""
        params = {"timeout": str(wait_s)} if self.channel == "zalo" else {"timeout": wait_s, "allowed_updates": ["message"]}
        if offset is not None and self.channel == "telegram":
            params["offset"] = offset
        try:
            res = self.call("getUpdates", params, timeout=wait_s + 10)
        except SendError as exc:
            if self.channel == "zalo" and exc.code == 408:      # Zalo's way to say "nothing new"
                return [], offset
            raise
        out = []
        for u in res if isinstance(res, list) else [res] if isinstance(res, dict) else []:
            if isinstance(u.get("update_id"), int):
                offset = max(offset or 0, u["update_id"] + 1)
            m = u.get("message")
            chat = m.get("chat") if isinstance(m, dict) else None
            if isinstance(chat, dict) and str(chat.get("type") or chat.get("chat_type")).lower() == "private":
                out.append({"chat_id": str(chat.get("id")), "text": str(m.get("text") or "")})
        return out, offset


# ------------------------------------------------------------------------------------------------ credentials
def _ring():
    import keyring
    return keyring


def save_credentials(channel: str, token: str, chat_id: str) -> None:
    ring = _ring()
    ring.set_password(SERVICE, f"{channel}/token", token)
    ring.set_password(SERVICE, f"{channel}/chat_id", chat_id)


def load_api(channel: str) -> BotApi | None:
    """The ready-to-send channel, or None when it was never paired (or its credentials were removed)."""
    ring = _ring()
    token, chat = ring.get_password(SERVICE, f"{channel}/token"), ring.get_password(SERVICE, f"{channel}/chat_id")
    return BotApi(channel, token, chat) if token and chat else None


def delete_credentials(channel: str) -> None:
    ring = _ring()
    for part in ("token", "chat_id"):
        if ring.get_password(SERVICE, f"{channel}/{part}") is not None:
            ring.delete_password(SERVICE, f"{channel}/{part}")
