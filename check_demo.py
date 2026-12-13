import os, sys, types, shutil
sys.path.insert(0, "src")
import gr_demo
from gr_audio import tone_wav
gr_demo.controls(4)
print(gr_demo.sealed_check())
class G:
    def can_afford(self, phase, est): return True
class Stub:
    """MOCK client for flow check only."""
    guard = G()
    def credits(self): return {"remaining_credits": 1}
    def tts(self, text, **kw): return types.SimpleNamespace(audio=tone_wav(0.3), session_id="stub-tts", latency_s=0.0, credits_est=len(text))
    def stt(self, wav, **kw): return types.SimpleNamespace(text="debit 1,000 rupees", session_id="stub-stt", latency_s=0.0, credits_est=3)
f = gr_demo.findings(Stub(), path="tmp_check/findings.json")
gr_demo.bench(Stub(), 1, arms=("A", "C"), run_dir="tmp_check/bench")
shutil.rmtree("tmp_check", ignore_errors=True); shutil.rmtree("artifacts/findings", ignore_errors=True); shutil.rmtree("artifacts/audio", ignore_errors=True)
