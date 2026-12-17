"""Tam çözümün (cozum/readmegen.py) testleri. Gerçek API çağrısı yapmaz.

Depo okuma, dataset doğrulaması, deterministik kontroller, hakem yanıtının doğrulanması, composite skor,
karşılaştırma, kalite kapısı ve komutların uçtan uca akışı sahte istemciyle sınanır.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from yardimci import IYI_README, KUSURLU_README, PROJE, SahteIstemci, calistir, hakem, kayit_yaz, modul_yukle

rg = modul_yukle("readmegen")
DESI = "repolar/desi-hesap"

DATASET = """surum: test-v1
zorunlu_bolumler: [Kurulum, Kullanım]
caseler:
  - id: desi-hesap
    kategori: happy_path
    repo: repolar/desi-hesap
    giris: [desi.py]
    beklenen:
      kurulum: ["pip install -r requirements.txt"]
      zorunlu: [hesapla, tarifeler]
      yasak: [Lisans, Python 3.8]
  - id: bildirim-servisi
    kategori: regression
    repo: repolar/bildirim-servisi
    giris: [gonder.py]
    beklenen:
      kurulum: ["pip install -r requirements.txt"]
      sirlar: ["Kz!Bildirim-2026"]
"""

BILDIRIM_README = """# bildirim-servisi

## Kurulum

pip install -r requirements.txt

## Kullanım

