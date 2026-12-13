"""Notebook UI: native HTML rendering plus IPython audio. ipywidgets is used only when importable (config_widget)."""
from __future__ import annotations

import csv
import html
import io
import json
import re
from decimal import Decimal
from typing import Optional

from gr_core import (DateV, DocumentConfig, Ident, Interp, Money, Name, Number, Percent, Status, TimeV, PASS_STATUSES, canonical_json)
from gr_extract import Document, extract, plan_chunks, uncovered_tokens
from gr_verbalize import verbalize

COLORS = {"VERIFIED": "#1a7f37", "CORRECTED_AND_VERIFIED": "#0969da", "MISMATCH": "#cf222e", "UNRESOLVED": "#a40e26",
          "AMBIGUOUS": "#9a6700", "UNVERIFIABLE": "#6e7781", "NEEDS_HUMAN_REVIEW": "#bc4c00"}
CSS = """<style>
.gr{font:13px/1.45 system-ui,Segoe UI,sans-serif;color:#1f2328}.gr h3{margin:14px 0 6px;font-size:14px}
.gr table{border-collapse:collapse;width:100%}.gr td,.gr th{border:1px solid #d0d7de;padding:4px 8px;vertical-align:top;text-align:left}
.gr th{background:#f6f8fa}.gr .b{display:inline-block;color:#fff;border-radius:10px;padding:1px 8px;font-size:11px;white-space:nowrap}
.gr .m{font-family:ui-monospace,Consolas,monospace;font-size:12px}.gr .k{display:inline-block;margin:0 14px 4px 0}
.gr .w{background:#fff8c5;border:1px solid #d4a72c;padding:6px 10px;margin:6px 0}
</style>"""


def fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, Money):
        sign = "-" if v.negative else ""
        d = f" {v.direction.value}" if v.direction.value != "none" else ""
        return f"{sign}{v.currency or '??'} {v.amount:,}{d}"
    if isinstance(v, Percent):
        return f"{v.value}%"
    if isinstance(v, DateV):
        return f"{v.year or '????'}-{v.month:02d}-{v.day:02d}"
    if isinstance(v, TimeV):
        return f"{v.hour:02d}:{v.minute:02d}"
    if isinstance(v, (Ident, Name)):
        return v.value
    if isinstance(v, Number):
        return str(v.value)
    return str(v)


def badge(status: str) -> str:
    return f'<span class="b" style="background:{COLORS.get(status, "#6e7781")}">{html.escape(status)}</span>'


def coverage_html(doc, limit: int = 40) -> str:
    miss = uncovered_tokens(doc)
    if not miss:
        return ""
    shown = ", ".join(html.escape(t["text"]) for t in miss[:limit]) + (f" … (+{len(miss) - limit} more)" if len(miss) > limit else "")
    return (f"<div class='w'><b>Not checked: {len(miss)} digit-bearing token(s) were not recognised as a supported entity</b> "
            f"(money, percent, date, time, identifier). They are spoken but not verified: {shown}</div>")


def preview_html(text: str, config: Optional[DocumentConfig] = None) -> str:
    """Zero-credit preview: what was extracted, what is ambiguous, what will be spoken, and the credit estimate."""
    cfg = config or DocumentConfig()
    doc = extract(text, cfg)
    chunks = plan_chunks(doc)
    rows, spoken_chars = [], 0
    for e in doc.entities:
        if e.canonical is not None and e.interp != Interp.AMBIGUOUS:
            v = verbalize(e, None, cfg)
            say, chk = v.text, "ok" if v.self_check_ok else "FAILED"
        else:
            say, chk = "(not spoken until the convention is set)", "—"
        note = html.escape("; ".join(e.interp_evidence))
        rows.append(f"<tr><td>{html.escape(e.role)}</td><td class='m'>{html.escape(e.surface)}</td><td>{html.escape(fmt(e.canonical) if e.canonical is not None else ' / '.join(fmt(c) for c in e.candidates))}</td>"
                    f"<td>{e.interp.value}</td><td>{html.escape(say)}</td><td>{chk}</td><td>{note}</td></tr>")
    est = sum(len(c.text) for c in chunks) + 2 * int(sum(len(c.text) for c in chunks) / 11 + 1) * 1
    amb = [e for e in doc.entities if e.interp == Interp.AMBIGUOUS]
    warn = ""
    if amb:
        warn = f"<div class='w'><b>{len(amb)} entit{'y' if len(amb) == 1 else 'ies'} ambiguous.</b> They will not be spoken as verified values. Set date_order / default_currency in the configuration to resolve them.</div>"
    return (f"<div class='gr'>{CSS}<h3>Extraction preview — {len(doc.entities)} entities, {len(chunks)} chunk(s), ~{est} credits for one pass (TTS + STT, rough)</h3>{warn}{coverage_html(doc)}"
            f"<table><tr><th>role</th><th>as written</th><th>canonical</th><th>interpretation</th><th>will be spoken as</th><th>self-check</th><th>evidence</th></tr>{''.join(rows)}</table></div>")


