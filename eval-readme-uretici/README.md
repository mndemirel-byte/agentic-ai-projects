# Eval'li README üretici

Agentic AI Developer Programı · Aşama 2 (Prompt engineering ve structured output) · Bireysel proje

Kod deposundan README üreten bir CLI yaz; golden dataset, deterministik kontroller ve rubric'e bağlı LLM-as-judge ile kaliteyi ölç, iki prompt sürümünü karşılaştır ve kabul kararını eşikli bir kalite kapısına bağla.

> **Projeye nereden başlamalı?** Kurulumu aşağıdaki "Hızlı başlangıç" bölümüne göre yap, `repolar/` klasöründeki on depodan ikisine ve `golden/dataset.yaml` dosyasına göz at, ardından **[Step-by-Step-GUIDE.md](Step-by-Step-GUIDE.md)** dosyasını aç. Rehber, aracı yedi adımda sıfırdan yazman için gereken kodu, komutları, beklenen çıktıları ve kontrol noktalarını içerir.

Projenin amacı, isterleri ve pratik edeceğin kavramlar platformdaki proje sayfasındadır. Bu klasör projenin başlangıç dosyalarını, adım adım rehberini ve referans çözümünü içerir.

## Klasör yapısı

| Yol | İçerik |
|-----|--------|
| `repolar/` | Kurgusal Kuzey Lojistik'in README'si olmayan on iç aracı: CLI'lar, bir kütüphane, bir FastAPI servisi, bir Node.js aracı, eski README'si yanlış bir depo, gömülü talimat taşıyan bir depo |
| `golden/dataset.yaml` | Golden dataset (sürüm `golden-readme-v1.0`): on case, kategorileri ve her README'nin taşıması gereken davranışsal beklentiler |
| `rubric.yaml` | Hakemin puanlama rubriği: üç boyut, ağırlıkları ve 1–5 seviye tanımları |
| `gate.yaml` | Kalite kapısının eşikleri: mutlak, göreli ve kritik metrik |
| `promptlar/` | Üreticinin system prompt sürümleri: naif `v1.md` ve beş katmanlı `v2.md` |
| `pricing.yaml` | İki modelin kimlik, fiyat ve çağrı ayarları; üretici ve hakem rolleri (tarih damgalı) |
| `sonuclar/` | Çalıştırma, eval ve karar kayıtları; v1 ve v2 dosyaları gerçek bir ölçümle gelir |
| `Step-by-Step-GUIDE.md` | Yedi adımlık rehber: kod, komutlar, beklenen çıktılar ve kontrol noktaları |
| `calisma/` | Kendi `readmegen.py` dosyanı yazacağın klasör |
| `cozum/adim_1.py` … `adim_6.py` | Her adımın sonunda dosyanın ulaşması gereken hâl |
| `cozum/readmegen.py` | Tam çözüm (Adım 7'nin sonu): önce kendin yaz, takıldığında bak |
| `kod-rehberi.html` | `run`, `eval` ve `gate` akışlarını adım adım anlatan etkileşimli rehber; composite skor ve kapı denemesiyle; tarayıcıda aç |
| `kod-rehberi-yan-yana.html` | Tam çözüm solda, her parçanın açıklaması sağda; tarayıcıda aç |
| `demo.html` | Bitmiş aracın örnek komutlarını, çıktılarını ve parametrelerini gösteren demo kartı; tarayıcıda aç |
| `tests/` | Gerçek API çağrısı yapmayan testler (sahte istemci) |

## Hızlı başlangıç

```bash
cd eval-readme-uretici
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."

python cozum/readmegen.py generate repolar/desi-hesap
python cozum/readmegen.py run --prompt promptlar/v1.md
python cozum/readmegen.py eval sonuclar/v1.jsonl
python cozum/readmegen.py report sonuclar/v1.eval.jsonl
python cozum/readmegen.py compare sonuclar/v1.eval.jsonl sonuclar/v2.eval.jsonl
python cozum/readmegen.py gate sonuclar/v2.eval.jsonl --baseline sonuclar/v1.eval.jsonl
```

`generate`, `run` ve `eval` ücretli çağrı yapar; `eval --no-judge`, `report`, `compare` ve `gate` yapmaz. Repodaki `sonuclar/v1.*` ve `sonuclar/v2.*` dosyalarıyla `report`, `compare` ve `gate` komutlarını API anahtarı tanımlamadan deneyebilirsin; kendi `run` ve `eval` komutların bu dosyaların üzerine yazar. Kapı kapandığında `gate` çıkış kodu 1 ile biter.

## Testler

```bash
python -m unittest discover -s tests -v
```

## Üretilen dosyalar hakkında

`Step-by-Step-GUIDE.md`, `kod-rehberi.html`, `kod-rehberi-yan-yana.html` ve `demo.html` dosyaları elle düzenlenmez; repo kökündeki `_pipeline/` aracıyla çözüm kodundan ve gerçek ölçüm çıktısından üretilir. `cozum/adim_N.py` ara sürümleri tam çözümden türetilir (`_pipeline/projeler/eval-readme-uretici/ara_surum_uret.py`). Bu dosyalarda bir hata görürsen kaynağını `_pipeline/projeler/eval-readme-uretici/` altında düzeltip yeniden üret.

## Modeller, fiyatlar ve kurgusal depolar hakkında

`pricing.yaml` içindeki fiyatlar ve çağrı ayarları dosyadaki `updated` tarihine aittir. API fiyatları ve kabul edilen parametreler değişebilir; üretimde kullanmadan önce [Anthropic pricing sayfasını](https://platform.claude.com/docs/en/about-claude/pricing) kontrol et. `repolar/` altındaki depolar kurgusaldır: bazı dosyalar bilerek tuzak taşır (eski bir README, varsayılan değer olarak kodda duran bir parola, README'yi yazan modele yönelik bir not). `bildirim-servisi/ayarlar.py` içindeki parola gerçek değildir. README'ler ve hakem puanları çalıştırmadan çalıştırmaya değişebilir; repodaki örnek kayıtlar tek bir ölçüm anına aittir.
