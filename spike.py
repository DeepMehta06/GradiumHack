"""Live spike S1-S9 (see hackathon-research/gradium-voice-challenge/15-spike-test.md).

Usage: python spike.py s1 s2 s3 ...   Results are appended to artifacts/spike/results.json; audio and transcripts are saved
under artifacts/spike/. All calls are guarded (phase 'spike', cap 10,000 credits) and ledgered with session ids.
The API key is read from .env / environment and never printed.
"""
import hashlib
import json
import os
import platform
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))

from gr_audio import wav_info  # noqa: E402
from gr_budget import BudgetGuard, Ledger  # noqa: E402
from gr_core import BudgetExceeded, RunConfig  # noqa: E402
from gr_http import GradiumClient, load_api_key  # noqa: E402

OUT = os.path.join(HERE, "artifacts", "spike")
os.makedirs(OUT, exist_ok=True)
RES = os.path.join(OUT, "results.json")
LEDGER_PATH = os.path.join(HERE, "runs", "spike_ledger.jsonl")


def load_res():
    return json.load(open(RES, encoding="utf-8")) if os.path.exists(RES) else {}


def save_res(stage, data):
    r = load_res()
    r[stage] = data
    json.dump(r, open(RES, "w", encoding="utf-8"), indent=2, ensure_ascii=False, default=str)


def mk():
    led = Ledger(LEDGER_PATH, run_id="spike")
    guard = BudgetGuard(led)
    c = GradiumClient(load_api_key(), led, guard, RunConfig())
    cr = c.credits()
    guard.cfg["balance_start"] = int(cr["remaining_credits"])
    return c, led, guard, cr


def save_audio(name, b):
    p = os.path.join(OUT, name + ".wav")
    open(p, "wb").write(b)
    return os.path.relpath(p, HERE)


def tts_stt(c, text, tag, rewrite=None, temp=None, stt_kw=None, delay=None):
    t = c.tts(text, phase="spike", tag=tag, rewrite_rules=rewrite, temp=temp)
    path = save_audio(tag, t.audio)
    s = c.stt(t.audio, phase="spike", tag=tag, keywords=stt_kw, delay_in_frames=delay)
    return t, s, path


def s1():
    out = {"python": sys.version, "platform": platform.platform()}
    for m in ("requests", "IPython", "ipywidgets", "pypdf", "numpy"):
        try:
            __import__(m)
            out[m] = "ok"
        except Exception as e:
            out[m] = f"missing:{type(e).__name__}"
    with open(os.path.join(OUT, "write_test.txt"), "w") as f:
        f.write("ok")
    out["fs_write"] = os.path.exists(os.path.join(OUT, "write_test.txt"))
    out["key_in_env_or_dotenv"] = bool(load_api_key())
    out["note"] = "Local environment only. The TensorTonic notebook runtime still needs to be checked by running notebook cell S1."
    save_res("s1", out)
    print(json.dumps(out, indent=2))


def s2():
    c, led, guard, cr = mk()
    print("credits endpoint keys:", sorted(cr.keys()), "remaining", cr["remaining_credits"], "plan", cr.get("plan_name"))
    text = "Your invoice total is rupees fifteen thousand."
    t, s, path = tts_stt(c, text, "s2_basic")
    info = wav_info(t.audio)
    out = {"credits_response_keys": sorted(cr.keys()), "credits": cr, "tts_text": text, "tts_session_id": t.session_id,
           "tts_latency_s": round(t.latency_s, 3), "wav": {"rate": info.rate, "channels": info.channels, "width": info.width, "dur_s": round(info.duration_s, 3)},
           "tts_problems": t.problems, "audio_path": path, "stt_text": s.text, "stt_session_id": s.session_id,
           "stt_latency_s": round(s.latency_s, 3), "stt_message_types": sorted({m.get("type") for m in s.messages}),
           "stt_text_message_keys": sorted({k for m in s.messages if m.get("type") == "text" for k in m}),
           "stt_messages_sample": s.messages[:6]}
    save_res("s2", out)
    print(json.dumps({k: v for k, v in out.items() if k != "credits"}, indent=2, ensure_ascii=False))


