"""cozum/adim_N.py ara sürümlerinin çalıştığını doğrular (gerçek API çağrısı yapmaz)."""

import contextlib
import importlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cozum"))
sys.path.insert(0, str(ROOT / "tests"))

from test_reviewer import DIFF_SQL, FREE_TEXT, FakeClient  # noqa: E402

# Her adım için çalıştırılacak komutlar, beklenen çıkış kodu ve çıktıda beklenen metin. {tmp} geçici klasördür.
PLAN = {
    1: [(["review", DIFF_SQL], 0, FREE_TEXT.splitlines()[0])],
    2: [(["prompt"], 0, "5 katman"),
        (["review", DIFF_SQL], 0, "girdi 3.000 token")],
    3: [(["review", DIFF_SQL, "--out", "{tmp}/x.json"], 0, "Kaydedildi")],
    4: [(["prompt", "--diff", DIFF_SQL], 0, "user mesajı"),
        (["review", DIFF_SQL, "--out", "{tmp}/x.json"], 0, "İş kuralları")],
    5: [(["prompt"], 0, "2 few-shot örneği"),
        (["review", DIFF_SQL, "--no-examples", "--out", "{tmp}/x.json"], 0, "Kaydedildi")],
    6: [(["review", DIFF_SQL, "--out", "{tmp}/x.json"], 0, "Kaydedildi"),
        (["report", "{tmp}/x.json", "--format", "md"], 0, "### Otomatik code review"),
        (["report", "{tmp}/x.json", "--fail-on", "high"], 1, "çıkış kodu 1")],
}


class StepSnapshotTests(unittest.TestCase):
    def test_each_step_runs(self):
        for n, commands in PLAN.items():
            with self.subTest(adim=n), tempfile.TemporaryDirectory() as tmp:
                module = importlib.import_module(f"adim_{n}")
                client = FakeClient()
                for argv, expected_code, expected in commands:
                    argv = [a.replace("{tmp}", tmp) for a in argv]
                    buffer = io.StringIO()
                    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                        code = module.main(argv, client=client)
                    self.assertEqual(code, expected_code, buffer.getvalue())
                    self.assertIn(expected, buffer.getvalue())

    def test_first_steps_send_free_text_requests(self):
        for n, has_system in ((1, False), (2, True)):
            with self.subTest(adim=n):
                client = FakeClient()
                with contextlib.redirect_stdout(io.StringIO()):
                    importlib.import_module(f"adim_{n}").main(["review", DIFF_SQL], client=client)
                self.assertNotIn("output_config", client.calls[0]["extra"])
                self.assertEqual(client.calls[0]["system"] is not None, has_system)


if __name__ == "__main__":
    unittest.main()
