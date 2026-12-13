import unittest
from gr_audio import tone_wav
from gr_core import DocumentConfig
from gr_pipeline import read_document
from gr_ui import preview_html, report_html, to_csv, to_json

CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")


class V:
    def can_afford(self, t): return True
    def speak(self, t, *, tag, temp):
        return {"audio": tone_wav(0.3), "transcript": "Invoice total, rupees 15,000. <script>x</script>", "tts_session": "mock-t", "stt_session": "mock-s", "credits": 10, "tts_latency": 0.0, "stt_latency": 0.0}


class TestUi(unittest.TestCase):
    def test_preview_flags_ambiguity(self):
        h = preview_html("Due Date: 03/04/2026\nInvoice total: ₹15,000", DocumentConfig(default_currency="INR"))
        self.assertIn("ambiguous", h)
        self.assertIn("fifteen thousand rupees", h)

    def test_report_escapes_and_exports(self):
        rep = read_document("Invoice total: ₹15,000", CFG, voice=V())
        h = report_html(rep)
        self.assertIn("VERIFIED", h)
        self.assertNotIn("<script>", h)
        self.assertIn("mock-t", h)
        self.assertIn("invoice_total", to_csv(rep))
        self.assertIn('"VERIFIED"', to_json(rep))


if __name__ == "__main__":
    unittest.main()


class TestFallbacks(unittest.TestCase):
    def test_text_fallback_when_ipython_display_lacks_html(self):
        import sys, types, io, contextlib
        fake = types.ModuleType("IPython.display")
        saved = sys.modules.get("IPython.display")
        sys.modules["IPython.display"] = fake
        try:
            from gr_ui import show, show_preview
            rep = read_document("Invoice total: ₹15,000", CFG, voice=V())
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                show_preview("Invoice total: ₹15,000", CFG)
                show(rep)
            out = buf.getvalue()
        finally:
            if saved is not None:
                sys.modules["IPython.display"] = saved
            else:
                del sys.modules["IPython.display"]
        self.assertIn("invoice_total", out)
        self.assertIn("audio widget unavailable", out)
        self.assertNotIn("<table", out)