def s3():
    c, led, guard, cr = mk()
    txt = "The amount due is rupees twelve lakh fifty thousand."
    h = lambda b: hashlib.sha256(b).hexdigest()[:10]
    runs = []
    for i in range(3):
        t, s, p = tts_stt(c, txt, f"s3_default_{i}")
        runs.append(dict(cfg="default", audio_hash=h(t.audio), dur=round(t.duration_s, 3), sid=t.session_id, stt=s.text, path=p))
    for i in range(2):
        t, s, p = tts_stt(c, txt, f"s3_temp0_{i}", temp=0.0)
        runs.append(dict(cfg="temp0", audio_hash=h(t.audio), dur=round(t.duration_s, 3), sid=t.session_id, stt=s.text, path=p))
    out = {"text": txt, "runs": runs,
           "default_all_identical": len({r["audio_hash"] for r in runs if r["cfg"] == "default"}) == 1,
           "temp0_identical": len({r["audio_hash"] for r in runs if r["cfg"] == "temp0"}) == 1}
    save_res("s3", out)
    print(json.dumps(out, indent=2, ensure_ascii=False))


STRINGS = [
    "Amount due: ₹1,25,000.50",
    "Amount due: Rs. 12,50,000",
    "Invoice total: $1,250.50",
    "Balance: (₹4,200.00) Dr",
    "Credit: ₹15,000 Cr",
    "Net change: -₹500.75",
    "Due date: 03/04/2026",
    "Due date: 25/12/2026",
    "Paid on 14-09-26",
    "Meeting at 15:30 IST",
    "Interest rate 8.75% p.a.",
    "Rate 0.075 per annum",
    "TDS @ 10% on 2,50,000",
    "GSTIN 27ABCDE1234F1Z5",
    "IFSC code ABCD0001234",
    "Invoice no. INV-2026-00457",
    "A/c No. 0012345678901234",
    "Account 000123456",
    "Ref UPI/4021/XYZ",
    "Dr. A. Sharma, 12 Oak St.",
    "EMI of Rs. 8,450 for 36 months",
    "Pay to Ms. Priyanka Venkataraman",
    "Payee: Srinivasan Raghunathan",
]


def s5():
    c, led, guard, cr = mk()
    rows = []
    for i, s in enumerate(STRINGS):
        for arm, rw in (("A", None), ("B", "none")):
            tag = f"s5_{i:02d}{arm}"
            try:
                t, st, p = tts_stt(c, s, tag, rewrite=rw)
                rows.append(dict(i=i, arm=arm, text=s, stt=st.text, tts_sid=t.session_id, stt_sid=st.session_id,
                                 dur=round(t.duration_s, 3), chars=len(s), problems=t.problems, path=p))
            except BudgetExceeded as e:
                rows.append(dict(i=i, arm=arm, text=s, error=str(e)))
                break
    save_res("s5", rows)
    for r in rows:
        print(r["i"], r["arm"], "|", r["text"], "=>", r.get("stt", r.get("error")))


PAIRS = [
    ("swap_amounts", "Invoice total rupees fifteen thousand. Amount paid rupees ten thousand.", "Invoice total rupees ten thousand. Amount paid rupees fifteen thousand."),
    ("sign_dropped", "Balance minus four thousand two hundred rupees.", "Balance four thousand two hundred rupees."),
    ("wrong_date", "Due date September fourteenth, twenty twenty six.", "Due date September fourth, twenty twenty six."),
    ("wrong_percent", "Interest rate eight point seven five percent.", "Interest rate eighty seven point five percent."),
    ("leading_zero_dropped", "Account number zero zero one two three four.", "Account number one two three four."),
    ("ident_char_wrong", "Reference A B C one two three.", "Reference A B C one three two."),
    ("debit_credit_reversal", "Credit of rupees fifteen thousand.", "Debit of rupees fifteen thousand."),
    ("lakh_error", "Amount rupees one lakh twenty five thousand.", "Amount rupees one lakh fifty two thousand."),
    ("crore_error", "Amount rupees one crore twenty lakh.", "Amount rupees one lakh twenty crore."),
    ("time_error", "Meeting at three thirty p m.", "Meeting at thirteen thirty p m."),
    ("decimal_dropped", "Balance rupees four thousand two hundred fifty and fifty paise.", "Balance rupees four thousand two hundred fifty."),
]


