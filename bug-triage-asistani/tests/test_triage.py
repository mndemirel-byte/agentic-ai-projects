"""triage.py (tam çözüm) testleri. Gerçek API çağrısı yapmaz.

Çalıştırma (proje klasöründen):  python -m unittest discover -s tests
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pydantic import ValidationError

from yardimci import PROJE, SahteIstemci, calistir, karar, modul_yukle, olgular

T = modul_yukle("triage")
EKIP = T.load_team(PROJE / "ekip.yaml")
FIYAT = T.load_pricing(PROJE / "pricing.yaml")
HAIKU = T.select_model(FIYAT, "haiku-5-5")
SONNET = T.select_model(FIYAT, "sonnet-5-5")
RAPOR = str(PROJE / "raporlar" / "01_iptal_hatasi.md")


def dogrula(metin: str, kurallar: bool = True):
    return T.Triage.model_validate_json(metin, context={"team": EKIP} if kurallar else None)


def hatalar(metin: str) -> list[str]:
    try:
        dogrula(metin)
    except ValidationError as e:
        return T.format_errors(e)
    raise AssertionError("Doğrulama hatası bekleniyordu")


class VeriYukleme(unittest.TestCase):
    def test_roller_eksikse_hata(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "p.yaml"
            yol.write_text("models:\n  - {key: a, name: A, id: a, input_per_mtok: 1, output_per_mtok: 1}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "roller"):
                T.load_pricing(yol)

    def test_bilinmeyen_model_anahtari(self):
        with self.assertRaisesRegex(ValueError, "Geçerli anahtarlar"):
            T.select_model(FIYAT, "opus-9")

    def test_yedek_model_kapatilabilir(self):
        args = mock.Mock(model=None, no_fallback=False)
        self.assertEqual([m["key"] for m in T.step_models(FIYAT, args)], ["haiku-5-5", "sonnet-5-5"])
        args.no_fallback = True
        self.assertEqual([m["key"] for m in T.step_models(FIYAT, args)], ["haiku-5-5"])
        args.no_fallback, args.model = False, "sonnet-5-5"
        self.assertEqual([m["key"] for m in T.step_models(FIYAT, args)], ["sonnet-5-5"])

    def test_ekipte_bilinmeyen_bilesen(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "e.yaml"
            yol.write_text("kisiler:\n  x: {ad: X, bilesenler: [mutfak], kapasite: 1, acik_is: 0}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bilinmeyen bileşen: mutfak"):
                T.load_team(yol)

    def test_bos_ve_uzun_rapor(self):
        with tempfile.TemporaryDirectory() as d:
            bos, uzun = Path(d) / "bos.md", Path(d) / "uzun.md"
            bos.write_text("  \n", encoding="utf-8")
            uzun.write_text("x" * (T.MAX_REPORT_CHARS + 1), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "rapor boş"):
                T.read_report(str(bos))
            with self.assertRaisesRegex(ValueError, "karakterden uzun"):
                T.read_report(str(uzun))

    def test_ekip_ozeti_sahipleri_ve_acik_isleri_tasir_izni_tasimaz(self):
        ozet = T.team_summary(EKIP)
        self.assertIn("- shipment_api (gönderi API'si): ayse: Ayşe Kaya, mert: Mert Yılmaz, can: Can Aydın", ozet)
        self.assertIn("- BUG-1047 [notifications]", ozet)
        self.assertNotIn("izin", ozet)
        self.assertNotIn("kapasite", ozet)


class IsKurallari(unittest.TestCase):
    def test_gecerli_karar(self):
        self.assertEqual(dogrula(karar()).suggested_assignee, "can")

    def test_p0_yalnizca_agir_etkide(self):
        self.assertTrue(hatalar(karar(priority="P0"))[0].startswith("priority: P0 yalnızca"))
        self.assertEqual(dogrula(karar(priority="P0", impact="data_loss")).priority, "P0")

    def test_xl_bolunmeli(self):
        self.assertIn("needs_breakdown: XL eforlu", hatalar(karar(estimated_effort="XL"))[0])
        self.assertTrue(dogrula(karar(estimated_effort="XL", needs_breakdown=True)).needs_breakdown)

    def test_sorumlu_ekipte_ve_sahip_olmali(self):
        self.assertIn("ekip listesinde yok", hatalar(karar(suggested_assignee="burcu"))[0])
        self.assertIn("sahibi değil. Bu bileşenin sahipleri: ayse, mert, can",
                      hatalar(karar(suggested_assignee="zeynep"))[0])

    def test_izindeki_kisi_ve_atanabilir_sahipler(self):
        satir = hatalar(karar(suggested_assignee="ayse"))[0]
        self.assertIn("15 Aralık'a kadar yıllık izinde", satir)
        self.assertTrue(satir.endswith("atanabilir sahipleri: can."))

    def test_kapasitesi_dolu_kisi(self):
        satir = hatalar(karar(component="payments", suggested_assignee="mert"))[0]
        self.assertIn("kapasitesi dolu (4/4 açık iş)", satir)

    def test_kopya_yalnizca_acik_islerden(self):
        self.assertIn("BUG-0981 açık işler listesinde yok", hatalar(karar(duplicate_of="BUG-0981"))[0])
        self.assertEqual(dogrula(karar(component="notifications", suggested_assignee="selin",
                                       duplicate_of="BUG-1047")).duplicate_of, "BUG-1047")

    def test_birden_fazla_ihlal_birlikte_raporlanir(self):
        satirlar = hatalar(karar(priority="P0", suggested_assignee="ayse", duplicate_of="BUG-0981"))
        self.assertEqual([s.split(":")[0] for s in satirlar], ["priority", "suggested_assignee", "duplicate_of"])

    def test_baglam_yoksa_kurallar_atlanir(self):
        self.assertEqual(dogrula(karar(priority="P0", suggested_assignee="ayse"), kurallar=False).priority, "P0")

    def test_sema_kisiti_baglamdan_bagimsiz(self):
        with self.assertRaises(ValidationError):
            dogrula(karar(summary="x" * 121), kurallar=False)

    def test_api_semasi_kisitlari_aciklamaya_tasir(self):
        sema = T.transform_schema(T.Triage)
        self.assertFalse(sema["additionalProperties"])
        self.assertNotIn("maxLength", sema["properties"]["summary"])
        self.assertTrue(sema["properties"]["summary"]["description"].endswith("{maxLength: 120}"))
        self.assertEqual(list(sema["properties"]), list(T.Triage.model_fields))


class YenidenDeneme(unittest.TestCase):
    def calistir(self, yanitlar, modeller, max_retries=2):
        istemci = SahteIstemci(yanitlar)
        sonuc = T.run_step(istemci, "decide", modeller, "sistem", "kullanıcı", T.Triage, {"team": EKIP}, max_retries)
        return sonuc, istemci

    def test_ilk_denemede_gecer_ve_semayi_ayarlarla_birlestirir(self):
        sonuc, istemci = self.calistir([karar()], [HAIKU])
        self.assertTrue(sonuc["ok"])
        self.assertEqual(len(sonuc["attempts"]), 1)
        istek = istemci.cagrilar[0]
        self.assertEqual(istek["output_config"]["effort"], "medium")
        self.assertEqual(istek["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(istek["thinking"], {"type": "disabled"})

    def test_hata_geri_beslenir_ve_ikinci_denemede_gecer(self):
        sonuc, istemci = self.calistir([karar(suggested_assignee="ayse"), karar()], [HAIKU])
        self.assertTrue(sonuc["ok"])
        self.assertEqual([a["durum"] for a in sonuc["attempts"]], ["reddedildi", "gecti"])
        ikinci = istemci.cagrilar[1]["messages"]
        self.assertEqual([m["role"] for m in ikinci], ["user", "assistant", "user"])
        self.assertIn("ayse", ikinci[1]["content"])
        self.assertIn("- suggested_assignee: Ayşe Kaya (ayse) 15 Aralık'a kadar", ikinci[2]["content"])
        self.assertEqual(len(istemci.cagrilar[0]["messages"]), 1)

    def test_denemeler_tukenince_yedek_model(self):
        kotu = karar(suggested_assignee="ayse")
        sonuc, istemci = self.calistir([kotu, kotu, kotu, karar()], [HAIKU, SONNET])
        self.assertTrue(sonuc["ok"])
        self.assertEqual([a["model"] for a in sonuc["attempts"]], ["haiku-5-5"] * 3 + ["sonnet-5-5"])
        self.assertEqual(istemci.cagrilar[3]["model"], "claude-sonnet-5-5")
        self.assertEqual(len(istemci.cagrilar[3]["messages"]), 7)
        self.assertEqual(istemci.cagrilar[3]["thinking"], {"type": "between_tools"})
        self.assertNotIn("effort", istemci.cagrilar[3]["output_config"])

    def test_yedek_yoksa_basarisiz(self):
        sonuc, _ = self.calistir([karar(duplicate_of="BUG-0981")] * 2, [HAIKU], max_retries=1)
        self.assertFalse(sonuc["ok"])
        self.assertEqual(sonuc["reason"], "validation_failed")
        self.assertIn("BUG-0981", sonuc["errors"][0])

    def test_red_ve_kesik_yanit_yeniden_denenmez(self):
        for durma in ("refusal", "max_tokens"):
            sonuc, istemci = self.calistir([("{", durma)], [HAIKU, SONNET])
            self.assertFalse(sonuc["ok"])
            self.assertEqual(sonuc["reason"], durma)
            self.assertEqual(len(istemci.cagrilar), 1)
            self.assertEqual(sonuc["attempts"][0]["durum"], "durdu")
            self.assertFalse(T.failure("decide", sonuc)["retryable"])

    def test_maliyet_o_anki_fiyatla(self):
        sonuc, _ = self.calistir([karar()], [SONNET])
        self.assertAlmostEqual(sonuc["attempts"][0]["maliyet"], (1200 * 2 + 200 * 10) / 1_000_000)


class Zincir(unittest.TestCase):
    def test_triage_kaydeder_ve_karar_adimina_yalnizca_olgulari_gonderir(self):
        istemci = SahteIstemci([olgular(), karar(suggested_assignee="ayse"), karar()])
        with tempfile.TemporaryDirectory() as d:
            cikti = Path(d) / "sonuc.json"
            kod, out, _ = calistir(T, ["triage", RAPOR, "--out", str(cikti)], istemci)
            kayit = json.loads(cikti.read_text(encoding="utf-8"))
        self.assertEqual(kod, 0)
        self.assertIn("REDDEDİLDİ", out)
        self.assertEqual(kayit["durum"], "tamam")
        self.assertEqual(kayit["karar"]["suggested_assignee"], "can")
        self.assertEqual([a["adim"] for a in kayit["denemeler"]], ["extract", "decide", "decide"])
        karar_mesaji = istemci.cagrilar[1]["messages"][0]["content"]
        self.assertTrue(karar_mesaji.startswith("<olgular>"))
        self.assertNotIn("Yelken Tekstil", karar_mesaji)
        self.assertIn("Yelken Tekstil", istemci.cagrilar[0]["messages"][0]["content"])
        self.assertIn("ayse: Ayşe Kaya", istemci.cagrilar[1]["system"])

    def test_insana_devir_sozlesmesi_ve_cikis_kodu(self):
        istemci = SahteIstemci([olgular(), karar(suggested_assignee="ayse")])
        with tempfile.TemporaryDirectory() as d:
            cikti = Path(d) / "sonuc.json"
            kod, out, _ = calistir(T, ["triage", RAPOR, "--max-retries", "0", "--no-fallback", "--out", str(cikti)], istemci)
            kayit = json.loads(cikti.read_text(encoding="utf-8"))
        self.assertEqual(kod, T.EXIT_NEEDS_HUMAN)
        self.assertEqual(kayit["hata"]["status"], "needs_human")
        self.assertEqual(kayit["hata"]["failed_step"], "decide")
        self.assertTrue(kayit["hata"]["retryable"])
        self.assertIsNone(kayit["karar"])
        self.assertIn('"failed_step": "decide"', out)

    def test_olgu_adimi_kalirsa_karar_adimi_calismaz(self):
        istemci = SahteIstemci(["{}", "{}"])
        with tempfile.TemporaryDirectory() as d:
            kod, _, _ = calistir(T, ["triage", RAPOR, "--max-retries", "0", "--out", str(Path(d) / "s.json")], istemci)
        self.assertEqual(kod, T.EXIT_NEEDS_HUMAN)
        self.assertEqual(len(istemci.cagrilar), 2)
        self.assertTrue(all(c["system"] == T.EXTRACT_SYSTEM for c in istemci.cagrilar))

    def test_kurallar_kapaliyken_izindeki_kisi_gecer(self):
        istemci = SahteIstemci([olgular(), karar(suggested_assignee="ayse")])
        with tempfile.TemporaryDirectory() as d:
            cikti = Path(d) / "s.json"
            kod, out, _ = calistir(T, ["triage", RAPOR, "--no-rules", "--out", str(cikti)], istemci)
            kayit = json.loads(cikti.read_text(encoding="utf-8"))
        self.assertEqual(kod, 0)
        self.assertFalse(kayit["kurallar"])
        self.assertIn("iş kuralları kapalı", out)

    def test_anahtar_yoksa_api_ye_gitmez(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            kod, _, err = calistir(T, ["triage", RAPOR])
        self.assertEqual(kod, 2)
        self.assertIn("ANTHROPIC_API_KEY", err)

    def test_negatif_yeniden_deneme(self):
        kod, _, err = calistir(T, ["triage", RAPOR, "--max-retries", "-1"], SahteIstemci([]))
        self.assertEqual(kod, 2)
        self.assertIn("--max-retries", err)

    def test_schema_komutu_cagri_yapmaz(self):
        kod, out, _ = calistir(T, ["schema"])
        self.assertEqual(kod, 0)
        self.assertIn("maxLength: 120 (yerelde doğrulanır)", out)
        self.assertIn("R5  duplicate_of", out)
        kod, out, _ = calistir(T, ["schema", "--json"])
        self.assertIn('"additionalProperties": false', out)


class TopluVeRapor(unittest.TestCase):
    def test_batch_ve_report(self):
        with tempfile.TemporaryDirectory() as d:
            klasor = Path(d) / "raporlar"
            klasor.mkdir()
            (klasor / "a.md").write_text("Rapor A", encoding="utf-8")
            (klasor / "b.md").write_text("Rapor B", encoding="utf-8")
            (klasor / "not.txt").write_text("okunmaz", encoding="utf-8")
            kotu = karar(suggested_assignee="ayse")
            istemci = SahteIstemci([olgular(), karar(), olgular(), kotu, kotu, kotu, karar()])
            kayitlar = Path(d) / "batch.jsonl"
            kod, out, _ = calistir(T, ["batch", str(klasor), "--out", str(kayitlar)], istemci)
            self.assertEqual(kod, 0)
            self.assertEqual(len(kayitlar.read_text(encoding="utf-8").splitlines()), 2)
            self.assertIn("3+1", out)

            etiket = Path(d) / "etiket.yaml"
            etiket.write_text("a.md: {suggested_assignee: [can], duplicate_of: [null]}\n"
                              "b.md: {priority: [P2]}\n", encoding="utf-8")
            kod, out, _ = calistir(T, ["report", str(kayitlar), "--labels", str(etiket)])
        self.assertEqual(kod, 0)
        self.assertIn("2 rapor: 2 tamam, 0 insana devredildi", out)
        self.assertIn("suggested_assignee   3", out)
        self.assertIn("b.md  priority: P1 (beklenen: P2)", out)

    def test_metrikler(self):
        def deneme(adim, no, durum, model="haiku-5-5", maliyet=1.0, hata=()):
            return {"adim": adim, "deneme": no, "durum": durum, "model": model, "maliyet": maliyet, "hatalar": list(hata)}
        kayitlar = [
            {"rapor": "a.md", "durum": "tamam", "karar": {}, "denemeler": [deneme("extract", 1, "gecti"),
                                                                       deneme("decide", 1, "gecti")]},
            {"rapor": "b.md", "durum": "insana_devredildi", "karar": None,
             "denemeler": [deneme("extract", 1, "gecti"), deneme("decide", 1, "reddedildi", hata=["priority: x"]),
                           deneme("decide", 2, "reddedildi", model="sonnet-5-5", maliyet=2.0, hata=["priority: y"])]},
        ]
        ozet = T.summarize(kayitlar)
        self.assertEqual(ozet["tamam"], 1)
        self.assertEqual(ozet["adimlar"]["decide"], {"calisti": 2, "ilk_denemede": 1, "deneme": 3, "yedek": 1})
        self.assertEqual(ozet["ihlaller"]["priority"], 2)
        self.assertEqual(ozet["cagri"], 5)
        self.assertAlmostEqual(ozet["retry_payi"], 2.0 / 6.0)
        skor, eksik = T.label_agreement(kayitlar, {"b.md": {"priority": ["P1"]}})
        self.assertEqual(skor["priority"], (0, 1))
        self.assertIn("karar yok", eksik[0])

    def test_etiket_dosyasi_dogrulanir(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "e.yaml"
            yol.write_text("a.md: {renk: [mavi]}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bilinmeyen alan: renk"):
                T.load_labels(str(yol))


class Bicim(unittest.TestCase):
    def test_turkce_sayilar(self):
        self.assertEqual(T.fmt_int(1234567), "1.234.567")
        self.assertEqual(T.fmt_usd(0.00042), "$0,00042")
        self.assertEqual(T.fmt_usd(1.5), "$1,50")
        self.assertEqual(T.fmt_pct(0.625), "%62")

    def test_hata_satirlari(self):
        with self.assertRaises(ValidationError) as yakalanan:
            dogrula("{bozuk", kurallar=False)
        self.assertTrue(T.format_errors(yakalanan.exception)[0].startswith("yanıt: Invalid JSON"))


if __name__ == "__main__":
    unittest.main()
