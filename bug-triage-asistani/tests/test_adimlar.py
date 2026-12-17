"""Ara sürümlerin (cozum/adim_1.py … adim_6.py) kendi başına çalıştığını doğrular. Gerçek API çağrısı yapmaz.

Her ara sürüm, rehberdeki o adımın sonunda dosyanın ulaşması gereken hâldir; öğrenci takıldığında ara sürümden
devam edebilmelidir.
"""

import json
import tempfile
import unittest
from pathlib import Path

from yardimci import PROJE, SahteIstemci, calistir, karar, modul_yukle, olgular

RAPOR = str(PROJE / "raporlar" / "01_iptal_hatasi.md")
IZINDE = karar(suggested_assignee="ayse")


class AraSurumler(unittest.TestCase):
    def test_adim_1_serbest_json(self):
        modul = modul_yukle("adim_1")
        kod, out, _ = calistir(modul, ["triage", RAPOR], SahteIstemci(["```json\n" + karar() + "\n```"]))
        self.assertEqual(kod, 0)
        self.assertIn("JSON çözülemedi", out)
        bozuk = json.dumps({**json.loads(karar()), "severity": "P1"})
        kod, out, _ = calistir(modul, ["triage", RAPOR], SahteIstemci([bozuk.replace('"priority"', '"oncelik"')]))
        self.assertIn("eksik: priority; fazladan: oncelik, severity", out)

    def test_adim_2_sema(self):
        modul = modul_yukle("adim_2")
        kod, out, _ = calistir(modul, ["schema"])
        self.assertEqual(kod, 0)
        self.assertIn("Karar (Triage)", out)
        istemci = SahteIstemci([IZINDE])
        kod, out, _ = calistir(modul, ["triage", RAPOR], istemci)
        self.assertEqual(kod, 0)
        self.assertIn("Sorumlu    : ayse", out)
        self.assertEqual(istemci.cagrilar[0]["output_config"]["format"]["type"], "json_schema")

    def test_adim_3_is_kurallari(self):
        modul = modul_yukle("adim_3")
        kod, out, _ = calistir(modul, ["triage", RAPOR], SahteIstemci([IZINDE]))
        self.assertEqual(kod, 3)
        self.assertIn("15 Aralık'a kadar yıllık izinde", out)
        kod, _, _ = calistir(modul, ["triage", RAPOR, "--no-rules"], SahteIstemci([IZINDE]))
        self.assertEqual(kod, 0)

    def test_adim_4_yeniden_deneme(self):
        modul = modul_yukle("adim_4")
        istemci = SahteIstemci([IZINDE, karar()])
        kod, out, _ = calistir(modul, ["triage", RAPOR], istemci)
        self.assertEqual(kod, 0)
        self.assertEqual(len(istemci.cagrilar), 2)
        kod, _, _ = calistir(modul, ["triage", RAPOR, "--max-retries", "0"], SahteIstemci([IZINDE]))
        self.assertEqual(kod, 3)

    def test_adim_5_yedek_model(self):
        modul = modul_yukle("adim_5")
        istemci = SahteIstemci([IZINDE, karar()])
        kod, out, _ = calistir(modul, ["triage", RAPOR, "--max-retries", "0"], istemci)
        self.assertEqual(kod, 0)
        self.assertEqual(istemci.cagrilar[1]["model"], "claude-sonnet-5-5")
        kod, out, _ = calistir(modul, ["triage", RAPOR, "--max-retries", "0", "--no-fallback"], SahteIstemci([IZINDE]))
        self.assertEqual(kod, 3)
        self.assertIn('"status": "needs_human"', out)

    def test_adim_6_zincir(self):
        modul = modul_yukle("adim_6")
        with tempfile.TemporaryDirectory() as d:
            cikti = Path(d) / "s.json"
            kod, out, _ = calistir(modul, ["triage", RAPOR, "--out", str(cikti)], SahteIstemci([olgular(), karar()]))
            self.assertEqual(kod, 0)
            self.assertEqual(json.loads(cikti.read_text(encoding="utf-8"))["durum"], "tamam")
        self.assertIn("Adım A — olgu çıkarma", out)


if __name__ == "__main__":
    unittest.main()
