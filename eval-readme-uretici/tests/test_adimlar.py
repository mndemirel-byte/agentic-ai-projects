"""Ara sürümlerin (cozum/adim_1.py … adim_6.py) kendi başına çalıştığını doğrular. Gerçek API çağrısı yapmaz.

Her ara sürüm, rehberdeki o adımın sonunda dosyanın ulaşması gereken hâldir; öğrenci takıldığında ara sürümden
devam edebilmelidir.
"""

import json
import tempfile
import unittest
from pathlib import Path

from test_readmegen import BILDIRIM_README, DATASET
from yardimci import IYI_README, KUSURLU_README, SahteIstemci, calistir, hakem, modul_yukle


class AraSurumler(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.klasor = Path(self.tmp.name)
        self.dataset = str(self.klasor / "dataset.yaml")
        Path(self.dataset).write_text(DATASET, encoding="utf-8")

    def uret(self, modul, readmeler, ad="v1"):
        cikti = str(self.klasor / f"{ad}.jsonl")
        kod, out, err = calistir(modul, ["--dataset", self.dataset, "run", "--out", cikti], SahteIstemci(readmeler))
        self.assertEqual(kod, 0, err)
        return cikti

    def degerlendir(self, modul, run_dosyasi, hakem_yanitlari):
        kod, out, err = calistir(modul, ["--dataset", self.dataset, "eval", run_dosyasi], SahteIstemci(hakem_yanitlari))
        self.assertEqual(kod, 0, err)
        return run_dosyasi.replace(".jsonl", ".eval.jsonl"), out

    def test_adim_1_generate(self):
        modul = modul_yukle("adim_1")
        kod, out, _ = calistir(modul, ["generate", "repolar/desi-hesap"], SahteIstemci([IYI_README]))
        self.assertEqual(kod, 0)
        self.assertIn("# desi-hesap", out)
        self.assertIn("3 dosya", out)

    def test_adim_2_run(self):
        modul = modul_yukle("adim_2")
        cikti = self.uret(modul, [IYI_README, BILDIRIM_README])
        kayitlar = [json.loads(s) for s in Path(cikti).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([k["case"] for k in kayitlar], ["desi-hesap", "bildirim-servisi"])
        self.assertEqual(kayitlar[0]["dataset_surumu"], "test-v1")

    def test_adim_3_kontroller_api_cagirmaz(self):
        modul = modul_yukle("adim_3")
        cikti = self.uret(modul, [KUSURLU_README, BILDIRIM_README])
        eval_dosyasi, out = self.degerlendir(modul, cikti, [])  # yanıtsız sahte istemci: çağrı olsaydı test düşerdi
        self.assertIn("Tüm kontrollerden geçen: 1/2 case", out)
        self.assertIn("geçiyor: Lisans, Python 3.8", out)
        self.assertNotIn("hakem", Path(eval_dosyasi).read_text(encoding="utf-8"))

    def test_adim_4_hakem(self):
        modul = modul_yukle("adim_4")
        cikti = self.uret(modul, [IYI_README, BILDIRIM_README])
        eval_dosyasi, out = self.degerlendir(modul, cikti, [hakem(5, 4, 4), hakem(4, 4, 5)])
        self.assertIn("5/4/4", out)
        kayit = json.loads(Path(eval_dosyasi).read_text(encoding="utf-8").splitlines()[1])
        self.assertEqual(kayit["hakem"]["netlik"]["puan"], 5)
        kod, out, _ = calistir(modul, ["--dataset", self.dataset, "eval", cikti, "--no-judge"])
        self.assertEqual(kod, 0)
        self.assertIn("--no-judge", out)

    def test_adim_5_rapor(self):
        modul = modul_yukle("adim_5")
        cikti = self.uret(modul, [IYI_README, BILDIRIM_README])
        eval_dosyasi, _ = self.degerlendir(modul, cikti, [hakem(5, 4, 4), hakem(4, 4, 5)])
        kod, out, _ = calistir(modul, ["report", eval_dosyasi])
        self.assertEqual(kod, 0)
        self.assertIn("composite                    0,86", out)
        kod, out, _ = calistir(modul, ["report", eval_dosyasi, "--case", "desi-hesap"])
        self.assertIn("Composite: 0,88", out)

    def test_adim_6_karsilastirma(self):
        modul = modul_yukle("adim_6")
        v1, _ = self.degerlendir(modul, self.uret(modul, [KUSURLU_README, BILDIRIM_README], "v1"), [hakem(3, 4, 3), hakem(4, 4, 4)])
        v2, _ = self.degerlendir(modul, self.uret(modul, [IYI_README, BILDIRIM_README], "v2"), [hakem(5, 4, 4), hakem(3, 4, 3)])
        kod, out, _ = calistir(modul, ["compare", v1, v2])
        self.assertEqual(kod, 0)
        self.assertIn("iyileşti: 1  |  geriledi: 1  |  aynı: 0", out)
        self.assertIn("GERİLEDİ", out)


if __name__ == "__main__":
    unittest.main()