def s6():
    c, led, guard, cr = mk()
    rows = []
    for name, good, bad in PAIRS:
        tg, sg, pg = tts_stt(c, good, f"s6_{name}_good")
        tb, sb, pb = tts_stt(c, bad, f"s6_{name}_bad")
        rows.append(dict(name=name, SEEDED_CONTROL=True, good_text=good, bad_text=bad, good_stt=sg.text, bad_stt=sb.text,
                         stt_differs=sg.text.strip().lower() != sb.text.strip().lower(), good_sid=tg.session_id, bad_sid=tb.session_id,
                         good_path=pg, bad_path=pb))
    save_res("s6", rows)
    for r in rows:
        print(r["name"], "| differs:", r["stt_differs"], "\n   GOOD:", r["good_stt"], "\n   BAD :", r["bad_stt"])


def kw(terms):
    import unicodedata
    out = []
    for term in terms:
        for tok in term.split():
            strip = "".join(ch for ch in unicodedata.normalize("NFKD", tok) if not unicodedata.combining(ch))
            for v in (tok, tok.lower(), strip, strip.lower()):
                if v not in out:
                    out.append(v)
    return out


def s7():
    c, led, guard, cr = mk()
    rows = []
    for n in ("Priyanka Venkataraman", "Srinivasan Raghunathan", "Chaudhary Subramaniam"):
        t = c.tts(f"Payment to {n} is confirmed.", phase="spike", tag="s7_" + n.split()[0])
        path = save_audio("s7_" + n.split()[0], t.audio)
        su = c.stt(t.audio, phase="spike", tag="s7_unboosted")
        sb = c.stt(t.audio, phase="spike", tag="s7_boosted", keywords=kw([n]))
        rows.append(dict(name=n, unboosted=su.text, boosted=sb.text, tts_sid=t.session_id, path=path))
    save_res("s7", rows)
    for r in rows:
        print(r["name"], "|", r["unboosted"], "|", r["boosted"])


def s9():
    c, led, guard, cr = mk()
    out = {"note": "optional; guard applies to every TTS call"}
    try:
        d = c.create_pronunciation("spike-dict", "en", [{"original": "IFSC", "rewrite": "eye ef ess see", "case_sensitive": True}])
        uid = d.get("uid")
        out["created_keys"] = sorted(d.keys())
        try:
            for label, pid in (("no_dict", None), ("dict", uid)):
                t = c.tts("The IFSC code is on the form.", phase="spike", tag="s9_" + label, pronunciation_id=pid)
                s = c.stt(t.audio, phase="spike", tag="s9_" + label)
                out[label] = dict(stt=s.text, sid=t.session_id, path=save_audio("s9_" + label, t.audio))
        finally:
            out["delete_status"] = c.delete_pronunciation(uid) if uid else None
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    save_res("s9", out)
    print(json.dumps(out, indent=2, ensure_ascii=False))


def s8():
    c, led, guard, cr0 = mk()
    first = json.load(open(LEDGER_PATH, encoding="utf-8")) if False else None
    rows = [json.loads(l) for l in open(LEDGER_PATH, encoding="utf-8") if l.strip()]
    ok = [r for r in rows if r["ok"]]
    tts_chars = sum(r["chars"] for r in ok if r["op"] == "tts")
    stt_secs = sum(r["audio_s"] for r in ok if r["op"] == "stt")
    failed = [r for r in rows if not r["ok"]]
    r = load_res()
    start = r.get("s2", {}).get("credits", {}).get("remaining_credits")
    now = c.credits()["remaining_credits"]
    used = None if start is None else start - now
    out = {"balance_before_spike": start, "balance_now": now, "endpoint_used": used, "tts_chars_ok": tts_chars,
           "stt_audio_s_ok": round(stt_secs, 2), "failed_calls": len(failed),
           "failed_credits_est": sum(x["credits_est"] for x in failed),
           "implied_stt_rate_if_tts_1_per_char": None if used is None or not stt_secs else round((used - tts_chars) / stt_secs, 3)}
    tts_ok = [x for x in ok if x["op"] == "tts"]
    out["mean_tts_latency_s"] = round(sum(x["latency_s"] for x in tts_ok) / max(1, len(tts_ok)), 3)
    stt_ok = [x for x in ok if x["op"] == "stt"]
    out["mean_stt_latency_s"] = round(sum(x["latency_s"] for x in stt_ok) / max(1, len(stt_ok)), 3)
    s5 = r.get("s5") or []
    cps = [x["chars"] / x["dur"] for x in s5 if x.get("dur")]
    out["s5_chars_per_audio_second_mean"] = round(sum(cps) / len(cps), 2) if cps else None
    save_res("s8", out)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    for st in sys.argv[1:]:
        print(f"\n===== {st} =====")
        globals()[st]()
