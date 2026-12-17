# Otomatik code reviewer

Agentic AI Developer Programı · Aşama 2 (Prompt engineering ve structured output) · Bireysel proje

Git diff'ini katmanlı system prompt ve few-shot örneklerle inceleyip bulguları dosya, satır, kategori ve önem derecesiyle şemaya bağlı JSON olarak raporlayan bir CLI yaz; diff dışına taşan bulguları ele ve aynı diff'te tutarlılığı ölç.

> **Projeye nereden başlamalı?** Kurulumu aşağıdaki "Hızlı başlangıç" bölümüne göre yap, `diffler/` klasöründeki üç PR'a ve `standartlar.md` dosyasına göz at, ardından **[Step-by-Step-GUIDE.md](Step-by-Step-GUIDE.md)** dosyasını aç. Rehber, aracı yedi adımda sıfırdan yazman için gereken kodu, komutları, beklenen çıktıları ve kontrol noktalarını içerir.

Projenin amacı, isterleri ve pratik edeceğin kavramlar platformdaki proje sayfasındadır. Bu klasör projenin başlangıç dosyalarını, adım adım rehberini ve referans çözümünü içerir.

## Klasör yapısı

| Yol | İçerik |
|-----|--------|
| `diffler/` | Kurgusal "Kuzey Lojistik kargo API'si" için üç pull request: SQL injection, temiz değişiklik, karışık PR |
| `pricing.yaml` | İki modelin kimlik, fiyat ve çağrı ayarları; varsayılan inceleme modeli (tarih damgalı) |
| `standartlar.md` | Ekibin inceleme kuralları ve önem derecesi tanımları; system prompt'un Bağlam katmanına girer |
| `ornekler/` | Few-shot örnekleri: iki diff ve beklenen çıktıları (`inceleme_ornekleri.yaml`) |
| `sonuclar/` | İnceleme kayıtları; `01_sql_injection.json` gerçek bir ölçüm örneğidir |
| `Step-by-Step-GUIDE.md` | Yedi adımlık rehber: kod, komutlar, beklenen çıktılar ve kontrol noktaları |
| `calisma/` | Kendi `reviewer.py` dosyanı yazacağın klasör |
| `cozum/adim_1.py` … `adim_6.py` | Her adımın sonunda dosyanın ulaşması gereken hâl |
| `cozum/reviewer.py` | Tam çözüm (Adım 7'nin sonu): önce kendin yaz, takıldığında bak |
| `kod-rehberi.html` | `review`, `report` ve `consistency` akışlarını adım adım anlatan etkileşimli rehber; diff numaralandırıcı ve kapı denemesiyle; tarayıcıda aç |
| `kod-rehberi-yan-yana.html` | Tam çözüm solda, her parçanın açıklaması sağda; tarayıcıda aç |
| `demo.html` | Bitmiş aracın örnek komutlarını, çıktılarını ve parametrelerini gösteren demo kartı; tarayıcıda aç |
| `tests/` | Gerçek API çağrısı yapmayan testler (sahte istemci) |

## Hızlı başlangıç

```bash
cd otomatik-code-reviewer
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."

python cozum/reviewer.py prompt --diff diffler/01_sql_injection.diff
python cozum/reviewer.py review diffler/01_sql_injection.diff
python cozum/reviewer.py report sonuclar/01_sql_injection.json --format md
python cozum/reviewer.py report sonuclar/01_sql_injection.json --fail-on high
python cozum/reviewer.py consistency diffler/03_karisik.diff --repeat 3 --model haiku-5-5
git diff | python cozum/reviewer.py review -
```

`review` ve `consistency` ücretli çağrı yapar (`consistency`, `--repeat` kadar); `prompt` ve `report` çağrı yapmaz. Repodaki `sonuclar/01_sql_injection.json` dosyasıyla `report` komutunu API anahtarı tanımlamadan deneyebilirsin; kendi `review` komutun bu dosyanın üzerine yazar.

## Testler

```bash
python -m unittest discover -s tests -v
```

## Üretilen dosyalar hakkında

`Step-by-Step-GUIDE.md`, `kod-rehberi.html`, `kod-rehberi-yan-yana.html` ve `demo.html` dosyaları elle düzenlenmez; repo kökündeki `_pipeline/` aracıyla çözüm kodundan ve gerçek ölçüm çıktısından üretilir. `cozum/adim_N.py` ara sürümleri tam çözümden türetilir (`_pipeline/projeler/otomatik-code-reviewer/ara_surum_uret.py`); `diffler/` ve `ornekler/` dosyaları da bir üretici script'le oluşturulur (`ornek_uret.py`). Bu dosyalarda bir hata görürsen kaynağını `_pipeline/projeler/otomatik-code-reviewer/` altında düzelt ve yeniden üret.

## Modeller ve fiyatlar hakkında

`pricing.yaml` içindeki fiyatlar ve çağrı ayarları dosyadaki `updated` tarihine aittir. API fiyatları ve kabul edilen parametreler değişebilir; üretimde kullanmadan önce [Anthropic pricing sayfasını](https://platform.claude.com/docs/en/about-claude/pricing) kontrol et. İnceleme sonuçları (bulgular, önem dereceleri, karar) çalıştırmadan çalıştırmaya değişebilir; repodaki örnek sonuç tek bir ölçüm anına aittir.
