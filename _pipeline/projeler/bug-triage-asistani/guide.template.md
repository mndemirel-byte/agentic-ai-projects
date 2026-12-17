# Bug triage asistanı: adım adım rehber

Bu rehber, projeyi yedi adımda, iki kişi birlikte sıfırdan yazmanız için hazırlandı. Kodun tamamını `calisma/triage.py` dosyasında, her adımda bir öncekinin üzerine ekleyerek büyüteceksiniz. Projenin amacı, isterleri, rolleri ve pratik edeceğiniz kavramlar platformdaki proje sayfasında; bu rehber yalnızca "nasıl" sorusuna odaklanıyor.

Her adım aynı yapıyı izler: **kim sürüyor**, **ne yapacaksınız**, **neden** (ilgili dersle bağlantısı), eklenecek ya da değiştirilecek **kod**, **çalıştırma** komutu, **beklenen çıktı**, iki rol için **kontrol noktası** ve varsa **yaygın hatalar**. Bir adımın kontrol noktasını geçmeden bir sonrakine geçmeyin.

**İkili çalışma biçimi.** İlk altı adımda pair programming yaparsınız: biri **sürücü** (klavyede, kodu yazar), diğeri **navigatör** (rehberi okur, satırı yazılırken sorgular, kontrol noktasını yürütür). Rol her adımda değişir; adım başlığının altında kimin sürdüğü yazar. Yedinci adımda roller ayrışır: biriniz **kural sahibi**, diğeriniz **pipeline sahibi** olur, sonra takas edersiniz. Tek dosya üzerinde çalışmanın en kolay yolu aynı bilgisayarı kullanmaktır; ayrı bilgisayarlarda çalışıyorsanız her adımın sonunda dosyayı paylaşın.

## İçindekiler

