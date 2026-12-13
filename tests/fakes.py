"""MOCK transports for unit tests only. Nothing here talks to Gradium; audio is synthetic tone data."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from gr_audio import tone_wav  # noqa: E402


class FakeResp:
    def __init__(self, status=200, content=b"", headers=None, lines=None, json_body=None, text=""):
        self.status_code = status
        self.content = content
        self.headers = headers or {}
        self._lines = lines or []
        self._json = json_body
        self.text = text

    def iter_lines(self, decode_unicode=True):
        return iter(self._lines)

    def json(self):
        if self._json is None:
            raise ValueError("no json")
        return self._json


class FakeSession:
    """Scripted responses: a list of FakeResp or Exception, consumed in order per URL suffix."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def _next(self, method, url, **kw):
        self.calls.append((method, url, kw))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def post(self, url, **kw):
        return self._next("POST", url, **kw)

    def get(self, url, **kw):
        return self._next("GET", url, **kw)

    def delete(self, url, **kw):
        return self._next("DELETE", url, **kw)


def ok_tts(sid="MOCK-SID-1", dur=2.0):
    return FakeResp(200, tone_wav(dur), {"X-Gradium-Session-Id": sid})


def ok_stt(text, sid="MOCK-STT-1"):
    lines = [json.dumps({"type": "text", "text": text}), json.dumps({"type": "end_text"})]
    return FakeResp(200, b"", {"X-Gradium-Session-Id": sid}, lines=lines)
