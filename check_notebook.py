import json, os, sys
sys.path = [p for p in sys.path if os.path.basename(os.path.normpath(p)) not in ("src", "tests")]
nb = json.load(open("notebook/gradium_voice_verifier.ipynb", encoding="utf-8"))
import types
mod = types.ModuleType("nbtest"); sys.modules["nbtest"] = mod; ns = mod.__dict__
mods = [c for c in nb["cells"] if c["cell_type"] == "code" and "".join(c["source"]).startswith("from __future__")]
for c in mods:
    exec(compile("".join(c["source"]), "cell", "exec"), ns)
print("modules executed", len(mods))
from_tone = ns["tone_wav"]
class V:
    def can_afford(self, t): return True
    def speak(self, t, *, tag, temp):
        return {"audio": from_tone(0.3), "transcript": "Invoice total, rupees 15,000.", "tts_session": "mock-t", "stt_session": "mock-s", "credits": 10, "tts_latency": 0.0, "stt_latency": 0.0}
rep = ns["read_document"]("Invoice total: ₹15,000", ns["DocumentConfig"](default_currency="INR"), voice=V())
print(rep.counts()["VERIFIED"], len(ns["report_html"](rep)) > 100)

import types as _t
class _R:
    status_code = 200
    def json(self): return {"remaining_credits": 120000, "allocated_credits": 120000}
class _S:
    def get(self, *a, **k): return _R()
os.environ["GRADIUM_API_KEY"] = "notebook-structure-test-not-a-real-key"
c = ns["build_client"]("check_ledger.jsonl", "chk", ns["RunConfig"](), auto_budget=True, session=_S())
print("auto_budget caps", c.guard.cfg["phase_caps"], c.guard.cfg["reserve_emergency"], c.guard.cfg["reserve_submission"])
os.remove("check_ledger.jsonl") if os.path.exists("check_ledger.jsonl") else None