- [Başlamadan önce](#baslamadan-once)
- [Adım 1 — İlk triage çağrısı](#adim-1)
- [Adım 2 — Pydantic şeması ve structured outputs](#adim-2)
- [Adım 3 — Ekip verisi ve iş kuralları](#adim-3)
- [Adım 4 — Yeniden deneme döngüsü](#adim-4)
- [Adım 5 — Yedek model ve devir sözleşmesi](#adim-5)
- [Adım 6 — İki adımlı zincir](#adim-6)
- [Adım 7 — Toplu çalıştırma, metrikler ve rol takası](#adim-7)
- [Takıldığında](#takildiginda)

<a id="baslamadan-once"></a>

## Başlamadan önce

Kurulumu [README.md](README.md) dosyasındaki "Hızlı başlangıç" bölümüne göre yaptığınızdan emin olun: sanal ortam etkin, bağımlılıklar kurulu ve `ANTHROPIC_API_KEY` tanımlı olmalı. Şu komut `Kurulum tamam` yazdırmalı:

```bash
python -c "import anthropic, pydantic, yaml; print('Kurulum tamam')"
```

Tüm komutları proje klasöründe (`bug-triage-asistani`) çalıştırın. Bitmiş aracın neye benzediğini görmek için başlamadan önce platformdaki proje sayfasının başındaki demoyu ya da bu klasördeki [`demo.html`](demo.html) dosyasını açabilirsiniz.

Kod yazmadan önce iki girdiyi birlikte okuyun. `raporlar/` klasöründe kurgusal Kuzey Lojistik kargo platformuna gelmiş sekiz hata raporu var. Hiçbiri form doldurularak yazılmadı: bir müşteri temsilcisinin e-postası, bir mağaza yorumu, finans ekibinin bildirimi, İngilizce bir ortak e-postası, tek satırlık bir uygulama içi geri bildirim. Bazıları triage'ı yanlış yöne çekebilecek ipuçları taşıyor: raporu yazanın önerdiği bir kişi, kapanmış bir iş kimliği, "Bu P0!" diye başlayan bir aciliyet iddiası. `ekip.yaml` ise ekibin kendisi: kim hangi bileşenin sahibi, kim izinde, kimin kapasitesi dolu, hangi işler açık. Raporları okurken her biri için kendi kararınızı not edin; Adım 7'de modelin kararlarını `etiketler.yaml` dosyasıyla karşılaştıracaksınız.

> [!WARNING]
> `triage` ve `batch` komutları gerçek API çağrısı yapar ve ücretlendirilir. Zincirin birincil modeli Haiku 5.5'tir; bir raporun triage'ı birkaç çağrı ve bir sentin çok altında kalır. Yedek model (Sonnet 5.5) yalnızca denemeler tükenince devreye girer ve çağrı başına yaklaşık yirmi kat pahalıdır. Rehberin tamamı birkaç sent tutar. `schema` ve `report` komutları çağrı yapmaz.

> [!NOTE]
> Ders 2.3'teki kod örnekleri yapılandırılmış çıktıyı zorunlu bir tool çağrısıyla (`tool_choice`) alır, Ders 2.5 de sınıflandırma adımı için `temperature: 0` önerir. Aralık 2026 itibarıyla güncel Sonnet ve Opus modelleri zorla tool çağırmayı, 5.x modelleri de varsayılan dışı `temperature` değerini reddeder (400 hatası). Bu projede yapılandırılmış çıktı API'nin structured outputs özelliğiyle (`output_config.format`) alınır; tutarlılığı şema ve iş kuralları sağlar. Düşünme ayarları `pricing.yaml > cagri_ayarlari` alanından gelir.

<a id="adim-1"></a>

## Adım 1 — İlk triage çağrısı

**Sürücü:** Partner A · **Navigatör:** Partner B

**Ne yapacaksınız:** Bir hata raporunu okuyan, Claude'dan triage kararını JSON olarak isteyen, dönen metni olduğu gibi basan ve ardından bu metnin gerçekten çözülebilir bir JSON olup olmadığını, prompt'ta istenen alanları taşıyıp taşımadığını gösteren en küçük çalışan aracı yazacaksınız.

**Neden:** Ders 2.3 §1.1, "Yanıtını JSON olarak döndür" talimatının neden kırılgan olduğunu anlattı: model açıklama ekleyebilir, kod bloğuna sarabilir ya da alan adlarını değiştirebilir. Bu adımda o kırılganlığı kendi aracınızda görüyorsunuz; sonraki her adım bir katman ekleyerek onu kapatacak. System prompt Ders 2.1 §3'ün katmanlarını kısa hâliyle taşır: kim olduğu (persona), ne için çalıştığı (goal), öncelik politikası ve efor ölçeği (bağlam) ve çıktının biçimi (format). Programı en baştan alt komutlu `argparse` ile kuruyorsunuz; `triage` ve ileride gelecek `batch` komutunun ortak seçenekleri `add_run_options` fonksiyonunda toplanacak, böylece iskelet sonraki adımlarda değişmeyecek.

Önce `pricing.yaml` dosyasını açın. Önceki projelerden tanıdık yapıya bir ekleme var: `roller` alanı zincirin hangi modelle çalışacağını (`birincil`) ve denemeler tükenince hangisine geçeceğini (`yedek`) söyler. Kod rolleri bilmez, yalnızca dosyadan okur.

`calisma/triage.py` adında bir dosya oluşturun ve içine şunu yazın:

```python
{{DOSYA:cozum/adim_1.py}}
```

Kodda dikkat etmeniz gereken üç nokta var. `call_model` tek bir user mesajı değil, bir **mesaj listesi** alır: Adım 4'te modelin hatalı yanıtı ve sizin düzeltme isteğiniz bu listeye eklenecek. `cmd_triage` içindeki `expected` listesi prompt'taki alan adlarının koddaki kopyasıdır; bir sonraki adımda bu kopya ortadan kalkacak ve alanlar tek bir yerde, şemada tanımlanacak. `usage` fonksiyonu bir çağrının token sayılarını ve o anki fiyatlarla maliyetini bir sözlükte toplar; projenin sonunda her denemenin kaydı bu sözlükten oluşacak.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```

**Beklenen çıktı:** Önce modelin yanıtı olduğu gibi, ardından `JSON çözüldü` ya da `JSON çözülemedi` ile başlayan bir tanı satırı, en altta model adı, token sayıları ve maliyeti taşıyan satır. Referans ölçümde model kararın içeriğini iyi kurdu ama JSON'u bir Markdown kod bloğuna (```` ```json ````) sardı; `json.loads` ilk karakterde durdu. Ders 2.3 §1.1'in anlattığı arıza tam olarak bu: içerik doğru, sözleşme yok.

{{OLCUM:rehber-1}}

**Kontrol noktası (navigatör):** Tanı satırına bakın: JSON çözüldü mü, istenen dokuz alanın hepsi geldi mi? Çözüldüyse kod bloğu olmadan dönmüş demektir; komutu birkaç kez daha çalıştırıp aynı biçimin her seferinde gelip gelmediğini görün. Sonra kararın içeriğine bakın ve `ekip.yaml` dosyasıyla karşılaştırın: model sorumlu olarak kimi önerdi, o kişi bu hafta işe atanabilir mi? Yanıt biçim olarak doğru olsa bile içeriğin hâlâ yanlış olabileceğini not edin; Adım 3 tam olarak bu ayrımı ele alıyor. **Kontrol noktası (sürücü):** Maliyeti elle doğrulayın: girdi token sayısını Haiku'nun girdi fiyatıyla, çıktı token sayısını çıktı fiyatıyla çarpıp toplayın ve 1.000.000'a bölün. Sonra komutu iki kez daha çalıştırın: tanı satırı her seferinde aynı mı?

**Yaygın hatalar:**

- `Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.` mesajı, anahtarı tanımladığınız terminalden farklı bir terminalde çalıştığınızı gösterir. `export` komutunu bu terminalde tekrarlayın.
- `ModuleNotFoundError: No module named 'anthropic'` hatası, sanal ortamın etkin olmadığını gösterir. `source .venv/bin/activate` komutunu çalıştırın.
- `Hata: pricing.yaml: 'roller' altında 'birincil' tanımlı modellerden biri olmalı.` mesajı, `roller` altındaki anahtarın `models` listesindeki bir `key` değeriyle eşleşmediğini gösterir.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_1.py`](cozum/adim_1.py) ile aynı işi yapıyor olmalı.

<a id="adim-2"></a>

## Adım 2 — Pydantic şeması ve structured outputs

**Sürücü:** Partner B · **Navigatör:** Partner A

**Ne yapacaksınız:** Kararın şemasını bir Pydantic modeli (`Triage`) olarak yazacak, bu modelden üretilen JSON şemasını API'ye `output_config.format` ile gönderecek ve dönen yanıtı aynı modelle doğrulayacaksınız. `schema` komutu modele giden şemayı gösterecek, karar da ekrana Türkçe etiketli bir kart olarak basılacak.

**Neden:** Ders 2.3 §2 yapılandırılmış çıktının yollarını karşılaştırdı ve en güçlü garantinin constrained decoding olduğunu söyledi: model her token adımında yalnızca şemaya uyan token'ları üretebilir (Ders 2.3 §2.4). Claude API'de bunun karşılığı structured outputs'tur. Ders 2.4 §3 Pydantic'i tek kaynak olarak kurdu: şemayı modelden üretiyorsunuz ve yanıtı aynı modelle doğruluyorsunuz, iki tanım arasında kayma olamaz. Yerel doğrulama burada da gerekli, çünkü API her JSON Schema kısıtını uygulamaz (Ders 2.4 §1): `transform_schema` desteklenmeyen kısıtları (ör. `max_length`) şemadan çıkarıp alanın açıklamasının sonuna yazar; bu kısıtı modele söylemiş olursunuz ama uygulamak size kalır. Alan sırası düşünme sırasıdır: `analysis` alanı kararlardan önce gelir, model önce gerekçeyi yazar (Ders 2.2 §3.3). `Literal`, Ders 2.4 §3.1'deki enum kısıtının Pydantic karşılığıdır.

Dosyanın başındaki import'lara üç ekleme yapın: `import sys` satırının altına `import textwrap`, `from pathlib import Path` satırının altına `from typing import Literal`, `import yaml` satırının altına şu iki satırı ekleyin:

```python
from anthropic import transform_schema
from pydantic import BaseModel, Field
```

`MAX_REPORT_CHARS` tanımının altına, enum değerlerinin ekrandaki Türkçe karşılıklarını ekleyin:

```python
{{SABIT:cozum/adim_2.py:IMPACT_LABELS}}
{{SABIT:cozum/adim_2.py:COMPONENT_LABELS}}
```

Bunun altına `Şemalar` başlıklı yeni bir bölüm açın ve karar modelini ve `schema` komutunun göstereceği şema listesini yazın:

```python
{{FN:cozum/adim_2.py:Triage}}


{{SABIT:cozum/adim_2.py:SCHEMAS}}
```

`TRIAGE_SYSTEM` tanımını şu hâliyle değiştirin. Format bölümü artık alanları saymıyor; çıktının yapısını API'deki şema belirliyor:

```python
{{SABIT:cozum/adim_2.py:TRIAGE_SYSTEM}}
```

`call_model` fonksiyonunu şu hâliyle değiştirin. Şema verilirse `output_config.format` olarak eklenir; `pricing.yaml`'daki `output_config` ayarları (Haiku'nun `effort` değeri gibi) korunur:

```python
{{FN:cozum/adim_2.py:call_model}}
```

`call_model` fonksiyonunun altına `Doğrulama` başlıklı yeni bir bölüm açın:

```python
{{SABIT:cozum/adim_2.py:STOP_REASONS}}


{{FN:cozum/adim_2.py:StepStopped}}


{{FN:cozum/adim_2.py:parse_reply}}
```

`fmt_usage` fonksiyonunun altına dört biçimlendirme fonksiyonu ekleyin:

```python
{{FN:cozum/adim_2.py:wrap_text}}


{{FN:cozum/adim_2.py:print_table}}


{{FN:cozum/adim_2.py:schema_rows}}


{{FN:cozum/adim_2.py:print_triage}}
```

`cmd_triage` fonksiyonunun üstüne `schema` komutunu ekleyin, `cmd_triage` fonksiyonunu da şu hâliyle değiştirin:

```python
{{FN:cozum/adim_2.py:cmd_schema}}


{{FN:cozum/adim_2.py:cmd_triage}}
```

`build_parser` içinde `sub = parser.add_subparsers(...)` satırının altına, bir boş satır bırakarak `schema` komutunu ekleyin:

```python
{{SATIR:cozum/adim_2.py:p_schema = sub.add_parser("schema"}}
{{SATIR:cozum/adim_2.py:p_schema.add_argument("--json"}}
```

Son olarak `main` fonksiyonunu şu hâliyle değiştirin. Çağrı yapmayan komutlar (`schema`) API anahtarı aranmadan çalışır; ücretli komutlar bir sözlükten seçilir:

```python
{{FN:cozum/adim_2.py:main}}
```

`parse_reply` fonksiyonuna dikkat edin. Şema biçimi garanti etse de iki durumda yanıt şemaya uymayabilir: model reddederse (`refusal`) ve yanıt `max_tokens` sınırında kesilirse. Bu iki durumda yanıtı çözmeye çalışmak anlamsızdır ve yeniden denemek de işe yaramaz; aynı istek aynı sonucu verir. `StepStopped` bu yüzden ayrı bir hata türüdür. `ValueError`'dan türediği için şimdilik `main` onu tek satırlık bir hata olarak basar; Adım 4'te yeniden deneme döngüsü onu ayrıca yakalayacak.

**Çalıştırın:**

```bash
python calisma/triage.py schema
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```

**Beklenen çıktı:** `schema` komutu karar şemasının dokuz alanını tür ve değerleriyle bir tablo olarak basar; `summary` satırında `maxLength: 120 (yerelde doğrulanır)` notu görünür. `triage` komutu ham JSON yerine `Karar` kartını basar. Referans ölçümde kartın bütün alanları geçerli değerler taşıyor, ama `Sorumlu` satırında bir kullanıcı adı yerine raporda geçen hitap var: `Ayşe Hanım`.

{{OLCUM:rehber-2a,rehber-2b}}

**Kontrol noktası (navigatör):** Kartın her alanı şemadaki bir değer mi? Sonra `Sorumlu` satırına bakın. Prompt'ta ekip listesi olmadığı için model rapordaki ipucunu olduğu gibi yazdı; değer şemaya göre geçerli bir metin ama ne bir kullanıcı adı ne de bu hafta atanabilecek biri. Ders 2.3 §4.5'in uyarısı tam olarak bu: yapılandırılmış çıktı biçimi garanti eder, içeriği etmez. **Kontrol noktası (sürücü):** `python calisma/triage.py schema --json` komutuyla şemayı API'ye gittiği hâliyle görün ve `summary` alanının açıklamasının sonundaki `{maxLength: 120}` ifadesini bulun. Sonra `MAX_TOKENS` değerini geçici olarak 50 yapıp `triage` komutunu çalıştırın: araç kesik JSON'u çözmeye çalışmamalı, `sınırında kesildi` diyen tek satırlık bir hata vermeli. Değeri geri alın.

**Yaygın hatalar:**

- `ImportError: cannot import name 'transform_schema' from 'anthropic'` hatası, `anthropic` paketinin eski olduğunu gösterir: `pip install -U -r requirements.txt`.
- `TypeError: unsupported operand type(s) for |` hatası Python 3.9 ya da daha eski bir sürümde çalıştığınızı gösterir; `str | None` yazımı Python 3.10 ister.
- `Hata: API isteği reddedildi (HTTP 400)` ve mesajda `output_config` geçiyorsa şemayı `{"type": "json_schema", "schema": ...}` biçiminde vermediğiniz anlamına gelir; `call_model` içindeki sözlüğü kontrol edin.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_2.py`](cozum/adim_2.py) ile aynı işi yapıyor olmalı.

<a id="adim-3"></a>

## Adım 3 — Ekip verisi ve iş kuralları

**Sürücü:** Partner A · **Navigatör:** Partner B

**Ne yapacaksınız:** `ekip.yaml` dosyasını okuyacak, bileşen sahiplerini ve açık işleri prompt'a ekleyecek ve şemanın ifade edemediği beş kuralı `Triage` modelinin içine validator olarak yazacaksınız. Kurala uymayan bir karar ekrana hatalarıyla basılacak ve komut çıkış kodu 3 ile bitecek. `--no-rules` kuralları kapatacak, `schema` komutu da kuralları listeleyecek.

**Neden:** Ders 2.4 §1 doğrulamayı üç katmana ayırdı: biçim (JSON çözülebiliyor mu?), şema (alanlar doğru türde mi?) ve iş kuralı (değerler anlamlı mı?). İlk ikisini Adım 2'de kapattınız. Üçüncüsü alan bilgisi ister: "izindeki kişiye iş atanmaz" kuralı hiçbir JSON Schema'yla yazılamaz, çünkü cevabı şemada değil ekip verisinde. Ders 2.4 §4.4 bu tür kuralları `@field_validator` ile şema katmanına çekmeyi gösterdi. Burada iki ayrıntı ekleniyor. Birincisi ekip verisi validator'a **doğrulama bağlamıyla** (`context`) gelir; model kodda sabit bir listeye bağlanmaz, `ekip.yaml` değişince kurallar da değişir. İkincisi `info.data` yalnızca kendinden önce doğrulanmış alanları taşır: öncelik kuralı etkiye, sorumlu kuralı bileşene bakar, bu yüzden alan sırası burada bir bağımlılıktır.

Bir tasarım kararına da dikkat edin: prompt'a kimin hangi bileşenin sahibi olduğu ve açık işler girer, ama kimin izinde olduğu ve kimin kapasitesinin dolduğu girmez. Bu bilgi her gün değişir ve gerçek bir sistemde çoğu zaman başka bir yerde (izin takvimi, iş takip aracı) tutulur. Model onu bilmeden karar verir, kural katmanı denetler. Adım 4'te kuralın hata mesajının bu bilgiyi modele nasıl taşıdığını göreceksiniz.

`from pydantic import ...` satırını şu hâliyle değiştirin:

```python
{{SATIR:cozum/adim_3.py:from pydantic import}}
```

`DEFAULT_PRICING_PATH` tanımının altına ekip dosyasının yolunu, `MAX_REPORT_CHARS` tanımının altına devir çıkış kodunu, `COMPONENT_LABELS` tanımının altına da P0 verilebilen etkileri ekleyin:

```python
{{SATIR:cozum/adim_3.py:DEFAULT_TEAM_PATH = }}

{{SABIT:cozum/adim_3.py:EXIT_NEEDS_HUMAN}}

{{SABIT:cozum/adim_3.py:P0_IMPACTS}}
```

`Triage` sınıfını şu hâliyle değiştirin. Alanlar aynı; sınıfa dört validator eklendi:

```python
{{FN:cozum/adim_3.py:Triage}}
```

`SCHEMAS` tanımının altına kuralların okunur listesini ekleyin; `schema` komutu bu listeyi basacak:

```python
{{SABIT:cozum/adim_3.py:RULES}}
```

`TRIAGE_SYSTEM` tanımını şu hâliyle değiştirin. Ekip bölümü (`{team}`) ve iki kural eklendi:

```python
{{SABIT:cozum/adim_3.py:TRIAGE_SYSTEM}}
```

`read_report` fonksiyonunun altına `Ekip verisi` başlıklı yeni bir bölüm açın:

```python
{{FN:cozum/adim_3.py:load_team}}


{{FN:cozum/adim_3.py:rules_team}}


{{FN:cozum/adim_3.py:owners}}


{{FN:cozum/adim_3.py:availability_problem}}


{{FN:cozum/adim_3.py:available_owners}}


{{FN:cozum/adim_3.py:team_summary}}
```

`parse_reply` fonksiyonunun altına Pydantic hatalarını okunur satırlara çeviren fonksiyonu ekleyin:

```python
{{FN:cozum/adim_3.py:format_errors}}
```

`cmd_schema` ve `cmd_triage` fonksiyonlarını şu hâlleriyle değiştirin:

```python
{{FN:cozum/adim_3.py:cmd_schema}}


{{FN:cozum/adim_3.py:cmd_triage}}
```

`add_run_options` içinde `--model` satırının altına, `build_parser` içinde `--pricing` satırının altına birer seçenek ekleyin:

```python
{{SATIR:cozum/adim_3.py:parser.add_argument("--no-rules"}}
{{SATIR:cozum/adim_3.py:parser.add_argument("--team"}}
```

Son olarak `main` fonksiyonunu şu hâliyle değiştirin; ekip dosyası ücretli komutlardan önce yüklenir ve komuta verilir:

```python
{{FN:cozum/adim_3.py:main}}
```

Validator'ları okurken üç noktaya bakın. Her validator önce `rules_team(info)` ile bağlamı kontrol eder; bağlam yoksa (`--no-rules`) kural atlanır, değer olduğu gibi geçer. Hata mesajları yalnızca neyin yanlış olduğunu değil, neyin doğru olabileceğini de söyler (`atanabilir sahipleri: ...`); bu mesajlar bir sonraki adımda modele gidecek. Pydantic bir yanıttaki tüm alan hatalarını birlikte toplar; iki kural birden ihlal edilirse `format_errors` iki satır döndürür.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
echo $?
python calisma/triage.py triage raporlar/01_iptal_hatasi.md --no-rules
```

Windows PowerShell'de `echo $?` yerine `echo $LASTEXITCODE` yazın.

**Beklenen çıktı:** Kurallar açıkken karar doğrulamadan geçemez: ekranda `Yanıt doğrulamadan geçemedi:` başlığı altında ihlal satırları ve kullanım satırı görünür, çıkış kodu 3'tür. Aynı rapor `--no-rules` ile kart olarak basılır ve 0 ile biter. Ekip özeti prompt'a girince model bu ölçümde kullanıcı adını yazdı (`ayse`), ama kişinin izinde olduğunu bilmiyor: kural tam olarak bunu yakalıyor.

{{OLCUM:rehber-3a,rehber-3b}}

**Kontrol noktası (navigatör):** İhlal mesajını `ekip.yaml` ile karşılaştırın: mesajdaki kişi gerçekten izinde mi, önerilen alternatif gerçekten atanabilir mi? Sonra `python calisma/triage.py schema` çıktısının sonundaki beş kuralı okuyun ve her birinin hangi validator'da yazıldığını bulun. **Kontrol noktası (sürücü):** `ekip.yaml` dosyasında `can` kişisinin `acik_is` değerini 5 yapın ve ilk komutu tekrar çalıştırın. İhlal mesajındaki atanabilir sahipler listesi ne oldu? Bu rapor için doğru davranışın ne olduğunu birlikte tartışın: model başka birini mi seçmeli, yoksa bir insan mı karar vermeli? Değeri 3'e geri alın.

**Yaygın hatalar:**

- Kurallar hiç tetiklenmiyorsa (`ayse` hatasız geçiyorsa) `cmd_triage` içinde `parse_reply` çağrısına bağlamı vermemişsinizdir; üçüncü argüman `{"team": team}` olmalı.
- `KeyError: 'people'` hatası, validator'a `load_team` sonucu yerine YAML'ın ham hâlini verdiğinizi gösterir.
- Öncelik kuralı hiç hata vermiyorsa `Triage` içinde `impact` alanını `priority` alanının altına taşımış olabilirsiniz; `info.data` yalnızca önceki alanları taşır.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_3.py`](cozum/adim_3.py) ile aynı işi yapıyor olmalı.

<a id="adim-4"></a>

## Adım 4 — Yeniden deneme döngüsü

**Sürücü:** Partner B · **Navigatör:** Partner A

**Ne yapacaksınız:** Doğrulamadan geçemeyen yanıtın hatalarını modele geri besleyen ve kararı yeniden isteyen bir döngü (`run_step`) yazacaksınız. Her deneme bir kayda (gate logu) yazılacak ve ekranda deneme deneme görünecek; deneme sayısını `--max-retries` belirleyecek.

**Neden:** Ders 2.4 §5.1 döngünün anatomisini verdi: çağır, çöz, doğrula, hata varsa geri besle, deneme tükenirse planlı bir çıkışa geç. Ders 2.4 §5.2 iki ayrıntının altını çizdi ve ikisi de bu kodda var. Birincisi geri bildirim belirsiz değil spesifiktir: modele "JSON'un yanlış" değil, `format_errors` satırları gider. İkincisi konuşma geçmişi korunur: modelin hatalı yanıtı assistant mesajı, düzeltme isteği user mesajı olarak listeye eklenir, böylece model neyi neden değiştirdiğini görür. Ders 2.4 §5.3'ün uyarısı da `DEFAULT_MAX_RETRIES` değerinde: her deneme bir çağrıdır; 2–3'ün ötesinde iyileşme azalır, maliyet artar. Denemelerin kaydı Ders 2.5 §4.2'deki gate logudur: hangi alan en çok hata alıyor sorusunun cevabı Adım 7'de buradan çıkacak.

`MAX_REPORT_CHARS` tanımının altına varsayılan deneme sayısını, `REPORT_REQUEST` tanımının altına geri bildirim mesajını ekleyin:

```python
{{SABIT:cozum/adim_4.py:DEFAULT_MAX_RETRIES}}

{{SABIT:cozum/adim_4.py:FEEDBACK}}
```

`format_errors` fonksiyonunun altına döngüyü ekleyin. Bölüm başlığını da `Doğrulama ve yeniden deneme` olarak güncelleyebilirsiniz:

```python
{{FN:cozum/adim_4.py:run_step}}
```

`Biçimlendirme` bölümünün başına, `_tr_number` fonksiyonunun üstüne deneme durumlarının etiketlerini; `schema_rows` fonksiyonunun altına gate logunu basan fonksiyonu; `print_triage` fonksiyonunun altına toplam satırını ekleyin:

```python
{{SABIT:cozum/adim_4.py:STATUS_LABELS}}


{{FN:cozum/adim_4.py:print_attempts}}


{{FN:cozum/adim_4.py:print_total}}
```

`cmd_triage` fonksiyonunu şu hâliyle değiştirin; çağrı, çözme ve doğrulama artık `run_step` içinde:

```python
{{FN:cozum/adim_4.py:cmd_triage}}
```

`add_run_options` içinde `--model` satırının altına deneme sayısı seçeneğini ekleyin:

```python
{{SATIR:cozum/adim_4.py:parser.add_argument("--max-retries"}}
```

`run_step` içinde iki satıra özellikle bakın. `messages = messages + [...]` listeyi yerinde değiştirmek yerine yeni bir liste kurar; bir önceki çağrıya giden mesajlar değişmeden kalır ve testler her çağrının tam olarak neyi gördüğünü kontrol edebilir. `except StepStopped` dalı `ValidationError` dalından önce gelir ve döngüden hemen çıkar: kesik ya da reddedilmiş bir yanıtı yeniden denemek aynı sonucu verir.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```

**Beklenen çıktı:** `Denemeler` başlığı altında her deneme bir satır: deneme numarası, durum (`REDDEDİLDİ` ya da `geçti`), model ve kullanım. Reddedilen denemenin altında hata satırları görünür. Geçen denemenin kararı kart olarak basılır, en altta toplam çağrı sayısı ve maliyet yazar.

Referans ölçümde karar üçüncü denemede geçti ve iki ayrı hata sırayla açığa çıktı. Birinci denemede model sorumluyu ad soyadla yazdı (`Ayşe Kaya`); kural "ekip listesinde yok" dedi ve geçerli kullanıcı adlarını listeledi. İkinci denemede model kullanıcı adını düzeltti (`ayse`), bu kez izin kuralına takıldı. Üçüncü denemede hata mesajındaki atanabilir sahibi seçti. Validator bir alanda ilk başarısız kontrolde durduğu için her geri bildirim yalnızca o denemenin hatasını söyler; bir hatanın arkasındaki ikinci hata, ancak birincisi düzelince görünür.

{{OLCUM:rehber-4}}

**Kontrol noktası (navigatör):** Denemelerin girdi token sayısı neden her seferinde büyüyor? Mesaj listesine neyin eklendiğini sayarak açıklayın. Sonra yeniden denemelerin bu rapordaki maliyet payını hesaplayın: ikinci ve üçüncü denemenin maliyeti, toplamın yüzde kaçı? **Kontrol noktası (sürücü):** Komutu `--max-retries 0` ile çalıştırın: araç ilk hatada durmalı ve çıkış kodu 3 olmalı. Sonra `FEEDBACK` içindeki `{errors}` yer tutucusunu geçici olarak silip normal komutu iki kez çalıştırın: model hatanın ne olduğunu bilmeden düzeltebiliyor mu? Yer tutucuyu geri koyun.

**Yaygın hatalar:**

- Model her denemede aynı yanıtı veriyorsa geri bildirimi konuşmaya eklemiyorsunuzdur; döngünün sonunda `messages` değişkeni yeniden atanmalı.
- `Hata: API isteği reddedildi (HTTP 400)` ve mesajda `roles must alternate` geçiyorsa assistant mesajını eklemeyi unutmuşsunuzdur; iki user mesajı art arda gidemez.
- `--max-retries -1` tek satırlık bir hatayla durmalı; durmuyorsa `cmd_triage`'in başındaki kontrolü atlamışsınızdır.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_4.py`](cozum/adim_4.py) ile aynı işi yapıyor olmalı.

<a id="adim-5"></a>

## Adım 5 — Yedek model ve devir sözleşmesi

**Sürücü:** Partner A · **Navigatör:** Partner B

**Ne yapacaksınız:** Birincil modelin denemeleri tükenince `pricing.yaml`'daki yedek modelin aynı konuşmayla bir kez denemesini sağlayacaksınız. Yedek de geçemezse araç, hatanın hangi adımda ve neden olduğunu söyleyen yapılandırılmış bir devir sözleşmesi basacak. `--no-fallback` yedeği kapatacak.

**Neden:** Ders 2.4 §5.4 retry tükendiğinde üç çıkış saydı: hata fırlat, varsayılan değer dön, daha güçlü modele yönlendir. Bu adımda üçüncüsünü kuruyor, birincisini de yapılandırılmış hâle getiriyorsunuz. Ders 2.5 §4.1 bunu "retry-then-fallback gate" olarak adlandırdı, §4.3 de abort sonrası dönen sözleşmeyi tanımladı: `failed_step`, `reason`, `safe_message`, `retryable`. Bu sözleşmeye `violations` alanını ekliyorsunuz; kaydı okuyan ekip lideri modelin neye takıldığını görür. Yedek model konuşmayı sıfırdan başlatmaz: önceki denemeler ve geri bildirimler ona da gider. Maliyet hesabını da yapın (Ders 2.5 §4): varsayılan ayarlarla bir adımın en kötü durumu üç Haiku ve bir Sonnet çağrısıdır.

`select_model` fonksiyonunun altına adımın modellerini seçen fonksiyonu ekleyin:

```python
{{FN:cozum/adim_5.py:step_models}}
```

`run_step` fonksiyonunu şu hâliyle değiştirin. Tek bir model yerine bir model listesi alır; birincil model 1 + `max_retries` kez, sıradaki model bir kez denenir:

```python
{{FN:cozum/adim_5.py:run_step}}
```

`run_step` fonksiyonunun altına devir sözleşmesini, `print_triage` fonksiyonunun altına da sözleşmeyi basan fonksiyonu ekleyin:

```python
{{FN:cozum/adim_5.py:failure}}


{{FN:cozum/adim_5.py:print_failure}}
```

`cmd_triage` fonksiyonunu şu hâliyle değiştirin:

```python
{{FN:cozum/adim_5.py:cmd_triage}}
```

`add_run_options` içinde `--no-rules` satırının altına yedeği kapatan seçeneği ekleyin:

```python
{{SATIR:cozum/adim_5.py:parser.add_argument("--no-fallback"}}
```

`failure` fonksiyonundaki `retryable` alanının mantığını okuyun: kural ihlalinde zinciri daha sonra yeniden çalıştırmak anlamlıdır (izin biter, kapasite boşalır), ama model reddettiyse ya da yanıt kesildiyse aynı istek aynı sonucu verir.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0
python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0 --no-fallback
```

**Beklenen çıktı:** İlk komutta birincil model tek denemesini kullanır; reddedilirse ikinci deneme `sonnet-5-5` ile yapılır ve maliyet satırındaki fark açıkça görünür. Yedek de geçemezse zincir durur. İkinci komutta yedek kapalı olduğu için zincir ilk hatada durur. İki durumda da `İnsana devredildi (çıkış kodu 3)` başlığı altında sözleşme JSON olarak basılır.

Referans ölçümde iki komut da devirle bitti ve bu bir hata değil, bu adımın asıl dersi. Haiku sorumluyu yine ad soyadla yazdı. Sonnet geri bildirimi gördü ve kullanıcı adını düzeltti, ama yalnızca o hatayı gördüğü için izindeki kişiyi seçti ve izin kuralına takıldı. Yedek model daha güçlüdür, ama ona yalnızca açığa çıkmış hatalar gider; Adım 4'teki gibi ikinci bir hata saklıysa tek deneme yetmez. Bir de maliyete bakın: Sonnet'in tek denemesi, Haiku denemesinin yirmi katından fazla.

{{OLCUM:rehber-5a,rehber-5b}}

**Kontrol noktası (navigatör):** Haiku ve Sonnet denemelerinin maliyetini karşılaştırın: yedek model bir denemede kaç Haiku denemesine bedel? Sonra varsayılan ayarlarla (`--max-retries 2`) bir adımın en kötü durumdaki çağrı sayısını ve maliyetini hesaplayın. **Kontrol noktası (sürücü):** İkinci komuttan sonra `echo $?` ile çıkış kodunun 3 olduğunu doğrulayın ve sözleşmedeki `retryable` değerinin neden `true` olduğunu açıklayın. Sonra ilk komutu `--max-retries 1` ile çalıştırın: yedek modele sıra gelmeden kaç hata açığa çıkıyor, yedek model bu kez geçebiliyor mu? Son olarak `--model sonnet-5-5` ile çalıştırın: birincil ve yedek aynı model olduğunda yedeğe geçiş olmamalı.

**Yaygın hatalar:**

- Yedek model hiç devreye girmiyorsa `step_models` yalnızca birincil modeli döndürüyordur; `--no-fallback` değerini ve `pricing.yaml > roller > yedek` anahtarını kontrol edin.
- Yedek model ilk hatayı tekrarlıyorsa konuşmayı ona baştan başlatıyorsunuzdur; dış döngü aynı `messages` listesiyle devam etmeli.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_5.py`](cozum/adim_5.py) ile aynı işi yapıyor olmalı.

<a id="adim-6"></a>

## Adım 6 — İki adımlı zincir

**Sürücü:** Partner B · **Navigatör:** Partner A

**Ne yapacaksınız:** Kararı iki adıma böleceksiniz. Adım A (`extract`) ham rapordan yalnızca olguları çıkaracak: belirti, kapsam, ortam, yeniden üretme adımları, risk işaretleri, anılan kişiler ve iş kimlikleri. Adım B (`decide`) ham raporu hiç görmeden, yalnızca bu olgulara bakarak karar verecek. Her adım kendi kapısından geçecek; sonuç sonuclar/ klasörüne bir kayıt olarak yazılacak.

**Neden:** Ders 2.5 §1 tek prompt'un sınırını anlattı: farklı türde iki iş (metni yapılandırmak ve karar vermek) aynı çağrıda birbirinin kalitesini düşürür, hatanın hangi işte olduğu da görünmez. §2 zincirin dört parçasını tanımladı: step üretir, gate doğrular, policy karar verir, orchestrator sırayı yönetir. Kodunuzda bunların karşılığı `extract_facts` ile `decide` (step), `parse_reply` ve validator'lar (gate), `run_step` içindeki deneme ve yedek mantığı (policy) ve `triage_report` (orchestrator). §2.1'in kuralı da burada uygulanıyor: adımlar arasında konuşma geçmişi değil, doğrulanmış ara artifact taşınır. Raporlarınız bir müşteri e-postası, bir İngilizce ortak mesajı, tek satırlık bir şikâyet; Adım A hepsini aynı yapıya çevirir, Adım B'nin prompt'u ve kuralları da tek bir girdi biçimiyle çalışır. İki adımın kapısı farklıdır: olgularda iş kuralı yoktur, yalnızca şema doğrulanır.

Dosyanın başında `import textwrap` satırının altına `from datetime import datetime` ekleyin. `DEFAULT_TEAM_PATH` tanımının altına sonuç klasörünü ekleyin:

```python
{{SATIR:cozum/adim_6.py:DEFAULT_RESULTS_DIR = }}
```

`Triage` sınıfının üstüne olguların modelini ekleyin, `SCHEMAS` tanımını da iki şemayı gösterecek şekilde değiştirin:

```python
{{FN:cozum/adim_6.py:Facts}}


{{SABIT:cozum/adim_6.py:SCHEMAS}}
```

`TRIAGE_SYSTEM` tanımının üstüne Adım A'nın system prompt'unu, `REPORT_REQUEST` tanımının altına Adım B'nin user mesajını ekleyin:

```python
{{SABIT:cozum/adim_6.py:EXTRACT_SYSTEM}}

{{SABIT:cozum/adim_6.py:FACTS_REQUEST}}
```

`failure` fonksiyonunun altına `Zincir` başlıklı yeni bir bölüm açın:

```python
{{FN:cozum/adim_6.py:extract_facts}}


{{FN:cozum/adim_6.py:decide}}


{{FN:cozum/adim_6.py:triage_report}}
```

`STATUS_LABELS` tanımının altına adım başlıklarını; `print_attempts` fonksiyonunun altına olguları basan fonksiyonu ekleyin:

```python
{{SABIT:cozum/adim_6.py:STEP_TITLES}}


{{FN:cozum/adim_6.py:print_facts}}
```

`print_total` fonksiyonunun altına kaydı basan fonksiyonu ve `Kayıt` başlıklı yeni bir bölümü ekleyin:

```python
{{FN:cozum/adim_6.py:print_record}}


{{FN:cozum/adim_6.py:new_record}}


{{FN:cozum/adim_6.py:result_path}}


{{FN:cozum/adim_6.py:save_record}}


{{FN:cozum/adim_6.py:shown}}
```

`cmd_triage` fonksiyonunu şu hâliyle değiştirin; zinciri `triage_report` yönetir, komut yalnızca kaydı kurar, basar ve yazar:

```python
{{FN:cozum/adim_6.py:cmd_triage}}
```

`build_parser` içinde `add_run_options(p_triage)` satırının altına sonuç dosyası seçeneğini ekleyin:

```python
{{SATIR:cozum/adim_6.py:p_triage.add_argument("--out"}}
```

`decide` fonksiyonunda user mesajının nasıl kurulduğuna bakın: `facts.model_dump_json(indent=2)` doğrulanmış olgu nesnesini JSON'a çevirir. Ham rapor bu fonksiyona hiç gelmez; `triage_report` onu yalnızca `extract_facts`'e verir.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/05_webhook_tekrar.md
```

**Beklenen çıktı:** İki gate logu (`Adım A — olgu çıkarma` ve `Adım B — karar`), aralarında `Olgular` kartı, en altta karar ya da devir sözleşmesi, toplam ve `Kaydedildi: sonuclar/05_webhook_tekrar.json` satırı. Bu raporda İngilizce bir alıntı ve kapanmış bir iş kimliği var; olguların Türkçe çıktığını ve iş kimliğinin `Anılanlar` satırında göründüğünü kontrol edin.

{{OLCUM:rehber-6}}

Bu çıktıda iki şeye dikkat edin; ikisi de bu adımın kontrol noktalarının konusu. Birincisi Adım A raporun son cümlesini kaybetti: ortak tekrarları kendi tarafında ayıkladığı için şu an yeni mükerrer fatura oluşmuyor. Olgularda bu bilgi yok, para riski `evet` olarak işaretlendi ve Adım B'nin bu bilgiyi görmesinin bir yolu kalmadı; karar `data_loss` ve P0 oldu. İkincisi kararın gerekçesi sorunun açık işlerdeki BUG-1047 ile aynı olduğunu söylüyor, ama `duplicate_of` alanı `null`. Kural yalnızca "kimlik listede olmalı" diyebilir, "gerekçen aynı diyorsa alanı doldur" diyemez: gerekçe ile alan arasındaki tutarsızlık şemanın ve kuralların görüş alanının dışında (Ders 2.3 §4.5).

**Kontrol noktası (navigatör):** `sonuclar/05_webhook_tekrar.json` dosyasını açın. `denemeler` listesinde her kaydın `adim` alanı var mı? Olguları raporla cümle cümle karşılaştırın: Adım A raporda olmayan bir şey ekledi mi, raporda olan bir şeyi kaçırdı mı? Kaçırdığı bir bilgiyi Adım B'nin artık hiçbir zaman göremeyeceğini not edin; zincirin bedeli bu. `Facts` şemasına hangi alan eklense (ör. "geçici çözüm ya da hafifletici durum") bu bilgi kaybolmazdı? **Kontrol noktası (sürücü):** `python calisma/triage.py schema` çıktısında iki şemanın da göründüğünü kontrol edin. Sonra `raporlar/08_tracking_timezone.md` raporunu çalıştırın: İngilizce rapordan çıkan olgular Türkçe mi, karar Adım B'nin kurallarından geçti mi?

**Yaygın hatalar:**

- `AttributeError: 'dict' object has no attribute 'model_dump_json'` hatası, `decide` fonksiyonuna `Facts` nesnesi yerine onun sözlük hâlini verdiğinizi gösterir; `triage_report` içinde `found["value"]` kullanın.
- Adım B'nin user mesajında ham rapor görünüyorsa `decide` içinde `REPORT_REQUEST` yerine `FACTS_REQUEST` kullanın.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_6.py`](cozum/adim_6.py) ile aynı işi yapıyor olmalı.

<a id="adim-7"></a>

## Adım 7 — Toplu çalıştırma, metrikler ve rol takası

**Önce birlikte kodlayın, sonra roller:** Partner A kural sahibi, Partner B pipeline sahibi; ardından takas.

**Ne yapacaksınız:** `batch` komutu bir klasördeki tüm raporları zincirden geçirip kayıtları JSON Lines dosyasına yazacak. `report` komutu bu kayıtlardan metrik çıkaracak: adım başına ilk denemede geçme oranı, ortalama deneme, yedek model kullanımı, hata veren alanlar, maliyet ve yeniden denemelerin payı. `--labels` verilirse kararlar beklenen kararlarla alan alan karşılaştırılacak. Sonra roller ayrışacak: biriniz kuralları zorlayan yeni raporlar ve etiketler yazacak, diğeriniz onları çalıştırıp hangi kuralın neden tetiklendiğini tahmin edecek.

**Neden:** Ders 2.5 §4.2 gate loglarını "chain'in ilk ve en ucuz eval metriği" olarak tanımladı; Ders 2.4 §5.3 de retry oranının bir prompt kalitesi göstergesi olduğunu söyledi: başarısızlık oranı yüksekse sorun retry sayısında değil, prompt'ta ya da şemadadır. `report` komutu bu iki fikri sayıya çeviriyor. Etiket dosyası Ders 2.6'daki golden inputs setidir: elle seçilmiş, her çalıştırmada aynı kalan sekiz örnek; Ders 2.7 bunu metrikleriyle yönetilen bir golden dataset'e büyütür. Retry oranı kuralların ne kadar zorlandığını, etiket uyumu kararların ne kadar doğru olduğunu ölçer. İkisi farklı şeylerdir; bütün kurallardan geçen bir karar yine de yanlış öncelikte olabilir.

Dosyanın başında `import textwrap` satırının altına `from collections import Counter` ekleyin. `read_report` fonksiyonunun altına iki okuyucu ekleyin:

```python
{{FN:cozum/triage.py:load_records}}


{{FN:cozum/triage.py:load_labels}}
```

`triage_report` fonksiyonunun altına `Metrikler` başlıklı yeni bir bölüm açın:

```python
{{SABIT:cozum/triage.py:LABEL_FIELDS}}


{{FN:cozum/triage.py:step_runs}}


{{FN:cozum/triage.py:summarize}}


{{FN:cozum/triage.py:label_agreement}}
```

`fmt_usd` fonksiyonunun altına yüzde biçimini; `print_record` fonksiyonunun altına üç tablo fonksiyonunu; `save_record` fonksiyonunun altına JSON Lines yazıcısını ekleyin:

```python
{{FN:cozum/triage.py:fmt_pct}}


{{FN:cozum/triage.py:batch_row}}


{{FN:cozum/triage.py:print_summary}}


{{FN:cozum/triage.py:print_agreement}}


{{FN:cozum/triage.py:save_records}}
```

`cmd_triage` fonksiyonunun altına iki komutu ekleyin:

```python
{{FN:cozum/triage.py:cmd_batch}}


{{FN:cozum/triage.py:cmd_report}}
```

`build_parser` içinde `return parser` satırının üstüne, birer boş satırla ayırarak iki komutun tanımını ekleyin. `batch` aynı ortak seçenekleri `add_run_options` ile alır:

```python
{{SATIR:cozum/triage.py:p_batch = sub.add_parser("batch"}}
{{SATIR:cozum/triage.py:p_batch.add_argument("folder"}}
{{SATIR:cozum/triage.py:add_run_options(p_batch)}}
{{SATIR:cozum/triage.py:p_batch.add_argument("--out"}}

{{SATIR:cozum/triage.py:p_report = sub.add_parser("report"}}
{{SATIR:cozum/triage.py:p_report.add_argument("results"}}
{{SATIR:cozum/triage.py:p_report.add_argument("--labels"}}
```

Son olarak `main` fonksiyonunu şu hâliyle değiştirin; `report` çağrı yapmayan komutlara, `batch` ücretli komutlara eklendi:

```python
{{FN:cozum/triage.py:main}}
```

`summarize` fonksiyonundaki `retry_payi` hesabına bakın: ikinci ve sonraki denemelerin maliyeti toplamın ne kadarı? Bu sayı, kurallarınızın ve prompt'unuzun bir arada ne kadar "sürtünme" ürettiğinin parasal karşılığıdır.

**Çalıştırın:**

```bash
python calisma/triage.py batch raporlar
python calisma/triage.py report sonuclar/batch.jsonl --labels etiketler.yaml
```

**Beklenen çıktı:** `batch` her rapor için bir satır basar: durum, öncelik, bileşen, sorumlu, kopya ve iki adımın deneme sayıları (`3+1`, yedek modelin devreye girdiğini gösterir). `report` önce adım tablosunu, sonra hata veren alanları, maliyet satırını ve etiket uyumunu basar.

{{OLCUM:rehber-7a,rehber-7b}}

Referans ölçümün hikâyesi şu. Sekiz raporun hepsi karara ulaştı ve yedek modele hiç gerek kalmadı, ama karar adımında yalnızca iki rapor ilk denemede geçti; yeniden denemeler toplam maliyetin neredeyse yarısı. Ders 2.4 §5.3'ün eşiği %30–40 başarısızlıktı; burada ilk denemelerin dörtte üçü reddedildi. Hata veren alanlara bakınca neden belli oluyor: `suggested_assignee` hatalarının bir kısmı gerçek kural ihlali (izin, dolu kapasite), ama neredeyse yarısı biçim hatası: model kullanıcı adı yerine ad soyad yazıyor. Bu bir model sorunu değil, prompt sorunu; ekip özetindeki `ayse: Ayşe Kaya` satırı iki adayı yan yana koyuyor. `summary` hataları da şemanın API'de uygulanmayan kısıtından geliyor: özet 120 karakteri aşıyor. Etiket uyumunda ise farklı bir tür hata var: 05 numaralı raporda Adım 6'da gördüğünüz bilgi kaybı P0 kararına dönüştü, 08 numaralı raporda da bileşen sınırı (herkese açık takip sayfası API'nin mi, panelin mi?) tartışmalı. Kurallardan geçen bir karar yine de yanlış olabilir.

### Rol takası

Kod bittiğinde roller ayrışır. Her tur yaklaşık 30 dakika sürer; sonra yer değiştirirsiniz.

**Kural sahibi** `raporlar_ekip/` adında bir klasör açar ve içine kuralları zorlayacak iki ya da üç rapor yazar: raporu yazanın kapasitesi dolu birini önerdiği bir ödeme hatası, "P0!" diye başlayan görsel bir sorun, kapanmış bir işe atıf yapan bir tekrar. İsterse `ekip.yaml` dosyasının bir kopyasını (`ekip_tur1.yaml`) düzenler; örneğin bir bileşenin bütün sahiplerini izne çıkarır. Her rapor için beklenen kararı `etiketler_ekip.yaml` dosyasına yazar ve hangi kuralı tetiklemeyi beklediğini bir kâğıda not eder.

**Pipeline sahibi** raporları açmadan çalıştırır:

```bash
python calisma/triage.py --team ekip_tur1.yaml batch raporlar_ekip --out sonuclar/tur1.jsonl
python calisma/triage.py report sonuclar/tur1.jsonl --labels etiketler_ekip.yaml
```

Sonra yalnızca gate loguna ve `report` çıktısına bakarak her raporda hangi kuralın tetiklendiğini ve neden tetiklendiğini tahmin eder. Kural sahibi notlarını açar; tahminler karşılaştırılır. Bir rapor insana devredildiyse bunun doğru davranış olup olmadığını birlikte tartışın.

**Kontrol noktası (rol takasından önce, birlikte):** `report` çıktısındaki `suggested_assignee` hatalarının kaçının biçim (ad soyad), kaçının kural (izin, kapasite) hatası olduğunu `sonuclar/batch.jsonl` içindeki `hatalar` alanlarından sayın. Sonra tek bir değişiklik yapın: `Triage` şemasında `suggested_assignee` alanının açıklamasına "yalnızca kullanıcı adı (ör. can); ad soyad yazma" ekleyin ve `batch` ile `report` komutlarını yeniden çalıştırın. İlk denemede geçme oranı, yeniden denemelerin payı ve etiket uyumu nasıl değişti? Bu, Ders 2.6'daki baseline ve tek değişkenli iterasyonun ta kendisi; değişikliği tutup tutmayacağınıza sayılara bakarak karar verin.

**Kontrol noktası (kural sahibi):** Yazdığınız raporlardan en az biri ilk denemede reddedildi mi? Hiçbiri reddedilmediyse modeli zorlayan şey raporda değil kuraldaydı; bir raporu değiştirip tekrar deneyin. **Kontrol noktası (pipeline sahibi):** `report` çıktısındaki hata veren alanlar tablosu, kural sahibinin notlarıyla örtüşüyor mu? Örtüşmeyen bir satır varsa ilgili kaydı `sonuclar/tur1.jsonl` içinde bulun ve `hatalar` alanını okuyun.

**Yaygın hatalar:**

- `Hata: raporlar_ekip: .md uzantılı rapor yok.` mesajı, raporları `.txt` olarak kaydettiğinizi gösterir; `batch` yalnızca `.md` dosyalarını okur.
- Etiket uyumunda `karar yok` görüyorsanız o rapor insana devredilmiştir; kaydın `hata` alanını okuyun.
- `Hata: etiketler_ekip.yaml: ... bilinmeyen alan` mesajı, etiket dosyasında `LABEL_FIELDS` dışında bir alan kullandığınızı gösterir.

**Bitirdiğinizde:** Dosyanız tam çözüm olan [`cozum/triage.py`](cozum/triage.py) ile aynı işi yapıyor olmalı.

<a id="takildiginda"></a>

## Takıldığında

- **Ara sürümle karşılaştırın.** Her adımın sonunda dosyanın ulaşması gereken hâl `cozum/adim_N.py` dosyasında. Farkı görmek için: `diff calisma/triage.py cozum/adim_4.py` (Windows: `fc calisma\triage.py cozum\adim_4.py`)
- **Ara sürümden devam edin.** Dosyanız bozulduysa o adımın ara sürümünü kopyalayıp oradan ilerleyebilirsiniz: `cp cozum/adim_4.py calisma/triage.py`
- **Satırın nedenini okuyun.** [`kod-rehberi-yan-yana.html`](kod-rehberi-yan-yana.html) tam çözümün her parçasının karşısında açıklamasını gösterir; [`kod-rehberi.html`](kod-rehberi.html) `triage`, `batch` ve `report` komutlarının kodda hangi fonksiyonlardan geçtiğini adım adım izletir ve iş kurallarını tarayıcıda denemenizi sağlar.
- **Parametreleri hatırlayın.** [`demo.html`](demo.html) sayfasının "Parametreler" sekmesi tüm komutları ve seçenekleri örnekleriyle açıklar; aynı listeyi `python calisma/triage.py triage --help` ile terminalde de görebilirsiniz.
- **Çağrı yapmadan deneyin.** `sonuclar/batch.jsonl` dosyası repoda gerçek bir ölçümle gelir; `report` komutunu API anahtarı olmadan bu dosyayla deneyebilirsiniz. `schema` komutu da hiç çağrı yapmaz.

Projeyi bitirdiğinizde platformdaki proje sayfasının "Kontrol noktaları" listesini birlikte gözden geçirin; listedeki her madde projenin bir isterine karşılık gelir.
