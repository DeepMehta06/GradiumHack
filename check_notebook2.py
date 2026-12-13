import json, os, sys, types
sys.path = [p for p in sys.path if os.path.basename(os.path.normpath(p)) not in ("src", "tests")]
nb = json.load(open("notebook/gradium_voice_verifier.ipynb", encoding="utf-8"))
mod = types.ModuleType("nbtest"); sys.modules["nbtest"] = mod; ns = mod.__dict__
cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
for c in cells:
    if c.startswith("from __future__"):
        exec(compile(c, "cell", "exec"), ns)
by = lambda key: next(c for c in cells if key in c)
exec(by("Zero-credit check"), ns)
exec(by("Integrity check only"), ns)

class G:
    def can_afford(self, phase, est): return True
class Stub:
    """MOCK client for flow check only: returns fixed transcripts, no network."""
    guard = G()
    def credits(self): return {"remaining_credits": 1}
    def tts(self, text, **kw):
        return types.SimpleNamespace(audio=ns["tone_wav"](0.3), session_id="stub-tts", latency_s=0.0, credits_est=len(text))
    def stt(self, wav, **kw):
        return types.SimpleNamespace(text="Debit 1,000 rupees. Credit 44,700 rupees.", session_id="stub-stt", latency_s=0.0, credits_est=3)
ns["client"] = Stub(); ns["DocumentConfig"] = ns["DocumentConfig"]
exec(by("FINDING_INPUTS"), ns)
print("findings entries", len(ns["findings"]))
exec(by("N = 3"), ns)
