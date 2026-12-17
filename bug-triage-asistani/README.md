# Bug triage asistanı

Agentic AI Developer Programı · Aşama 2 (Prompt engineering ve structured output) · İkili proje

Hata raporlarını Pydantic şemasına bağlı structured output ile önceliklendirip bileşen, efor ve sorumlu öneren iki adımlı bir pipeline kur; iş kuralı ihlallerini hata mesajıyla modele geri besleyerek yeniden dene ve retry oranını ölç.

> **Projeye nereden başlamalı?** Kurulumu aşağıdaki "Hızlı başlangıç" bölümüne göre yapın, `raporlar/` klasöründeki sekiz rapora ve `ekip.yaml` dosyasına birlikte göz atın, ardından **[Step-by-Step-GUIDE.md](Step-by-Step-GUIDE.md)** dosyasını açın. Rehber, aracı yedi adımda, iki kişi birlikte sıfırdan yazmanız için gereken kodu, komutları, beklenen çıktıları ve kontrol noktalarını içerir.

Projenin amacı, isterleri, rolleri ve pratik edeceğiniz kavramlar platformdaki proje sayfasındadır. Bu klasör projenin başlangıç dosyalarını, adım adım rehberini ve referans çözümünü içerir.

## Klasör yapısı

| Yol | İçerik |
|-----|--------|
| `raporlar/` | Kurgusal "Kuzey Lojistik kargo platformu"na gelmiş sekiz hata raporu: müşteri e-postası, mağaza yorumu, finans bildirimi, İngilizce ortak e-postası, tek satırlık geri bildirim |
| `ekip.yaml` | Ekip: kişiler, sahip oldukları bileşenler, izin ve kapasite durumu, açık işler listesi |
| `etiketler.yaml` | Sekiz rapor için beklenen kararlar; `report --labels` ile uyum ölçülür |
| `pricing.yaml` | İki modelin kimlik, fiyat ve çağrı ayarları; birincil ve yedek model rolleri (tarih damgalı) |
| `sonuclar/` | Triage kayıtları; `batch.jsonl` gerçek bir ölçümün sekiz kaydıdır |
| `Step-by-Step-GUIDE.md` | Yedi adımlık rehber: kod, komutlar, beklenen çıktılar ve kontrol noktaları |
| `calisma/` | Kendi `triage.py` dosyanızı yazacağınız klasör |
| `cozum/adim_1.py` … `adim_6.py` | Her adımın sonunda dosyanın ulaşması gereken hâl |
| `cozum/triage.py` | Tam çözüm (Adım 7'nin sonu): önce kendiniz yazın, takıldığınızda bakın |
| `kod-rehberi.html` | `triage`, `batch` ve `report` akışlarını adım adım anlatan etkileşimli rehber; kural denemesiyle; tarayıcıda açın |
| `kod-rehberi-yan-yana.html` | Tam çözüm solda, her parçanın açıklaması sağda; tarayıcıda açın |
| `demo.html` | Bitmiş aracın örnek komutlarını, çıktılarını ve parametrelerini gösteren demo kartı; tarayıcıda açın |
| `tests/` | Gerçek API çağrısı yapmayan testler (sahte istemci) |

## Hızlı başlangıç

```bash
cd bug-triage-asistani
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."

python cozum/triage.py schema
python cozum/triage.py triage raporlar/01_iptal_hatasi.md
python cozum/triage.py triage raporlar/01_iptal_hatasi.md --no-rules
python cozum/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0 --no-fallback
python cozum/triage.py batch raporlar
python cozum/triage.py report sonuclar/batch.jsonl --labels etiketler.yaml
```

`triage` ve `batch` ücretli çağrı yapar; `schema` ve `report` yapmaz. Repodaki `sonuclar/batch.jsonl` dosyasıyla `report` komutunu API anahtarı tanımlamadan deneyebilirsiniz; kendi `batch` komutunuz bu dosyanın üzerine yazar. Rapor bir insana devredildiğinde `triage` çıkış kodu 3 ile biter.

## Testler

```bash
python -m unittest discover -s tests -v
```

## Üretilen dosyalar hakkında

`Step-by-Step-GUIDE.md`, `kod-rehberi.html`, `kod-rehberi-yan-yana.html` ve `demo.html` dosyaları elle düzenlenmez; repo kökündeki `_pipeline/` aracıyla çözüm kodundan ve gerçek ölçüm çıktısından üretilir. `cozum/adim_N.py` ara sürümleri tam çözümden türetilir (`_pipeline/projeler/bug-triage-asistani/ara_surum_uret.py`). Bu dosyalarda bir hata görürseniz kaynağını `_pipeline/projeler/bug-triage-asistani/` altında düzeltip yeniden üretin.

## Modeller, fiyatlar ve ekip verisi hakkında

`pricing.yaml` içindeki fiyatlar ve çağrı ayarları dosyadaki `updated` tarihine aittir. API fiyatları ve kabul edilen parametreler değişebilir; üretimde kullanmadan önce [Anthropic pricing sayfasını](https://platform.claude.com/docs/en/about-claude/pricing) kontrol edin. `ekip.yaml` kurgusaldır: kişiler, izinler ve açık işler senaryoyu kurmak için yazıldı. Triage kararları çalıştırmadan çalıştırmaya değişebilir; repodaki örnek kayıtlar tek bir ölçüm anına aittir.
