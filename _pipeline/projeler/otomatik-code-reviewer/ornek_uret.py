"""Örnek diff'leri ve few-shot örneklerini üretir (deterministik).

Kullanım (repo kökünden):  python _pipeline/projeler/otomatik-code-reviewer/ornek_uret.py

Kurgusal "Kuzey Lojistik kargo API'si" kod tabanının değişiklik öncesi ve sonrası hâlleri aşağıdadır.
Her değişiklik geçici bir git deposunda gerçekten uygulanır; diff'ler `git diff` çıktısıdır, hunk
başlıkları elle yazılmaz. Few-shot örneklerindeki satır numaraları da diff'ten hesaplanır.

Çıktılar:
  otomatik-code-reviewer/diffler/01_sql_injection.diff, 02_temiz.diff, 03_karisik.diff
  otomatik-code-reviewer/ornekler/inceleme_ornekleri.yaml, ornek_1_etiket.diff, ornek_2_desi.diff
"""

import subprocess
import tempfile
from pathlib import Path

import yaml

KLASOR = Path(__file__).resolve().parents[3] / "otomatik-code-reviewer"

# ---------------------------------------------------------------------------
# Test diff'leri: {ad: (açıklama, {dosya: (önce | None, sonra)})}
# ---------------------------------------------------------------------------

ARAMA_ONCE = '''"""Gönderi arama fonksiyonları."""

from kargo.db import baglanti_al

SAYFA_BOYUTU = 20


def takip_no_ile_bul(takip_no: str) -> dict | None:
    """Takip numarasıyla tek bir gönderiyi döndürür."""
    with baglanti_al() as db:
        satir = db.execute("SELECT * FROM gonderiler WHERE takip_no = %s", (takip_no,)).fetchone()
    return dict(satir) if satir else None
'''

ARAMA_SONRA = '''"""Gönderi arama fonksiyonları."""

from kargo.db import baglanti_al
from kargo.yetki import oturum_musteri_id

SAYFA_BOYUTU = 20


def takip_no_ile_bul(takip_no: str) -> dict | None:
    """Takip numarasıyla tek bir gönderiyi döndürür."""
    with baglanti_al() as db:
        satir = db.execute("SELECT * FROM gonderiler WHERE takip_no = %s", (takip_no,)).fetchone()
    return dict(satir) if satir else None


def alici_adi_ile_ara(alici_adi: str, sayfa: int = 1) -> list[dict]:
    """Oturumdaki müşterinin gönderilerini alıcı adına göre arar."""
    musteri_id = oturum_musteri_id()
    sorgu = (
        f"SELECT takip_no, alici_adi, durum FROM gonderiler "
        f"WHERE musteri_id = {musteri_id} AND alici_adi ILIKE '%{alici_adi}%' "
        f"ORDER BY olusturma_tarihi DESC LIMIT {SAYFA_BOYUTU} OFFSET {(sayfa - 1) * SAYFA_BOYUTU}"
    )
    with baglanti_al() as db:
        satirlar = db.execute(sorgu).fetchall()
    return [dict(s) for s in satirlar]
'''

TESLIM_ONCE = '''"""Teslim süresi hesapları."""

# İl → bölge eşlemesi (yalnızca hizmet verilen iller)
BOLGE = {
    "İstanbul": "marmara",
    "Kocaeli": "marmara",
    "Bursa": "marmara",
    "Ankara": "ic_anadolu",
    "Konya": "ic_anadolu",
    "İzmir": "ege",
    "Antalya": "akdeniz",
}

# İli bilinmeyen gönderide kullanılan temel süre (iş günü)
VARSAYILAN_SURE = 3
'''

TESLIM_SONRA = TESLIM_ONCE + '''
# Hizmet türüne göre temel süreye eklenen iş günü
HIZMET_EK_GUN = {"ekspres": 0, "standart": 1, "ekonomik": 2}


def tahmini_teslim_gunu(cikis_il: str, varis_il: str, hizmet: str = "standart") -> int:
    """İki il arasındaki tahmini teslim süresini iş günü olarak döndürür.

    Aynı bölge içinde temel süre 1, bölgeler arasında 2 iş günüdür; ili bilinmeyen gönderide
    VARSAYILAN_SURE kullanılır. Bilinmeyen hizmet türü ValueError verir.
    """
    if hizmet not in HIZMET_EK_GUN:
        raise ValueError(f"Bilinmeyen hizmet türü: {hizmet}")
    cikis, varis = BOLGE.get(cikis_il), BOLGE.get(varis_il)
    if cikis is None or varis is None:
        temel = VARSAYILAN_SURE
    elif cikis == varis:
        temel = 1
    else:
        temel = 2
    return temel + HIZMET_EK_GUN[hizmet]
'''

