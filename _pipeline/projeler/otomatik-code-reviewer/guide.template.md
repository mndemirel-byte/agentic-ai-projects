# Otomatik code reviewer: adım adım rehber

Bu rehber, projeyi yedi adımda sıfırdan yazman için hazırlandı. Kodun tamamını `calisma/reviewer.py` dosyasında, her adımda bir öncekinin üzerine ekleyerek büyüteceksin. Projenin amacı, isterleri ve pratik edeceğin kavramlar platformdaki proje sayfasında; bu rehber yalnızca "nasıl" sorusuna odaklanıyor.

Her adım aynı yapıyı izler: **ne yapacaksın**, **neden** (ilgili dersle bağlantısı), eklenecek ya da değiştirilecek **kod**, **çalıştırma** komutu, **beklenen çıktı**, **kontrol noktası** ve varsa **yaygın hatalar**. Bir adımın kontrol noktasını geçmeden bir sonrakine geçme.

## İçindekiler

- [Başlamadan önce](#baslamadan-once)
- [Adım 1 — İlk inceleme çağrısı](#adim-1)
- [Adım 2 — Beş katmanlı system prompt](#adim-2)
- [Adım 3 — Şemaya bağlı çıktı](#adim-3)
- [Adım 4 — Diff ayrıştırma ve iş kuralı kapısı](#adim-4)
- [Adım 5 — Few-shot örnekleri](#adim-5)
- [Adım 6 — PR yorumu ve kalite kapısı](#adim-6)
- [Adım 7 — Tutarlılık ölçümü](#adim-7)
- [Takıldığında](#takildiginda)

<a id="baslamadan-once"></a>

## Başlamadan önce

Kurulumu [README.md](README.md) dosyasındaki "Hızlı başlangıç" bölümüne göre yaptığından emin ol: sanal ortam etkin, bağımlılıklar kurulu ve `ANTHROPIC_API_KEY` tanımlı olmalı. Şu komut `Kurulum tamam` yazdırmalı:

```bash
python -c "import anthropic, yaml; print('Kurulum tamam')"
```

Tüm komutları proje klasöründe (`otomatik-code-reviewer`) çalıştır. Bitmiş aracın neye benzediğini görmek için başlamadan önce platformdaki proje sayfasının başındaki demoyu ya da bu klasördeki [`demo.html`](demo.html) dosyasını açabilirsin.

Kod yazmadan önce üç girdiye göz at. `diffler/` klasöründe kurgusal "Kuzey Lojistik kargo API'si" için hazırlanmış üç pull request var: SQL injection içeren bir arama fonksiyonu (`01_sql_injection.diff`), testleriyle gelen temiz bir değişiklik (`02_temiz.diff`) ve iki dosyada birkaç sorun barındıran karışık bir PR (`03_karisik.diff`). `standartlar.md` ekibin inceleme kurallarıdır. `ornekler/` klasörü Adım 5'te kullanacağın few-shot örneklerini içerir.

Diff'leri `git diff` çıktısı biçiminde okuyacaksın. Bir hunk başlığı olan `@@ -10,3 +11,16 @@`, eski dosyada 10. satırdan başlayan 3 satırın yeni dosyada 11. satırdan başlayan 16 satıra dönüştüğünü söyler. Altındaki satırlar `+` (eklendi), `-` (silindi) ya da boşluk (değişmedi, bağlam) ile başlar.

> [!WARNING]
> `review` komutunun her çalıştırması gerçek bir API çağrısı yapar ve ücretlendirilir. Sonnet 5.5 ile bir inceleme birkaç sent tutar; `consistency` komutu `--repeat` kadar çağrı yapar, bu yüzden rehber onu ucuz modelle (Haiku 5.5) çalıştırır. Rehberin tamamı bir doların çok altında kalır. `prompt` ve `report` komutları çağrı yapmaz.

<a id="adim-1"></a>

## Adım 1 — İlk inceleme çağrısı

**Ne yapacaksın:** Bir diff dosyasını okuyup Claude'a inceleten ve yanıtı, token sayılarını ve maliyeti basan en küçük çalışan aracı yazacaksın. Bu adımda system prompt yok: model yalnızca diff'i ve tek cümlelik bir talimatı görüyor.

**Neden:** Ders 1.4'te bir API çağrısının anatomisini (`model`, `max_tokens`, `messages`; yanıtta `usage` ve `stop_reason`) ve §6.2'de maliyet hesabını gördün. Ders 2.1 §1'de system prompt'u olmayan bir modelin "en olası devamı" ürettiğini okudun. Bu adım o başlangıç noktasını ölçüyor: sonraki her adımda çıktının neden ve nasıl değiştiğini bu ilk sonuçla karşılaştıracaksın. Program en baştan `argparse` ile alt komut (`review`) alacak şekilde kuruluyor; Adım 2'de `prompt`, Adım 6'da `report` komutunu eklerken yapıyı değiştirmeyeceksin. İnceleme bütün olarak işleneceği için çağrı streaming değil (Ders 1.4 §4.4).

Önce `pricing.yaml` dosyasını aç. Aşama 1 projelerinden tanıdık bir yapı: her modelin anahtarı, API kimliği ve fiyatları. İki alan bu projeye özgü. `varsayilan_model`, `--model` verilmediğinde incelemeyi yapacak modeli seçer. `cagri_ayarlari` ise modele özgü ek istek parametrelerini tutar: Sonnet 5.5 için ön düşünmeyi kapatan `between_tools` ayarı. Düşünme token'ları ekranda görünmez ama çıktı olarak faturalanır; ayar API'ye göre değiştiği için koda değil veri dosyasına yazılır.

`calisma/reviewer.py` adında bir dosya oluştur ve içine şunu yaz:

```python
{{DOSYA:cozum/adim_1.py}}
```

Kodda dikkat etmen gereken üç nokta var. `read_diff`, yol yerine `-` verilirse diff'i standart girdiden okur; girdi bayt olarak okunup UTF-8 çözülür, böylece Windows terminalinin kodlaması Türkçe karakterleri bozmaz. `call_model`, modelin `cagri_ayarlari` sözlüğünü içeriğine bakmadan isteğe ekler; API bir gün başka bir parametre isterse yalnızca YAML değişir. `main` fonksiyonundaki `client=None` parametresi testlerin sahte bir istemci vermesine izin verir; gerçek kullanımda bu değer boş gelir ve gerçek istemci kurulur.

**Çalıştır:**

```bash
python calisma/reviewer.py review diffler/01_sql_injection.diff
```

İstersen aynı diff'i standart girdiden de verebilirsin: `cat diffler/01_sql_injection.diff | python calisma/reviewer.py review -` (Windows PowerShell'de `Get-Content diffler/01_sql_injection.diff -Raw | python calisma/reviewer.py review -`).

**Beklenen çıktı:** Modelin serbest metinle yazdığı bir inceleme ve en altta model, token sayıları ve maliyeti taşıyan tek bir satır. İncelemenin biçimi tamamen modele kalmış: aşağıdaki ölçümde model Markdown başlıkları, renkli simgeler, kod blokları ve bir "Sonuç" bölümü kullandı. Senin çalıştırmanda biçim, uzunluk ve başlıklar farklı olacak; tam da bu yüzden.

{{OLCUM:rehber-1}}

**Kontrol noktası:** Maliyet satırındaki tutarı elle hesapla: `(girdi × 2 + çıktı × 10) / 1.000.000` dolar (Sonnet 5.5 fiyatları, `pricing.yaml`). Ardından şu soruyu cevapla: bu çıktıyı bir PR botunun okuyup "kritik bulgu var mı?" sorusuna cevap vermesi gerekseydi, hangi satırı ararsın? Komutu bir kez daha çalıştırırsan aynı satırı aynı yerde bulur musun?

**Yaygın hatalar:**

- `Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.` mesajı, anahtarı tanımladığın terminalden farklı bir terminalde çalıştığını gösterir. Anahtarı bu terminalde yeniden tanımla.
- `Hata: ...: unified diff biçiminde değil` mesajı, verdiğin dosyada `@@` hunk başlığı olmadığını gösterir. `git diff` çıktısını ya da `diffler/` klasöründeki bir dosyayı ver.
- `ModuleNotFoundError: No module named 'anthropic'` hatası, sanal ortamın etkin olmadığını gösterir.

**Bitirdiğinde:** Dosyan [`cozum/adim_1.py`](cozum/adim_1.py) ile aynı işi yapıyor olmalı.

<a id="adim-2"></a>

## Adım 2 — Beş katmanlı system prompt

**Ne yapacaksın:** Modele bir rol, bir amaç, bir bağlam, kısıtlar ve bir çıktı biçimi vereceksin. Ekibin inceleme standartlarını ayrı bir dosyadan okuyup Bağlam katmanına koyacak, modele giden system prompt'u gösteren `prompt` komutunu ekleyeceksin.

**Neden:** Ders 2.1 §3'teki beş katmanı (Persona, Goal, Bağlam, Kısıtlar, Format) birebir uyguluyorsun; her katman ayrı bir sabit, çünkü her birinin tek sorumluluğu var. Goal katmanı negatif kapsamı da söylüyor: stil ve biçimlendirme kapsam dışı (§3.2). Kısıtlar katmanı modelin hareket alanını daraltıyor: yalnızca eklenen satırları incele, bulgu uydurma, temiz değişikliği onayla (§3.4). Standartların ayrı dosyada durması, Aşama 1'deki "veri koddan ayrıdır" ilkesinin prompt'taki karşılığı: ekip kuralları değiştiğinde kod değişmez. Bedeli de var: standartlar her çağrıda yeniden gönderilir ve girdi token'ını artırır (§5). Format katmanı şimdilik çıktının yapısını metinle tarif ediyor; Adım 3'te bu yükü API'ye devredeceksin.

Önce `standartlar.md` dosyasını oku: önem derecelerinin tanımları, sekiz ekip kuralı ve kapsam dışı konular. Model bu dosyayı her incelemede görecek.

`DEFAULT_PRICING_PATH` satırının altına standartlar dosyasının yolunu ekle:

```python
{{SATIR:cozum/adim_2.py:DEFAULT_STANDARDS_PATH = }}
```

"Prompt'lar" bölümünde, `REVIEW_REQUEST` sabitinin üstüne beş katmanı ve onları sıralayan listeyi ekle:

```python
{{SABIT:cozum/adim_2.py:PERSONA}}

{{SABIT:cozum/adim_2.py:GOAL}}

{{SABIT:cozum/adim_2.py:CONTEXT}}

{{SABIT:cozum/adim_2.py:CONSTRAINTS}}

{{SABIT:cozum/adim_2.py:OUTPUT_FORMAT}}

{{SABIT:cozum/adim_2.py:SYSTEM_LAYERS}}
```

`read_diff` fonksiyonunun altına standartları okuyan fonksiyonu ekle:

```python
{{FN:cozum/adim_2.py:load_standards}}
```

`call_model` fonksiyonunun üstüne, yeni bir "Prompt kurma" bölüm başlığıyla, katmanları birleştiren iki fonksiyon ekle:

```python
{{FN:cozum/adim_2.py:build_system_prompt}}


{{FN:cozum/adim_2.py:system_prompt_for}}
```

`cmd_review` fonksiyonunun üstüne `prompt` komutunu ekle ve `cmd_review` fonksiyonunu şu hâliyle değiştir:

```python
{{FN:cozum/adim_2.py:cmd_prompt}}


{{FN:cozum/adim_2.py:cmd_review}}
```

`build_parser` içinde `parser.add_argument("--pricing", ...)` satırının altına standartlar seçeneğini, `sub = parser.add_subparsers(...)` satırının altına da bir boş satır ve `prompt` alt komutunu ekle:

```python
{{SATIR:cozum/adim_2.py:parser.add_argument("--standards"}}
```

```python

{{SATIR:cozum/adim_2.py:sub.add_parser("prompt"}}
```

Son olarak `main` fonksiyonunu şu hâliyle değiştir. `prompt` komutu API'ye gitmediği için anahtar kontrolünden önce yönlendiriliyor:

```python
{{FN:cozum/adim_2.py:main}}
```

Kodda dikkat etmen gereken iki nokta var. `build_system_prompt`, standartları `str.format` ile değil `replace` ile yerleştirir: standartlar metninde süslü parantez geçebilir (ör. bir f-string örneği), `format` bunları yer tutucu sanıp hata verirdi. `system_prompt_for` system prompt'u tek yerde kurar; `prompt` komutu ve `review` komutu böylece her zaman aynı prompt'u görür.

**Çalıştır:**

```bash
python calisma/reviewer.py prompt
python calisma/reviewer.py review diffler/01_sql_injection.diff
```

**Beklenen çıktı:** `prompt` komutu beş başlığı (`# Persona`, `# Goal`, `# Bağlam`, `# Kısıtlar`, `# Format`) sırayla basar; Bağlam katmanında `standartlar.md` dosyasının tamamı yer alır. Son satır katman ve karakter sayısını verir.

{{OLCUM:rehber-2a}}

`review` komutunun yanıtı artık Format katmanındaki yapıya yaklaşır: bir özet satırı, `[ÖNEM] dosya:satır` biçiminde bulgular ve bir karar. Girdi token sayısı Adım 1'e göre belirgin biçimde artar (ölçümde 658'den 2.415 token'a): fark, system prompt'un her çağrıdaki maliyetidir. Çıktı token'ı ise azalır, çünkü model artık uzun bir Markdown raporu değil, istenen kısa yapıyı yazıyor.

{{OLCUM:rehber-2b}}

**Kontrol noktası:** Adım 1 ve Adım 2 ölçümlerindeki girdi token sayılarını karşılaştır ve farkın kaç dolar tuttuğunu hesapla: bu, standartları her incelemeye eklemenin bedeli. Sonra Adım 2 yanıtındaki bulgu satırlarına bak: hepsi `[ÖNEM] dosya:satır (kategori) — sorun. Öneri: ...` kalıbına tam uyuyor mu? Yukarıdaki ölçümde ilk bulgu tek bir satır yerine `kargo/gonderi_arama.py:19-23` aralığını gösteriyor; Format katmanı tek satır istiyordu. `dosya:(\d+)` gibi bir regex bu satırda ne yapardı? Bir de satır numaralarını diff'le karşılaştır: eksik test bulgusu 15. satırı gösteriyor, oysa fonksiyon 16. satırda başlıyor; 15 boş bir satır.

**Yaygın hatalar:**

- `prompt` komutu `ANTHROPIC_API_KEY` hatası veriyorsa `main` içinde `prompt` yönlendirmesi anahtar kontrolünden sonra kalmıştır.
- `KeyError` ya da `IndexError` ile biten bir `format` hatası, standartları `str.format` ile yerleştirdiğini gösterir; `replace` kullan.
- `--standards` ile verdiğin göreli yol, komutu çalıştırdığın klasöre göre çözülür. Varsayılan yol ise dosyanın konumundan hesaplandığı için her yerden çalışır.

**Bitirdiğinde:** Dosyan [`cozum/adim_2.py`](cozum/adim_2.py) ile aynı işi yapıyor olmalı.

<a id="adim-3"></a>

## Adım 3 — Şemaya bağlı çıktı

**Ne yapacaksın:** Çıktının yapısını metinle tarif etmeyi bırakıp API'ye bir JSON şeması vereceksin. Model yalnızca bu şemaya uyan JSON üretebilecek; araç yanıtı çözecek, enum değerlerini denetleyecek, bulguları önem sırasıyla basacak ve sonucu JSON dosyasına kaydedecek.

**Neden:** Adım 2'deki kontrol noktası Ders 2.3 §1'in konusuydu: metinle tarif edilen biçim "çoğunlukla" tutar, bir gün tutmaz. Ders 2.3 §2'de yapılandırılmış çıktının üç yolunu gördün. Bu projede Anthropic'in structured outputs özelliğini kullanıyorsun: şema `output_config.format` alanıyla gönderilir ve model, şemaya uymayan token üretemez (constrained decoding). Zorla tool çağırma (`tool_choice: {"type": "tool"}`) güncel Sonnet ve Opus modellerinde artık desteklenmediği için bu proje şemayı doğrudan yanıt biçimi olarak veriyor. Ders 2.3 §4'teki şema tasarımı ilkelerini uyguluyorsun: enum ile sınırlı değerler, her alanda bir `description` (alanın mikro talimatı) ve şemada olmayan alanların sızmasını engelleyen `additionalProperties: false`. Bir tasarım kararı da Ders 2.2 §3.3'ten: bulgu şemasında `analysis` alanı `severity` alanından önce gelir. Structured outputs, tüm alanlar zorunlu olduğunda alan sırasını korur; model önce gerekçeyi yazar, önem derecesine sonra karar verir.

Dosyanın başındaki import satırlarına üç satır ekle: `import argparse` satırının altına `import json`, `import sys` satırının altına `import textwrap` ve `from datetime import datetime`. `DEFAULT_STANDARDS_PATH` satırının altına sonuç klasörünü ekle:

```python
{{SATIR:cozum/adim_3.py:DEFAULT_RESULTS_DIR = }}
```

`MAX_TOKENS` sabitinin altına şemanın enum değerlerini ve ekrandaki Türkçe karşılıklarını ekle:

```python
{{SABIT:cozum/adim_3.py:CATEGORY_LABELS}}
{{SABIT:cozum/adim_3.py:SEVERITY_LABELS}}
{{SABIT:cozum/adim_3.py:VERDICT_LABELS}}
```

`OUTPUT_FORMAT` sabitini şu hâliyle değiştir. Yapıyı artık şema belirliyor; katman yalnızca şemanın söyleyemediklerini anlatıyor:

```python
{{SABIT:cozum/adim_3.py:OUTPUT_FORMAT}}
```

`SYSTEM_LAYERS` listesinin altına iki şemayı ekle:

```python
{{SABIT:cozum/adim_3.py:FINDING_SCHEMA}}

{{SABIT:cozum/adim_3.py:REVIEW_SCHEMA}}
```

`call_model` fonksiyonunu şu hâliyle değiştir ve altına incelemeyi isteyen ve çözen iki fonksiyon ekle:

```python
{{FN:cozum/adim_3.py:call_model}}


{{FN:cozum/adim_3.py:request_review}}


{{FN:cozum/adim_3.py:parse_review}}
```

`parse_review` fonksiyonunun altına, yeni bir "İş kuralları" bölüm başlığıyla, sıralama yardımcılarını ekle:

```python
{{FN:cozum/adim_3.py:severity_rank}}


{{FN:cozum/adim_3.py:sort_findings}}
```

`fmt_usage` fonksiyonunun altına metin kırpıcıyı ve incelemeyi basan fonksiyonu, onların altına da yeni bir "Kayıt" bölüm başlığıyla dosya yardımcılarını ekle:

```python
{{FN:cozum/adim_3.py:wrap_text}}


{{FN:cozum/adim_3.py:print_review}}


{{FN:cozum/adim_3.py:result_path}}


{{FN:cozum/adim_3.py:save_record}}


{{FN:cozum/adim_3.py:shown}}
```

`cmd_review` fonksiyonunu şu hâliyle değiştir:

```python
{{FN:cozum/adim_3.py:cmd_review}}
```

`build_parser` içinde `p_review.add_argument("--model", ...)` satırının altına çıktı dosyası seçeneğini ekle:

```python
{{SATIR:cozum/adim_3.py:p_review.add_argument("--out"}}
```

Kodda dikkat etmen gereken üç nokta var. `call_model`, şemayı `output_config` altına koyarken modelin kendi `output_config` ayarlarını (ör. Haiku 5.5'in `effort` değeri) korur; sözlüğü üzerine yazsaydın o ayar sessizce kaybolurdu. `parse_review`, şemanın garanti veremediği iki durumu yakalar: model incelemeyi reddederse (`refusal`) ya da yanıt `max_tokens` sınırında kesilirse JSON eksik kalabilir. Enum değerleri farklı büyük/küçük harfle gelebilir; küçük harfe çevirmek bilinen ve zararsız bir sapmayı düzeltmektir (Ders 2.4 §4.3), listede olmayan bir değeri ise reddeder. Kayıt, modelin o anki fiyatlarını da içerir; Adım 6'da rapor, fiyat dosyası değişse bile incelemenin yapıldığı andaki tutarı gösterecek.

**Çalıştır:**

```bash
python calisma/reviewer.py review diffler/03_karisik.diff
```

**Beklenen çıktı:** Bir özet satırı, önem derecesine göre sıralanmış numaralı bulgular (`[KRİTİK]`, `[YÜKSEK]` ...), her bulgunun altında sorun ve öneri, ardından karar satırı, maliyet satırı ve kaydedilen dosyanın yolu. Biçim artık modele değil koduna ait: aynı komutu yeniden çalıştırdığında bulgular değişebilir, görünüm değişmez.

{{OLCUM:rehber-3}}

**Kontrol noktası:** `sonuclar/03_karisik.json` dosyasını aç. `inceleme > findings` içindeki her bulgunun alanları şemadaki sırada mı (`analysis`, `severity`'den önce)? Ardından koda yazılmış anahtar bulgusunun satır numarasını diff'le karşılaştır. `kargo/webhook.py` için ilk hunk başlığı `@@ -5,8 +5,12 @@`: hunk'taki ilk satır yeni dosyada 5. satır. Oradan sayarak `WEBHOOK_IMZA_ANAHTARI` satırına ulaş: 12. Yukarıdaki ölçümde model bu bulguyu 11. satıra bağladı; 11 boş bir bağlam satırı. Biçim artık kusursuz ama içerik hâlâ modelin sayımına bağlı. Bu sayımı modelin her seferinde doğru yaptığına nasıl emin olabilirsin? Adım 4 bu sorunun cevabı.

**Yaygın hatalar:**

- `API isteği reddedildi (HTTP 400)` ve mesajda `additionalProperties` geçiyorsa şemadaki bir nesnede `"additionalProperties": False` eksiktir; structured outputs her nesnede bunu ister.
- Şemayı zorla tool çağırmayla (`tools` + `tool_choice: {"type": "tool"}`) vermeyi denediysen güncel Sonnet ve Opus modelleri 400 döner; bu projede şema `output_config.format` ile verilir.
- `json.decoder.JSONDecodeError` görürsen `parse_review` içindeki `stop_reason` kontrollerini atlamışsındır: kesilen yanıt eksik JSON'dur.

**Bitirdiğinde:** Dosyan [`cozum/adim_3.py`](cozum/adim_3.py) ile aynı işi yapıyor olmalı.

<a id="adim-4"></a>

## Adım 4 — Diff ayrıştırma ve iş kuralı kapısı

**Ne yapacaksın:** Diff'i satır satır yürüyen bir ayrıştırıcı yazacaksın. Ayrıştırıcı iki işe yarayacak: modele giden diff'in her satırının başına yeni dosyadaki numarasını yazacak ve modelden dönen bulguları diff'e karşı doğrulayacak. Diff'te olmayan bir dosyayı, eklenmemiş bir satırı gösteren ya da tekrar eden bulgular nedenleriyle birlikte elenecek. `prompt --diff` seçeneği modele giden user mesajını gösterecek.

**Neden:** Ders 2.4 §1'deki üç doğrulama katmanını düşün. Format katmanını structured outputs çözdü, şema katmanını Adım 3'teki enum denetimi. Üçüncü katman iş kuralları: şema `line` alanının bir tam sayı olduğunu garanti eder ama o satırın bu PR'da eklenmiş olduğunu bilemez. Bu bilgi yalnızca diff'te var, bu yüzden kontrol de kodda. Ders 2.4 §4.3'teki "düzelt mi, reddet mi?" sorusunun iki cevabı bu adımda yan yana: diff dışı bir bulgu düzeltilemez, nedeniyle birlikte reddedilir ve kayda yazılır (sessizce kaybolmaz). Onay kararı ise alanlar arası bir kurala göre düzeltilir: kritik ya da yüksek bulgu varken inceleme onaylanamaz. Ayrıştırıcının girdi tarafındaki işi de önemli: satır numaralarını modele vermek, modelin hunk başlığından satır sayma yükünü kaldırır. Aynı ayrıştırıcı hem girdiyi yapılandırır hem çıktıyı doğrular.

`import os` satırının altına `import re` ekle. `VERDICT_LABELS` sabitinin altına hunk başlığını tanıyan düzenli ifadeyi ekle:

```python
{{SABIT:cozum/adim_4.py:HUNK_RE}}
```

`REVIEW_REQUEST` sabitini şu hâliyle değiştir; model artık numaraların ne anlama geldiğini biliyor:

```python
{{SABIT:cozum/adim_4.py:REVIEW_REQUEST}}
```

`load_standards` fonksiyonunun altına, yeni bir "Diff ayrıştırma" bölüm başlığıyla, üç fonksiyon ekle:

```python
{{FN:cozum/adim_4.py:walk_diff}}


{{FN:cozum/adim_4.py:number_diff}}


{{FN:cozum/adim_4.py:parse_diff}}
```

`request_review` fonksiyonunu şu hâliyle değiştir; diff modele numaralı gidiyor:

```python
{{FN:cozum/adim_4.py:request_review}}
```

"İş kuralları" bölümünün başına, `severity_rank` fonksiyonunun üstüne, kapıyı ve karar kuralını ekle:

```python
{{FN:cozum/adim_4.py:apply_rules}}


{{FN:cozum/adim_4.py:enforce_verdict}}
```

`print_review`, `cmd_prompt` ve `cmd_review` fonksiyonlarını şu hâlleriyle değiştir:

```python
{{FN:cozum/adim_4.py:print_review}}


{{FN:cozum/adim_4.py:cmd_prompt}}


{{FN:cozum/adim_4.py:cmd_review}}
```

`build_parser` içinde `sub.add_parser("prompt", ...)` satırını şu iki satırla değiştir:

```python
{{SATIR:cozum/adim_4.py:p_prompt = sub.add_parser("prompt"}}
{{SATIR:cozum/adim_4.py:p_prompt.add_argument("--diff"}}
```

Kodda dikkat etmen gereken üç nokta var. `walk_diff` bir generator: diff'i bir kez yürür, her satır için türünü, dosyasını ve yeni numarasını verir; `number_diff` ve `parse_diff` aynı yürüyüşü farklı amaçlarla tüketir. Yeni satır numarası eklenen ve bağlam satırlarında artar, silinen satırlarda artmaz; silinen bir satırın yeni dosyada numarası yoktur. `apply_rules` bir bulgunun kimliğini dosya, satır ve kategori üçlüsüyle tanımlar: aynı satırda farklı kategoride iki bulgu olabilir (ör. bir güvenlik sorunu ve eksik test), aynı kategoride iki bulgu tekrardır.

**Çalıştır:**

```bash
python calisma/reviewer.py prompt --diff diffler/03_karisik.diff
python calisma/reviewer.py review diffler/03_karisik.diff
```

**Beklenen çıktı:** `prompt --diff` system prompt'un ardından user mesajını basar; diff'teki her eklenen ve bağlam satırının başında yeni dosyadaki numarası yazar, silinen satırlarda numara yoktur. Bu komut ücretsizdir. `review` çıktısı Adım 3'tekiyle aynı görünür; karar satırının altına iş kuralı kapısının sonucu eklenir: elenen bulgu yoksa bunu söyler, varsa her birini nedeniyle listeler. Aşağıdaki ölçümde Adım 3'te 11. satıra bağlanan anahtar bulgusu bu kez doğru satırda (12) ve kapı hiçbir bulguyu elemedi. Model bu kez iki bulgu daha yazdı (müşteri kaydı bulunamazsa çöken rapor, testsiz webhook fonksiyonu); bulgu sayısının çalıştırmadan çalıştırmaya değişmesi Adım 7'nin konusu.

{{OLCUM:rehber-4}}

**Kontrol noktası:** `prompt --diff` çıktısında `kargo/webhook.py` dosyasının `logger.info("Webhook hazırlandı: %s alıcı=%s", ...)` satırını bul. Başında `+` yok: bu bir bağlam satırı, PR'da değişmedi. Standart 6 kişisel veriyi loglamayı yasaklıyor, yani satır gerçekten sorunlu. Model bu satır için bir bulgu yazsaydı kapı ne yapardı, `İş kuralları` satırında hangi nedeni görürdün? Sonra hunk başlığından (`@@ -18,3 +22,14 @@`) başlayıp bu satırın numarasını elle hesapla ve çıktıdaki numarayla karşılaştır.

**Yaygın hatalar:**

- Numaralar birer kaymışsa yeni satır sayacını bağlam satırlarında artırmayı unutmuşsundur.
- Silinen satırlar da numaralanıyorsa `-` ile başlayan satırlarda sayacı artırıyorsundur.
- `Hata: Hatalı hunk başlığı` mesajı, `@@` ile başlayan ama `@@ -a,b +c,d @@` biçimine uymayan bir satır gördüğünü söyler; diff dosyasının elle düzenlenip bozulmadığını kontrol et.

**Bitirdiğinde:** Dosyan [`cozum/adim_4.py`](cozum/adim_4.py) ile aynı işi yapıyor olmalı.

<a id="adim-5"></a>

## Adım 5 — Few-shot örnekleri

**Ne yapacaksın:** `ornekler/inceleme_ornekleri.yaml` dosyasındaki iki örneği okuyup doğrulayacak ve system prompt'un sonuna `<examples>` bloğu olarak ekleyeceksin. `--no-examples` seçeneği örnekleri kapatacak.

**Neden:** Ders 2.2 §1'de modele talimatla anlatmak yerine örnekle göstermenin tutarlılığı artırdığını gördün; örnekler görevin kendisini tanımladığı için system prompt'ta durur. Örnekler §2'deki üç ölçüte göre seçildi. Çeşitlilik: test diff'lerinde olmayan sorunlar (değiştirilebilir varsayılan argüman, eksik test); örnekler test sorularının cevabını sızdırmaz. Temiz örnek: biri hiç bulgusu olmayan bir onay; modelin her diff'te bir şey bulma eğilimini dengeler. Format tutarlılığı: örnek çıktılar şemadaki alan sırasıyla yazılmış. Örneklerdeki kısa `analysis` alanları da §4'teki few-shot reasoning examples'ın karşılığı: modele gerekçenin ne uzunlukta ve hangi tonda yazılacağını gösterir. Örnek de bir girdi ve örnekteki bir hata modele doğrudan öğretilir; bu yüzden örnekler, canlı yanıtın geçtiği kapıdan geçerek yüklenir.

Önce `ornekler/inceleme_ornekleri.yaml` dosyasını ve yanındaki iki diff'i aç.

`DEFAULT_STANDARDS_PATH` satırının altına örnek dosyasının yolunu ekle:

```python
{{SATIR:cozum/adim_5.py:DEFAULT_EXAMPLES_PATH = }}
```

`load_standards` fonksiyonunun altına örnekleri okuyan ve doğrulayan fonksiyonu ekle:

```python
{{FN:cozum/adim_5.py:load_examples}}
```

`build_system_prompt` fonksiyonunu şu hâliyle değiştir ve altına örnekleri biçimlendiren fonksiyonu ekle:

```python
{{FN:cozum/adim_5.py:build_system_prompt}}


{{FN:cozum/adim_5.py:format_examples}}
```

`system_prompt_for` ve `cmd_prompt` fonksiyonlarını şu hâlleriyle değiştir:

```python
{{FN:cozum/adim_5.py:system_prompt_for}}


{{FN:cozum/adim_5.py:cmd_prompt}}
```

`build_parser` içinde üç satır ekle: `parser.add_argument("--standards", ...)` satırının altına, `p_prompt.add_argument("--diff", ...)` satırının altına ve `p_review.add_argument("--model", ...)` satırının altına sırasıyla:

```python
{{SATIR:cozum/adim_5.py:parser.add_argument("--examples"}}
```

```python
{{SATIR:cozum/adim_5.py:p_prompt.add_argument("--no-examples"}}
```

```python
{{SATIR:cozum/adim_5.py:p_review.add_argument("--no-examples"}}
```

Kodda dikkat etmen gereken iki nokta var. `load_examples`, Adım 4'teki `parse_diff` ve `apply_rules` fonksiyonlarını yeniden kullanır: bir örnekteki bulgu diff'te eklenmemiş bir satırı gösteriyorsa yükleme durur. `format_examples`, örnek diff'leri canlı girdiyle aynı `number_diff` fonksiyonundan geçirir; model örnekte ve gerçek istekte aynı biçimi görür.

**Çalıştır:**

```bash
python calisma/reviewer.py prompt
python calisma/reviewer.py review diffler/03_karisik.diff
```

**Beklenen çıktı:** `prompt` çıktısının sonunda `# Örnekler` başlığı altında iki `<example>` bloğu görünür; son satır `2 few-shot örneği` der. `review` çıktısı Adım 4'tekiyle aynı biçimdedir; girdi token sayısı örnekler kadar artar (ölçümde 4.213'ten 5.879'a). Aşağıdaki ölçüm, Adım 4'teki kontrol noktasının cevabını da veriyor: model değişmeyen `logger.info` bağlam satırı (23) için bir güvenlik bulgusu yazdı ve kapı onu "23. satır bu diff'te eklenmiş bir satır değil" nedeniyle eledi. Bulgu gerçek bir sorunu gösteriyor ama bu PR'ın kapsamında değil.

{{OLCUM:rehber-5}}

**Kontrol noktası:** Bu ölçümü Adım 4'ün ölçümüyle yan yana koy: girdi token'ı ne kadar arttı, bulguların sayısı, önem dereceleri ya da mesajlarının uzunluğu değişti mi? Tek bir karşılaştırmadan "örnekler daha iyi" sonucu çıkarma; Adım 7'de aynı diff'in kendi içinde ne kadar dalgalandığını göreceksin. Sonra kapıyı dene: `inceleme_ornekleri.yaml` dosyasında ilk örneğin ilk bulgusundaki `line: 9` değerini `line: 5` yap ve `python calisma/reviewer.py prompt` çalıştır. Hata mesajını oku, değeri geri al.

**Yaygın hatalar:**

- `Hata: ...: 1. örneğin çıktı alanları şu sırada olmalı` mesajı, YAML'da `summary`, `findings`, `verdict` sırasının bozulduğunu gösterir.
- `FileNotFoundError` ile biten bir hata, örnekteki `diff` alanındaki dosya adının YAML dosyasının klasörüne göre çözüldüğünü unuttuğunu gösterir.
- Kendi örneğini eklerken test diff'lerindeki sorunların aynısını kullanırsan model ezberler; aracın test diff'lerindeki başarısı gerçek PR'lardaki başarısını göstermez.

**Bitirdiğinde:** Dosyan [`cozum/adim_5.py`](cozum/adim_5.py) ile aynı işi yapıyor olmalı.

<a id="adim-6"></a>

## Adım 6 — PR yorumu ve kalite kapısı

**Ne yapacaksın:** Kaydedilmiş bir incelemeyi API'ye gitmeden üç biçimde gösteren `report` komutunu yazacaksın: terminal görünümü, PR'a yapıştırılabilecek Markdown yorumu ve başka bir aracın okuyacağı JSON. `--fail-on` seçeneğiyle komut bir CI kalite kapısına dönüşecek.

**Neden:** Ders 2.3 §1.3'teki "pipeline uyumu" faydasını somutlaştırıyorsun: yapılandırılmış çıktı bir kez üretilir ve farklı tüketicilere gider; insan terminali okur, PR yorumu Markdown ister, başka bir araç JSON bekler, CI ise yalnızca çıkış koduna bakar. Ders 2.5 §2'deki gate kavramı burada pipeline'ın kendisinde: kapı, birleştirme adımına geçişi durdurur. Ders 2.7 §5'teki CI gate ile aynı mantık, tek farkla: orada prompt değişikliğini, burada kod değişikliğini ölçüyorsun. Kapı API'ye gitmediği için inceleme bir kez ücretlenir, kapı her pipeline çalışmasında ücretsiz çalışır. Çıkış kodlarının anlamı da sözleşmenin parçası: 0 geçti, 1 kapı durdurdu, 2 kullanıcı hatası.

`load_examples` fonksiyonunun altına kayıt okuyucuyu, `sort_findings` fonksiyonunun altına eşik filtresini ekle:

```python
{{FN:cozum/adim_6.py:load_record}}
```

```python
{{FN:cozum/adim_6.py:blocking_findings}}
```

`print_review` fonksiyonunun altına Markdown üreticiyi, `cmd_review` fonksiyonunun altına `report` komutunu ekle:

```python
{{FN:cozum/adim_6.py:render_markdown}}
```

```python
{{FN:cozum/adim_6.py:cmd_report}}
```

`build_parser` içinde `return parser` satırının üstüne `report` alt komutunu ekle:

```python
{{SATIR:cozum/adim_6.py:}}
{{SATIR:cozum/adim_6.py:p_report = sub.add_parser("report"}}
{{SATIR:cozum/adim_6.py:p_report.add_argument("result"}}
{{SATIR:cozum/adim_6.py:p_report.add_argument("--format"}}
{{SATIR:cozum/adim_6.py:p_report.add_argument("--fail-on"}}
```

`main` fonksiyonunu şu hâliyle değiştir; `report` de çağrı yapmayan komutlar arasında:

```python
{{FN:cozum/adim_6.py:main}}
```

Kodda dikkat etmen gereken iki nokta var. Kapı satırı standart hataya (`stderr`) yazılır: `--format json --fail-on high` birlikte verildiğinde standart çıktı yalnızca JSON taşır ve başka bir araca borulanabilir. `blocking_findings`, önem sırasını Adım 3'teki `severity_rank` ile hesaplar; `critical` en küçük sıradır, bu yüzden "eşikte ya da daha ciddi" koşulu `<=` ile yazılır.

**Çalıştır:**

```bash
python calisma/reviewer.py report sonuclar/03_karisik.json --format md
python calisma/reviewer.py report sonuclar/03_karisik.json --fail-on high
echo $?
```

Windows PowerShell'de son komut yerine `echo $LASTEXITCODE` yaz.

**Beklenen çıktı:** `--format md` bir başlık (`### Otomatik code review: ...`), özet, önem sırasıyla bulgular ve önerileri, en altta model ve maliyet satırını içeren bir Markdown metni basar. Bu komut API'ye gitmez.

{{OLCUM:rehber-6a}}

`--fail-on high`, karışık PR'daki bir kritik ve iki yüksek bulgu yüzünden çıkış kodu 1 ile biter; kapı satırı kaç bulgunun eşiği aştığını söyler.

{{OLCUM:rehber-6b}}

**Kontrol noktası:** Aynı dosyayla `--fail-on critical` ve `--fail-on low` için çıkış kodunu önce tahmin et, sonra çalıştırıp `echo $?` ile doğrula. Ardından `python calisma/reviewer.py report sonuclar/03_karisik.json --format json --fail-on high | python -m json.tool` çalıştır: JSON bozulmadan ayrıştırılıyor mu, kapı satırı nerede görünüyor?

**Yaygın hatalar:**

- `Hata: ...: review komutunun yazdığı bir sonuç dosyası değil.` mesajı, `report` komutuna başka bir JSON verdiğini gösterir.
- PowerShell'de `$?` çıkış kodunu değil başarılı/başarısız bilgisini (`True`/`False`) verir; kodu görmek için `$LASTEXITCODE` kullan.

**Bitirdiğinde:** Dosyan [`cozum/adim_6.py`](cozum/adim_6.py) ile aynı işi yapıyor olmalı.

<a id="adim-7"></a>

## Adım 7 — Tutarlılık ölçümü

**Ne yapacaksın:** Aynı diff'i birkaç kez inceleyip bulguları kimliklerine (dosya, satır, kategori) göre eşleyen `consistency` komutunu yazacaksın. Komut her bulgunun kaç çalıştırmada bulunduğunu, önem derecesinin değişip değişmediğini ve kararların dağılımını gösterecek.

**Neden:** Ders 1.5'te aynı girdinin farklı çıktılar üretebildiğini gördün; bu projede sampling parametresi kullanılmıyor, dalgalanma modelin kendi doğasından geliyor. Ders 2.6 §2'deki baseline ilkesi bu adımın gerekçesi: bir prompt değişikliğinden sonra bir bulgunun kaybolması, o bulgu zaten her çalıştırmada çıkmıyorsa değişikliğin etkisi olmayabilir. "Farklı" ile "daha iyi"yi ayırmak için önce aynı prompt'un kendi içindeki dalgalanmasını bilmen gerekir. Ders 2.7 §2'deki çok boyutlu metrik fikrini de uyguluyorsun: "doğru mu?" yerine iki ölçü, kararlı bulgu oranı ve önem derecesi sapması. Bulgu kimliği, iş kuralı kapısındaki tekrar kuralıyla aynı üçlü; projede tek bir tanım var. Tekrarlı ölçüm çağrı sayısını çarptığı için ucuz modelle (Haiku 5.5) yapılıyor.

`blocking_findings` fonksiyonunun altına gruplayıcıyı, `fmt_usd` fonksiyonunun altına yüzde biçimlendiricisini, `wrap_text` fonksiyonunun altına tablo yardımcısını ekle:

```python
{{FN:cozum/reviewer.py:group_findings}}
```

```python
{{FN:cozum/reviewer.py:fmt_pct}}
```

```python
{{FN:cozum/reviewer.py:print_table}}
```

`render_markdown` fonksiyonunun altına tutarlılık tablosunu, `cmd_report` fonksiyonunun altına `consistency` komutunu ekle:

```python
{{FN:cozum/reviewer.py:print_consistency}}
```

```python
{{FN:cozum/reviewer.py:cmd_consistency}}
```

`build_parser` içinde `return parser` satırının üstüne `consistency` alt komutunu ekle:

```python
{{SATIR:cozum/reviewer.py:}}
{{SATIR:cozum/reviewer.py:p_consistency = sub.add_parser("consistency"}}
{{SATIR:cozum/reviewer.py:p_consistency.add_argument("diff"}}
{{SATIR:cozum/reviewer.py:p_consistency.add_argument("--repeat"}}
{{SATIR:cozum/reviewer.py:p_consistency.add_argument("--model"}}
{{SATIR:cozum/reviewer.py:p_consistency.add_argument("--no-examples"}}
```

`main` fonksiyonunu son hâliyle değiştir:

```python
{{FN:cozum/reviewer.py:main}}
```

Kodda dikkat etmen gereken iki nokta var. `cmd_consistency` her çalıştırmada aynı system prompt'u kullanır ve bulguları önce iş kuralı kapısından geçirir; diff dışı bir bulgu kararsızlık sayılmaz, zaten elenir. `group_findings`, satır numarası bir kaymış aynı sorunu iki ayrı bulgu sayar; bu ölçümün bilinen bir sınırı ve proje sayfasındaki genişletme fikirlerinden birinin konusu.

**Çalıştır:**

```bash
python calisma/reviewer.py consistency diffler/03_karisik.diff --repeat 3 --model haiku-5-5
```

**Beklenen çıktı:** Her çalıştırma için bulgu sayısı ve karar, ardından bir tablo: her bulgunun konumu, kategorisi, kaç çalıştırmada bulunduğu (`3/3`, `1/3` ...) ve verilen önem dereceleri. Tablonun altında kararlı bulgu oranı, önem derecesi değişen bulgu sayısı, karar dağılımı ve toplam maliyet yer alır. Aşağıdaki ölçümde üç çalıştırma 5, 8 ve 6 bulgu üretti. Beş bulgu (koda yazılmış anahtar, zaman aşımı, yutulan hata, N+1 sorgu, eksik test) her seferinde bulundu; N+1 bulgusu bir çalıştırmada YÜKSEK, diğerlerinde ORTA işaretlendi; dört bulgu yalnızca bir kez çıktı. Karar üç çalıştırmada da aynıydı ve üç çağrı toplam yarım sentin altında kaldı.

{{OLCUM:rehber-7}}

**Kontrol noktası:** Aynı komutu `--no-examples` ile çalıştır ve iki tabloyu karşılaştır: kararlı bulgu oranı değişti mi? Bu, bir prompt değişikliğinin etkisini ölçmenin en küçük hâli; Ders 2.6 §4'teki A/B karşılaştırmasının ilk adımı. Tek bir üçlü ölçümün de dalgalanabileceğini unutma: farkı yorumlamadan önce aynı karşılaştırmayı bir kez daha yap.

**Yaygın hatalar:**

- `Hata: --repeat en az 2 olmalı` mesajı, tek çalıştırmayla tutarlılık ölçülemeyeceğini hatırlatır.
- Aynı sorun tabloda iki satırda görünüyorsa (ör. `:30` ve `:32`), model sorunu bir çalıştırmada farklı bir satıra bağlamıştır; kimlik satır numarasını içerdiği için bunlar ayrı bulgu sayılır.

**Bitirdiğinde:** Dosyan [`cozum/reviewer.py`](cozum/reviewer.py) ile aynı işi yapıyor olmalı.

<a id="takildiginda"></a>

## Takıldığında

- **Ara sürümle karşılaştır.** Her adımın sonunda dosyanın ulaşması gereken hâl `cozum/adim_N.py` dosyasında. Farkı görmek için: `diff calisma/reviewer.py cozum/adim_4.py` (Windows: `fc calisma\reviewer.py cozum\adim_4.py`)
- **Ara sürümden devam et.** Dosyan bozulduysa o adımın ara sürümünü kopyalayıp oradan ilerleyebilirsin: `cp cozum/adim_4.py calisma/reviewer.py`
- **Satırın nedenini oku.** [`kod-rehberi-yan-yana.html`](kod-rehberi-yan-yana.html) tam çözümün her parçasının karşısında açıklamasını gösterir; [`kod-rehberi.html`](kod-rehberi.html) `review`, `report` ve `consistency` komutlarının kodda hangi fonksiyonlardan geçtiğini adım adım izletir.
- **Parametreleri hatırla.** [`demo.html`](demo.html) sayfasının "Parametreler" sekmesi tüm komutları ve seçenekleri örnekleriyle açıklar; aynı listeyi `python calisma/reviewer.py review --help` ile terminalde de görebilirsin.
- **Çağrı yapmadan dene.** `sonuclar/01_sql_injection.json` dosyası repoda gerçek bir ölçümle gelir; `report` komutunu API anahtarı olmadan bu dosyayla deneyebilirsin. `prompt` komutu da hiç çağrı yapmaz.

Projeyi bitirdiğinde platformdaki proje sayfasının "Kontrol noktaları" listesini gözden geçir; listedeki her madde projenin bir isterine karşılık gelir.