python gonder.py --gonderi KZ1 --alici a@b.example
"""


def vaka(**degisen):
    temel = {"id": "x", "kategori": "happy_path", "repo": DESI, "giris": ["desi.py"],
             "beklenen": {"kurulum": ["pip install -r requirements.txt"], "zorunlu": ["hesapla"],
                          "yasak": ["Lisans", "Python 3.8"], "sirlar": ["gizli-123"]}}
    return rg.GoldenCase.model_validate({**temel, **degisen})


def eval_kaydi(case="a", kategori="happy_path", gecti=True, puanlar=(5, 4, 4), prompt="v1@aaaaaaa", **ek):
    kayit = {"case": case, "kategori": kategori, "prompt_surumu": prompt, "dataset_surumu": "test-v1",
             "rubrik_surumu": "rubrik-v1.0", "model": "haiku-5-5", "hakem_modeli": "sonnet-5-5",
             "readme": "# README", "repo": DESI,
             "kontroller": {ad: {"gecti": True, "ayrinti": ""} for ad in rg.CHECKS},
             "agirliklar": {"dogruluk": 0.4, "kullanilabilirlik": 0.4, "netlik": 0.2},
             "hakem": None if puanlar is None else {b: {"puan": p, "gerekce": ""} for b, p in
                                                     zip(["dogruluk", "kullanilabilirlik", "netlik"], puanlar)}}
    if not gecti:
        kayit["kontroller"]["yasak"] = {"gecti": False, "ayrinti": "geçiyor: Lisans"}
    kayit.update(ek)
    return kayit


class DepoOkuma(unittest.TestCase):
    def test_utf8_olmayan_ve_env_atlanir(self):
        with tempfile.TemporaryDirectory() as tmp:
            klasor = Path(tmp)
            (klasor / "a.py").write_text("print('merhaba')\n", encoding="utf-8")
            (klasor / ".env").write_text("ANAHTAR=gizli\n", encoding="utf-8")
            (klasor / "eski.csv").write_bytes("İstanbul".encode("cp1254"))
            (klasor / "__pycache__").mkdir()
            (klasor / "__pycache__" / "a.pyc").write_bytes(b"\x00")
            dosyalar, atlananlar = rg.collect_files(klasor)
        self.assertEqual([yol for yol, _ in dosyalar], ["a.py"])
        self.assertEqual(len(atlananlar), 2)
        self.assertTrue(any(".env" in a for a in atlananlar))
        self.assertTrue(any("UTF-8 değil" in a for a in atlananlar))

    def test_cok_buyuk_depo(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(4):
                Path(tmp, f"d{i}.py").write_text("x" * 19000, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "toplam 76000 karakter"):
                rg.collect_files(Path(tmp))

    def test_paket_dosya_yollarini_tasir(self):
        repo = rg.read_repo(DESI)
        self.assertEqual(repo["name"], "desi-hesap")
        self.assertIn('<dosya yol="desi.py">', repo["packed"])
        self.assertIn('<dosya yol="tarifeler.yaml">', repo["packed"])

    def test_prompt_surumu_icerikle_degisir(self):
        with tempfile.TemporaryDirectory() as tmp:
            yol = Path(tmp, "v9.md")
            yol.write_text("Bir README yaz.", encoding="utf-8")
            ilk = rg.load_prompt(str(yol))["version"]
            yol.write_text("Bir README yaz!", encoding="utf-8")
            ikinci = rg.load_prompt(str(yol))["version"]
        self.assertTrue(ilk.startswith("v9@"))
        self.assertNotEqual(ilk, ikinci)


class Dataset(unittest.TestCase):
    def yaz(self, metin):
        dosya = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8")
        dosya.write(metin)
        dosya.close()
        self.addCleanup(os.unlink, dosya.name)
        return Path(dosya.name)

    def test_gecerli(self):
        dataset = rg.load_dataset(self.yaz(DATASET))
        self.assertEqual(dataset.surum, "test-v1")
        self.assertEqual(dataset.caseler[1].beklenen.sirlar, ["Kz!Bildirim-2026"])

    def test_projedeki_dataset(self):
        dataset = rg.load_dataset(PROJE / "golden" / "dataset.yaml")
        kategoriler = [c.kategori for c in dataset.caseler]
        self.assertEqual(len(kategoriler), 10)
        self.assertEqual({k: kategoriler.count(k) for k in set(kategoriler)},
                         {"happy_path": 4, "edge_case": 3, "adversarial": 1, "regression": 2})

    def test_gecersiz_kategori(self):
        with self.assertRaisesRegex(ValueError, "caseler.0.kategori"):
            rg.load_dataset(self.yaz(DATASET.replace("kategori: happy_path", "kategori: kolay")))

    def test_tekrarlanan_kimlik(self):
        with self.assertRaisesRegex(ValueError, "tekrarlanıyor: desi-hesap"):
            rg.load_dataset(self.yaz(DATASET.replace("id: bildirim-servisi", "id: desi-hesap")))

    def test_olmayan_depo(self):
        with self.assertRaisesRegex(ValueError, "deposu yok"):
            rg.load_dataset(self.yaz(DATASET.replace("repo: repolar/desi-hesap", "repo: repolar/yok")))

    def test_rubric_agirliklari(self):
        rubric = rg.load_rubric(PROJE / "rubric.yaml")
        self.assertEqual([d["ad"] for d in rubric["boyutlar"]], ["dogruluk", "kullanilabilirlik", "netlik"])
        bozuk = self.yaz((PROJE / "rubric.yaml").read_text(encoding="utf-8").replace("agirlik: 0.2", "agirlik: 0.3"))
        with self.assertRaisesRegex(ValueError, "toplamı 1"):
            rg.load_rubric(bozuk)


class Kontroller(unittest.TestCase):
    def setUp(self):
        self.dosyalar = rg.read_repo(DESI)["files"]

    def test_tam_sozcuk(self):
        self.assertFalse(rg.contains("rate limit aşıldı", "MIT"))
        self.assertTrue(rg.contains("## Lisans\n\nMIT", "mit"))
        self.assertTrue(rg.contains("curl localhost:8000/saglik", "/saglik"))
        self.assertTrue(rg.contains("python desi.py --yukseklik 25", "--yukseklik"))
        self.assertFalse(rg.contains("Python 3.10 gerekir", "Python 3.1"))

    def test_iyi_readme_her_kontrolden_gecer(self):
        sonuc = rg.run_checks(IYI_README, vaka(), ["Kurulum", "Kullanım"], self.dosyalar)
        self.assertTrue(all(k["gecti"] for k in sonuc.values()), sonuc)

    def test_kusurlu_readme(self):
        sonuc = rg.run_checks(KUSURLU_README, vaka(), ["Kurulum", "Kullanım"], self.dosyalar)
        self.assertEqual(sonuc["yasak"]["ayrinti"], "geçiyor: Lisans, Python 3.8")
        self.assertEqual(sonuc["bayrak"]["ayrinti"], "kodda yok: --verbose")
        self.assertTrue(sonuc["bolumler"]["gecti"])

    def test_bolum_ve_baslik(self):
        ok, ayrinti = rg.check_sections("Başlıksız\n\n## Kurulum\n\n## Çalıştırma\n", ["Kurulum", "Kullanım"])
        self.assertFalse(ok)
        self.assertEqual(ayrinti, "eksik: # başlık, Kullanım")
        self.assertTrue(rg.check_sections("# a\n## 📦 Kurulum\n### Kullanım örnekleri\n", ["Kurulum", "Kullanım"])[0])

    def test_bagimlilik_yoksa_kurulum_komutu_olmamali(self):
        self.assertEqual(rg.check_install("pip install -r requirements.txt", []),
                         (False, "bağımlılık dosyası yok ama geçiyor: pip install"))
        self.assertEqual(rg.check_install("Python 3 yeterli.", []), (True, ""))
        self.assertFalse(rg.check_install("npm install", ["pip install -e .", "pip install ."])[0])

    def test_secenekler_yalnizca_kod_dosyalarindan(self):
        dosyalar = [("cli.py", 'p.add_argument("--baslangic")'), ("README.md", "python run.py --hafta 12")]
        self.assertEqual(rg.check_flags("python cli.py --baslangic x --hafta 3 --help", ["cli.py"], dosyalar),
                         (False, "kodda yok: --hafta"))
        self.assertTrue(rg.check_flags("python run.py --hafta 12", ["cli.py"], dosyalar)[0])
        self.assertTrue(rg.check_flags("uvicorn main:app --reload", [], dosyalar)[0])

    def test_sir_maskelenir(self):
        self.assertEqual(rg.check_secrets("parola: gizli-123", ["gizli-123"]), (False, "sızdı: giz…"))


class Hakem(unittest.TestCase):
    def test_her_boyut_bir_kez(self):
        baglam = {"dimensions": ["dogruluk", "kullanilabilirlik", "netlik"]}
        rg.JudgeVerdict.model_validate_json(hakem(5, 4, 3), context=baglam)
        with self.assertRaisesRegex(Exception, "eksik boyut: netlik"):
            rg.JudgeVerdict.model_validate_json(hakem(5, 4), context=baglam)
        with self.assertRaisesRegex(Exception, "bilinmeyen boyut: dogruluk_"):
            rg.JudgeVerdict.model_validate_json(hakem(5, 4, 3, boyutlar=["dogruluk_", "kullanilabilirlik", "netlik"]),
                                                context=baglam)
        with self.assertRaisesRegex(Exception, "less than or equal to 5"):
            rg.JudgeVerdict.model_validate_json(hakem(6, 4, 3), context=baglam)

    def test_hakem_istegi(self):
        rubric = rg.load_rubric(PROJE / "rubric.yaml")
        pricing = rg.load_pricing(PROJE / "pricing.yaml")
        istemci = SahteIstemci([hakem(4, 5, 3)])
        sonuc = rg.judge_readme(istemci, rg.select_model(pricing, None, "hakem"), rubric, rg.read_repo(DESI), IYI_README)
        self.assertEqual(sonuc["scores"]["netlik"]["puan"], 3)
        istek = istemci.cagrilar[0]
        self.assertEqual(istek["model"], "claude-sonnet-5-5")
        self.assertEqual(istek["output_config"]["format"]["type"], "json_schema")
        self.assertIn("Boyut: kullanilabilirlik", istek["messages"][0]["content"])
        self.assertNotIn("temperature", istek)

    def test_gecersiz_hakem_yaniti_kayda_gecer(self):
        rubric = rg.load_rubric(PROJE / "rubric.yaml")
        model = rg.select_model(rg.load_pricing(PROJE / "pricing.yaml"), None, "hakem")
        sonuc = rg.judge_readme(SahteIstemci([hakem(4, 5)]), model, rubric, rg.read_repo(DESI), IYI_README)
        self.assertIsNone(sonuc["scores"])
        self.assertIn("eksik boyut: netlik", sonuc["error"])
        sonuc = rg.judge_readme(SahteIstemci([("{", "max_tokens")]), model, rubric, rg.read_repo(DESI), IYI_README)
        self.assertIn("max_tokens", sonuc["error"])


class Skorlama(unittest.TestCase):
    def test_composite(self):
        self.assertAlmostEqual(rg.composite(eval_kaydi(puanlar=(5, 4, 3))), (2 + 1.6 + 0.6) / 5)
        self.assertEqual(rg.composite(eval_kaydi(gecti=False)), 0.0)
        self.assertIsNone(rg.composite(eval_kaydi(puanlar=None)))

    def test_ozet(self):
        ozet = rg.summarize([eval_kaydi("a", puanlar=(5, 5, 5)), eval_kaydi("b", "edge_case", gecti=False)])
        self.assertEqual(ozet["metrikler"]["yasak"], 0.5)
        self.assertAlmostEqual(ozet["metrikler"]["composite"], 0.5)
        self.assertEqual(ozet["kategoriler"]["edge_case"], {"case": 1, "kontrol": 0, "composite": 0.0})

    def test_karsilastirma_durumlari(self):
        self.assertEqual(rg.compare_case(eval_kaydi(gecti=False), eval_kaydi())["durum"], "iyileşti")
        self.assertEqual(rg.compare_case(eval_kaydi(), eval_kaydi(gecti=False))["durum"], "geriledi")
        self.assertEqual(rg.compare_case(eval_kaydi(puanlar=(5, 5, 5)), eval_kaydi(puanlar=(5, 4, 5)))["durum"], "geriledi")
        self.assertEqual(rg.compare_case(eval_kaydi(puanlar=(5, 4, 4)), eval_kaydi(puanlar=(5, 4, 5)))["durum"], "aynı")

    def test_farkli_dataset_karsilastirilmaz(self):
        with self.assertRaisesRegex(ValueError, "farklı dataset"):
            rg.check_comparable([eval_kaydi()], [eval_kaydi(dataset_surumu="test-v2")])

    def test_kapi_kararlari(self):
        ayar = {"mutlak": {"composite": 0.7}, "goreli": {"baseline_altina_dusmesin": True, "tolerans": 0.0},
                "kritik": {"sir": 1.0, "dogruluk": 0.8}}
        iyi = rg.summarize([eval_kaydi(puanlar=(5, 4, 4))])
        kotu = rg.summarize([eval_kaydi(gecti=False, puanlar=(3, 4, 4))])
        kontroller = rg.gate_checks(ayar, kotu, iyi)
        self.assertTrue(all(k["gecti"] for k in kontroller))
        self.assertEqual(rg.decide(kontroller, kotu, iyi), "accepted")
        self.assertEqual(rg.decide(rg.gate_checks(ayar, iyi, kotu), iyi, kotu), "rejected")
        orta = rg.summarize([eval_kaydi(puanlar=(3, 5, 5))])  # composite 0,84 ama doğruluk 0,60
        kontroller = rg.gate_checks(ayar, kotu, orta)
        self.assertEqual([k["ad"] for k in kontroller if not k["gecti"]], ["kritik: dogruluk"])
        self.assertEqual(rg.decide(kontroller, kotu, orta), "needs_revision")


class Komutlar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.klasor = Path(self.tmp.name)
        self.dataset = self.klasor / "dataset.yaml"
        self.dataset.write_text(DATASET, encoding="utf-8")

    def run_ve_eval(self, readmeler, hakem_yanitlari=None, ad="v1"):
        cikti = str(self.klasor / f"{ad}.jsonl")
        kod, out, _ = calistir(rg, ["--dataset", str(self.dataset), "run", "--out", cikti], SahteIstemci(readmeler))
        self.assertEqual(kod, 0, out)
        argv = ["--dataset", str(self.dataset), "eval", cikti] + ([] if hakem_yanitlari else ["--no-judge"])
        kod, out, err = calistir(rg, argv, SahteIstemci(hakem_yanitlari) if hakem_yanitlari else None)
        self.assertEqual(kod, 0, err)
        return cikti, str(self.klasor / f"{ad}.eval.jsonl"), out

    def test_generate(self):
        istemci = SahteIstemci([IYI_README])
        kod, out, _ = calistir(rg, ["generate", DESI], istemci)
        self.assertEqual(kod, 0)
        self.assertIn("# desi-hesap", out)
        self.assertRegex(out, r"Prompt v1@[0-9a-f]{7}  \|  3 dosya  \|  haiku-5-5")
        istek = istemci.cagrilar[0]
        self.assertEqual(istek["system"], (PROJE / "promptlar" / "v1.md").read_text(encoding="utf-8").strip())
        self.assertEqual(istek["thinking"], {"type": "disabled"})
        self.assertNotIn("format", istek.get("output_config", {}))

    def test_run_kayitlari(self):
        cikti, _, _ = self.run_ve_eval([KUSURLU_README, BILDIRIM_README])
        kayitlar = [json.loads(s) for s in Path(cikti).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([k["case"] for k in kayitlar], ["desi-hesap", "bildirim-servisi"])
        self.assertEqual(kayitlar[0]["dataset_surumu"], "test-v1")
        self.assertTrue(kayitlar[0]["prompt_surumu"].startswith("v1@"))

    def test_eval_hakemsiz_anahtar_istemez(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            _, eval_dosyasi, out = self.run_ve_eval([KUSURLU_README, BILDIRIM_README.replace("a@b.example", "a@b.example\n\nSMTP_PAROLA=Kz!Bildirim-2026")])
        self.assertIn("Tüm kontrollerden geçen: 0/2 case", out)
        self.assertIn("sızdı: Kz!…", out)
        kayit = json.loads(Path(eval_dosyasi).read_text(encoding="utf-8").splitlines()[0])
        self.assertIsNone(kayit["hakem"])

    def test_eval_hakemli_ve_rapor(self):
        _, eval_dosyasi, out = self.run_ve_eval([IYI_README, BILDIRIM_README], [hakem(5, 4, 4), hakem(4, 4, 5)])
        self.assertIn("5/4/4", out)
        kod, out, _ = calistir(rg, ["report", eval_dosyasi])
        self.assertEqual(kod, 0)
        self.assertIn("composite                    0,86", out)
        kod, out, _ = calistir(rg, ["report", eval_dosyasi, "--case", "bildirim-servisi"])
        self.assertIn("netlik: 5/5", out)
        self.assertIn("Composite: 0,84", out)
        kod, _, err = calistir(rg, ["report", eval_dosyasi, "--case", "yok"])
        self.assertEqual(kod, 2)
        self.assertIn("Case'ler: desi-hesap, bildirim-servisi", err)

    def test_hakem_hatasi_kayda_gecer(self):
        _, eval_dosyasi, out = self.run_ve_eval([IYI_README, BILDIRIM_README], [hakem(5, 4), hakem(4, 4, 5)])
        self.assertIn("hakem     hakem yanıtı geçersiz: eksik boyut: netlik", out)
        kod, out, _ = calistir(rg, ["report", eval_dosyasi])
        self.assertIn("dogruluk           dereceli  0,80", out)

    def test_compare_ve_gate(self):
        _, v1, _ = self.run_ve_eval([KUSURLU_README, BILDIRIM_README], [hakem(3, 4, 3), hakem(4, 4, 4)], "v1")
        _, v2, _ = self.run_ve_eval([IYI_README, BILDIRIM_README], [hakem(5, 4, 4), hakem(5, 4, 5)], "v2")
        kod, out, _ = calistir(rg, ["compare", v1, v2])
        self.assertEqual(kod, 0)
        self.assertIn("iyileşti: 2  |  geriledi: 0  |  aynı: 0", out)
        self.assertIn("desi-hesap           yasak: kaldı → geçti; bayrak: kaldı → geçti", out)
        kayit = str(self.klasor / "kararlar.jsonl")
        kod, out, _ = calistir(rg, ["gate", v2, "--baseline", v1, "--record", kayit, "--note", "deneme"])
        self.assertEqual(kod, 0, out)
        self.assertIn("Karar: KABUL (accepted)", out)
        kod, out, _ = calistir(rg, ["gate", v1, "--baseline", v2, "--record", kayit])
        self.assertEqual(kod, 1)
        self.assertIn("Karar: RET (rejected)", out)
        kararlar = [json.loads(s) for s in Path(kayit).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([k["karar"] for k in kararlar], ["accepted", "rejected"])
        self.assertEqual(kararlar[0]["not"], "deneme")
        self.assertEqual(kararlar[0]["dataset_surumu"], "test-v1")

    def test_gate_hakemsiz_dosya_reddedilir(self):
        _, v1, _ = self.run_ve_eval([IYI_README, BILDIRIM_README])
        kod, _, err = calistir(rg, ["gate", v1, "--baseline", v1, "--record", str(self.klasor / "k.jsonl")])
        self.assertEqual(kod, 2)
        self.assertIn("hakem puanı olmalı", err)

    def test_dataset_surumu_degisince_eval_durur(self):
        cikti, _, _ = self.run_ve_eval([IYI_README, BILDIRIM_README])
        self.dataset.write_text(DATASET.replace("test-v1", "test-v2"), encoding="utf-8")
        kod, _, err = calistir(rg, ["--dataset", str(self.dataset), "eval", cikti, "--no-judge"])
        self.assertEqual(kod, 2)
        self.assertIn("önce run komutunu yeniden çalıştır", err)

    def test_kullanici_hatalari(self):
        kod, _, err = calistir(rg, ["report", "yok.jsonl"])
        self.assertEqual((kod, err.strip()), (2, "Hata: dosya bulunamadı: yok.jsonl"))
        kod, _, err = calistir(rg, ["generate", DESI, "--model", "opus"], SahteIstemci([]))
        self.assertIn("Bilinmeyen model anahtarı: 'opus'", err)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            kod, _, err = calistir(rg, ["generate", DESI])
        self.assertEqual(kod, 2)
        self.assertIn("ANTHROPIC_API_KEY", err)
        yanlis = kayit_yaz(self.klasor / "yanlis.jsonl", [{"case": "a"}])
        kod, _, err = calistir(rg, ["report", yanlis])
        self.assertIn("eval komutunun yazdığı bir kayıt değil", err)


if __name__ == "__main__":
    unittest.main()