TESLIM_TEST = '''import unittest

from kargo.teslim_suresi import VARSAYILAN_SURE, tahmini_teslim_gunu


class TahminiTeslimGunuTests(unittest.TestCase):
    def test_ayni_bolge_standart(self):
        self.assertEqual(tahmini_teslim_gunu("İstanbul", "Bursa"), 2)

    def test_bolgeler_arasi_ekspres(self):
        self.assertEqual(tahmini_teslim_gunu("İstanbul", "Ankara", "ekspres"), 2)

    def test_bilinmeyen_il_varsayilan_sure(self):
        self.assertEqual(tahmini_teslim_gunu("İstanbul", "Van"), VARSAYILAN_SURE + 1)

    def test_bilinmeyen_hizmet_hata_verir(self):
        with self.assertRaises(ValueError):
            tahmini_teslim_gunu("İstanbul", "Ankara", "uçak")
'''

WEBHOOK_ORTAK = '''

def imza_hesapla(govde: bytes, anahtar: str) -> str:
    """Gövdenin HMAC-SHA256 imzasını hex olarak döndürür."""
    return hmac.new(anahtar.encode(), govde, hashlib.sha256).hexdigest()


def olay_hazirla(gonderi: dict, olay: str) -> bytes:
    """Webhook gövdesini hazırlar."""
    govde = {"olay": olay, "takip_no": gonderi["takip_no"], "durum": gonderi["durum"]}
    logger.info("Webhook hazırlandı: %s alıcı=%s", olay, gonderi["alici_adi"])
    return json.dumps(govde, ensure_ascii=False).encode("utf-8")
'''

WEBHOOK_ONCE = '''"""Müşteri webhook'larına olay bildirimi."""

import hashlib
import hmac
import json
import logging

logger = logging.getLogger(__name__)
''' + WEBHOOK_ORTAK

WEBHOOK_SONRA = '''"""Müşteri webhook'larına olay bildirimi."""

import hashlib
import hmac
import json
import logging

import requests

logger = logging.getLogger(__name__)

WEBHOOK_IMZA_ANAHTARI = "kz_imza_7f3c9a1e5b2d4f60a8c1"
''' + WEBHOOK_ORTAK + '''

def bildirim_gonder(gonderi: dict, olay: str, url: str) -> bool:
    """Olayı müşterinin webhook adresine imzalı olarak gönderir; başarılıysa True döner."""
    govde = olay_hazirla(gonderi, olay)
    imza = imza_hesapla(govde, WEBHOOK_IMZA_ANAHTARI)
    try:
        yanit = requests.post(url, data=govde, headers={"X-Kuzey-Imza": imza, "Content-Type": "application/json"})
        return yanit.status_code < 300
    except Exception:
        return False
'''

RAPOR_ONCE = '''"""Operasyon ekibi için günlük raporlar."""

from datetime import date

from kargo.db import baglanti_al


def gunluk_gonderi_sayisi(gun: date) -> int:
    """Verilen gün oluşturulan gönderi sayısını döndürür."""
    with baglanti_al() as db:
        satir = db.execute("SELECT COUNT(*) AS sayi FROM gonderiler WHERE olusturma_tarihi::date = %s", (gun,)).fetchone()
    return satir["sayi"]
'''

RAPOR_SONRA = RAPOR_ONCE + '''

def gecikme_raporu(gun: date) -> list[dict]:
    """Tahmini teslim tarihi geçmiş ve teslim edilmemiş gönderileri müşteri unvanıyla listeler."""
    with baglanti_al() as db:
        geciken = db.execute(
            "SELECT takip_no, musteri_id, tahmini_teslim FROM gonderiler "
            "WHERE tahmini_teslim < %s AND durum != 'teslim_edildi'",
            (gun,),
        ).fetchall()
        rapor = []
        for g in geciken:
            musteri = db.execute("SELECT unvan FROM musteriler WHERE id = %s", (g["musteri_id"],)).fetchone()
            rapor.append({
                "takip_no": g["takip_no"],
                "musteri": musteri["unvan"],
                "gecikme_gun": (gun - g["tahmini_teslim"]).days,
            })
    return rapor
'''