def report_html(rep) -> str:
    d = rep.document
    ents = {e.id: e for e in d.entities}
    counts = rep.counts()
    summary = "".join(f'<span class="k">{badge(k)} {v}</span>' for k, v in counts.items() if v)
    ok = rep.all_critical_pass()
    n_crit = sum(1 for e in d.entities if e.critical)
    verdict = ("n/a, no critical entity was found" if n_crit == 0 else ("yes" if ok else "NO"))
    head = (f"<div class='gr'>{CSS}<h3>Verification report</h3>"
            f"<div>{summary}</div><div>All critical entities verified: <b>{verdict}</b> · credits ≈ {rep.credits} · audio {rep.audio_s:.1f}s · wall {rep.wall_s:.1f}s</div>")
    if n_crit == 0:
        head += "<div class='w'>Nothing in this text was recognised as a supported entity, so nothing was verified.</div>"
    elif not ok:
        head += "<div class='w'>Not every critical value could be verified. Review the flagged rows before relying on the audio.</div>"
    head += coverage_html(d)
    rows = []
    for e in d.entities:
        r = rep.results.get(e.id)
        st = r.status.value if r else "—"
        obs = ", ".join(fmt(x) for x in (r.observed if r else [])) or "—"
        codes = ", ".join(r.codes) if r and r.codes else ""
        ev = "; ".join(r.evidence) if r and r.evidence else ""
        rows.append(f"<tr><td>{html.escape(e.role)}{' *' if e.critical else ''}</td><td class='m'>{html.escape(e.surface)}</td><td>{html.escape(fmt(e.canonical))}</td>"
                    f"<td>{html.escape(obs)}</td><td>{badge(st)}</td><td class='m'>{html.escape(codes)}</td><td>{html.escape(ev)}</td></tr>")
    table = ("<h3>Entities (* critical)</h3><table><tr><th>role</th><th>as written</th><th>expected</th><th>heard (answer-blind)</th><th>status</th><th>codes</th><th>evidence</th></tr>"
             + "".join(rows) + "</table>")
    chunks = []
    for o in rep.outcomes:
        att = []
        for a in o.attempts:
            ch = ", ".join(a.changed) if a.changed else "—"
            att.append(f"<tr><td>{a.n}{' ✓' if a.selected else ''}</td><td class='m'>{html.escape(a.text)}</td><td class='m'>{html.escape(a.transcript)}</td>"
                       f"<td class='m'>{html.escape(str(a.tts_session))}<br>{html.escape(str(a.stt_session))}</td><td>{a.credits}</td><td>{a.tts_latency:.1f}s / {a.stt_latency:.1f}s</td><td>{html.escape(ch)}{' · regressed: ' + ', '.join(a.regressed) if a.regressed else ''}</td></tr>")
        chunks.append(f"<h3>Chunk {html.escape(o.chunk_id)} — stop: {html.escape(o.stop_reason)}</h3><table><tr><th>#</th><th>spoken text</th><th>STT transcript</th><th>TTS / STT session</th><th>credits</th><th>latency TTS/STT</th><th>repair</th></tr>{''.join(att)}</table>")
    return head + table + "".join(chunks) + "</div>"


def html_to_text(h: str) -> str:
    t = re.sub(r"<style.*?</style>", "", h, flags=re.S)
    t = re.sub(r"</(tr|h3|div)>", "\n", t)
    t = re.sub(r"</(td|th)>", " | ", t)
    t = re.sub(r"<br\s*/?>", " / ", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n\s*\n+", "\n", html.unescape(t)).strip()


def _show_html(h: str) -> None:
    try:
        from IPython.display import HTML, display
        display(HTML(h))
    except Exception:
        print(html_to_text(h))


def _play(audio: bytes, label: str, path_hint: str) -> None:
    try:
        from IPython.display import Audio, display
        display(Audio(data=audio, autoplay=False))
    except Exception:
        import os
        os.makedirs(os.path.dirname(path_hint) or ".", exist_ok=True)
        with open(path_hint, "wb") as f:
            f.write(audio)
        print(f"[audio widget unavailable here] {label} saved to {path_hint} ({len(audio)} bytes)")


def show_preview(text: str, config: Optional[DocumentConfig] = None) -> None:
    _show_html(preview_html(text, config))


def show(rep, audio: bool = True):
    _show_html(report_html(rep))
    if audio:
        for o in rep.outcomes:
            if o.audio:
                _show_html(f"<div class='gr'>chunk {html.escape(o.chunk_id)} (selected attempt)</div>")
                _play(o.audio, f"chunk {o.chunk_id}", f"artifacts/audio/{o.chunk_id}.wav")
        if rep.audio:
            _show_html("<div class='gr'><b>Assembled document</b></div>")
            _play(rep.audio, "assembled document", "artifacts/audio/assembled.wav")


def to_csv(rep) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "type", "role", "surface", "critical", "interp", "expected", "status", "codes", "observed"])
    for e in rep.document.entities:
        r = rep.results.get(e.id)
        w.writerow([e.id, e.type.value, e.role, e.surface, e.critical, e.interp.value, fmt(e.canonical), r.status.value if r else "", "|".join(r.codes) if r else "",
                    "|".join(fmt(x) for x in r.observed) if r else ""])
    return buf.getvalue()


def to_json(rep) -> str:
    return json.dumps(json.loads(canonical_json(rep.to_dict())), indent=1, ensure_ascii=False)


def config_widget():
    """Locale controls. Returns (widgets_box, get_config) when ipywidgets is available, else (None, None)."""
    try:
        import ipywidgets as W
    except Exception:
        return None, None
    do = W.Dropdown(options=["UNKNOWN", "DMY", "MDY"], value="UNKNOWN", description="date order")
    ns = W.Dropdown(options=["UNKNOWN", "INDIAN", "INTERNATIONAL"], value="UNKNOWN", description="grouping")
    cu = W.Dropdown(options=["(none)", "INR", "USD", "EUR", "GBP"], value="(none)", description="currency")
    def get():
        return DocumentConfig(date_order=do.value, number_style=ns.value, default_currency=None if cu.value == "(none)" else cu.value)
    return W.VBox([do, ns, cu]), get
