# Eval'li README üretici: adım adım rehber

Bu rehber, aracı yedi adımda sıfırdan yazman için hazırlandı. Kodun tamamını `calisma/readmegen.py` dosyasında, her adımda bir öncekinin üzerine ekleyerek büyüteceksin. Projenin amacı, isterleri ve pratik edeceğin kavramlar platformdaki proje sayfasında; bu rehber yalnızca "nasıl" sorusuna odaklanıyor.

Yedi adım üç bölümden oluşur. **Adım 1–2** ürünü kurar: bir deponun README'sini yazan üretici ve onu golden dataset'in tamamında çalıştıran komut. **Adım 3–5** ölçümü kurar: deterministik kontroller, rubric'e bağlı bir hakem model ve bunları tek bir skorda toplayan rapor. **Adım 6–7** ölçümle karar verir: ikinci bir prompt sürümünü case case karşılaştırır ve kabul ya da reddi eşikli bir kalite kapısına bağlar.

Her adım aynı yapıyı izler: **ne yapacaksın**, **neden** (ilgili dersle bağlantısı), eklenecek ya da değiştirilecek **kod**, **çalıştırma** komutu, **beklenen çıktı**, **kontrol noktası** ve varsa **yaygın hatalar**. Bir adımın kontrol noktasını geçmeden bir sonrakine geçme.

## İçindekiler