DIFFLER = {
    "01_sql_injection": {"kargo/gonderi_arama.py": (ARAMA_ONCE, ARAMA_SONRA)},
    "02_temiz": {"kargo/teslim_suresi.py": (TESLIM_ONCE, TESLIM_SONRA),
                 "tests/test_teslim_suresi.py": (None, TESLIM_TEST)},
    "03_karisik": {"kargo/raporlar.py": (RAPOR_ONCE, RAPOR_SONRA),
                   "kargo/webhook.py": (WEBHOOK_ONCE, WEBHOOK_SONRA)},
}

# ---------------------------------------------------------------------------
# Few-shot örnekleri: test diff'lerinden farklı sorunlar (Ders 2.2 §2: çeşitlilik ve temiz örnek)
# ---------------------------------------------------------------------------

ETIKET_ONCE = '''"""Gönderi etiketi yardımcıları."""


def etiket_formatla(takip_no: str) -> str:
    """Takip numarasını etiket üzerindeki biçimine çevirir: KZ-1234-5678."""
    return f"KZ-{takip_no[:4]}-{takip_no[4:]}"
'''

ETIKET_SONRA = ETIKET_ONCE + '''

def etiketlere_ekle(takip_no: str, etiketler: list[str] = []) -> list[str]:
    """Takip numarasını biçimlendirip etiket listesine ekler."""
    etiketler.append(etiket_formatla(takip_no))
    return etiketler
'''

UCRET_ONCE = '''"""Gönderi ücreti hesapları."""

# Desi hesabında kullanılan bölen (cm³ → desi)
DESI_BOLENI = 3000
'''

UCRET_SONRA = UCRET_ONCE + '''

def desi_hesapla(en_cm: float, boy_cm: float, yukseklik_cm: float) -> float:
    """Paketin hacimsel ağırlığını (desi) bir ondalık basamağa yuvarlayarak döndürür."""
    if min(en_cm, boy_cm, yukseklik_cm) <= 0:
        raise ValueError("Paket ölçüleri pozitif olmalı.")
    return round(en_cm * boy_cm * yukseklik_cm / DESI_BOLENI, 1)
'''

UCRET_TEST = '''import unittest

from kargo.ucret import desi_hesapla


class DesiTests(unittest.TestCase):
    def test_desi_bir_ondalik_basamak(self):
        self.assertEqual(desi_hesapla(40, 30, 20), 8.0)

    def test_sifir_olcu_hata_verir(self):
        with self.assertRaises(ValueError):
            desi_hesapla(40, 0, 20)
'''

# Bulgu satırları, sonraki dosyada çapa metniyle başlayan satırdan hesaplanır.
ORNEKLER = [
    {
        "dosya": "ornek_1_etiket.diff",
        "aciklama": "Değiştirilebilir varsayılan argüman ve eksik test: iki bulgu, değişiklik isteniyor",
        "dosyalar": {"kargo/etiketler.py": (ETIKET_ONCE, ETIKET_SONRA)},
        "output": {
            "summary": "Takip numarasını biçimlendirip bir etiket listesine ekleyen yardımcı fonksiyon ekleniyor.",
            "findings": [
                {"file": "kargo/etiketler.py", "line": ("kargo/etiketler.py", "def etiketlere_ekle"),
                 "category": "correctness",
                 "analysis": "Varsayılan liste fonksiyon tanımlanırken bir kez oluşturulur. etiketler verilmeden yapılan "
                             "her çağrı aynı listeyi büyütür; önceki çağrıların etiketleri sonrakilere sızar ve hata "
                             "ancak ikinci çağrıda ortaya çıkar.",
                 "severity": "high",
                 "message": "etiketler için verilen [] varsayılanı çağrılar arasında paylaşılıyor.",
                 "suggestion": "Varsayılanı None yap ve listeyi fonksiyon içinde oluştur: "
                               "etiketler = [] if etiketler is None else etiketler"},
                {"file": "kargo/etiketler.py", "line": ("kargo/etiketler.py", "def etiketlere_ekle"),
                 "category": "testing",
                 "analysis": "Standart 7 yeni public fonksiyonun testle gelmesini istiyor. İki ardışık çağrıyı "
                             "karşılaştıran tek bir test, varsayılan argüman hatasını da yakalardı.",
                 "severity": "medium",
                 "message": "Yeni public fonksiyon etiketlere_ekle testsiz geliyor.",
                 "suggestion": "tests/test_etiketler.py dosyasına, argümansız iki çağrının birbirini etkilemediğini "
                               "doğrulayan bir test ekle."},
            ],
            "verdict": "request_changes",
        },
    },
    {
        "dosya": "ornek_2_desi.diff",
        "aciklama": "Temiz değişiklik: girdi doğrulaması ve testiyle gelen fonksiyon, bulgu yok",
        "dosyalar": {"kargo/ucret.py": (UCRET_ONCE, UCRET_SONRA), "tests/test_ucret.py": (None, UCRET_TEST)},
        "output": {
            "summary": "Desi hesabı için girdi doğrulaması yapan bir yardımcı fonksiyon ve iki testi ekleniyor.",
            "findings": [],
            "verdict": "approve",
        },
    },
]

# ---------------------------------------------------------------------------
# Üretim
# ---------------------------------------------------------------------------


def git(depo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.quotepath=false", *args],
                          cwd=depo, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def diff_uret(dosyalar: dict) -> str:
    """Dosyaların önceki hâlini commit'ler, sonraki hâlini yazar ve git diff çıktısını döndürür."""
    with tempfile.TemporaryDirectory() as tmp:
        depo = Path(tmp)
        git(depo, "init", "-q")
        git(depo, "config", "user.email", "ornek@kuzey.example")
        git(depo, "config", "user.name", "ornek")
        for yol, (once, _) in dosyalar.items():
            if once is not None:
                (depo / yol).parent.mkdir(parents=True, exist_ok=True)
                (depo / yol).write_text(once, encoding="utf-8", newline="\n")
        git(depo, "add", "-A")
        git(depo, "commit", "-q", "--allow-empty", "-m", "once")
        for yol, (_, sonra) in dosyalar.items():
            (depo / yol).parent.mkdir(parents=True, exist_ok=True)
            (depo / yol).write_text(sonra, encoding="utf-8", newline="\n")
        git(depo, "add", "-A")
        return git(depo, "diff", "--cached")


def satir_no(dosyalar: dict, dosya: str, capa: str) -> int:
    satirlar = dosyalar[dosya][1].split("\n")
    return next(i + 1 for i, s in enumerate(satirlar) if s.strip().startswith(capa))


def main():
    (KLASOR / "diffler").mkdir(exist_ok=True)
    for ad, dosyalar in DIFFLER.items():
        hedef = KLASOR / "diffler" / f"{ad}.diff"
        hedef.write_text(diff_uret(dosyalar), encoding="utf-8", newline="\n")
        print(f"Yazıldı: {hedef.relative_to(KLASOR)}")

    kayitlar = []
    for ornek in ORNEKLER:
        diff_yolu = KLASOR / "ornekler" / ornek["dosya"]
        diff_yolu.write_text(diff_uret(ornek["dosyalar"]), encoding="utf-8", newline="\n")
        print(f"Yazıldı: {diff_yolu.relative_to(KLASOR)}")
        output = {**ornek["output"], "findings": [
            {**f, "line": satir_no(ornek["dosyalar"], *f["line"])} for f in ornek["output"]["findings"]]}
        kayitlar.append({"aciklama": ornek["aciklama"], "diff": ornek["dosya"], "output": output})
    baslik = ("# Few-shot örnekleri: system prompt'un sonuna <examples> bloğu olarak eklenir (Ders 2.2 §1).\n"
              "# Her örnekte bir diff dosyası (bu klasörde) ve modelden beklenen çıktı bulunur; çıktı alanları\n"
              "# şemadaki sırayla yazılır. Araç örnekleri yüklerken şemaya ve iş kurallarına göre doğrular: alan\n"
              "# sırası şemayla aynı olmalı, her bulgu diff'te eklenen bir satırı göstermeli. Satır numaraları\n"
              "# yeni dosyadaki numaralardır. Kendi örneğini eklemek için bir diff dosyası ve aynı yapıda bir\n"
              "# kayıt yazman yeterli. (Bu dosya _pipeline/projeler/otomatik-code-reviewer/ornek_uret.py ile üretildi.)\n\n")
    metin = yaml.dump({"ornekler": kayitlar}, allow_unicode=True, sort_keys=False, width=110)
    hedef = KLASOR / "ornekler" / "inceleme_ornekleri.yaml"
    hedef.write_text(baslik + metin, encoding="utf-8", newline="\n")
    print(f"Yazıldı: {hedef.relative_to(KLASOR)}")


if __name__ == "__main__":
    main()