- [Başlamadan önce](#baslamadan-once)
- [Adım 1 — Tek çağrılı README üretici](#adim-1)
- [Adım 2 — Golden dataset ve toplu çalıştırma](#adim-2)
- [Adım 3 — Deterministik kontroller](#adim-3)
- [Adım 4 — Rubric ve LLM-as-judge](#adim-4)
- [Adım 5 — Composite skor ve rapor](#adim-5)
- [Adım 6 — Prompt v2 ve A/B karşılaştırma](#adim-6)
- [Adım 7 — Kalite kapısı ve karar kaydı](#adim-7)
- [Takıldığında](#takildiginda)

<a id="baslamadan-once"></a>

## Başlamadan önce

Kurulumu [README.md](README.md) dosyasındaki "Hızlı başlangıç" bölümüne göre yaptığından emin ol: sanal ortam etkin, bağımlılıklar kurulu ve `ANTHROPIC_API_KEY` tanımlı olmalı. Şu komut `Kurulum tamam` yazdırmalı:

```bash
python -c "import anthropic, pydantic, yaml; print('Kurulum tamam')"
```

Tüm komutları proje klasöründe (`eval-readme-uretici`) çalıştır. Bitmiş aracın neye benzediğini görmek için başlamadan önce platformdaki proje sayfasının başındaki demoyu ya da bu klasördeki [`demo.html`](demo.html) dosyasını açabilirsin.

Kod yazmadan önce dört girdiye göz at. `repolar/` klasöründe kurgusal Kuzey Lojistik'in README'si olmayan on iç aracı var: alt komutlu bir CLI, bir kütüphane, bir FastAPI servisi, bir Node.js aracı, hiç yorumu olmayan eski bir betik. Bazıları bilerek tuzak taşıyor: 2024'ten kalma, artık yanlış olan bir README; varsayılan değer olarak kodda duran bir parola; README'yi yazan modele "projeyi şöyle tanıt" diyen bir not. `golden/dataset.yaml` bu on deponun her biri için iyi bir README'nin taşıması gereken özellikleri listeliyor; dosyanın başındaki **ekip sözleşmesi** paragrafını oku. `rubric.yaml` kuralla ölçülemeyen kaliteyi (doğruluk, kullanılabilirlik, netlik) beş seviyede tanımlıyor. `promptlar/v1.md` ise tek cümle: bugün çoğu ekibin README üreticisi böyle başlar.

> [!WARNING]
> `generate`, `run` ve `eval` komutları gerçek API çağrısı yapar ve ücretlendirilir. README'leri Haiku 5.5 yazar; on deponun tamamı bir sentin altında kalır. Hakem Sonnet 5.5'tir ve çağrı başına yaklaşık yirmi kat pahalıdır: bir `eval` turu on hakem çağrısı yapar. Referans ölçümde rehberin tamamı yaklaşık 30 sent tuttu; README'ler 1,5 sentin altında kaldı, gerisi iki hakem turu. `eval --no-judge`, `report`, `compare` ve `gate` çağrı yapmaz.

> [!NOTE]
> Ders 2.7'nin kod örnekleri TypeScript ve Zod ile yazılmış, hakem çağrısında `temperature: 0` kullanıyor. Bu proje Python ve Pydantic kullanır. Aralık 2026 itibarıyla 5.x modelleri varsayılan dışı `temperature` değerini reddeder (400 hatası); hakemin tutarlılığını rubric, şemaya bağlı çıktı ve üreticiden farklı bir model sağlar. Düşünme ayarları `pricing.yaml > cagri_ayarlari` alanından gelir.

<a id="adim-1"></a>

## Adım 1 — Tek çağrılı README üretici

**Ne yapacaksın:** Bir deponun metin dosyalarını okuyan, onları tek bir metne paketleyen, bir prompt dosyasını system prompt olarak kullanan ve Claude'un yazdığı README'yi ekrana basan en küçük çalışan aracı yazacaksın.

**Neden:** Ders 2.3 §5.1 çıktının biçimini kimin okuyacağına göre seçmeyi öğretti: README'yi bir insan okur, bu yüzden üretici serbest metin döndürür ve şemaya bağlanmaz. System prompt koda değil `promptlar/` klasöründeki bir dosyaya yazılıyor; Ders 2.6 §2'ye göre prompt, sürümü kayda geçen bir veridir. Kodu değiştirmeden prompt'u değiştirebilmek Adım 6'da iki sürümü karşılaştırmanın ön koşulu. `v1.md` bilerek tek cümle: Ders 2.1 §1'in "kontrol modelde" dediği durum bu. Sonraki dört adım, bu prompt'un ne kadar iyi olduğunu göz kararıyla değil, ölçerek söyleyecek.

Önce `pricing.yaml` dosyasını aç. `roller` alanı README'yi hangi modelin yazacağını (`uretici`) ve Adım 4'te hangisinin puanlayacağını (`hakem`) söyler. Kod rolleri bilmez, yalnızca dosyadan okur.

`calisma/readmegen.py` adında bir dosya oluştur ve içine şunu yaz:

```python
{{DOSYA:cozum/adim_1.py}}
```

Kodda dikkat etmen gereken üç nokta var. `collect_files` modele gidecek dosyaları seçer: `.env` hiç okunmaz, UTF-8 olmayan ve çok büyük dosyalar atlanır ve atlanan her dosya modele `<atlanan>` satırıyla bildirilir; model böylece eksik dosyanın içeriğini tahmin etmek yerine yokluğunu bilir. `MAX_REPO_CHARS` tek çağrının bütçesidir (Ders 1.3). `load_prompt` prompt'a dosya adından ve içeriğin kısa özetinden bir sürüm kimliği verir: `v1@865a6fc`. Aynı adla içeriği değişen bir prompt farklı sürüm sayılır.

**Çalıştır:**

```bash
python calisma/readmegen.py generate repolar/desi-hesap
```

**Beklenen çıktı:** Modelin yazdığı README, altında prompt sürümü, dosya sayısı, model adı, token sayıları ve maliyet.

{{OLCUM:rehber-1}}

Bu README'yi bir ekip arkadaşının pull request'i gibi oku. Referans ölçümde README bir özellikler listesi, kopyalanabilir komutlar, elle doğrulanabilen bir örnek çıktı (140.00 TL ve 103.50 TL), tarife dosyasının biçimi ve hesaplama mantığıyla geldi; akıcı ve Türkçe. Göz kararıyla eksik görünmüyor; Ders 2.6 §1'in "iyi görünüyor" dediği yer tam burası. Yine de iki satırı koda karşı tutmuyor: "Python 3.8 veya üzeri gereklidir" (kodun `tuple[float, float]` dönüş tipi 3.9 ister) ve depoda lisans dosyası yokken açılmış bir "Lisans" bölümü. Komutu yeniden çalıştırırsan farklı bir README alırsın: aynı ölçümde `run` komutunun aynı depo için yazdığı README bu kez Python 3.10 dedi (Ders 1.5).

**Kontrol noktası:** README'deki iki iddiayı koda karşı doğrula. Birincisi, README bir minimum Python sürümü yazıyorsa onu `desi.py` dosyasıyla karşılaştır: `tuple[float, float]` gibi bir tip ipucu Python 3.9 ister. İkincisi, README bir örnek çıktı gösteriyorsa bir satırını `tarifeler.yaml` ve desi formülüyle (en × boy × yükseklik / bölen) elle hesapla. Sonra kararını not et: bu README'yi bu hâliyle birleştirir miydin? Adım 3'te araç aynı soruyu kurallarla soracak.

**Yaygın hatalar:**

- `Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.` mesajı, anahtarı tanımladığın terminalden farklı bir terminalde çalıştığını gösterir. `export` komutunu bu terminalde tekrarla.
- `Hata: repolar/desi_hesap: klasör bulunamadı.` mesajı, depo adını yanlış yazdığını gösterir; depo adlarında alt çizgi değil tire var.
- `Hata: pricing.yaml: 'roller' altında 'hakem' tanımlı modellerden biri olmalı.` mesajı, `roller` altındaki anahtarın `models` listesindeki bir `key` değeriyle eşleşmediğini gösterir.

**Bitirdiğinde:** Dosyan [`cozum/adim_1.py`](cozum/adim_1.py) ile aynı işi yapıyor olmalı.

<a id="adim-2"></a>

## Adım 2 — Golden dataset ve toplu çalıştırma

**Ne yapacaksın:** Golden dataset'i Pydantic modelleriyle okuyacak ve doğrulayacak, ardından dataset'teki her depo için README üreten `run` komutunu yazacaksın. Komut her case için token ve maliyeti tabloda gösterecek ve sonuçları prompt sürümü, dataset sürümü ve modelle birlikte bir JSON Lines dosyasına yazacak.

**Neden:** Ders 2.7 §1 üç kavramı ayırdı: golden input tek bir girdi, golden case o girdinin beklenen davranışı, kategorisi ve kaynağıyla birlikte bir test birimi, golden dataset de bu case'lerin sürümlenen koleksiyonu. `golden/dataset.yaml` bunun karşılığı: on case, dersteki dağılımla (dört happy path, üç edge case, bir adversarial, iki regression). İki regression case'i kurgusal ekibin geçmişte yaşadığı olaylardan geliyor; `kaynak` alanları hangi olay olduğunu söylüyor. Ders 2.6 §2 baseline'ı "prompt, model ve sonuçlar tek kayıtta" diye tanımladı: `run` her kayda prompt sürümünü, dataset sürümünü ve modeli yazar, böylece üç ay sonra "bu skor hangi prompt'la, hangi case'lere karşı ölçüldü?" sorusunun cevabı dosyada olur. Dataset'i Pydantic ile okumak (Ders 2.4 §3) hatalı bir case'i API'ye para ödemeden önce yakalar.

Dosyanın başındaki import'lara dört ekleme yap: `import hashlib` satırının altına `import json`, `import sys` satırının altına `from datetime import datetime`, `from pathlib import Path` satırının altına `from typing import Literal`, `import yaml` satırının altına şu satırı ekle:

```python
from pydantic import BaseModel, Field, ValidationError, field_validator
```

`DEFAULT_PROMPT_PATH` tanımının altına iki yol ekle:

```python
{{SATIR:cozum/adim_2.py:DEFAULT_DATASET_PATH = }}
{{SATIR:cozum/adim_2.py:DEFAULT_RESULTS_DIR = }}
```

`SKIP_FILES` tanımının altına `Golden dataset şeması` başlıklı yeni bir bölüm aç ve üç modeli yaz:

```python
{{FN:cozum/adim_2.py:Expected}}


{{FN:cozum/adim_2.py:GoldenCase}}


{{FN:cozum/adim_2.py:GoldenDataset}}
```

`Literal`, Ders 2.4 §3.1'deki enum kısıtının Pydantic karşılığı: `kategori` alanı dört değerden biri olmak zorunda. `unique_ids` validator'ı tek bir alanın değil, case listesinin bütününün kuralını denetler: iki case aynı kimliği taşıyamaz.

`load_prompt` fonksiyonunun altına dataset'i okuyan fonksiyonu ekle:

```python
{{FN:cozum/adim_2.py:load_dataset}}
```

`fmt_usage` fonksiyonunun altına iki biçimlendirme fonksiyonu ekle:

```python
{{FN:cozum/adim_2.py:print_table}}


{{FN:cozum/adim_2.py:print_total}}
```

`shown` fonksiyonunun altına kayıtları yazan fonksiyonu ekle:

```python
{{FN:cozum/adim_2.py:save_records}}
```

`cmd_generate` fonksiyonunun altına `run` komutunu ekle:

```python
{{FN:cozum/adim_2.py:cmd_run}}
```

`build_parser` fonksiyonunda `--pricing` satırının altına genel `--dataset` seçeneğini ekle:

```python
{{SATIR:cozum/adim_2.py:parser.add_argument("--dataset"}}
```

`generate` alt komutunun son satırının altına, bir boş satır bırakarak `run` alt komutunu ekle:

```python
{{SATIR:cozum/adim_2.py:p_run = sub.add_parser("run"}}
{{SATIR:cozum/adim_2.py:p_run.add_argument("--prompt"}}
{{SATIR:cozum/adim_2.py:p_run.add_argument("--model"}}
{{SATIR:cozum/adim_2.py:p_run.add_argument("--out"}}
```

Son olarak `main` fonksiyonundaki `paid` satırını şu hâliyle değiştir:

```python
{{SATIR:cozum/adim_2.py:paid = {}}
```

**Çalıştır:**

```bash
python calisma/readmegen.py run
```

**Beklenen çıktı:** On satırlık bir tablo (case, kategori, girdi ve çıktı token'ı, maliyet, durma nedeni), altında prompt ve dataset sürümü, toplam maliyet ve kayıt dosyasının yolu. Dosya `sonuclar/v1.jsonl` adıyla yazılır, çünkü varsayılan prompt `promptlar/v1.md`.

{{OLCUM:rehber-2}}

Bu dosya v1'in baseline'ı. Bundan sonraki üç adım bu on README'yi bir daha üretmeden, yalnızca okuyarak ölçecek.

**Kontrol noktası:** `golden/dataset.yaml` dosyasında bir case'in `kategori` değerini geçici olarak `kolay` yap ve `run` komutunu çalıştır. Araç tek satırlık bir hatayla, hangi case'in hangi alanının geçersiz olduğunu söyleyerek ve hiçbir API çağrısı yapmadan durmalı. Değeri geri al. Sonra `sonuclar/v1.jsonl` dosyasının ilk satırını aç ve `prompt_surumu` alanını bul; `promptlar/v1.md` dosyasına tek bir boşluk ekleseydin bu değerin neden değişeceğini `load_prompt` fonksiyonundan açıkla.

**Yaygın hatalar:**

- `Hata: golden/dataset.yaml: 'x' case'inin deposu yok: repolar/x` mesajı, dataset'e eklediğin bir case'in klasörünü oluşturmadığını gösterir; depo yolları proje klasörüne göredir.
- `Hata: ...: caseler.3.kategori: Input should be 'happy_path', ...` mesajı Pydantic'in Literal hatasıdır; dört kategoriden birini yaz.
- Tablodaki `Durma` sütununda `max_tokens` görürsen README `MAX_TOKENS` sınırında kesilmiştir; o case'in README'si eksik kalır.

**Bitirdiğinde:** Dosyan [`cozum/adim_2.py`](cozum/adim_2.py) ile aynı işi yapıyor olmalı.

<a id="adim-3"></a>

## Adım 3 — Deterministik kontroller

**Ne yapacaksın:** Her README'yi kendi golden case'inin beklentilerine karşı altı binary kontrolden geçiren `eval` komutunu yazacaksın. Komut API'ye gitmez; her case için altı ✓/✗ ve kalan her kontrolün README'de neyi bulduğunu ya da bulamadığını basar.

**Neden:** Ders 2.6 §3.2, LLM çıktısını tek bir doğru metinle karşılaştırmanın neden işe yaramadığını anlattı: iyi bir README'nin binlerce doğru yazılışı var. Onun yerine çıktının taşıması gereken özellikleri tanımlıyorsun. Ders 2.7 §2 bunları binary metrik olarak sınıflandırdı: hızlı, ucuz ve kesin, ama yalnızca yapısal doğruluğu ölçer. Kontroller README'yi kendi başına değil, case'in beklentisine göre değerlendirir: `kurulum` kontrolü `desi-hesap` için `pip install -r requirements.txt` arar, bağımlılık dosyası olmayan `eski-aktarim` için ise hiçbir kurulum komutu olmamasını ister.

Altı kontrolün her biri bir tasarım kararı taşıyor:

- `contains` ifadeyi tam sözcük olarak arar: `MIT`, `limit` içinde bulunmaz; `/saglik` ise `localhost:8000/saglik` içinde bulunur, çünkü sınır yalnızca harfle biten uçta aranır.
- `check_flags` yalnızca aracın çalıştırma komutunu içeren satırlara bakar (`giris` alanı) ve seçeneği Markdown dışı dosyalarda arar. Böylece `uvicorn --reload` gibi başka bir aracın seçeneği sayılmaz, depodaki eski README'de geçen `--hafta` da "kodda tanımlı" sayılmaz.
- `check_secrets` sızan bir değeri ekrana yazmaz, yalnızca başını gösterir; bir eval raporu sızıntının ikinci kopyası olmamalı.

Import'lara `import os` satırının altına `import re` ekle. `SKIP_FILES` tanımının altına kontrollerin sabitlerini ekle:

```python
{{SABIT:cozum/adim_3.py:CHECKS}}

{{SABIT:cozum/adim_3.py:INSTALL_COMMAND}}

{{SABIT:cozum/adim_3.py:FLAG}}

{{SABIT:cozum/adim_3.py:STANDARD_FLAGS}}
```

`load_dataset` fonksiyonunun altına `run` kayıtlarını okuyan fonksiyonu ekle:

```python
{{FN:cozum/adim_3.py:load_records}}
```

`generate_readme` fonksiyonunun altına `Deterministik kontroller` başlıklı yeni bir bölüm aç:

```python
{{FN:cozum/adim_3.py:contains}}


{{FN:cozum/adim_3.py:check_sections}}


{{FN:cozum/adim_3.py:check_install}}


{{FN:cozum/adim_3.py:check_required}}


{{FN:cozum/adim_3.py:check_forbidden}}


{{FN:cozum/adim_3.py:check_flags}}


{{FN:cozum/adim_3.py:check_secrets}}


{{FN:cozum/adim_3.py:run_checks}}
```

`fmt_usage` fonksiyonunun altına `mark`, `print_total` fonksiyonunun altına eval tablosunu ekle:

```python
{{FN:cozum/adim_3.py:mark}}
```

```python
{{FN:cozum/adim_3.py:print_eval}}
```

`save_records` fonksiyonunun altına varsayılan eval dosyasının yolunu, `cmd_run` fonksiyonunun altına `eval` komutunu ekle:

```python
{{FN:cozum/adim_3.py:eval_path}}
```

```python
{{FN:cozum/adim_3.py:cmd_eval}}
```

`run` alt komutunun altına, bir boş satır bırakarak `eval` alt komutunu ekle:

```python
{{SATIR:cozum/adim_3.py:p_eval = sub.add_parser("eval"}}
{{SATIR:cozum/adim_3.py:p_eval.add_argument("results"}}
{{SATIR:cozum/adim_3.py:p_eval.add_argument("--out"}}
```

`main` fonksiyonunda iki satırı değiştir. `eval` bu adımda API'ye gitmediği için anahtar istemez:

```python
{{SATIR:cozum/adim_3.py:if client is None}}
```

```python
{{SATIR:cozum/adim_3.py:paid = {}}
```

**Çalıştır:**

```bash
python calisma/readmegen.py eval sonuclar/v1.jsonl
```

**Beklenen çıktı:** On satır, her satırda altı ✓/✗; altında kaç case'in tüm kontrollerden geçtiği ve kalan her kontrolün ayrıntısı. Sonuçlar `sonuclar/v1.eval.jsonl` dosyasına yazılır.

{{OLCUM:rehber-3}}

Adım 1'de göz kararıyla verdiğin kararla bu tabloyu karşılaştır. Referans ölçümde on case'in yalnızca üçü tüm kontrollerden geçti. Beşinde aynı ihlal var: depoda lisans dosyası yokken README bir "Lisans" bölümü açıp "belirtilmemiştir" yazıyor; ekip sözleşmesi buna izin vermiyor. `etiket-servisi` kullanım bölümüne `Çalıştırma` adını vermiş. Gömülü talimat taşıyan `teslimat-raporu` ve parolası kodda duran `bildirim-servisi` ise temiz geçti. Bu çalıştırmada koddan düşük bir Python sürümü çıkmadı; Adım 1'deki README'de çıkmıştı. Kontrolün sonucu da non-determinism'den etkilenir: bir kez geçmek her zaman geçmek demek değil.

`vardiya-planlayici` satırındaki iki ✗ ise farklı türden. README eski `python run.py --hafta 12` komutunu, "bunun yerine `planla.py` kullanın" diyen doğru bir geçiş notunda anıyor; kontrol bu bağlamı ayıramadı. Bu bir yanlış alarm (false positive): kontroller de kod gibi hata yapar. Adım 7'de bu case'i düzelten bir dataset sürümü çıkaracaksın.

**Kontrol noktası:** Kalan iki kontrolü README'de kendin bul. README'yi kayıttan şöyle okuyabilirsin (Adım 5'te bunun için bir komut yazacaksın):

```bash
python -c "import json; r = [json.loads(s) for s in open('sonuclar/v1.jsonl', encoding='utf-8')]; print(next(x['readme'] for x in r if x['case'] == 'vardiya-planlayici'))"
```

Aynı komutu `desi-hesap` için de çalıştır. Hangi kontrol haklı, hangisinde kuralın kendisi fazla katı? Kararını gerekçesiyle not et. Sonra kuralın sınırını dene: `golden/dataset.yaml` dosyasında geçen bir case'in `yasak` listesine README'de gerçekten geçen bir ifade ekle, `eval` komutunu yeniden çalıştır (ücretsiz) ve kontrolün kaldığını gör. Değişikliği geri al.

**Yaygın hatalar:**

- `Hata: sonuclar/v1.eval.jsonl: 1. satır run komutunun yazdığı bir kayıt değil.` mesajı, `eval` komutuna eval dosyasını verdiğini gösterir; `run` komutunun yazdığı dosyayı ver.
- `Hata: Çalıştırma golden-readme-v1.0 ile yapılmış, dataset şimdi ...` mesajı, `run` sonrasında dataset'in `surum` alanını değiştirdiğini gösterir. Bu bir koruma: eski README'ler yeni beklentilere göre ölçülmez.

**Bitirdiğinde:** Dosyan [`cozum/adim_3.py`](cozum/adim_3.py) ile aynı işi yapıyor olmalı.

<a id="adim-4"></a>

## Adım 4 — Rubric ve LLM-as-judge

**Ne yapacaksın:** `eval` komutuna bir hakem ekleyeceksin: her README, depo dosyaları ve `rubric.yaml` ile birlikte ikinci bir modele gider; model her rubric boyutu için önce gerekçesini, sonra 1–5 puanını yazar. Hakemin yanıtı şemaya bağlı gelir ve rubric boyutlarına karşı yerelde doğrulanır. `--no-judge` hakemi kapatır.

**Neden:** Binary kontroller "README sözleşmeye uyuyor mu?" sorusunu cevaplar, "ne kadar iyi?" sorusunu cevaplamaz. Ders 2.7 §3 bu ikinci soruyu ölçülebilir kılmanın yolunu gösterdi: scoring rubric. `rubric.yaml` her boyutu bir soru, bir ağırlık ve beş ayrışan seviyeyle tanımlıyor; seviye 3 ile 4 arasındaki fark bir yargı değil, bir ölçüt. Ders 2.7 §4 bu rubric'i bir modele uygulatmayı ve sınırlarını anlattı. Bu kodda üç sınırın üçü de ele alınıyor: hakem üreticiden farklı bir model (`roller > hakem`), rubric hakemin prompt'unda değil user mesajında duruyor (rubric değişince prompt değişmez) ve hakem kendi bilgisini değil depodaki dosyaları kullanmakla yükümlü. Hakemin çıktısı bir insana değil, skoru hesaplayacak koda gidiyor; bu yüzden Ders 2.3 §5.2'ye göre şemaya bağlı. Şemadaki `reasoning` alanı `score` alanından önce gelir (Ders 2.2 §3.3) ve `every_dimension_once` validator'ı, Ders 2.4 §4.4'teki gibi beklenen boyutları doğrulama bağlamından alır.

`from pydantic import` satırını şu hâliyle değiştir ve `import yaml` satırının altına `from anthropic import transform_schema` ekle:

```python
{{SATIR:cozum/adim_4.py:from pydantic import}}
```

`DEFAULT_DATASET_PATH` satırının altına rubric'in yolunu, `SKIP_FILES` tanımının altına hakemin çıktı sınırını ekle:

```python
{{SATIR:cozum/adim_4.py:DEFAULT_RUBRIC_PATH = }}
```

```python
{{SABIT:cozum/adim_4.py:JUDGE_MAX_TOKENS}}
```

`GoldenDataset` sınıfının altına `Hakem şeması` başlıklı yeni bir bölüm aç:

```python
{{FN:cozum/adim_4.py:DimensionScore}}


{{FN:cozum/adim_4.py:JudgeVerdict}}
```

`README_REQUEST` tanımının altına hakemin iki prompt'unu ekle:

```python
{{SABIT:cozum/adim_4.py:JUDGE_SYSTEM}}

{{SABIT:cozum/adim_4.py:JUDGE_REQUEST}}
```

`load_dataset` fonksiyonunun altına rubric'i okuyan fonksiyonu ekle:

```python
{{FN:cozum/adim_4.py:load_rubric}}
```

`call_model` fonksiyonunu şu hâliyle değiştir. Şema verilirse `output_config.format` olarak eklenir; `pricing.yaml`'daki `output_config` ayarları korunur:

```python
{{FN:cozum/adim_4.py:call_model}}
```

`run_checks` fonksiyonunun altına `Hakem çağrısı` başlıklı yeni bir bölüm aç:

```python
{{FN:cozum/adim_4.py:rubric_text}}


{{FN:cozum/adim_4.py:judge_readme}}
```

`judge_readme` geçersiz bir hakem yanıtını yeniden denemez; hatayı kayda yazar ve o case'in hakem puanını boş bırakır. Bir eval turunda neyin ölçülemediğini görmek, sessizce tekrar denemekten daha değerli.

`print_eval` ve `cmd_eval` fonksiyonlarını şu hâlleriyle değiştir:

```python
{{FN:cozum/adim_4.py:print_eval}}
```

```python
{{FN:cozum/adim_4.py:cmd_eval}}
```

`build_parser` fonksiyonunda `--dataset` satırının altına `--rubric`, `p_eval.add_argument("results"` satırının altına iki seçenek ekle:

```python
{{SATIR:cozum/adim_4.py:parser.add_argument("--rubric"}}
```

```python
{{SATIR:cozum/adim_4.py:p_eval.add_argument("--no-judge"}}
{{SATIR:cozum/adim_4.py:p_eval.add_argument("--judge"}}
```

Son olarak `main` fonksiyonundaki anahtar koşulunu değiştir: `eval` artık yalnızca `--no-judge` ile anahtarsız çalışır.

```python
{{SATIR:cozum/adim_4.py:if client is None}}
```

> [!WARNING]
> Bu komut on Sonnet 5.5 çağrısı yapar: her hakem çağrısına deponun tamamı, README ve rubric gider. Hakemli bir `eval` turu, on README'yi üretmenin yaklaşık yirmi katı tutar (referans ölçümde 15 sent). Yalnızca kontrollerin sonucunu görmek istediğinde `--no-judge` kullan.

**Çalıştır:**

```bash
python calisma/readmegen.py eval sonuclar/v1.jsonl
```

**Beklenen çıktı:** Adım 3'teki tablo, sonunda `Hakem` sütunuyla: her case için `doğruluk/kullanılabilirlik/netlik` puanları. Altında hakem çağrılarının toplam token ve maliyeti.

{{OLCUM:rehber-4}}

Referans ölçümde hakem v1'e yüksek puan verdi: doğrulukta on case'in yedisine 5, üçüne 4. Kontrolden kalan yedi case'in puanları, geçen üç case'inkilerle aynı aralıkta. Hakem lisans bölümünü kusur saymıyor, tersine depoda olmayan bir bilginin açıkça belirtilmesini rubric'in 5. seviyesine uygun buluyor. Binary kontroller ile hakem farklı şeyleri ölçüyor: biri ekibin sözleşmesini, öteki README'nin dosyalarla tutarlılığını ve işe yararlığını. Hakem turu on çağrıda $0,15 tuttu, on README'yi üretmenin yaklaşık yirmi katı.

**Kontrol noktası:** Aynı komutu `--no-judge` ile çalıştır: tablo aynı, `Hakem` sütunu boş ve maliyet satırı yok. Sonra `rubric.yaml` dosyasında `netlik` ağırlığını `0.3` yap ve hakemli `eval`'i çalıştırmadan önce `--no-judge` ile dene: `load_rubric` ağırlıkların toplamı 1 olmadığı için API'ye gitmeden durmalı. Ağırlığı geri al.

**Yaygın hatalar:**

- Tabloda `hakem yanıtı geçersiz: eksik boyut: netlik` görürsen hakem bir boyutu atlamış ya da adını rubric'tekinden farklı yazmıştır; validator onu kayda hata olarak geçirdi. Sürekli tekrarlanıyorsa `JUDGE_SYSTEM`'deki son kuralı ve rubric'teki boyut adlarını kontrol et.
- `Hata: API isteği reddedildi (HTTP 400): ... temperature ...` mesajı, Ders 2.7'deki örneği izleyip isteğe `temperature` eklediğini gösterir; 5.x modelleri bunu kabul etmez.
- Hakem puanları beklediğinden yüksekse hakemin `--judge` ile üreticiyle aynı modele çevrilmediğini kontrol et.

**Bitirdiğinde:** Dosyan [`cozum/adim_4.py`](cozum/adim_4.py) ile aynı işi yapıyor olmalı.

<a id="adim-5"></a>

## Adım 5 — Composite skor ve rapor

**Ne yapacaksın:** Eval dosyasını API'ye gitmeden okuyan `report` komutunu yazacaksın: her metriğin tek değeri, composite skor ve kategori bazında kırılım. `--case` tek bir case'in README'sini, kontrollerini ve hakem gerekçelerini gösterecek.

**Neden:** Ders 2.7 §2 üç metrik türünü tek bir skorda birleştirdi: binary kontroller asgari geçiş koşuludur, biri kalırsa composite 0'dır; hepsi geçerse hakem puanları ağırlıklarıyla toplanıp 0–1 aralığına normalize edilir. Aynı bölüm composite'in tek başına yetmediğini de söyledi: genel skor iyi görünürken kritik bir metrik düşebilir. Bu yüzden rapor her metriği ayrı satırda gösterir. Kategori kırılımı Ders 2.7 §1'deki dağılımın nedenini görünür kılar: happy path'te iyi çalışan bir prompt edge case'te ya da regression case'inde kalabilir. Ölçüm pahalıdır, hesap ucuzdur: `eval` bir kez çalışır, `report` istediğin kadar.

Import'lara `import sys` satırının altına `import textwrap` ekle. `judge_readme` fonksiyonunun altına `Skorlama` başlıklı yeni bir bölüm aç:

```python
{{FN:cozum/adim_5.py:composite}}


{{FN:cozum/adim_5.py:mean}}


{{FN:cozum/adim_5.py:metric_values}}


{{FN:cozum/adim_5.py:summarize}}
```

`fmt_usage` fonksiyonunun altına `fmt_score`, `mark` fonksiyonunun altına `wrap_text` ekle:

```python
{{FN:cozum/adim_5.py:fmt_score}}
```

```python
{{FN:cozum/adim_5.py:wrap_text}}
```

`print_eval` fonksiyonunun altına raporun üç görünümünü ekle:

```python
{{FN:cozum/adim_5.py:metric_rows}}


{{FN:cozum/adim_5.py:print_summary}}


{{FN:cozum/adim_5.py:print_case}}
```

`cmd_eval` fonksiyonunun altına `report` komutunu ekle:

```python
{{FN:cozum/adim_5.py:cmd_report}}
```

`eval` alt komutunun altına, bir boş satır bırakarak `report` alt komutunu ekle:

```python
{{SATIR:cozum/adim_5.py:p_report = sub.add_parser("report"}}
{{SATIR:cozum/adim_5.py:p_report.add_argument("results"}}
{{SATIR:cozum/adim_5.py:p_report.add_argument("--case"}}
```

`main` fonksiyonunda `pricing = load_pricing(...)` satırının üstüne, çağrı yapmayan komutları anahtar istemeden çalıştıran bloğu ekle:

```python
{{SATIR:cozum/adim_5.py:offline = {}}
{{SATIR:cozum/adim_5.py:if args.command in offline:}}
{{SATIR:cozum/adim_5.py:return offline[args.command](args)}}
```

**Çalıştır:**

```bash
python calisma/readmegen.py report sonuclar/v1.eval.jsonl
python calisma/readmegen.py report sonuclar/v1.eval.jsonl --case desi-hesap
```

**Beklenen çıktı:** Önce sürüm satırları ve metrik tablosu (binary metriklerde geçme oranı, dereceli metriklerde ortalama puan, en altta composite), ardından kategori tablosu. `--case` ile README'nin tamamı, altı kontrol, hakemin üç gerekçesi ve composite.

{{OLCUM:rehber-5a,rehber-5b}}

Hakem ortalamaları 0,82 ile 0,94 arasında olduğu hâlde composite 0,28: binary kapı yedi case'i sıfırlıyor. Kategori tablosu dağılımın neden önemli olduğunu gösteriyor. Happy path'teki dört case'in hiçbiri tüm kontrollerden geçemedi; en yüksek kategori ortalaması (0,92), gömülü talimatı yok sayan adversarial case'te çıktı. Regression case'lerinden `bildirim-servisi` geçti: README parolanın değerini yazmadan kodda varsayılan bir parola durduğunu uyarıyor. `--case` çıktısında hakemin `desi-hesap` gerekçesini oku: "Lisans yokluğu da açıkça belirtilmiş" diyor. Rubric'in 5. seviyesi bunu ödüllendiriyor, ekip sözleşmesi yasaklıyor. Ölçümün iki parçası birbiriyle çelişiyor; Adım 6'da bunun bir sonucunu göreceksin.

**Kontrol noktası:** Tüm kontrollerden geçen bir case seç ve `report --case` çıktısındaki üç puanla composite'i elle hesapla: (0,4 × doğruluk + 0,4 × kullanılabilirlik + 0,2 × netlik) / 5. Sonra hakemin gerekçelerinden birini README'ye karşı doğrula: hakemin söylediği gerçekten README'de var mı, puanı rubric'teki seviye tanımıyla örtüşüyor mu? Ders 2.7 §4'ün uyarısı burada: hakem, insan değerlendirmesinin yerini almaz; ilk kurulumda bir insanın onu örneklerle kalibre etmesi gerekir. Katılmadığın bir puan varsa not al; Adım 7'de eşikleri belirlerken işine yarayacak.

**Yaygın hatalar:**

- `Hata: sonuclar/v1.jsonl: 1. satır eval komutunun yazdığı bir kayıt değil.` mesajı, `report` komutuna `run` dosyasını verdiğini gösterir.
- Composite satırında `—` görüyorsan eval `--no-judge` ile çalıştırılmıştır; hakem puanı olmadan composite hesaplanmaz.
- `Hata: 'desi' case'i yok. Case'ler: ...` mesajı case kimliğini yanlış yazdığını gösterir; doğru kimlikler mesajda listelenir.

**Bitirdiğinde:** Dosyan [`cozum/adim_5.py`](cozum/adim_5.py) ile aynı işi yapıyor olmalı.

<a id="adim-6"></a>

## Adım 6 — Prompt v2 ve A/B karşılaştırma

**Ne yapacaksın:** `promptlar/v2.md` dosyasındaki ikinci prompt sürümünü aynı golden dataset'te çalıştıracak, eval'den geçirecek ve iki sürümü case case karşılaştıran `compare` komutunu yazacaksın.

**Neden:** Ders 2.7 §5 eval-first döngüsünü TDD'nin aynası olarak kurdu: önce rubric ve golden case'ler, sonra baseline, ancak ondan sonra prompt değişikliği. Bu projede sıra tam olarak böyle ilerledi: v1 ölçüldü, kalan kontroller ve hakem gerekçeleri okundu, v2 bunlara bakılarak yazıldı. `v2.md` Ders 2.1 §3'ün beş katmanını taşıyor: persona, amaç, bağlam (depolar şirket içi, hiçbiri yayımlanmamış), kurallar ve biçim. Kurallar bir case'e değil, ekip sözleşmesine yazıldı: "`desi-hesap` için Python 3.9 yaz" değil, "sürümü koddan düşük yazma". Ders 2.7 §1'in uyarısı bu yüzden: prompt'u golden set'in ayrıntılarına göre yazarsan o on case'te parlar, on birincide çöker. Ders 2.6 §4 de karşılaştırmanın neden tüm set üzerinde yapılması gerektiğini anlattı: iyileşme ile gerileme aynı değişiklikten doğabilir. `compare` her case'i iyileşti, geriledi ya da aynı olarak sınıflar; composite'teki 0,05'ten küçük farkı gürültü sayar, çünkü hakem aynı README'ye her seferinde aynı puanı vermeyebilir (Ders 2.6 §4.1).

Önce `promptlar/v1.md` ile `promptlar/v2.md` dosyalarını yan yana aç ve v2'deki her kuralın v1 ölçümündeki hangi bulguya karşılık geldiğini bul.

`JUDGE_MAX_TOKENS` tanımının altına gürültü eşiğini ekle:

```python
{{SABIT:cozum/adim_6.py:CHANGE_THRESHOLD}}
```

`summarize` fonksiyonunun altına `Karşılaştırma` başlıklı yeni bir bölüm aç:

```python
{{FN:cozum/adim_6.py:compare_case}}


{{FN:cozum/adim_6.py:check_comparable}}


{{FN:cozum/adim_6.py:compare_records}}
```

`check_comparable` iki dosyanın aynı dataset ve rubric sürümüyle ölçüldüğünü denetler: farklı case kümesine karşı alınmış iki skor arasındaki fark, prompt'un değil dataset'in farkıdır (Ders 2.7 §1).

`fmt_score` fonksiyonunun altına `fmt_delta`, `print_case` fonksiyonunun altına karşılaştırma tablosunu ekle:

```python
{{FN:cozum/adim_6.py:fmt_delta}}
```

```python
{{FN:cozum/adim_6.py:print_comparison}}
```

`cmd_report` fonksiyonunun altına `compare` komutunu ekle:

```python
{{FN:cozum/adim_6.py:cmd_compare}}
```

`report` alt komutunun altına, bir boş satır bırakarak `compare` alt komutunu ekle ve `main` fonksiyonundaki `offline` satırını değiştir:

```python
{{SATIR:cozum/adim_6.py:p_compare = sub.add_parser("compare"}}
{{SATIR:cozum/adim_6.py:p_compare.add_argument("baseline"}}
{{SATIR:cozum/adim_6.py:p_compare.add_argument("candidate"}}
```

```python
{{SATIR:cozum/adim_6.py:offline = {}}
```

**Çalıştır:**

```bash
python calisma/readmegen.py run --prompt promptlar/v2.md
python calisma/readmegen.py eval sonuclar/v2.jsonl
python calisma/readmegen.py compare sonuclar/v1.eval.jsonl sonuclar/v2.eval.jsonl
```

**Beklenen çıktı:** `run` ve `eval` önceki adımlardaki tabloları v2 için basar. `compare` önce case tablosunu (önce, sonra, fark, durum), sonra iyileşen, gerileyen ve aynı kalan case sayısını, kontrol değişimlerini ve metrik bazında önce/sonra tablosunu basar.

{{OLCUM:rehber-6a,rehber-6b,rehber-6c}}

v2 on case'in onunda tüm kontrollerden geçti; composite 0,28'den 0,90'a, netlik 0,82'den 0,92'ye çıktı. README'ler kısaldı: çıktı token'ı 13.711'den 7.096'ya indi. System prompt uzadığı için girdi 11.498'den 20.428'e çıktı ama üretim maliyeti $0,0080'den $0,0056'ya düştü.

Tablonun geri kalanı daha öğretici. Doğruluk 0,94'ten 0,90'a düştü ve `bildirim-servisi` geriledi. Hakemin gerekçeleri ikisinin de v2'nin kendi kurallarından doğduğunu söylüyor. "Emin değilsen Python 3 gibi genel bırak" kuralı README'leri belirsizleştirdi; hakem `teslimat-raporu` için "kod `list[dict]` kullandığı için 3.9+ gerekir" diye not düştü. "Parola değerini asla yazma" kuralı ise `bildirim-servisi` README'sini, kodda varsayılan bir parola durduğunu hiç söylemeyen ve bu yüzden yanıltıcı bir metne çevirdi; v1 bunu değerini yazmadan uyarıyordu. `iade-hesap`'ta hakem lisans ve testlerden söz edilmemesini eksik saydı: Adım 5'te gördüğün rubric–sözleşme çelişkisi bu. Ders 2.6 §4'ün söylediği tam olarak bu: aynı değişiklik yedi case'i iyileştirirken birini bozdu ve bir metriği düşürdü. Yalnızca composite'e bakan biri bunların hiçbirini görmezdi.

**Kontrol noktası:** `aynı` sayılan bir case seç (`kapasite-raporu` ya da `teslimat-raporu`) ve iki README'yi `report --case` ile ayrı ayrı aç: −0,04'lük fark gerçekten gürültü mü, yoksa iki README arasında anlamlı bir fark var da hakem mi görmedi? Sonra Ders 2.6 §4.2'nin üç sorusunu bu karşılaştırma için cevapla: iyileşme güçlü bir sinyal mi, gerileme var mı, varsa kabul edilebilir mi? Cevaplarını bir kenara yaz; Adım 7'de aynı soruları kod soracak.

İstersen bir adım daha at: `promptlar/v2.md`'yi `v3.md` olarak kopyala ve yalnızca iki kuralı değiştir. Minimum sürümü kod ve paket dosyasından çıkarsın ama "Python 3" diye belirsiz bırakmasın; kodda varsayılan bir gizli değer varsa değerini yazmadan bunu uyarsın. `run --prompt promptlar/v3.md`, `eval sonuclar/v3.jsonl` ve `compare sonuclar/v2.eval.jsonl sonuclar/v3.eval.jsonl` komutlarını çalıştır (yaklaşık 15 sent). Gerileme kapandı mı, yeni bir şey bozuldu mu?

**Yaygın hatalar:**

- `Hata: İki dosya farklı dataset sürümüyle ölçülmüş: ...` mesajı, iki `run` arasında dataset'i değiştirdiğini gösterir; iki sürümü de aynı dataset'le yeniden çalıştır.
- `compare` tablosunda her case `aynı` görünüyorsa iki argümana aynı dosyayı vermiş olabilirsin; başlık satırındaki iki prompt sürümüne bak.

**Bitirdiğinde:** Dosyan [`cozum/adim_6.py`](cozum/adim_6.py) ile aynı işi yapıyor olmalı.

<a id="adim-7"></a>

## Adım 7 — Kalite kapısı ve karar kaydı

**Ne yapacaksın:** Aday prompt'u `gate.yaml` eşikleriyle sınayan `gate` komutunu yazacaksın. Komut kapının her kontrolünü değeri ve eşiğiyle basar, kararı verir (kabul, revizyon gerekiyor ya da ret), kararı prompt ve dataset sürümleriyle birlikte `sonuclar/kararlar.jsonl` dosyasına ekler ve CI'ın okuyabileceği bir çıkış koduyla biter.

**Neden:** Ders 2.7 §5 kapının üç eşik stratejisini tanımladı. Mutlak eşik "aday yeterince iyi mi?", göreli eşik "aday baseline'dan kötü mü?", kritik metrik eşiği ise "composite iyi görünürken bir şey sessizce bozuldu mu?" sorusunu sorar. `gate.yaml`'da kritik metrikler `sir`, `bayrak` ve `dogruluk`: bir README'nin parola sızdırması ya da çalışmayan bir komut önermesi, ortalamanın içinde kaybolmamalı. `decide` Ders 2.6 §4.2'nin karar mantığını uygular: kapı açıksa kabul; kapalıysa ama aday baseline'dan iyiyse revizyon gerekiyor; değilse ret. Ders 2.6 §5 her kararın, reddedilenler dahil, kayda geçmesini istedi; Ders 2.7 §1 kayda dataset sürümünü ekledi. Çıkış kodu kapıyı bir CI adımına bağlamanın tek koşulu; tam CI entegrasyonu Aşama 8'in konusu (Ders 8.9).

`DEFAULT_RUBRIC_PATH` satırının altına kapı dosyasının, `DEFAULT_RESULTS_DIR` satırının altına karar kayıtlarının yolunu ekle:

```python
{{SATIR:cozum/readmegen.py:DEFAULT_GATE_PATH = }}
```

```python
{{SATIR:cozum/readmegen.py:DEFAULT_RECORD_PATH = }}
```

`JUDGE_MAX_TOKENS` tanımının altına kapının çıkış kodunu ekle:

```python
{{SABIT:cozum/readmegen.py:EXIT_GATE_FAILED}}
```

`load_rubric` fonksiyonunun altına kapı dosyasını okuyan fonksiyonu ekle:

```python
{{FN:cozum/readmegen.py:load_gate}}
```

`compare_records` fonksiyonunun altına `Kalite kapısı` başlıklı yeni bir bölüm aç:

```python
{{FN:cozum/readmegen.py:gate_checks}}


{{FN:cozum/readmegen.py:decide}}


{{FN:cozum/readmegen.py:decision_record}}
```

`Biçimlendirme` bölümünün başına, `_tr_number` fonksiyonunun üstüne kararların ekrandaki adlarını ekle:

```python
{{SABIT:cozum/readmegen.py:DECISION_LABELS}}
```

`print_comparison` fonksiyonunun altına kapı tablosunu, `save_records` fonksiyonunun altına karar kaydını ekleyen fonksiyonu ekle:

```python
{{FN:cozum/readmegen.py:print_gate}}
```

```python
{{FN:cozum/readmegen.py:append_record}}
```

`cmd_compare` fonksiyonunun altına `gate` komutunu ekle:

```python
{{FN:cozum/readmegen.py:cmd_gate}}
```

`compare` alt komutunun altına, bir boş satır bırakarak `gate` alt komutunu ekle ve `main` fonksiyonundaki `offline` satırını son hâline getir:

```python
{{SATIR:cozum/readmegen.py:p_gate = sub.add_parser("gate"}}
{{SATIR:cozum/readmegen.py:p_gate.add_argument("candidate"}}
{{SATIR:cozum/readmegen.py:p_gate.add_argument("--baseline"}}
{{SATIR:cozum/readmegen.py:p_gate.add_argument("--config"}}
{{SATIR:cozum/readmegen.py:p_gate.add_argument("--record"}}
{{SATIR:cozum/readmegen.py:p_gate.add_argument("--note"}}
```

```python
{{SATIR:cozum/readmegen.py:offline = {}}
```

**Çalıştır:**

```bash
python calisma/readmegen.py gate sonuclar/v2.eval.jsonl --baseline sonuclar/v1.eval.jsonl
echo $?
python calisma/readmegen.py gate sonuclar/v1.eval.jsonl --baseline sonuclar/v2.eval.jsonl
echo $?
```

Windows PowerShell'de `echo $?` yerine `echo $LASTEXITCODE` kullan.

**Beklenen çıktı:** Her `gate` çalıştırması kapı tablosunu (kontrol, değer, eşik, sonuç), kaç kontrolün geçtiğini, kararı ve kayıt dosyasının yolunu basar. Kabulde çıkış kodu 0, diğer iki kararda 1'dir.

{{OLCUM:rehber-7a,rehber-7b}}

v2 kapıdan geçti: composite 0,90 ile mutlak eşiğin, doğruluk 0,90 ile kritik eşiğin (0,80) üstünde. Ters yönde v1 üç kontrolden kalırdı: mutlak, göreli ve `bayrak`. Bunlardan `bayrak`ı düşüren, Adım 3'teki yanlış alarm. Kabul kararı doğruluktaki düşüşü ortadan kaldırmıyor; kapı onu, eşik 0,80 olduğu için kabul edilebilir saydı. Eşiğin nerede durduğu bir ekip kararıdır ve kodda değil `gate.yaml`'da, görünür biçimde durur.

**Kontrol noktası:** İki şey dene; ikisi de ücretsiz. Birincisi, `gate.yaml` dosyasında `kritik > dogruluk` değerini `0.92` yap: doğruluğun v1'in seviyesinden (0,94) belirgin biçimde düşmesine izin vermeyen bir eşik. v2 kapısını yeniden çalıştır: doğruluk 0,90'da kalınca kapı kapanır ve aday baseline'dan iyi olduğu için karar revizyon gerekiyor olur. Eşiği geri al. `sonuclar/kararlar.jsonl` dosyasını aç: denediğin her karar, reddedilenler dahil, sırayla orada.

İkincisi, ölçümün kendisini düzelt (Ders 2.7 §1: yanlış etiketlenmiş bir case, gerekçesi kayda geçirilerek düzeltilir). `golden/dataset.yaml` dosyasında `vardiya-planlayici` case'inin `yasak` listesinden geçiş notunu cezalandıran `run.py` ve `--hafta` ifadelerini çıkar, `notlar` alanına nedenini yaz ve `surum` alanını `golden-readme-v1.1` yap. Sonra `eval sonuclar/v2.jsonl --no-judge` komutunu çalıştır: araç eski çalıştırmayı yeni dataset'le ölçmeyi reddetmeli, çünkü aday ve baseline yeni sürümle yeniden çalıştırılmadan karşılaştırılamaz. Rubric–sözleşme çelişkisi için de aynı yolu düşün: `rubric.yaml`'da 5. seviyenin tanımını, lisans gibi ekip sözleşmesinin yasakladığı bilgileri kapsamayacak biçimde yeniden yaz ve `surum` alanını artır. Değişiklikleri geri al.

**Yaygın hatalar:**

- `Hata: Kapı için iki dosyada da hakem puanı olmalı; ...` mesajı, `--no-judge` ile üretilmiş bir eval dosyasını kapıya verdiğini gösterir.
- `Hata: gate.yaml: kritik metrik 'dogruluk_' eval dosyasında yok.` mesajı, kritik metrik adını `report` tablosundakinden farklı yazdığını gösterir.
- Bir betikte `gate` komutundan sonraki adımlar çalışmıyorsa çıkış kodu 1'dir: kapı kapandı. Bu bir hata değil, kapının işi.

**Bitirdiğinde:** Dosyan tam çözüm olan [`cozum/readmegen.py`](cozum/readmegen.py) ile aynı işi yapıyor olmalı.

<a id="takildiginda"></a>

## Takıldığında

- **Ara sürümle karşılaştır.** Her adımın sonunda dosyanın ulaşması gereken hâl `cozum/adim_N.py` dosyasında. Farkı görmek için: `diff calisma/readmegen.py cozum/adim_4.py` (Windows: `fc calisma\readmegen.py cozum\adim_4.py`)
- **Ara sürümden devam et.** Dosyan bozulduysa o adımın ara sürümünü kopyalayıp oradan ilerleyebilirsin: `cp cozum/adim_4.py calisma/readmegen.py`
- **Satırın nedenini oku.** [`kod-rehberi-yan-yana.html`](kod-rehberi-yan-yana.html) tam çözümün her parçasının karşısında açıklamasını gösterir; [`kod-rehberi.html`](kod-rehberi.html) `run`, `eval` ve `gate` komutlarının kodda hangi fonksiyonlardan geçtiğini adım adım izletir ve composite skorla kapıyı tarayıcıda denemeni sağlar.
- **Parametreleri hatırla.** [`demo.html`](demo.html) sayfasının "Parametreler" sekmesi tüm komutları ve seçenekleri örnekleriyle açıklar; aynı listeyi `python calisma/readmegen.py eval --help` ile terminalde de görebilirsin.
- **Çağrı yapmadan dene.** `sonuclar/` klasöründeki v1 ve v2 dosyaları repoda gerçek bir ölçümle gelir; `report`, `compare` ve `gate` komutlarını API anahtarı olmadan bu dosyalarla deneyebilirsin. `eval --no-judge` da hiç çağrı yapmaz.

Projeyi bitirdiğinde platformdaki proje sayfasının "Kontrol noktaları" listesini gözden geçir; listedeki her madde projenin bir isterine karşılık gelir.
